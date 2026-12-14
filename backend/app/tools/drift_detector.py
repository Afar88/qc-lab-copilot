from __future__ import annotations

from app.models import DriftFinding, NormalizedAnalyte, ProductSpec


def detect_multi_batch_drift(
    product_spec: ProductSpec,
    current_lot_id: str,
    current_analytes: list[NormalizedAnalyte],
    historical_lots: list[dict],
    min_consecutive_steps: int = 3,
) -> list[DriftFinding]:
    """Deterministically detect monotonic multi-batch drift moving toward a spec limit.

    `historical_lots` must be ordered oldest -> newest (excluding the current lot).
    """
    current_map = {a.analyte_key: a.value for a in current_analytes if a.value is not None}
    findings: list[DriftFinding] = []

    for spec in product_spec.analytes:
        curr_val = current_map.get(spec.analyte_key)
        if curr_val is None:
            continue

        # Build series of (lot_id, value) from historical + current
        series: list[tuple[str, float]] = []
        for lot in historical_lots:
            if lot.get("lot_id") == current_lot_id:
                continue
            val = lot.get("analytes", {}).get(spec.analyte_key)
            if val is not None:
                series.append((str(lot["lot_id"]), float(val)))
        series.append((current_lot_id, float(curr_val)))

        if len(series) < min_consecutive_steps + 1:
            continue

        # Count consecutive strictly increasing steps ending at current lot
        up_steps = 0
        for i in range(len(series) - 1, 0, -1):
            if series[i][1] > series[i - 1][1]:
                up_steps += 1
            else:
                break

        # Count consecutive strictly decreasing steps ending at current lot
        down_steps = 0
        for i in range(len(series) - 1, 0, -1):
            if series[i][1] < series[i - 1][1]:
                down_steps += 1
            else:
                break

        # Flag upward drift only if there is an upper spec bound (warn_max or critical_max)
        if up_steps >= min_consecutive_steps and (spec.critical_max is not None or spec.warn_max is not None):
            window = series[-(up_steps + 1) :]
            limit_ref = spec.critical_max if spec.critical_max is not None else spec.warn_max
            # Require the current value to be meaningful (>= 50% of warn_max or above warn_min)
            if limit_ref is None or curr_val >= (limit_ref * 0.5):
                findings.append(
                    DriftFinding(
                        analyte_key=spec.analyte_key,
                        display_name=spec.display_name,
                        direction="upward",
                        consecutive_steps=up_steps,
                        recent_values=[round(v, 4) for _, v in window],
                        recent_lots=[lid for lid, _ in window],
                        critical_limit=spec.critical_max,
                        summary=(
                            f"{spec.display_name} climbed for {up_steps} consecutive lots "
                            f"({window[0][1]} -> {window[-1][1]} {spec.unit}), approaching "
                            f"critical max {spec.critical_max} {spec.unit}."
                        ),
                    )
                )

        # Flag downward drift only if there is a lower spec bound (warn_min or critical_min)
        if down_steps >= min_consecutive_steps and (spec.critical_min is not None or spec.warn_min is not None):
            window = series[-(down_steps + 1) :]
            findings.append(
                DriftFinding(
                    analyte_key=spec.analyte_key,
                    display_name=spec.display_name,
                    direction="downward",
                    consecutive_steps=down_steps,
                    recent_values=[round(v, 4) for _, v in window],
                    recent_lots=[lid for lid, _ in window],
                    critical_limit=spec.critical_min,
                    summary=(
                        f"{spec.display_name} declined for {down_steps} consecutive lots "
                        f"({window[0][1]} -> {window[-1][1]} {spec.unit}), approaching "
                        f"critical min {spec.critical_min} {spec.unit}."
                    ),
                )
            )

    return findings
