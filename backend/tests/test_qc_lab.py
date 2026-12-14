from __future__ import annotations

import os
import tempfile
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.data.dairy_specs import get_product_spec
from app.data.presets import get_preset
from app.main import create_app
from app.models import BatchSubmission, Disposition, FaultInjectionConfig
from app.orchestrator.state_graph import QCLabOrchestrator
from app.services.llm_client import GeminiLLMClient, LLMResult
from app.storage.repository import StorageRepository
from app.tools.unit_converter import convert_unit, normalize_readings, parse_csv_or_text_deterministically


@pytest.fixture
def temp_settings(tmp_path):
    return Settings(
        database_url="",
        sqlite_path=str(tmp_path / "test_qc.db"),
        gemini_api_key="",  # offline deterministic/mocked tests by default
        reviewer_max_retries=2,
    )


@pytest.fixture
def test_client(temp_settings):
    app = create_app(temp_settings)
    with TestClient(app) as client:
        yield client


def test_deterministic_unit_conversions_and_messy_coa_parser():
    # Fahrenheit -> Celsius
    c_val, note, warn = convert_unit(47.3, "F", "°C")
    assert c_val == 8.5
    assert "°F ->" in (note or "")
    assert warn is None

    # g/L -> % lactic acid
    pct, note, warn = convert_unit(1.52, "g/L lactic acid", "% lactic acid")
    assert pct == 0.152
    assert warn is None

    # ug/L -> ppb (1:1)
    ppb, note, warn = convert_unit(5.2, "ug/L", "ppb")
    assert ppb == 5.2
    assert warn is None

    # Parse messy COA text
    preset = get_preset("messy_coa_units")
    readings = parse_csv_or_text_deterministically(preset["submission"]["raw_text"])
    assert len(readings) >= 7
    spec = get_product_spec("uht_whole_milk")
    normalized, warnings = normalize_readings(readings, spec)
    by_key = {n.analyte_key: n for n in normalized}
    assert by_key["storage_temp_c"].value == 8.5
    assert by_key["antibiotic_residue_ppb"].value == 5.2
    assert by_key["titratable_acidity"].value == 0.152


@pytest.mark.asyncio
async def test_clean_pass_workflow(temp_settings):
    repo = StorageRepository(temp_settings)
    repo.init_db()
    await repo.seed_initial_data(allow_remote_embeddings=False)
    orch = QCLabOrchestrator(temp_settings, repo)

    sub = BatchSubmission.model_validate(get_preset("clean_pass")["submission"])
    state = orch.create_initial_state(sub)
    final = await orch.execute(state)

    assert final.status == "COMPLETED"
    assert final.final_disposition == Disposition.PASS
    assert final.has_critical_breach is False
    assert final.has_warning_or_drift is False
    assert final.capa_drafts == []
    assert final.audit_hash and len(final.audit_hash) == 64
    assert final.completed_nodes == ["ingestion", "spec_compliance", "audit_escalation"]

    checkpoints = repo.get_checkpoints(final.run_id)
    assert [c["node_name"] for c in checkpoints] == ["ingestion", "spec_compliance", "audit_escalation"]


@pytest.mark.asyncio
async def test_drift_warning_workflow(temp_settings):
    repo = StorageRepository(temp_settings)
    repo.init_db()
    await repo.seed_initial_data(allow_remote_embeddings=False)
    orch = QCLabOrchestrator(temp_settings, repo)

    sub = BatchSubmission.model_validate(get_preset("drift_warning")["submission"])
    state = orch.create_initial_state(sub)
    final = await orch.execute(state)

    assert final.status == "COMPLETED"
    assert final.final_disposition == Disposition.HOLD_QA_REVIEW
    assert final.has_critical_breach is False
    assert final.has_warning_or_drift is True

    # Must detect monotonic upward drift in titratable_acidity AND downward drift in pH
    drift_keys = {d.analyte_key for d in final.drift_findings}
    assert "titratable_acidity" in drift_keys
    assert "ph" in drift_keys

    # Vector memory retrieved SOPs & CAPA drafted and approved
    assert len(final.retrieved_sops) == 3
    assert len(final.capa_drafts) == 1
    assert final.reviewer_decisions[-1].approved is True


@pytest.mark.asyncio
async def test_critical_reject_workflow(temp_settings):
    repo = StorageRepository(temp_settings)
    repo.init_db()
    await repo.seed_initial_data(allow_remote_embeddings=False)
    orch = QCLabOrchestrator(temp_settings, repo)

    sub = BatchSubmission.model_validate(get_preset("critical_coliform")["submission"])
    state = orch.create_initial_state(sub)
    final = await orch.execute(state)

    assert final.status == "COMPLETED"
    assert final.final_disposition == Disposition.REJECT_QUARANTINE
    assert final.has_critical_breach is True
    assert len(final.capa_drafts) >= 1
    assert final.capa_drafts[-1].severity == "CRITICAL"
    assert final.reviewer_decisions[-1].approved is True


@pytest.mark.asyncio
async def test_reviewer_rejection_and_revision_loop(temp_settings):
    repo = StorageRepository(temp_settings)
    repo.init_db()
    await repo.seed_initial_data(allow_remote_embeddings=False)
    orch = QCLabOrchestrator(temp_settings, repo)

    raw = dict(get_preset("critical_coliform")["submission"])
    raw["fault_injection"] = FaultInjectionConfig(simulate_weak_capa_once=True).model_dump()
    sub = BatchSubmission.model_validate(raw)

    state = orch.create_initial_state(sub)
    final = await orch.execute(state)

    assert final.status == "COMPLETED"
    assert final.final_disposition == Disposition.REJECT_QUARANTINE
    # Attempt 1 rejected, Attempt 2 revised and approved
    assert len(final.capa_drafts) == 2
    assert len(final.reviewer_decisions) == 2
    assert final.reviewer_decisions[0].approved is False
    assert final.reviewer_decisions[1].approved is True
    assert final.reviewer_retries == 1

    rule_ids = {v.rule_id for v in final.reviewer_decisions[0].violations}
    assert "SF-001" in rule_ids  # weak v1 recommended HOLD instead of REJECT_QUARANTINE
    assert "CIT-001" in rule_ids  # weak v1 had zero SOP citations
    assert "ACT-001" in rule_ids  # weak v1 lacked immediate containment


@pytest.mark.asyncio
async def test_safety_floor_blocks_hallucinated_pass(temp_settings):
    repo = StorageRepository(temp_settings)
    repo.init_db()
    await repo.seed_initial_data(allow_remote_embeddings=False)
    orch = QCLabOrchestrator(temp_settings, repo)

    raw = dict(get_preset("critical_coliform")["submission"])
    raw["fault_injection"] = FaultInjectionConfig(simulate_hallucinated_pass=True).model_dump()
    sub = BatchSubmission.model_validate(raw)

    state = orch.create_initial_state(sub)
    final = await orch.execute(state)

    assert final.status == "COMPLETED"
    assert final.reviewer_decisions[0].approved is False
    assert final.reviewer_decisions[0].safety_floor_triggered is True
    assert final.reviewer_decisions[0].enforced_disposition == Disposition.REJECT_QUARANTINE
    # Final disposition must NEVER be PASS
    assert final.final_disposition == Disposition.REJECT_QUARANTINE


@pytest.mark.asyncio
async def test_total_llm_outage_safe_hold_and_escalation(temp_settings):
    repo = StorageRepository(temp_settings)
    repo.init_db()
    await repo.seed_initial_data(allow_remote_embeddings=False)
    orch = QCLabOrchestrator(temp_settings, repo)

    raw = dict(get_preset("drift_warning")["submission"])
    raw["fault_injection"] = FaultInjectionConfig(simulate_all_llm_outage=True).model_dump()
    sub = BatchSubmission.model_validate(raw)

    state = orch.create_initial_state(sub)
    final = await orch.execute(state)

    assert final.status == "COMPLETED"
    assert final.final_disposition == Disposition.HOLD_QA_REVIEW
    assert final.escalated_to_human is True


@pytest.mark.asyncio
async def test_primary_rate_limit_model_fallback(temp_settings, monkeypatch):
    settings_with_key = Settings(
        database_url="",
        sqlite_path=temp_settings.sqlite_path,
        gemini_api_key="test-fake-key",
        gemini_primary_model="gemini-2.5-flash",
        gemini_fallback_model="gemini-2.0-flash",
    )
    client = GeminiLLMClient(settings_with_key)

    called_models: list[str] = []

    async def fake_call_gemini(self, model, system_prompt, user_prompt, inline_base64=None, inline_mime=None):
        called_models.append(model)
        return {"ok": True}

    monkeypatch.setattr(GeminiLLMClient, "_call_gemini", fake_call_gemini)

    events: list[str] = []
    res = await client.generate_json(
        system_prompt="sys",
        user_prompt="usr",
        faults=FaultInjectionConfig(simulate_primary_rate_limit=True),
        on_event=lambda etype, msg, det: events.append(etype),
    )

    assert res.model_used == "gemini-2.0-flash"
    assert res.fallback_triggered is True
    assert called_models == ["gemini-2.0-flash"]
    assert "model_fallback" in events


def test_fastapi_endpoints_upload_signoff_and_exports(test_client):
    # Health, specs, presets
    assert test_client.get("/api/health").status_code == 200
    assert len(test_client.get("/api/specs").json()) == 3
    assert len(test_client.get("/api/presets").json()) == 5

    # Run via CSV upload
    csv_body = (
        "analyte,value,unit\n"
        "pH,6.45,pH\n"
        "Milk Fat,3.5,%\n"
        "Titratable Acidity,0.19,% lactic acid\n"
        "Total Plate Count,150,CFU/mL\n"
        "Coliform Count,9,CFU/mL\n"
        "Storage Temp,46.4,F\n"
        "Beta-Lactam Residue,0,ppb\n"
    )
    resp = test_client.post(
        "/api/runs/upload",
        data={
            "lot_id": "LOT-CSV-9001",
            "product_code": "uht_whole_milk",
            "production_line": "Line-A1",
            "sync": "true",
        },
        files={"file": ("lab_sheet.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 200
    run_data = resp.json()
    run_id = run_data["run_id"]
    assert run_data["final_disposition"] == "REJECT_QUARANTINE"

    # Checkpoints endpoint
    cp = test_client.get(f"/api/runs/{run_id}/checkpoints")
    assert cp.status_code == 200
    assert len(cp.json()) >= 5

    # Human QA sign-off
    so = test_client.post(
        f"/api/runs/{run_id}/signoff",
        json={
            "reviewer_name": "Dr. Amara Okafor",
            "decision": "CONFIRM_QUARANTINE",
            "notes": "Confirmed coliform breach; Line-A1 CIP scheduled.",
        },
    )
    assert so.status_code == 200
    assert so.json()["qa_signoff"]["reviewer_name"] == "Dr. Amara Okafor"

    # JSON export
    exp_json = test_client.get(f"/api/runs/{run_id}/export/json")
    assert exp_json.status_code == 200
    assert exp_json.json()["lot_id"] == "LOT-CSV-9001"

    # PDF export
    exp_pdf = test_client.get(f"/api/runs/{run_id}/export/pdf")
    assert exp_pdf.status_code == 200
    assert exp_pdf.headers["content-type"] == "application/pdf"
    assert exp_pdf.content.startswith(b"%PDF")


@pytest.mark.asyncio
async def test_scanned_pdf_without_text_layer_is_sent_to_gemini_for_ocr(temp_settings, monkeypatch):
    import base64
    import io

    from pypdf import PdfWriter

    from app.agents.ingestion import run_ingestion_agent
    from app.models import RunState

    buf = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)  # image-only scan: no text layer
    writer.write(buf)
    pdf_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    settings_with_key = Settings(
        database_url="",
        sqlite_path=temp_settings.sqlite_path,
        gemini_api_key="test-fake-key",
    )
    client = GeminiLLMClient(settings_with_key)
    seen: dict[str, object] = {}

    async def fake_call_gemini(self, model, system_prompt, user_prompt, inline_base64=None, inline_mime=None):
        seen["mime"] = inline_mime
        seen["has_data"] = bool(inline_base64)
        return {"readings": [{"name": "pH", "value": 6.7, "unit": "pH", "method": None}]}

    monkeypatch.setattr(GeminiLLMClient, "_call_gemini", fake_call_gemini)

    events: list[tuple[str, dict]] = []
    state = RunState(
        run_id="ocr-test",
        lot_id="LOT-OCR-1",
        product_code="uht_whole_milk",
        attachment_base64=pdf_b64,
        attachment_mime="application/pdf",
    )
    state = await run_ingestion_agent(state, client, lambda node, etype, msg, det: events.append((etype, det)))

    assert seen == {"mime": "application/pdf", "has_data": True}
    assert any(det.get("tool") == "gemini_ocr" for _, det in events)
    assert state.normalized_analytes, "OCR readings should flow into normalization"
