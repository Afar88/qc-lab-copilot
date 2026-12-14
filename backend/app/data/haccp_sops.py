from __future__ import annotations

HACCP_SOP_DOCUMENTS: list[dict[str, str]] = [
    {
        "doc_id": "SOP-MICRO-01",
        "title": "Post-Pasteurization Coliform & Sterility Breach Protocol",
        "section": "Section 4.2 — Immediate Quarantine & Aseptic Integrity Audit",
        "content": (
            "Any detection of coliforms above 1 CFU/mL in UHT fluid milk or above 10 CFU/mL in fermented dairy "
            "constitutes a CRITICAL food-safety deviation. Immediately place the affected lot and bracketed "
            "pallets on REJECT_QUARANTINE hold. Inspect aseptic filler gaskets, sterile-air HEPA differential "
            "pressure, and pasteurizer regeneration plates for pinholes. Perform full 5-step CIP (caustic 2.0% "
            "at 80°C for 20 min, acid 1.2% at 65°C for 15 min) and require 3 consecutive negative swab and "
            "incubation checks before line restart."
        ),
    },
    {
        "doc_id": "SOP-ACID-02",
        "title": "Titratable Acidity & pH Drift Investigation (Raw & UHT Milk)",
        "section": "Section 3.1 — Multi-Lot Trend & Silo Hygiene Control",
        "content": (
            "When titratable acidity exceeds 0.16% lactic acid or trends upward across 3 or more consecutive "
            "lots while pH trends downward toward 6.55, place the lot on HOLD_QA_REVIEW. Verify raw-milk "
            "receiving temperature (<=4.0°C), inspect silo agitator seals for biofilm buildup, audit raw-milk "
            "residence time (max 24 hours before thermal processing), and recalibrate laboratory pH electrodes "
            "with pH 4.01/7.00 NIST buffers."
        ),
    },
    {
        "doc_id": "SOP-TEMP-03",
        "title": "Cold-Chain & Silo Temperature Excursion Response (CCP-2 / CCP-4)",
        "section": "Section 5.1 — Thermal Excursion Containment",
        "content": (
            "If cold-holding or cold-room storage temperature exceeds 4.5°C (warning) or 7.0°C (critical), "
            "pull continuous SCADA temperature recorder logs for the prior 12 hours. For critical excursions "
            "(>7.0°C for >2 hours), quarantine all exposed pallets, run Total Plate Count and coliform "
            "confirmation assays, inspect glycol chiller valves and evaporator defrost cycles, and verify "
            "RTD probe calibration against a reference thermometer."
        ),
    },
    {
        "doc_id": "SOP-CHEM-04",
        "title": "Beta-Lactam & Antibiotic Residue Positive Action Plan",
        "section": "Section 2.4 — Tanker Rejection & Regulatory Traceability",
        "content": (
            "Beta-lactam residue above 4.0 ppb (Codex MRL) mandates immediate REJECT_QUARANTINE and "
            "segregation from all food-grade streams; milk must never be blended or diluted to pass. "
            "Trace back to individual farm-tanker composite samples using rapid Charm/SNAP confirmation, "
            "notify the supplier quality manager within 4 hours, and suspend the offending farm route "
            "until two consecutive negative tanker clearances are documented."
        ),
    },
    {
        "doc_id": "SOP-YOGURT-05",
        "title": "Fermented Dairy Yeast, Mold & Over-Acidification Control",
        "section": "Section 4.1 — Filling Room Air & Starter Culture Control",
        "content": (
            "Elevated yeast and mold counts (>50 CFU/g warning, >100 CFU/g critical) or pH below 4.05 in "
            "Greek yogurt indicate post-fermentation air contamination or cooling lag after straining. "
            "Verify positive-pressure filling room air filtration, sanitize fruit/strainer transfer lines, "
            "audit starter culture inoculation rate and incubation cut-off pH, and confirm rapid blast-chill "
            "to <=4.5°C within 90 minutes of packaging."
        ),
    },
    {
        "doc_id": "SOP-CHEESE-06",
        "title": "Cheddar Moisture, Staph. aureus & Curd pH Deviation Protocol",
        "section": "Section 6.2 — Vat Acidification & Pathogen Hold",
        "content": (
            "Coagulase-positive Staphylococcus aureus above 100 CFU/g in cheddar cheese requires immediate "
            "REJECT_QUARANTINE and enterotoxin screening (SET-RPLA) because slow vat acidification (curd "
            "pH >5.45) permits toxin growth. Moisture above 39.0% violates 21 CFR 133.113 standard of "
            "identity and requires HOLD_QA_REVIEW for rework or non-standard relabeling plus curd-cooking "
            "temperature and cheddaring time verification."
        ),
    },
    {
        "doc_id": "SOP-CAPA-07",
        "title": "Historical CAPA Record — LOT-2026-0912 Line-A1 Acidity Drift",
        "section": "Closed CAPA #2026-041 (Root Cause: Silo-2 Gasket Biofilm)",
        "content": (
            "In LOT-2026-0912, UHT Whole Milk showed a 4-lot upward drift in titratable acidity (0.138 to "
            "0.166% lactic acid) with concurrent pH decline. Root cause was a cracked EPDM gasket on Raw "
            "Silo-2 outlet valve harboring psychrotrophic bacteria. Corrective action: replaced EPDM gasket "
            "and ran extended caustic/peracetic acid sanitization. Preventive action: added bi-weekly valve "
            "teardown inspection to PM schedule."
        ),
    },
    {
        "doc_id": "SOP-CAPA-08",
        "title": "Historical CAPA Record — LOT-2026-0988 Aseptic Filler Coliform",
        "section": "Closed CAPA #2026-053 (Root Cause: Filler Nozzle Steam-Barrier Drop)",
        "content": (
            "In LOT-2026-0988, post-incubation coliform reached 8 CFU/mL on Line-A1. Lot was quarantined "
            "and destroyed. Root cause was intermittent steam-barrier pressure drop at aseptic filler head #3. "
            "Corrective action: rebuilt steam regulator and performed full CIP + SIP sterilization. "
            "Preventive action: added automated PLC interlock halting filler if steam pressure drops below 1.5 bar."
        ),
    },
]
