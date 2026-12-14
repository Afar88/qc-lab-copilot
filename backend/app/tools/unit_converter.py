from __future__ import annotations

import csv
import io
import re
from app.models import NormalizedAnalyte, ProductSpec, RawAnalyteReading

# Canonical analyte key aliases (lowercased, stripped of punctuation)
ANALYTE_ALIASES: dict[str, str] = {
    "ph": "ph",
    "ph at 20c": "ph",
    "ph 20c": "ph",
    "curd ph": "ph",
    "block ph": "ph",
    "curd block ph": "ph",
    "milk fat": "fat_pct",
    "fat": "fat_pct",
    "fat content": "fat_pct",
    "fat pct": "fat_pct",
    "butterfat": "fat_pct",
    "titratable acidity": "titratable_acidity",
    "acidity": "titratable_acidity",
    "lactic acid": "titratable_acidity",
    "ta": "titratable_acidity",
    "total plate count": "tpc_cfu_ml",
    "total plate count post incubation": "tpc_cfu_ml",
    "tpc": "tpc_cfu_ml",
    "apc": "tpc_cfu_ml",
    "aerobic plate count": "tpc_cfu_ml",
    "standard plate count": "tpc_cfu_ml",
    "coliform": "coliform_cfu_ml",
    "coliforms": "coliform_cfu_ml",
    "coliform count": "coliform_cfu_ml",
    "storage temp": "storage_temp_c",
    "storage temperature": "storage_temp_c",
    "silo holding temp": "storage_temp_c",
    "cold holding silo temp": "storage_temp_c",
    "cold room storage temp": "storage_temp_c",
    "curing storage temp": "storage_temp_c",
    "holding temp": "storage_temp_c",
    "temperature": "storage_temp_c",
    "temp": "storage_temp_c",
    "beta lactam residue": "antibiotic_residue_ppb",
    "beta lactam antibiotic residue": "antibiotic_residue_ppb",
    "antibiotic residue": "antibiotic_residue_ppb",
    "antibiotics": "antibiotic_residue_ppb",
    "penicillin residue": "antibiotic_residue_ppb",
    "yeast mold": "yeast_mold_cfu_g",
    "yeast and mold": "yeast_mold_cfu_g",
    "yeast mold count": "yeast_mold_cfu_g",
    "yeast and mold count": "yeast_mold_cfu_g",
    "moisture": "moisture_pct",
    "moisture content": "moisture_pct",
    "fat in dry matter": "fat_dry_basis_pct",
    "fat dry basis": "fat_dry_basis_pct",
    "fdb": "fat_dry_basis_pct",
    "staph aureus": "staph_aureus_cfu_g",
    "coagulase staph aureus": "staph_aureus_cfu_g",
    "staphylococcus aureus": "staph_aureus_cfu_g",
}


def _clean_key(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    return cleaned


def resolve_analyte_key(raw_name: str, product_spec: ProductSpec) -> str | None:
    cleaned = _clean_key(raw_name)
    valid_keys = {a.analyte_key for a in product_spec.analytes}

    if raw_name in valid_keys:
        return raw_name

    # Exact alias lookup
    candidate = ANALYTE_ALIASES.get(cleaned)
    if candidate:
        if candidate in valid_keys:
            return candidate
        # Map coliform_cfu_ml <-> coliform_cfu_g when product uses per-gram
        if candidate == "coliform_cfu_ml" and "coliform_cfu_g" in valid_keys:
            return "coliform_cfu_g"

    # Substring fallback against aliases
    for alias, key in ANALYTE_ALIASES.items():
        if alias in cleaned or cleaned in alias:
            if key in valid_keys:
                return key
            if key == "coliform_cfu_ml" and "coliform_cfu_g" in valid_keys:
                return "coliform_cfu_g"

    return None


def parse_numeric_value(raw_value: float | int | str | None) -> tuple[float | None, str | None]:
    if raw_value is None:
        return None, "Missing numeric value"
    if isinstance(raw_value, (int, float)):
        return float(raw_value), None

    text = str(raw_value).strip()
    lower = text.lower()
    if lower in {"nd", "not detected", "absent", "negative", "none", "<1", "< 1", "0"}:
        return 0.0, f"Interpreted '{text}' as 0.0"

    match = re.search(r"[-+]?\d*\.?\d+", text)
    if not match:
        return None, f"Could not parse numeric value from '{text}'"
    return float(match.group(0)), None


def convert_unit(value: float, raw_unit: str | None, target_unit: str) -> tuple[float, str | None, str | None]:
    """Deterministically convert a numeric measurement into target_unit.

    Returns (converted_value, conversion_note, warning_note).
    """
    if not raw_unit:
        return round(value, 4), None, None

    u = raw_unit.strip().lower().replace("°", "").replace("µ", "u")
    t = target_unit.strip().lower().replace("°", "").replace("µ", "u")

    if u == t or (t == "ph" and u in {"ph", "ph units", "su"}):
        return round(value, 4), None, None

    # Temperature conversions -> C
    if t == "c":
        if u in {"f", "degf", "fahrenheit"}:
            c = (value - 32.0) * 5.0 / 9.0
            return round(c, 2), f"{value} °F -> {round(c, 2)} °C", None
        if u in {"k", "kelvin"}:
            c = value - 273.15
            return round(c, 2), f"{value} K -> {round(c, 2)} °C", None
        if u in {"c", "degc", "celsius"}:
            return round(value, 2), None, None

    # Titratable acidity conversions -> % lactic acid
    if t == "% lactic acid":
        if u in {"g/l", "g/l lactic acid", "gl"}:
            pct = value / 10.0
            return round(pct, 4), f"{value} g/L -> {round(pct, 4)} % lactic acid", None
        if u in {"sh", "soxhlet-henkel", "deg sh"}:
            pct = value * 0.0225
            return round(pct, 4), f"{value} °SH -> {round(pct, 4)} % lactic acid", None
        if u in {"d", "dornic", "deg d"}:
            pct = value * 0.01
            return round(pct, 4), f"{value} °D -> {round(pct, 4)} % lactic acid", None
        if u in {"%", "% la", "pct"}:
            return round(value, 4), None, None

    # Concentration conversions -> ppb
    if t == "ppb":
        if u in {"ug/l", "ug/kg", "ng/ml", "ng/g"}:
            return round(value, 4), f"{value} {raw_unit} -> {round(value, 4)} ppb (1:1)", None
        if u in {"ppm", "mg/l", "mg/kg"}:
            ppb = value * 1000.0
            return round(ppb, 4), f"{value} {raw_unit} -> {round(ppb, 4)} ppb", None

    # Percentage conversions -> %
    if t == "%":
        if u in {"g/100g", "g/100ml", "pct", "percent", "% w/w", "% w/v"}:
            return round(value, 4), f"{value} {raw_unit} -> {round(value, 4)} %", None
        if u in {"g/l"}:
            pct = value / 10.0
            return round(pct, 4), f"{value} g/L -> {round(pct, 4)} %", None

    # Microbiological conversions -> CFU/mL or CFU/g
    if t in {"cfu/ml", "cfu/g"}:
        if u in {"cfu/100ml", "cfu/100g"}:
            per_one = value / 100.0
            return round(per_one, 4), f"{value} {raw_unit} -> {round(per_one, 4)} {target_unit}", None
        if u in {"log cfu/ml", "log10 cfu/ml", "log cfu/g", "log10 cfu/g"}:
            linear = 10.0 ** value
            return round(linear, 2), f"{value} {raw_unit} -> {round(linear, 2)} {target_unit}", None
        if u in {"cfu/ml", "cfu/g", "cfu"}:
            return round(value, 4), None, None

    return round(value, 4), None, f"Unrecognized unit '{raw_unit}' for target '{target_unit}'; kept numeric value"


def normalize_readings(
    readings: list[RawAnalyteReading], product_spec: ProductSpec
) -> tuple[list[NormalizedAnalyte], list[str]]:
    spec_by_key = {a.analyte_key: a for a in product_spec.analytes}
    normalized: dict[str, NormalizedAnalyte] = {}
    warnings: list[str] = []

    for r in readings:
        key = resolve_analyte_key(r.name, product_spec)
        if not key:
            warnings.append(f"Ignored unrecognized analyte '{r.name}'")
            continue

        spec = spec_by_key[key]
        num, parse_note = parse_numeric_value(r.value)
        if num is None:
            warnings.append(f"{spec.display_name}: {parse_note}")
            normalized[key] = NormalizedAnalyte(
                analyte_key=key,
                display_name=spec.display_name,
                raw_value=r.value,
                raw_unit=r.unit,
                value=None,
                unit=spec.unit,
                warning=parse_note,
            )
            continue

        converted, conv_note, unit_warn = convert_unit(num, r.unit, spec.unit)
        combined_warn = "; ".join(w for w in [parse_note, unit_warn] if w) or None
        if unit_warn:
            warnings.append(f"{spec.display_name}: {unit_warn}")

        normalized[key] = NormalizedAnalyte(
            analyte_key=key,
            display_name=spec.display_name,
            raw_value=r.value,
            raw_unit=r.unit,
            value=converted,
            unit=spec.unit,
            conversion_applied=conv_note,
            warning=combined_warn,
        )

    # Ensure every analyte in the product spec appears in output (mark missing if absent)
    ordered: list[NormalizedAnalyte] = []
    for spec in product_spec.analytes:
        if spec.analyte_key in normalized:
            ordered.append(normalized[spec.analyte_key])
        else:
            warnings.append(f"Missing required analyte: {spec.display_name}")
            ordered.append(
                NormalizedAnalyte(
                    analyte_key=spec.analyte_key,
                    display_name=spec.display_name,
                    raw_value=None,
                    raw_unit=None,
                    value=None,
                    unit=spec.unit,
                    warning="Not reported in lab sheet",
                )
            )

    return ordered, warnings


def parse_csv_or_text_deterministically(raw_text: str) -> list[RawAnalyteReading]:
    """Deterministic parser for CSV lab sheets or key: value COA text."""
    text = raw_text.strip()
    if not text:
        return []

    readings: list[RawAnalyteReading] = []

    # Try CSV first if header looks like analyte/name + value
    first_line = text.splitlines()[0].lower()
    if "," in first_line and any(h in first_line for h in ("analyte", "name", "parameter", "test")):
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            lowered = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
            name = (
                lowered.get("analyte")
                or lowered.get("name")
                or lowered.get("parameter")
                or lowered.get("test")
                or ""
            )
            val = lowered.get("value") or lowered.get("result") or lowered.get("reading")
            unit = lowered.get("unit") or lowered.get("units")
            method = lowered.get("method")
            if name:
                readings.append(RawAnalyteReading(name=name, value=val, unit=unit, method=method))
        if readings:
            return readings

    # Fallback: line-by-line "Name: Value Unit" parsing
    line_pattern = re.compile(
        r"^\s*([A-Za-z0-9\s\-\(\)/&%.]+?)\s*[:=]\s*([-+]?\d*\.?\d+|ND|Absent|Negative|<\s*1)\s*([A-Za-z0-9°µ/%.\-\s]*)$",
        re.IGNORECASE,
    )
    skip_prefixes = ("lot", "product", "line", "date", "certificate", "plant", "batch", "sample")
    for line in text.splitlines():
        m = line_pattern.match(line.strip())
        if not m:
            continue
        name, val_str, unit_str = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        if any(name.lower().startswith(p) for p in skip_prefixes):
            continue
        readings.append(RawAnalyteReading(name=name, value=val_str, unit=unit_str or None))

    return readings
