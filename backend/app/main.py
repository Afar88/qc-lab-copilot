from __future__ import annotations

import asyncio
import base64
import json
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse

from app.config import Settings, get_settings
from app.data.dairy_specs import get_product_spec, list_product_specs
from app.data.presets import list_presets
from app.models import BatchSubmission, FaultInjectionConfig, QASignOff, RunState
from app.orchestrator.state_graph import QCLabOrchestrator
from app.services.pdf_export import build_audit_pdf
from app.storage.repository import StorageRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    repo = StorageRepository(cfg)
    orchestrator = QCLabOrchestrator(cfg, repo)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        repo.init_db()
        await repo.seed_initial_data(allow_remote_embeddings=False)
        yield

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="Multi-agent QC Lab Copilot for food & dairy quality assurance.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = cfg
    app.state.repo = repo
    app.state.orchestrator = orchestrator

    @app.get("/api/health")
    async def health():
        return {
            "status": "ok",
            "app": cfg.app_name,
            "version": cfg.app_version,
            "storage_backend": repo.backend_name,
            "llm_configured": bool(cfg.gemini_api_key),
            "primary_model": cfg.gemini_primary_model,
            "fallback_model": cfg.gemini_fallback_model,
        }

    @app.get("/api/specs")
    async def get_specs():
        return [s.model_dump() for s in list_product_specs()]

    @app.get("/api/presets")
    async def get_presets():
        return list_presets()

    @app.get("/api/runs")
    async def list_runs(limit: int = 25):
        return repo.list_runs(limit=limit)

    @app.post("/api/runs")
    async def start_run(submission: BatchSubmission, background_tasks: BackgroundTasks, sync: bool = False):
        if not get_product_spec(submission.product_code):
            raise HTTPException(status_code=400, detail=f"Unknown product_code: {submission.product_code}")
        state = orchestrator.create_initial_state(submission)
        if sync:
            final_state = await orchestrator.execute(state)
            return final_state.model_dump()
        background_tasks.add_task(orchestrator.execute, state)
        return {"run_id": state.run_id, "status": state.status}

    @app.post("/api/runs/upload")
    async def start_run_upload(
        background_tasks: BackgroundTasks,
        file: UploadFile = File(...),
        lot_id: str = Form(...),
        product_code: str = Form("uht_whole_milk"),
        production_line: str = Form("Line-A1"),
        fault_injection_json: str = Form("{}"),
        sync: bool = Form(False),
    ):
        if not get_product_spec(product_code):
            raise HTTPException(status_code=400, detail=f"Unknown product_code: {product_code}")

        content = await file.read()
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Uploaded file exceeds 5 MB limit")

        try:
            faults = FaultInjectionConfig.model_validate(json.loads(fault_injection_json or "{}"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid fault_injection_json: {exc}")

        mime = file.content_type or "text/plain"
        filename = file.filename or "uploaded_lab_sheet"
        raw_text: str | None = None
        readings = []
        att_b64: str | None = None
        att_mime: str | None = None

        if filename.lower().endswith(".json") or mime == "application/json":
            try:
                parsed = json.loads(content.decode("utf-8"))
                if isinstance(parsed, dict) and "readings" in parsed:
                    readings = parsed["readings"]
                elif isinstance(parsed, list):
                    readings = parsed
                else:
                    raw_text = content.decode("utf-8", errors="replace")
            except Exception:
                raw_text = content.decode("utf-8", errors="replace")
        elif filename.lower().endswith((".csv", ".txt")) or mime.startswith("text/"):
            raw_text = content.decode("utf-8", errors="replace")
        else:
            att_b64 = base64.b64encode(content).decode("ascii")
            att_mime = mime

        submission = BatchSubmission(
            lot_id=lot_id,
            product_code=product_code,
            production_line=production_line,
            raw_text=raw_text,
            readings=readings,
            source_filename=filename,
            fault_injection=faults,
        )
        state = orchestrator.create_initial_state(
            submission, attachment_base64=att_b64, attachment_mime=att_mime
        )
        if sync:
            final_state = await orchestrator.execute(state)
            return final_state.model_dump()
        background_tasks.add_task(orchestrator.execute, state)
        return {"run_id": state.run_id, "status": state.status}

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str):
        state = repo.get_run(run_id)
        if not state:
            raise HTTPException(status_code=404, detail="Run not found")
        return state.model_dump()

    @app.get("/api/runs/{run_id}/stream")
    async def stream_run(run_id: str):
        if not repo.get_run(run_id):
            raise HTTPException(status_code=404, detail="Run not found")
        return StreamingResponse(
            orchestrator.stream_events(run_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/runs/{run_id}/checkpoints")
    async def get_checkpoints(run_id: str):
        if not repo.get_run(run_id):
            raise HTTPException(status_code=404, detail="Run not found")
        return repo.get_checkpoints(run_id)

    @app.post("/api/runs/{run_id}/signoff")
    async def sign_off_run(run_id: str, signoff: QASignOff):
        state = repo.get_run(run_id)
        if not state:
            raise HTTPException(status_code=404, detail="Run not found")
        state.qa_signoff = signoff
        repo.save_run(state)
        return state.model_dump()

    @app.get("/api/runs/{run_id}/export/json")
    async def export_json(run_id: str):
        state = repo.get_run(run_id)
        if not state:
            raise HTTPException(status_code=404, detail="Run not found")
        return JSONResponse(
            content=state.model_dump(),
            headers={"Content-Disposition": f'attachment; filename="audit_{state.lot_id}_{state.run_id}.json"'},
        )

    @app.get("/api/runs/{run_id}/export/pdf")
    async def export_pdf(run_id: str):
        state = repo.get_run(run_id)
        if not state:
            raise HTTPException(status_code=404, detail="Run not found")
        pdf_bytes = build_audit_pdf(state)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="audit_{state.lot_id}_{state.run_id}.pdf"'},
        )

    @app.get("/api/history/{product_code}")
    async def get_history(product_code: str, production_line: str | None = None):
        if not get_product_spec(product_code):
            raise HTTPException(status_code=404, detail="Unknown product_code")
        return repo.get_historical_lots(product_code=product_code, production_line=production_line, limit=20)

    return app


app = create_app()
