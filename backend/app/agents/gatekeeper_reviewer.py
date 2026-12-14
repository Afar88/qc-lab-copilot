from __future__ import annotations

from typing import Any, Callable

from app.models import (
    AnalyteStatus,
    CAPADraft,
    Disposition,
    NodeName,
    ReviewerDecision,
    ReviewerViolation,
    RunState,
)
from app.services.llm_client import GeminiLLMClient, LLMUnavailableError

REVIEWER_SYSTEM_PROMPT = """You are Agent 4 (Independent Gatekeeper / QA Reviewer) in a dairy QC laboratory.
Audit the CAPA draft strictly for technical accuracy, completeness, and food-safety compliance.
Return ONLY valid JSON:
{
  "approved": true | false,
  "critique": "<concise audit assessment>",
  "advisory_notes": ["<optional non-blocking suggestion>"]
}"""


def _deterministic_safety_and_quality_check(
    state: RunState, draft: CAPADraft
) -> tuple[list[ReviewerViolation], bool, Disposition | None]:
    """Deterministic Safety Floor & CAPA Citation Validator (cannot be bypassed by LLM)."""
    violations: list[ReviewerViolation] = []
    safety_floor_triggered = False
    enforced_disposition: Disposition | None = None

    # 1. Hard Food-Safety Floor: CRITICAL breach -> MUST be REJECT_QUARANTINE
    if state.has_critical_breach and draft.recommended_disposition != Disposition.REJECT_QUARANTINE:
        safety_floor_triggered = True
        enforced_disposition = Disposition.REJECT_QUARANTINE
        violations.append(
            ReviewerViolation(
                rule_id="SF-001",
                severity="BLOCKING",
                message=(
                    f"Safety Floor BLOCK: Draft recommended '{draft.recommended_disposition.value}' "
                    f"despite CRITICAL analyte breach. Mandatory disposition is REJECT_QUARANTINE."
                ),
            )
        )

    # 2. Hard Warning/Drift Floor: WARN/MISSING/Drift -> CANNOT be PASS
    if (
        not state.has_critical_breach
        and state.has_warning_or_drift
        and draft.recommended_disposition == Disposition.PASS
    ):
        safety_floor_triggered = True
        enforced_disposition = Disposition.HOLD_QA_REVIEW
        violations.append(
            ReviewerViolation(
                rule_id="SF-002",
                severity="BLOCKING",
                message=(
                    "Safety Floor BLOCK: Draft recommended PASS despite warning/drift findings. "
                    "Mandatory disposition is HOLD_QA_REVIEW."
                ),
            )
        )

    # 3. Grounded SOP citations
    valid_sop_ids = {s.doc_id for s in state.retrieved_sops}
    if not draft.cited_sop_ids:
        violations.append(
            ReviewerViolation(
                rule_id="CIT-001",
                severity="BLOCKING",
                message="CAPA draft cites zero HACCP SOP documents. Must cite at least one retrieved SOP.",
            )
        )
    else:
        invalid_sops = [sid for sid in draft.cited_sop_ids if sid not in valid_sop_ids]
        if invalid_sops:
            violations.append(
                ReviewerViolation(
                    rule_id="CIT-002",
                    severity="BLOCKING",
                    message=f"CAPA draft cites unverified SOP IDs not in retrieved context: {invalid_sops}",
                )
            )

    # 4. Action completeness & specificity
    flagged_keys = {
        r.analyte_key for r in state.spec_results if r.status != AnalyteStatus.PASS
    } | {d.analyte_key for d in state.drift_findings}

    action_types = {a.action_type for a in draft.actions}
    if "immediate_containment" not in action_types:
        violations.append(
            ReviewerViolation(
                rule_id="ACT-001",
                severity="BLOCKING",
                message="Missing required 'immediate_containment' action for lot segregation.",
            )
        )
    if "corrective" not in action_types:
        violations.append(
            ReviewerViolation(
                rule_id="ACT-002",
                severity="BLOCKING",
                message="Missing required 'corrective' action addressing root cause.",
            )
        )

    for idx, act in enumerate(draft.actions, start=1):
        if len(act.description.strip()) < 25:
            violations.append(
                ReviewerViolation(
                    rule_id="ACT-003",
                    severity="BLOCKING",
                    message=f"Action #{idx} is too vague ('{act.description}'). Must specify concrete steps (>=25 chars).",
                )
            )
        if valid_sop_ids and act.cited_sop_id not in valid_sop_ids:
            violations.append(
                ReviewerViolation(
                    rule_id="CIT-003",
                    severity="BLOCKING",
                    message=f"Action #{idx} cites invalid SOP '{act.cited_sop_id}' (valid: {sorted(valid_sop_ids)}).",
                )
            )
        if flagged_keys and act.cited_analyte not in flagged_keys:
            violations.append(
                ReviewerViolation(
                    rule_id="CIT-004",
                    severity="BLOCKING",
                    message=f"Action #{idx} references '{act.cited_analyte}' which is not among flagged analytes {sorted(flagged_keys)}.",
                )
            )

    return violations, safety_floor_triggered, enforced_disposition


async def run_gatekeeper_reviewer_agent(
    state: RunState,
    llm: GeminiLLMClient,
    emit: Callable[[str, str, str, dict[str, Any]], None],
) -> RunState:
    """Agent 4: Independent Gatekeeper that blocks unsafe dispositions and ungrounded CAPAs."""
    attempt = len(state.reviewer_decisions) + 1
    draft = state.capa_drafts[-1]

    violations, safety_floor, enforced_disp = _deterministic_safety_and_quality_check(state, draft)
    blocking = [v for v in violations if v.severity == "BLOCKING"]

    if safety_floor:
        emit(
            NodeName.GATEKEEPER_REVIEWER.value,
            "safety_floor_blocked",
            f"Deterministic Safety Floor BLOCKED disposition '{draft.recommended_disposition.value}' -> enforced '{enforced_disp.value if enforced_disp else 'HOLD_QA_REVIEW'}'",
            {"rule_ids": [v.rule_id for v in blocking], "enforced": enforced_disp.value if enforced_disp else None},
        )

    model_used = "deterministic-gatekeeper"
    llm_critique = ""

    # Run independent LLM review when deterministic checks pass and LLM is available
    if not blocking:
        try:
            prompt = (
                f"Lot {state.lot_id} ({state.product_name}) | Critical Breach: {state.has_critical_breach}\n"
                f"Draft Disposition: {draft.recommended_disposition.value}\n"
                f"Summary: {draft.deviation_summary}\n"
                f"Actions: {[a.model_dump() for a in draft.actions]}\n"
                f"Cited SOPs: {draft.cited_sop_ids}"
            )
            res = await llm.generate_json(
                system_prompt=REVIEWER_SYSTEM_PROMPT,
                user_prompt=prompt,
                faults=state.fault_injection,
                on_event=lambda etype, msg, det: emit(NodeName.GATEKEEPER_REVIEWER.value, etype, msg, det),
            )
            model_used = f"deterministic+{res.model_used}"
            if res.model_used not in state.models_used:
                state.models_used.append(res.model_used)
            if res.fallback_triggered:
                state.fallbacks_triggered += 1
            llm_critique = str(res.data.get("critique") or "")
        except (LLMUnavailableError, Exception):
            llm_critique = "Passed all deterministic food-safety, citation, and CAPA completeness gates."

    approved = len(blocking) == 0
    if approved:
        critique = llm_critique or "CAPA approved: disposition obeys safety floor and all actions cite verified SOPs."
    else:
        critique = (
            f"BLOCKED ({len(blocking)} violation(s)): "
            + "; ".join(f"[{v.rule_id}] {v.message}" for v in blocking[:3])
        )
        emit(
            NodeName.GATEKEEPER_REVIEWER.value,
            "reviewer_rejected",
            f"Gatekeeper rejected CAPA v{draft.version} on attempt {attempt} ({len(blocking)} blocking violations)",
            {"attempt": attempt, "violations": [v.rule_id for v in blocking]},
        )

    decision = ReviewerDecision(
        attempt=attempt,
        approved=approved,
        safety_floor_triggered=safety_floor,
        enforced_disposition=enforced_disp,
        violations=violations,
        critique=critique,
        model_used=model_used,
    )
    state.reviewer_decisions.append(decision)
    return state
