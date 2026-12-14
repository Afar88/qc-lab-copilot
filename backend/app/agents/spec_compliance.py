from __future__ import annotations

from typing import Any, Callable

from app.data.dairy_specs import get_product_spec
from app.models import AnalyteStatus, NodeName, RunState
from app.storage.repository import StorageRepository
from app.tools.drift_detector import detect_multi_batch_drift
from app.tools.spec_engine import evaluate_batch_specs


async def run_spec_compliance_agent(
    state: RunState,
    repo: StorageRepository,
    emit: Callable[[str, str, str, dict[str, Any]], None],
) -> RunState:
    """Agent 2: Deterministic spec-limit verification + multi-batch drift detection."""
    product_spec = get_product_spec(state.product_code)
    if not product_spec:
        raise ValueError(f"Unknown product_code: {state.product_code}")

    # 1. Deterministic spec-limit check (zero LLM math)
    spec_results = evaluate_batch_specs(product_spec, state.normalized_analytes)
    state.spec_results = spec_results

    critical_items = [r for r in spec_results if r.status == AnalyteStatus.CRITICAL]
    warn_items = [r for r in spec_results if r.status == AnalyteStatus.WARN]
    missing_items = [r for r in spec_results if r.status == AnalyteStatus.MISSING]

    emit(
        NodeName.SPEC_COMPLIANCE.value,
        "tool_called",
        (
            f"Spec Engine evaluated {len(spec_results)} analytes: "
            f"{len(critical_items)} CRITICAL, {len(warn_items)} WARN, {len(missing_items)} MISSING"
        ),
        {
            "tool": "spec_engine",
            "critical": [r.analyte_key for r in critical_items],
            "warn": [r.analyte_key for r in warn_items],
            "missing": [r.analyte_key for r in missing_items],
        },
    )

    # 2. Query Batch Memory & run deterministic multi-batch drift detector
    historical = repo.get_historical_lots(
        product_code=state.product_code,
        production_line=state.production_line,
        limit=12,
    )
    drift_findings = detect_multi_batch_drift(
        product_spec=product_spec,
        current_lot_id=state.lot_id,
        current_analytes=state.normalized_analytes,
        historical_lots=historical,
        min_consecutive_steps=3,
    )
    state.drift_findings = drift_findings

    emit(
        NodeName.SPEC_COMPLIANCE.value,
        "tool_called",
        f"Batch Memory queried {len(historical)} prior lots on {state.production_line}; detected {len(drift_findings)} drift trends",
        {
            "tool": "drift_detector",
            "historical_lot_count": len(historical),
            "drift_analytes": [d.analyte_key for d in drift_findings],
        },
    )

    state.has_critical_breach = len(critical_items) > 0
    state.has_warning_or_drift = (
        len(warn_items) > 0 or len(missing_items) > 0 or len(drift_findings) > 0
    )
    return state
