from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, AsyncIterator

from app.agents.audit_escalation import run_audit_escalation_agent
from app.agents.capa_drafter import run_capa_drafter_agent
from app.agents.gatekeeper_reviewer import run_gatekeeper_reviewer_agent
from app.agents.ingestion import run_ingestion_agent
from app.agents.spec_compliance import run_spec_compliance_agent
from app.config import Settings
from app.models import BatchSubmission, NodeName, RunState, TraceEvent, utc_now_iso
from app.services.llm_client import GeminiLLMClient
from app.storage.repository import StorageRepository


class QCLabOrchestrator:
    """Explicit typed async state-graph orchestrator with step checkpointing and SSE streaming.

    Graph topology:
      ingestion
        -> spec_compliance
          -> [clean PASS] -> audit_escalation
          -> [warn / drift / critical] -> capa_drafter
            -> gatekeeper_reviewer
              -> [blocked & retries < max] -> capa_drafter
              -> [approved OR max retries reached (escalate)] -> audit_escalation
    """

    def __init__(self, settings: Settings, repo: StorageRepository, llm: GeminiLLMClient | None = None):
        self.settings = settings
        self.repo = repo
        self.llm = llm or GeminiLLMClient(settings)
        self._subscribers: dict[str, list[asyncio.Queue[TraceEvent | None]]] = {}

    def subscribe(self, run_id: str) -> asyncio.Queue[TraceEvent | None]:
        q: asyncio.Queue[TraceEvent | None] = asyncio.Queue()
        self._subscribers.setdefault(run_id, []).append(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue[TraceEvent | None]) -> None:
        subs = self._subscribers.get(run_id)
        if subs and q in subs:
            subs.remove(q)

    def _emit(
        self,
        state: RunState,
        node: str,
        event_type: str,
        message: str,
        details: dict[str, Any] | None = None,
        latency_ms: float | None = None,
    ) -> None:
        evt = TraceEvent(
            run_id=state.run_id,
            node=node,
            event_type=event_type,  # type: ignore[arg-type]
            message=message,
            latency_ms=latency_ms,
            details=details or {},
        )
        state.trace_events.append(evt)
        for q in self._subscribers.get(state.run_id, []):
            q.put_nowait(evt)

    def _finish_stream(self, run_id: str) -> None:
        for q in self._subscribers.get(run_id, []):
            q.put_nowait(None)

    def create_initial_state(
        self,
        submission: BatchSubmission,
        attachment_base64: str | None = None,
        attachment_mime: str | None = None,
    ) -> RunState:
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        state = RunState(
            run_id=run_id,
            lot_id=submission.lot_id,
            product_code=submission.product_code,
            production_line=submission.production_line,
            sampled_at=submission.sampled_at,
            raw_text=submission.raw_text,
            raw_readings=submission.readings,
            source_filename=submission.source_filename,
            attachment_base64=attachment_base64,
            attachment_mime=attachment_mime,
            fault_injection=submission.fault_injection,
        )
        self.repo.save_run(state)
        return state

    async def execute(self, state: RunState) -> RunState:
        t0 = time.perf_counter()
        self._emit(
            state,
            "orchestrator",
            "run_started",
            f"Started QC Lab Copilot graph for lot {state.lot_id} ({state.product_code})",
            {"lot_id": state.lot_id, "product_code": state.product_code},
        )

        def emit_cb(node: str, etype: str, msg: str, det: dict[str, Any]) -> None:
            self._emit(state, node, etype, msg, det)

        next_node: NodeName | None = NodeName.INGESTION
        node_attempts: dict[str, int] = {}

        try:
            while next_node is not None:
                node_key = next_node.value
                attempt = node_attempts.get(node_key, 0) + 1
                node_attempts[node_key] = attempt
                state.current_node = node_key

                node_t0 = time.perf_counter()
                self._emit(
                    state,
                    node_key,
                    "node_started",
                    f"Entering {node_key} (attempt {attempt})",
                    {"attempt": attempt},
                )

                if next_node == NodeName.INGESTION:
                    state = await run_ingestion_agent(state, self.llm, emit_cb)
                    next_node = NodeName.SPEC_COMPLIANCE

                elif next_node == NodeName.SPEC_COMPLIANCE:
                    state = await run_spec_compliance_agent(state, self.repo, emit_cb)
                    if state.has_critical_breach or state.has_warning_or_drift:
                        next_node = NodeName.CAPA_DRAFTER
                    else:
                        next_node = NodeName.AUDIT_ESCALATION

                elif next_node == NodeName.CAPA_DRAFTER:
                    state = await run_capa_drafter_agent(state, self.repo, self.llm, emit_cb)
                    next_node = NodeName.GATEKEEPER_REVIEWER

                elif next_node == NodeName.GATEKEEPER_REVIEWER:
                    state = await run_gatekeeper_reviewer_agent(state, self.llm, emit_cb)
                    last_dec = state.reviewer_decisions[-1]
                    if last_dec.approved:
                        next_node = NodeName.AUDIT_ESCALATION
                    elif state.reviewer_retries < self.settings.reviewer_max_retries:
                        state.reviewer_retries += 1
                        self._emit(
                            state,
                            node_key,
                            "retry_scheduled",
                            f"Routing back to capa_drafter for revision (retry {state.reviewer_retries}/{self.settings.reviewer_max_retries})",
                            {"retry": state.reviewer_retries, "max_retries": self.settings.reviewer_max_retries},
                        )
                        next_node = NodeName.CAPA_DRAFTER
                    else:
                        state.escalated_to_human = True
                        self._emit(
                            state,
                            node_key,
                            "safety_floor_blocked",
                            f"Max reviewer retries ({self.settings.reviewer_max_retries}) reached -> escalating to Human QA Lead",
                            {"escalated_to_human": True},
                        )
                        next_node = NodeName.AUDIT_ESCALATION

                elif next_node == NodeName.AUDIT_ESCALATION:
                    state = await run_audit_escalation_agent(state, self.repo, emit_cb)
                    next_node = None

                node_ms = round((time.perf_counter() - node_t0) * 1000.0, 2)
                if node_key not in state.completed_nodes:
                    state.completed_nodes.append(node_key)
                self._emit(
                    state,
                    node_key,
                    "node_completed",
                    f"Completed {node_key} in {node_ms} ms",
                    {"attempt": attempt},
                    latency_ms=node_ms,
                )

                # Persist step checkpoint + updated run state
                self.repo.save_checkpoint(state.run_id, node_key, attempt, state)
                self.repo.save_run(state)

            state.status = "COMPLETED"
            state.current_node = None
            state.completed_at = utc_now_iso()
            state.total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self._emit(
                state,
                "orchestrator",
                "run_completed",
                f"Run completed with disposition {state.final_disposition.value if state.final_disposition else 'UNKNOWN'} in {state.total_latency_ms} ms",
                {
                    "disposition": state.final_disposition.value if state.final_disposition else None,
                    "audit_hash": state.audit_hash,
                },
                latency_ms=state.total_latency_ms,
            )
            self.repo.save_run(state)
        except Exception as exc:
            state.status = "FAILED"
            state.error = str(exc)
            state.completed_at = utc_now_iso()
            state.total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self._emit(
                state,
                state.current_node or "orchestrator",
                "node_failed",
                f"Workflow failed: {exc}",
                {"error": str(exc)},
                latency_ms=state.total_latency_ms,
            )
            self.repo.save_run(state)
        finally:
            self._finish_stream(state.run_id)

        return state

    async def stream_events(self, run_id: str) -> AsyncIterator[str]:
        """Yield SSE-formatted trace events for a running or completed workflow."""
        q = self.subscribe(run_id)
        try:
            existing = self.repo.get_run(run_id)
            sent_count = 0
            if existing:
                for evt in existing.trace_events:
                    yield f"data: {evt.model_dump_json()}\n\n"
                    sent_count += 1
                if existing.status in ("COMPLETED", "FAILED"):
                    yield f"event: done\ndata: {existing.model_dump_json()}\n\n"
                    return

            while True:
                evt = await asyncio.wait_for(q.get(), timeout=60.0)
                if evt is None:
                    final_state = self.repo.get_run(run_id)
                    if final_state:
                        yield f"event: done\ndata: {final_state.model_dump_json()}\n\n"
                    break
                yield f"data: {evt.model_dump_json()}\n\n"
        except asyncio.TimeoutError:
            yield "event: timeout\ndata: {}\n\n"
        finally:
            self.unsubscribe(run_id, q)
