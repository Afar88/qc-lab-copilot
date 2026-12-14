from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from app.models import AnalyteStatus, Disposition, NodeName, RunState
from app.storage.repository import StorageRepository


async def run_audit_escalation_agent(
    state: RunState,
    repo: StorageRepository,
    emit: Callable[[str, str, str, dict[str, Any]], None],
) -> RunState:
    """Agent 5: Finalizes immutable disposition, computes SHA-256 audit hash, and persists lot history."""
    # Final deterministic invariant check (defense-in-depth: never allow PASS on critical/warn/drift)
    if state.has_critical_breach:
        final_disp = Disposition.REJECT_QUARANTINE
        crit_names = [r.display_name for r in state.spec_results if r.status == AnalyteStatus.CRITICAL]
        reason = (
            f"Mandatory quarantine due to CRITICAL spec breach in {', '.join(crit_names)}."
        )
    elif state.has_warning_or_drift:
        final_disp = Disposition.HOLD_QA_REVIEW
        warn_names = [r.display_name for r in state.spec_results if r.status in (AnalyteStatus.WARN, AnalyteStatus.MISSING)]
        drift_names = [d.display_name for d in state.drift_findings]
        parts = []
        if warn_names:
            parts.append(f"warning/missing analytes ({', '.join(warn_names)})")
        if drift_names:
            parts.append(f"multi-batch drift ({', '.join(drift_names)})")
        reason = f"Held for QA review due to {' and '.join(parts)}."
    else:
        final_disp = Disposition.PASS
        reason = "All analytes within normal Codex/HACCP specification with no adverse multi-batch drift."

    if state.escalated_to_human:
        reason += " Escalated to Human QA Lead for sign-off."

    state.final_disposition = final_disp
    state.disposition_reason = reason

    # Compute deterministic SHA-256 audit digest
    audit_payload = {
        "run_id": state.run_id,
        "lot_id": state.lot_id,
        "product_code": state.product_code,
        "final_disposition": final_disp.value,
        "spec_results": [r.model_dump() for r in state.spec_results],
        "drift_findings": [d.model_dump() for d in state.drift_findings],
        "capa_version": state.capa_drafts[-1].version if state.capa_drafts else 0,
        "reviewer_attempts": len(state.reviewer_decisions),
    }
    state.audit_hash = hashlib.sha256(
        json.dumps(audit_payload, sort_keys=True).encode("utf-8")
    ).hexdigest()

    # Persist normalized analytes to lot_history for future drift checks
    analyte_map = {
        a.analyte_key: a.value for a in state.normalized_analytes if a.value is not None
    }
    if analyte_map:
        repo.record_lot_history(
            lot_id=state.lot_id,
            product_code=state.product_code,
            production_line=state.production_line,
            sampled_at=state.sampled_at,
            disposition=final_disp.value,
            analytes=analyte_map,
            overwrite=True,
        )

    emit(
        NodeName.AUDIT_ESCALATION.value,
        "tool_called",
        f"Recorded immutable disposition {final_disp.value} (audit SHA-256: {state.audit_hash[:12]}...)",
        {
            "tool": "audit_commit",
            "disposition": final_disp.value,
            "audit_hash": state.audit_hash,
            "escalated_to_human": state.escalated_to_human,
        },
    )
    return state
