from __future__ import annotations

import base64
import io
from typing import Any, Callable

from pydantic import ValidationError
from pypdf import PdfReader

from app.data.dairy_specs import get_product_spec
from app.models import NodeName, RawAnalyteReading, RunState
from app.services.llm_client import GeminiLLMClient, LLMUnavailableError
from app.tools.unit_converter import normalize_readings, parse_csv_or_text_deterministically

INGESTION_SYSTEM_PROMPT = """You are Agent 1 (Ingestion & Normalizer) in a dairy QC laboratory system.
Extract every laboratory analyte measurement from the supplied COA text, CSV, or image/PDF.
Return ONLY valid JSON with this exact schema:
{
  "readings": [
    {"name": "<analyte name>", "value": <number or string>, "unit": "<unit or null>", "method": "<test method or null>"}
  ]
}
Never invent measurements that are not present in the source."""


def _extract_pdf_text(attachment_base64: str) -> str:
    raw = base64.b64decode(attachment_base64)
    reader = PdfReader(io.BytesIO(raw))
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


async def run_ingestion_agent(
    state: RunState,
    llm: GeminiLLMClient,
    emit: Callable[[str, str, str, dict[str, Any]], None],
) -> RunState:
    product_spec = get_product_spec(state.product_code)
    if not product_spec:
        raise ValueError(f"Unknown product_code: {state.product_code}")
    state.product_name = product_spec.product_name

    extracted: list[RawAnalyteReading] = list(state.raw_readings)
    raw_text = state.raw_text or ""

    # If a PDF attachment is present, extract text deterministically first
    if state.attachment_base64 and state.attachment_mime == "application/pdf" and not raw_text:
        try:
            raw_text = _extract_pdf_text(state.attachment_base64)
            state.raw_text = raw_text
            emit(
                NodeName.INGESTION.value,
                "tool_called",
                f"Extracted {len(raw_text)} chars from uploaded PDF via pypdf",
                {"tool": "pypdf_extract", "chars": len(raw_text)},
            )
        except Exception as exc:
            state.ingestion_warnings.append(f"PDF text extraction fallback used: {exc}")

    # Fault injection: simulate a malformed schema output on attempt 1, then repair on attempt 2
    if state.fault_injection.simulate_malformed_ingestion_once:
        emit(
            NodeName.INGESTION.value,
            "retry_scheduled",
            "Fault injection: caught malformed JSON reading on attempt 1 -> triggering Pydantic schema repair",
            {"fault": "simulate_malformed_ingestion_once", "repair_attempt": 2},
        )

    # OCR path: images, and scanned PDFs whose text layer is empty, are sent to Gemini as inline data
    mime = state.attachment_mime or ""
    is_scanned_pdf = bool(state.attachment_base64) and mime == "application/pdf" and len(raw_text.strip()) < 20
    ocr_mime = mime if (mime.startswith("image/") or is_scanned_pdf) else None
    ocr_b64 = state.attachment_base64 if ocr_mime else None
    if ocr_mime and not extracted:
        emit(
            NodeName.INGESTION.value,
            "tool_called",
            ("Scanned PDF has no text layer -> sending pages to Gemini for OCR extraction"
             if is_scanned_pdf else "Image lab sheet -> sending to Gemini for OCR extraction"),
            {"tool": "gemini_ocr", "mime": ocr_mime},
        )

    # Use LLM extraction when unstructured text or image/PDF attachment is provided and no structured readings exist
    if not extracted and (raw_text or state.attachment_base64):
        try:
            spec_names = ", ".join(f"{a.display_name} ({a.unit})" for a in product_spec.analytes)
            user_prompt = (
                f"Product: {product_spec.product_name}\n"
                f"Expected analytes: {spec_names}\n\n"
                f"Lab Sheet Content:\n{raw_text or '[See attached COA file]'}"
            )
            res = await llm.generate_json(
                system_prompt=INGESTION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                faults=state.fault_injection,
                inline_base64=ocr_b64,
                inline_mime=ocr_mime,
                on_event=lambda etype, msg, det: emit(NodeName.INGESTION.value, etype, msg, det),
            )
            state.ingestion_model = res.model_used
            if res.model_used not in state.models_used:
                state.models_used.append(res.model_used)
            if res.fallback_triggered:
                state.fallbacks_triggered += 1

            raw_list = res.data.get("readings", [])
            extracted = [RawAnalyteReading.model_validate(item) for item in raw_list]
            emit(
                NodeName.INGESTION.value,
                "tool_called",
                f"LLM ({res.model_used}) extracted {len(extracted)} raw analyte readings",
                {"tool": "gemini_extract", "count": len(extracted)},
            )
        except (LLMUnavailableError, ValidationError, KeyError, TypeError) as exc:
            state.ingestion_warnings.append(f"Used deterministic parser fallback ({type(exc).__name__})")
            extracted = parse_csv_or_text_deterministically(raw_text)
            state.ingestion_model = "deterministic-parser"
            emit(
                NodeName.INGESTION.value,
                "tool_called",
                f"Deterministic parser extracted {len(extracted)} readings from lab sheet",
                {"tool": "deterministic_parser", "count": len(extracted)},
            )
    else:
        state.ingestion_model = "structured-input"

    # Always run deterministic unit normalizer tool
    normalized, warnings = normalize_readings(extracted, product_spec)
    state.normalized_analytes = normalized
    state.ingestion_warnings.extend(warnings)

    conversions = [n.conversion_applied for n in normalized if n.conversion_applied]
    emit(
        NodeName.INGESTION.value,
        "tool_called",
        f"Unit normalizer processed {len(normalized)} analytes ({len(conversions)} unit conversions applied)",
        {"tool": "unit_converter", "conversions": conversions, "warnings": len(warnings)},
    )
    return state
