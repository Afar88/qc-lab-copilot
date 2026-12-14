from __future__ import annotations

from app.models import (
    AnalyteSpec,
    AnalyteStatus,
    NormalizedAnalyte,
    ProductSpec,
    SpecCheckResult,
)


def _format_band(low: float | None, high: float | None, unit: str) -> str:
    if low is not None and high is not None:
        return f"{low} – {high} {unit}"
    if high is not None:
        return f"<= {high} {unit}"
    if low is not None:
        return f">= {low} {unit}"
    return "N/A"


def evaluate_analyte(spec: AnalyteSpec, reading: NormalizedAnalyte | None) -> SpecCheckResult:
    """Deterministic spec-limit evaluation (zero LLM arithmetic)."""
    warn_band = _format_band(spec.warn_min, spec.warn_max, spec.unit)
    critical_band = _format_band(spec.critical_min, spec.critical_max, spec.unit)

    if reading is None or reading.value is None:
        return SpecCheckResult(
            analyte_key=spec.analyte_key,
            display_name=spec.display_name,
            value=None,
            unit=spec.unit,
            status=AnalyteStatus.MISSING,
            warn_band=warn_band,
            critical_band=critical_band,
            standard_ref=spec.standard_ref,
            margin_note="Required measurement missing from lab sheet",
            is_critical_safety=spec.is_critical_safety,
        )

    v = reading.value

    # 1. Critical bounds check
    if spec.critical_min is not None and v < spec.critical_min:
        delta = round(spec.critical_min - v, 4)
        return SpecCheckResult(
            analyte_key=spec.analyte_key,
            display_name=spec.display_name,
            value=v,
            unit=spec.unit,
            status=AnalyteStatus.CRITICAL,
            warn_band=warn_band,
            critical_band=critical_band,
            standard_ref=spec.standard_ref,
            margin_note=f"{delta} {spec.unit} below critical minimum ({spec.critical_min})",
            is_critical_safety=spec.is_critical_safety,
        )
    if spec.critical_max is not None and v > spec.critical_max:
        delta = round(v - spec.critical_max, 4)
        return SpecCheckResult(
            analyte_key=spec.analyte_key,
            display_name=spec.display_name,
            value=v,
            unit=spec.unit,
            status=AnalyteStatus.CRITICAL,
            warn_band=warn_band,
            critical_band=critical_band,
            standard_ref=spec.standard_ref,
            margin_note=f"{delta} {spec.unit} above critical maximum ({spec.critical_max})",
            is_critical_safety=spec.is_critical_safety,
        )

    # 2. Warning bounds check
    if spec.warn_min is not None and v < spec.warn_min:
        margin_to_crit = (
            f"; {round(v - spec.critical_min, 4)} {spec.unit} above critical min"
            if spec.critical_min is not None
            else ""
        )
        return SpecCheckResult(
            analyte_key=spec.analyte_key,
            display_name=spec.display_name,
            value=v,
            unit=spec.unit,
            status=AnalyteStatus.WARN,
            warn_band=warn_band,
            critical_band=critical_band,
            standard_ref=spec.standard_ref,
            margin_note=f"Below warning min ({spec.warn_min}){margin_to_crit}",
            is_critical_safety=spec.is_critical_safety,
        )
    if spec.warn_max is not None and v > spec.warn_max:
        margin_to_crit = (
            f"; {round(spec.critical_max - v, 4)} {spec.unit} below critical max"
            if spec.critical_max is not None
            else ""
        )
        return SpecCheckResult(
            analyte_key=spec.analyte_key,
            display_name=spec.display_name,
            value=v,
            unit=spec.unit,
            status=AnalyteStatus.WARN,
            warn_band=warn_band,
            critical_band=critical_band,
            standard_ref=spec.standard_ref,
            margin_note=f"Above warning max ({spec.warn_max}){margin_to_crit}",
            is_critical_safety=spec.is_critical_safety,
        )

    # 3. Within normal limits
    return SpecCheckResult(
        analyte_key=spec.analyte_key,
        display_name=spec.display_name,
        value=v,
        unit=spec.unit,
        status=AnalyteStatus.PASS,
        warn_band=warn_band,
        critical_band=critical_band,
        standard_ref=spec.standard_ref,
        margin_note="Within normal operating specification",
        is_critical_safety=spec.is_critical_safety,
    )


def evaluate_batch_specs(
    product_spec: ProductSpec, normalized: list[NormalizedAnalyte]
) -> list[SpecCheckResult]:
    by_key = {n.analyte_key: n for n in normalized}
    return [evaluate_analyte(spec, by_key.get(spec.analyte_key)) for spec in product_spec.analytes]
