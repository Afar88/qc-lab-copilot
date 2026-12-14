from __future__ import annotations

from app.models import BatchSubmission, RawAnalyteReading

PRESET_BATCHES: dict[str, dict] = {
    "clean_pass": {
        "id": "clean_pass",
        "label": "Clean Pass — UHT Milk",
        "description": "All 7 analytes squarely inside Codex/PMO limits with no negative trend.",
        "expected_outcome": "PASS",
        "submission": BatchSubmission(
            lot_id="LOT-2026-1201",
            product_code="uht_whole_milk",
            production_line="Line-A2",
            source_filename="coa_lot_1201_pass.json",
            readings=[
                RawAnalyteReading(name="pH", value=6.71, unit="pH", method="ISO 26323"),
                RawAnalyteReading(name="Milk Fat", value=3.54, unit="%", method="Gerber"),
                RawAnalyteReading(name="Titratable Acidity", value=0.141, unit="% lactic acid", method="AOAC 947.05"),
                RawAnalyteReading(name="Total Plate Count", value=1, unit="CFU/mL", method="ISO 4833-1"),
                RawAnalyteReading(name="Coliform Count", value=0, unit="CFU/mL", method="ISO 4832"),
                RawAnalyteReading(name="Storage Temp", value=3.2, unit="°C", method="SCADA RTD"),
                RawAnalyteReading(name="Beta-Lactam Residue", value=0.0, unit="ppb", method="Charm II"),
            ],
        ).model_dump(),
    },
    "drift_warning": {
        "id": "drift_warning",
        "label": "Drift Warning — Acidity Trend",
        "description": "5th consecutive upward step in titratable acidity (0.134 -> 0.165%) and falling pH on Line-A1.",
        "expected_outcome": "HOLD_QA_REVIEW",
        "submission": BatchSubmission(
            lot_id="LOT-2026-1105",
            product_code="uht_whole_milk",
            production_line="Line-A1",
            source_filename="coa_lot_1105_drift.csv",
            readings=[
                RawAnalyteReading(name="pH", value=6.54, unit="pH", method="ISO 26323"),
                RawAnalyteReading(name="Milk Fat", value=3.48, unit="%", method="Gerber"),
                RawAnalyteReading(name="Titratable Acidity", value=0.165, unit="% lactic acid", method="AOAC 947.05"),
                RawAnalyteReading(name="Total Plate Count", value=8, unit="CFU/mL", method="ISO 4833-1"),
                RawAnalyteReading(name="Coliform Count", value=0, unit="CFU/mL", method="ISO 4832"),
                RawAnalyteReading(name="Storage Temp", value=4.1, unit="°C", method="SCADA RTD"),
                RawAnalyteReading(name="Beta-Lactam Residue", value=0.0, unit="ppb", method="Charm II"),
            ],
        ).model_dump(),
    },
    "critical_coliform": {
        "id": "critical_coliform",
        "label": "Critical Reject — Coliform & Temp",
        "description": "Post-incubation coliform at 14 CFU/mL and cold-holding temp at 8.4°C — mandatory quarantine.",
        "expected_outcome": "REJECT_QUARANTINE",
        "submission": BatchSubmission(
            lot_id="LOT-2026-1209",
            product_code="uht_whole_milk",
            production_line="Line-A1",
            source_filename="coa_lot_1209_critical.csv",
            readings=[
                RawAnalyteReading(name="pH", value=6.46, unit="pH", method="ISO 26323"),
                RawAnalyteReading(name="Milk Fat", value=3.51, unit="%", method="Gerber"),
                RawAnalyteReading(name="Titratable Acidity", value=0.192, unit="% lactic acid", method="AOAC 947.05"),
                RawAnalyteReading(name="Total Plate Count", value=240, unit="CFU/mL", method="ISO 4833-1"),
                RawAnalyteReading(name="Coliform Count", value=14, unit="CFU/mL", method="ISO 4832"),
                RawAnalyteReading(name="Storage Temp", value=8.4, unit="°C", method="SCADA RTD"),
                RawAnalyteReading(name="Beta-Lactam Residue", value=0.5, unit="ppb", method="Charm II"),
            ],
        ).model_dump(),
    },
    "messy_coa_units": {
        "id": "messy_coa_units",
        "label": "Messy COA — Mixed Units (°F, ug/L)",
        "description": "Unstructured lab report with Fahrenheit temperature (47.3 °F -> 8.5 °C) and ug/L antibiotic residue (5.2 ug/L -> 5.2 ppb).",
        "expected_outcome": "REJECT_QUARANTINE",
        "submission": BatchSubmission(
            lot_id="LOT-2026-1214",
            product_code="uht_whole_milk",
            production_line="Line-A3",
            source_filename="raw_lab_sheet_1214.txt",
            raw_text=(
                "CERTIFICATE OF ANALYSIS — DAIRY PLANT #3\n"
                "Lot: LOT-2026-1214 | Product: UHT Whole Milk | Line: Line-A3\n"
                "pH (20C): 6.68 pH\n"
                "Fat content: 3.45 %\n"
                "Titratable Acidity: 1.52 g/L lactic acid\n"
                "Total Plate Count: 6 CFU/mL\n"
                "Coliforms: 0 CFU/mL\n"
                "Silo Holding Temp: 47.3 F\n"
                "Beta-Lactam Antibiotic Residue: 5.2 ug/L\n"
            ),
        ).model_dump(),
    },
    "yogurt_yeast_warn": {
        "id": "yogurt_yeast_warn",
        "label": "Greek Yogurt — Yeast & Mold Drift",
        "description": "Strained Greek Yogurt showing rising yeast/mold (72 CFU/g) and falling pH (4.01).",
        "expected_outcome": "HOLD_QA_REVIEW",
        "submission": BatchSubmission(
            lot_id="LOT-2026-2204",
            product_code="greek_yogurt",
            production_line="Line-B2",
            source_filename="yogurt_lot_2204.csv",
            readings=[
                RawAnalyteReading(name="pH", value=4.01, unit="pH"),
                RawAnalyteReading(name="Milk Fat", value=5.04, unit="%"),
                RawAnalyteReading(name="Titratable Acidity", value=1.28, unit="% lactic acid"),
                RawAnalyteReading(name="Coliform Count", value=3, unit="CFU/mL"),
                RawAnalyteReading(name="Yeast & Mold", value=72, unit="CFU/g"),
                RawAnalyteReading(name="Storage Temp", value=4.2, unit="°C"),
            ],
        ).model_dump(),
    },
}


def list_presets() -> list[dict]:
    return list(PRESET_BATCHES.values())


def get_preset(preset_id: str) -> dict | None:
    return PRESET_BATCHES.get(preset_id)
