from __future__ import annotations

from typing import Any, Callable

from app.models import (
    AnalyteStatus,
    CAPAAction,
    CAPADraft,
    Disposition,
    NodeName,
    RunState,
    SOPCitation,
)
from app.services.llm_client import GeminiLLMClient, LLMUnavailableError
from app.storage.repository import StorageRepository

CAPA_SYSTEM_PROMPT = """You are Agent 3 (Deviation & CAPA Drafter) in an ISO 22000 / HACCP dairy QC lab.
Draft a rigorous, specific Deviation Report and Corrective & Preventive Action (CAPA) plan based ONLY on the measured analytes, drift findings, and retrieved SOP documents.

Hard requirements:
1. If any analyte has status CRITICAL, recommended_disposition MUST be "REJECT_QUARANTINE" and severity MUST be "CRITICAL".
2. If there are WARN, MISSING, or drift findings (with no CRITICAL), recommended_disposition MUST be "HOLD_QA_REVIEW".
3. Cite ONLY doc_ids that appear in the provided Retrieved SOPs list.
4. Include at least one "immediate_containment", one "corrective", and one "preventive" action. Each action description must be specific (>= 35 characters), naming concrete equipment, tests, or thresholds, and citing both a valid cited_sop_id and a breached/drifting analyte_key.

Return ONLY valid JSON matching this schema:
{
  "deviation_summary": "<concise technical summary>",
  "severity": "MINOR" | "MAJOR" | "CRITICAL",
  "recommended_disposition": "PASS" | "HOLD_QA_REVIEW" | "REJECT_QUARANTINE",
  "root_cause_hypotheses": ["<hypothesis 1>", "<hypothesis 2>"],
  "actions": [
    {
      "action_type": "immediate_containment" | "corrective" | "preventive",
      "description": "<specific technical action>",
      "owner_role": "<e.g. QA Lead, Process Engineer, Micro Lab>",
      "target_hours": <integer>,
      "cited_sop_id": "<doc_id from retrieved SOPs>",
      "cited_analyte": "<analyte_key>"
    }
  ],
  "cited_sop_ids": ["<doc_id>"],
  "cited_historical_lots": ["<lot_id if relevant>"]
}"""


def _deterministic_capa_fallback(
    state: RunState, version: int, sops: list[SOPCitation], reason_tag: str
) -> CAPADraft:
    """Grounded deterministic CAPA generator used when LLMs are unavailable (safe-mode)."""
    flagged = [r for r in state.spec_results if r.status != AnalyteStatus.PASS]
    drift_keys = [d.analyte_key for d in state.drift_findings]
    primary_analyte = (
        flagged[0].analyte_key
        if flagged
        else (drift_keys[0] if drift_keys else state.spec_results[0].analyte_key)
    )
    primary_sop = sops[0].doc_id if sops else "SOP-MICRO-01"
    secondary_sop = sops[1].doc_id if len(sops) > 1 else primary_sop

    if state.has_critical_breach:
        disposition = Disposition.REJECT_QUARANTINE
        severity = "CRITICAL"
    else:
        disposition = Disposition.HOLD_QA_REVIEW
        severity = "MAJOR"

    breach_desc = ", ".join(
        f"{r.display_name}={r.value} {r.unit} ({r.status.value})" for r in flagged
    )
    drift_desc = "; ".join(d.summary for d in state.drift_findings)
    summary_parts = [p for p in [breach_desc, drift_desc] if p]
    deviation_summary = (
        f"Lot {state.lot_id} ({state.product_name}, {state.production_line}) flagged for "
        + " | ".join(summary_parts)
    )

    actions = [
        CAPAAction(
            action_type="immediate_containment",
            description=(
                f"Segregate and tag all pallets from {state.lot_id} under {disposition.value}; "
                f"verify bracketed lots on {state.production_line} per {primary_sop}."
            ),
            owner_role="QA Lead",
            target_hours=2 if state.has_critical_breach else 4,
            cited_sop_id=primary_sop,
            cited_analyte=primary_analyte,
        ),
        CAPAAction(
            action_type="corrective",
            description=(
                f"Perform root-cause inspection of {state.production_line} thermal/sanitation controls, "
                f"execute full CIP verification, and run confirmation assays for {primary_analyte}."
            ),
            owner_role="Process Engineer",
            target_hours=12,
            cited_sop_id=primary_sop,
            cited_analyte=primary_analyte,
        ),
        CAPAAction(
            action_type="preventive",
            description=(
                f"Update preventive maintenance checklist and tighten SPC alert limits for {primary_analyte} "
                f"across {state.production_line} with 3-lot verification sign-off."
            ),
            owner_role="Plant Quality Manager",
            target_hours=48,
            cited_sop_id=secondary_sop,
            cited_analyte=primary_analyte,
        ),
    ]

    hist_lots = []
    for d in state.drift_findings:
        hist_lots.extend([lid for lid in d.recent_lots if lid != state.lot_id])

    return CAPADraft(
        version=version,
        deviation_summary=deviation_summary,
        severity=severity,
        recommended_disposition=disposition,
        root_cause_hypotheses=[
            f"Process or hygiene excursion on {state.production_line} impacting {primary_analyte} ({sops[0].title if sops else 'HACCP protocol'}).",
            "Potential sensor drift, raw-material holding lag, or sanitation gasket wear requiring physical audit.",
        ],
        actions=actions,
        cited_sop_ids=list(dict.fromkeys([primary_sop, secondary_sop])),
        cited_historical_lots=list(dict.fromkeys(hist_lots))[:5],
        model_used=reason_tag,
    )


async def run_capa_drafter_agent(
    state: RunState,
    repo: StorageRepository,
    llm: GeminiLLMClient,
    emit: Callable[[str, str, str, dict[str, Any]], None],
) -> RunState:
    """Agent 3: Retrieves HACCP SOPs from vector memory and drafts cited Deviation/CAPA."""
    version = len(state.capa_drafts) + 1

    # 1. Retrieve relevant SOPs & historical CAPAs via vector search (once per run, reuse on retries)
    if not state.retrieved_sops:
        flagged_names = [r.display_name for r in state.spec_results if r.status != AnalyteStatus.PASS]
        drift_names = [d.display_name for d in state.drift_findings]
        query = f"{state.product_name} {' '.join(flagged_names + drift_names)} deviation CAPA quarantine"
        sops = await repo.search_sops(query_text=query, top_k=3, allow_remote=False)
        state.retrieved_sops = sops
        emit(
            NodeName.CAPA_DRAFTER.value,
            "tool_called",
            f"Vector Memory ({repo.backend_name}) retrieved {len(sops)} SOPs: {', '.join(s.doc_id for s in sops)}",
            {"tool": "vector_memory_search", "backend": repo.backend_name, "doc_ids": [s.doc_id for s in sops]},
        )

    # Fault injection #1: simulate weak/uncited CAPA on v1 to demonstrate Gatekeeper rejection + revision loop
    if version == 1 and state.fault_injection.simulate_weak_capa_once:
        weak = CAPADraft(
            version=1,
            deviation_summary=f"Minor lab issue noted on {state.lot_id}.",
            severity="MINOR",
            recommended_disposition=Disposition.HOLD_QA_REVIEW,
            root_cause_hypotheses=["Possible lab variance"],
            actions=[
                CAPAAction(
                    action_type="corrective",
                    description="Check again later",
                    owner_role="Lab Tech",
                    target_hours=24,
                    cited_sop_id="SOP-UNKNOWN-99",
                    cited_analyte="unknown_analyte",
                )
            ],
            cited_sop_ids=[],
            cited_historical_lots=[],
            model_used="fault-injected-weak-v1",
        )
        state.capa_drafts.append(weak)
        emit(
            NodeName.CAPA_DRAFTER.value,
            "tool_called",
            "Fault injection: emitted weak/uncited CAPA v1 to test Gatekeeper Reviewer loop",
            {"fault": "simulate_weak_capa_once", "version": 1},
        )
        return state

    # Build prompt including any previous Gatekeeper critique
    flagged_lines = "\n".join(
        f"- {r.analyte_key} ({r.display_name}): {r.value} {r.unit} | status={r.status.value} | {r.margin_note}"
        for r in state.spec_results
        if r.status != AnalyteStatus.PASS
    )
    drift_lines = "\n".join(f"- {d.analyte_key}: {d.summary}" for d in state.drift_findings) or "None"
    sop_lines = "\n".join(
        f"- [{s.doc_id}] {s.title} ({s.section}): {s.snippet}" for s in state.retrieved_sops
    )

    critique_block = ""
    if state.reviewer_decisions:
        last_dec = state.reviewer_decisions[-1]
        viols = "\n".join(f"  - [{v.rule_id}] {v.message}" for v in last_dec.violations)
        critique_block = (
            f"\n\nPREVIOUS DRAFT WAS REJECTED BY GATEKEEPER REVIEWER (Attempt {last_dec.attempt}).\n"
            f"Critique: {last_dec.critique}\nViolations you MUST fix:\n{viols}\n"
        )

    user_prompt = (
        f"Lot ID: {state.lot_id}\n"
        f"Product: {state.product_name} ({state.product_code})\n"
        f"Production Line: {state.production_line}\n"
        f"Has Critical Breach: {state.has_critical_breach}\n\n"
        f"Flagged Analytes:\n{flagged_lines or 'None'}\n\n"
        f"Multi-Batch Drift Findings:\n{drift_lines}\n\n"
        f"Retrieved HACCP SOPs:\n{sop_lines}"
        f"{critique_block}"
    )

    try:
        res = await llm.generate_json(
            system_prompt=CAPA_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            faults=state.fault_injection,
            on_event=lambda etype, msg, det: emit(NodeName.CAPA_DRAFTER.value, etype, msg, det),
        )
        draft = CAPADraft.model_validate({**res.data, "version": version, "model_used": res.model_used})
        if res.model_used not in state.models_used:
            state.models_used.append(res.model_used)
        if res.fallback_triggered:
            state.fallbacks_triggered += 1
    except Exception:
        draft = _deterministic_capa_fallback(state, version, state.retrieved_sops, "deterministic-safe-fallback")
        if state.fault_injection.simulate_all_llm_outage:
            state.escalated_to_human = True

    # Fault injection #2: simulate an LLM hallucinating PASS on a critical/warning batch
    if version == 1 and state.fault_injection.simulate_hallucinated_pass:
        draft.recommended_disposition = Disposition.PASS
        draft.model_used = f"{draft.model_used}+hallucinated-pass"
        emit(
            NodeName.CAPA_DRAFTER.value,
            "tool_called",
            "Fault injection: simulated LLM hallucinating PASS disposition to test deterministic Safety Floor",
            {"fault": "simulate_hallucinated_pass", "version": version},
        )

    state.capa_drafts.append(draft)
    return state
