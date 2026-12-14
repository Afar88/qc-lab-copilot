# QC Lab Copilot

**Multi-Agent Food & Dairy Quality Assurance Orchestrator** — built for the [Zyrelyx Global AI Hackathon](https://zyrelyx-global-ai-hackathon.devpost.com/) (December 2026).

QC Lab Copilot automates laboratory batch disposition and HACCP deviation handling for food and dairy factories. Instead of wrapping a single LLM prompt, it runs an explicit **5-agent async state-graph** backed by deterministic food-safety math, persistent `pgvector` SOP/CAPA memory, multi-batch drift detection, step checkpointing, and an independent **Gatekeeper Reviewer** with a hard deterministic Safety Floor that physically blocks unsafe batch releases.

---

## Architecture Diagram

```mermaid
flowchart TD
    IN[Lab Sheet / COA Upload\nCSV, JSON, TXT, PDF, Image] --> N1

    subgraph ORCH[Custom Typed Async State-Graph Orchestrator + SSE Trace + Step Checkpoints]
        N1[1. Ingestion & Normalizer Agent\nPydantic Schema Repair + Unit Converter Tool]
        N2[2. Spec & Trend Compliance Agent\nDeterministic Spec Engine + Multi-Lot Drift Detector]
        N3[3. Deviation & CAPA Drafter Agent\nVector SOP & Historical CAPA Memory]
        N4[4. Gatekeeper / Reviewer Agent\nDeterministic Safety Floor + Citation/Action Verifier]
        N5[5. Audit & Escalation Agent\nImmutable Disposition + SHA-256 Digest + Lot History]

        N1 --> N2
        N2 -- "All PASS & No Drift" --> N5
        N2 -- "WARN / CRITICAL / Drift" --> N3
        N3 --> N4
        N4 -- "BLOCKED & retries < 2" --> N3
        N4 -- "APPROVED or Max Retries -> Human Escalation" --> N5
    end

    MEM[(PostgreSQL + pgvector\nor SQLite Vector Fallback\nSOPs • Lot History • Checkpoints)]
    N2 <--> MEM
    N3 <--> MEM
    N5 --> MEM

    N5 --> OUT[JSON & PDF Audit Packet\n+ Human QA Sign-Off]
```

---

## Multi-Agent Design & Deterministic Tools

1. **Agent 1 — Ingestion & Normalizer (`backend/app/agents/ingestion.py`)**
   - Parses structured JSON/CSV, unstructured lab text, PDFs (`pypdf`), and COA images (multimodal Gemini) into strict Pydantic v2 models (`RawAnalyteReading`).
   - Runs the deterministic **Unit Converter** (`backend/app/tools/unit_converter.py`) to normalize mixed lab units (`°F -> °C`, `g/L -> % lactic acid`, `°SH / °D -> % lactic acid`, `ug/L -> ppb`, `CFU/100mL -> CFU/mL`, `ND / <1 -> 0.0`).
   - Falls back cleanly to a deterministic CSV/COA parser if the LLM is unreachable.

2. **Agent 2 — Spec & Trend Compliance (`backend/app/agents/spec_compliance.py`)**
   - **Zero LLM math:** Evaluates every analyte deterministically (`backend/app/tools/spec_engine.py`) against Codex / FDA PMO / 21 CFR 133 dairy product specs (`PASS`, `WARN`, `CRITICAL`, `MISSING`).
   - Queries **Batch Memory** (`lot_history`) and runs the deterministic **Multi-Batch Drift Detector** (`backend/app/tools/drift_detector.py`) to catch monotonic multi-lot trends (e.g., 3+ consecutive upward steps in titratable acidity or downward steps in pH) before they breach critical limits.

3. **Agent 3 — Deviation & CAPA Drafter (`backend/app/agents/capa_drafter.py`)**
   - Queries **SOP & Historical CAPA Vector Memory** (`sop_documents` via `pgvector` cosine distance `<=>` on PostgreSQL, or exact cosine similarity fallback on SQLite).
   - Drafts structured Deviation Reports, root-cause hypotheses, and Concrete Actions (`immediate_containment`, `corrective`, `preventive`) with mandatory SOP ID and analyte citations.
   - Incorporates structured Gatekeeper critique on revision attempts.

4. **Agent 4 — Gatekeeper / Reviewer (`backend/app/agents/gatekeeper_reviewer.py`)**
   - Independent verifier with a **Deterministic Safety Floor** that cannot be overridden by any LLM:
     - `SF-001`: Blocks any disposition other than `REJECT_QUARANTINE` when a `CRITICAL` analyte breach exists.
     - `SF-002`: Blocks `PASS` when any `WARN`, `MISSING`, or multi-batch drift finding exists.
     - `CIT-001`–`CIT-004` & `ACT-001`–`ACT-003`: Rejects uncited SOPs, hallucinated SOP IDs, vague actions (`<25` chars), or missing containment/corrective actions.
   - Routes rejected drafts back to Agent 3 up to `reviewer_max_retries` (2); if still blocked, escalates to **Human QA Lead** while enforcing the safe disposition.

5. **Agent 5 — Audit & Escalation (`backend/app/agents/audit_escalation.py`)**
   - Re-verifies final safety invariants, computes a deterministic **SHA-256 audit hash**, persists normalized readings to `lot_history` for future drift checks, and powers downloadable **JSON** and **PDF** (`reportlab`) audit packets plus Human QA Sign-Off.

---

## Realistic Dairy Specifications Included

Specs live in `backend/app/data/dairy_specs.py` (no fabricated metrics):

| Product | Standard Basis | Key Analytes Checked |
| :--- | :--- | :--- |
| **UHT Whole Milk (3.5% Fat)** | Codex CXS 206 / FDA PMO / ISO 22000 | pH, Milk Fat %, Titratable Acidity, Post-Incubation TPC, Coliform (0 tolerance), Cold-Holding Temp, Beta-Lactam Residue (4 ppb MRL) |
| **Plain Strained Greek Yogurt** | Codex CXS 243-2003 / EU 2073/2005 | pH, Milk Fat %, Titratable Acidity, Coliform, Yeast & Mold, Cold-Room Temp |
| **Aged Cheddar Cheese (Block)** | 21 CFR 133.113 / Codex CXS 263 | Curd/Block pH, Moisture (<=39%), Fat in Dry Matter (>=50%), Coliform, Coagulase+ *Staph. aureus*, Curing Temp |

---

## Failure Modes, Guardrails & Live Fault Injection

| Failure Mode | System Guardrail / Recovery | Live UI Fault Toggle |
| :--- | :--- | :--- |
| **Primary LLM 429 / 5xx / Timeout** | Exponential backoff retry + automatic failover from `gemini-flash-lite-latest` to `gemini-3.1-flash-lite` | `Primary 429 Rate Limit -> Model Fallback` |
| **Total LLM Outage** | Deterministic safe-mode CAPA template + mandatory `HOLD_QA_REVIEW` / `REJECT_QUARANTINE` + Human QA escalation (never silent `PASS`) | `Total LLM Outage -> Safe HOLD Escalation` |
| **LLM Hallucinates `PASS` on Breach** | Deterministic Safety Floor (`SF-001` / `SF-002`) blocks release and enforces `REJECT_QUARANTINE` / `HOLD_QA_REVIEW` | `Hallucinated PASS -> Safety Floor Block` |
| **Uncited or Vague CAPA Draft** | Gatekeeper rejects draft (`CIT-*`, `ACT-*`), emits `reviewer_rejected`, and loops back to Drafter for bounded revision | `Weak/Uncited CAPA v1 -> Reviewer Loop` |
| **Malformed Ingestion Output** | Strict Pydantic v2 validation + schema repair retry + deterministic CSV/text parser fallback | `Malformed JSON -> Schema Repair` |
| **Mid-Run Crash / Observability** | Every node writes a durable step checkpoint (`run_checkpoints`) and streams append-only `TraceEvent`s over SSE | Inspectable in `Live Execution Trace` & `/api/runs/{id}/checkpoints` |

---

## Local Setup & Running

### 1. Backend (FastAPI + Python 3.10+)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Optional: set GEMINI_API_KEY in .env (free tier). Works offline in deterministic safe mode if omitted.
# Optional: set DATABASE_URL to a Neon PostgreSQL URL with pgvector; defaults to local SQLite.
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + TypeScript + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` to `http://127.0.0.1:8000`.

### 3. Run Automated Tests

```bash
cd backend
.venv/bin/pytest -v
```

Tests verify unit conversion & messy COA parsing, Clean Pass, Multi-Batch Drift Warning, Critical Reject, Reviewer Rejection & Revision Loop, Safety Floor blocking hallucinated PASS, Total LLM Outage safe HOLD, Primary 429 Model Fallback, and all FastAPI upload/sign-off/JSON/PDF endpoints.

---

## Free-Tier Deployment Guide (Render)

Both the FastAPI backend and the React static frontend run on **Render Free Tier ($0)**:

1. **Backend (Render Free Web Service):**
   - Root directory: `backend`
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Env vars: `GEMINI_API_KEY`, `CORS_ORIGINS=https://<your-frontend>.onrender.com`
2. **Frontend (Render Free Static Site):**
   - Root directory: `frontend`
   - Build command: `npm ci --include=dev && npm run build`
   - Publish directory: `dist`
   - Env var: `VITE_API_BASE_URL=https://<your-backend>.onrender.com`

### Memory Persistence & Switching to `DATABASE_URL` (PostgreSQL + `pgvector`)

- **Current live default (SQLite fallback):** When `DATABASE_URL` is unset, the backend uses a local SQLite database with exact 768-dim cosine vector similarity. On Render free-tier web services, the ephemeral filesystem **resets on service restarts or spin-down**, so new runs and sign-offs are cleared on restart. On every startup, FastAPI's lifespan hook automatically seeds all 8 HACCP SOP/CAPA vector documents and 7 historical dairy lots so the live demo works immediately from a cold start.
- **Switching to persistent PostgreSQL + `pgvector` later:** Provision a free Postgres database (e.g. Neon), set a single environment variable `DATABASE_URL=postgresql://...` on the Render backend service, and redeploy. No code changes are needed — `StorageRepository.init_db()` automatically enables `CREATE EXTENSION IF NOT EXISTS vector`, creates the `pgvector` tables, and seeds the SOPs and historical lots idempotently.

---

## Third-Party Libraries & APIs Credits

All core orchestration logic, agent prompts, deterministic QC tools, storage adapters, and UI components were written from scratch in December 2026 for the Zyrelyx Global AI Hackathon. The following open-source libraries and public APIs are used and credited:

- **Google Gemini API** (`gemini-flash-lite-latest`, `gemini-3.1-flash-lite`, `text-embedding-004`) — structured JSON generation, multimodal COA extraction, and embeddings.
- **FastAPI** & **Uvicorn** — async Python API server and SSE streaming.
- **Pydantic v2** & **pydantic-settings** — strict schema validation and configuration.
- **HTTPX** — async HTTP client for Gemini REST calls.
- **psycopg (v3)** & **pgvector** — PostgreSQL and vector similarity storage driver.
- **pypdf** — deterministic PDF text extraction for uploaded COAs.
- **ReportLab** — deterministic PDF audit packet generation.
- **pytest** & **pytest-asyncio** — automated backend test suite.
- **React**, **TypeScript**, **Vite**, **Tailwind CSS**, and **Lucide React** — frontend UI and icons.
