# QC Lab Copilot

**A 5-agent food & dairy QA orchestrator that pairs deterministic HACCP spec math and multi-lot drift detection with SOP vector memory and a hard-blocking Gatekeeper reviewer.**

- **Live App:** https://qc-lab-copilot.onrender.com
- **API Health:** https://qc-lab-copilot-api.onrender.com/api/health
- **Demo Video Kit:** [Walkthrough Script](./docs/DEMO_SCRIPT.md) · [Narrated Walkthrough Video (MP4, 2:58 with captions)](./docs/demo/qc-lab-copilot-walkthrough.mp4) · [Devpost Draft](./docs/SUBMISSION.md)

---

## Try It in 2 Minutes

> **Cold-start note (Render Free Tier):** The backend runs on Render's $0 free web service, which spins down after 15 minutes of inactivity. If the app was idle, the first request takes **~30–50 seconds** while the container wakes and automatically seeds all 8 HACCP SOP/CAPA documents and 7 historical dairy lots. Once warm, requests complete in a few seconds (Clean Pass runs in ~50 ms; LLM-backed runs take ~3–9 s).

### Step 1 — Open the live app & verify backend status
Open **[https://qc-lab-copilot.onrender.com](https://qc-lab-copilot.onrender.com)**. In the top-right header, confirm both live status pills are active: `sqlite+vector-fallback` and `gemini-flash-lite-latest -> gemini-3.1-flash-lite`.

![Step 1 — Live QC Lab Copilot landing view](docs/images/01-overview.png)

### Step 2 — Run a Critical Reject preset & read the verdict
Click **Critical Reject — Coliform & Temp** (`LOT-2026-1209`) in the left sidebar. Watch all 5 nodes execute in the live state graph, then read the **`REJECT_QUARANTINE`** verdict banner (with SHA-256 audit digest and JSON/PDF export buttons) and the **Multi-Batch Drift Detected** cards below it.

![Step 2 — Critical Reject verdict, 5-node graph, and multi-batch drift cards](docs/images/02-critical-reject.png)

### Step 3 — Test unstructured ingestion & deterministic unit conversion
Click **Messy COA — Mixed Units (°F, ug/L)** (`LOT-2026-1214`). In the **Spec & Drift Compliance** table, inspect the cyan conversion badges showing deterministic code-level normalization before spec checking:
- `1.52 g/L -> 0.152 % lactic acid`
- `47.3 °F -> 8.5 °C` (`CRITICAL`: 1.5 °C above 7.0 °C limit)
- `5.2 ug/L -> 5.2 ppb (1:1)` (`CRITICAL`: 1.2 ppb above 4.0 ppb Codex MRL)

![Step 3 — Messy COA deterministic unit conversions and Fault Injection panel](docs/images/03-messy-coa-units.png)

### Step 4 — Trigger the Fault-Injection toggle & inspect the Reviewer Loop
Scroll down the left sidebar to **Fault Injection & Guardrail Testing**, enable **`Weak/Uncited CAPA v1 -> Reviewer Loop`**, and click **Critical Reject — Coliform & Temp** again. Open the **CAPA & Reviewer Diff (2)** tab to see:
1. **CAPA Draft v1** (`model: fault-injected-weak-v1`) **BLOCKED** by **Gatekeeper Review #1** with the **`SAFETY FLOOR`** badge and 6 concrete violations (`SF-001`, `CIT-001`, `ACT-001`, `ACT-003`, `CIT-003`, `CIT-004`).
2. Automatic loop-back (`Reviewer -> Drafter Loop (1x)`) where `gemini-flash-lite-latest` drafts **CAPA Draft v2** citing `SOP-MICRO-01`, `SOP-TEMP-03`, and `SOP-ACID-02`, which passes **Gatekeeper Review #2**.

![Step 4 — Fault injection triggering Safety Floor block and Reviewer retry loop](docs/images/04-fault-injection-reviewer-loop.png)

### Step 5 — Inspect the live execution trace & audit exports
Click **Live Execution Trace** to inspect every timestamped SSE event, tool invocation, per-node latency, and safety-floor decision. Use **JSON** or **PDF Packet** in the verdict banner to download the audit packet, or switch to **Human QA Sign-Off** to record a QA disposition sign-off.

![Step 5 — Timestamped SSE Live Execution Trace and audit export actions](docs/images/05-live-trace.png)

---

## Architecture

Instead of wrapping a single LLM prompt, QC Lab Copilot runs a custom typed async **state-graph orchestrator** (`backend/app/orchestrator/state_graph.py`) with per-node database checkpointing and Server-Sent Events (SSE) trace streaming:

```mermaid
flowchart TD
    IN[Lab Sheet / COA Input\nPresets or CSV / JSON / TXT / PDF / Image] --> N1

    subgraph ORCH[Custom Typed Async State-Graph Orchestrator + SSE Trace + Step Checkpoints]
        N1[1. Ingestion & Normalizer Agent\nSchema Validation + Deterministic Unit Converter]
        N2[2. Spec & Trend Compliance Agent\nDeterministic Spec Engine + Multi-Lot Drift Detector]
        N3[3. Deviation & CAPA Drafter Agent\nSOP & Historical CAPA Vector Retrieval]
        N4[4. Gatekeeper / Reviewer Agent\nDeterministic Safety Floor + Citation & Action Verifier]
        N5[5. Audit & Escalation Agent\nImmutable Disposition + SHA-256 Digest + Lot History]

        N1 --> N2
        N2 -- "All PASS & No Drift" --> N5
        N2 -- "WARN / CRITICAL / Drift" --> N3
        N3 --> N4
        N4 -- "BLOCKED & retries < 2" --> N3
        N4 -- "APPROVED or Max Retries -> Human QA Escalation" --> N5
    end

    LLM[Gemini API Router\nPrimary: gemini-flash-lite-latest\nFallback: gemini-3.1-flash-lite\nTimeouts + Exponential Backoff]
    MEM[(SOP & Lot Memory\nSQLite + Cosine Vector Fallback\nor PostgreSQL + pgvector via DATABASE_URL)]

    N1 -. "Unstructured COA Extraction" .-> LLM
    N3 <--> LLM
    N4 -. "Semantic Review after Deterministic Checks" .-> LLM
    N2 <--> MEM
    N3 <--> MEM
    N5 --> MEM

    N5 --> OUT[Verdict Banner + JSON / PDF Audit Packet\n+ Human QA Sign-Off]
```

### Realistic Dairy Specifications Included
Specs live in `backend/app/data/dairy_specs.py` (Codex Alimentarius, FDA PMO, EU 2073/2005, 21 CFR 133):

| Product | Standard Basis | Key Analytes Evaluated Deterministically |
| :--- | :--- | :--- |
| **UHT Whole Milk (3.5% Fat)** | Codex CXS 206 / FDA PMO / ISO 22000 | pH, Milk Fat %, Titratable Acidity, Post-Incubation TPC, Coliform (0 tolerance), Cold-Holding Temp, Beta-Lactam Residue (4 ppb MRL) |
| **Plain Strained Greek Yogurt** | Codex CXS 243-2003 / EU 2073/2005 | pH, Milk Fat %, Titratable Acidity, Coliform, Yeast & Mold, Cold-Room Temp |
| **Aged Cheddar Cheese (Block)** | 21 CFR 133.113 / Codex CXS 263 | Curd/Block pH, Moisture (<=39%), Fat in Dry Matter (>=50%), Coliform, Coagulase+ *Staph. aureus*, Curing Temp |

---

## Guardrails & Failure Handling

Every guardrail below is enforced in code and can be tested live via the **Fault Injection & Guardrail Testing** panel:

| Guardrail / Failure Mode | Mechanism in Code | Live UI Fault Toggle |
| :--- | :--- | :--- |
| **Deterministic Safety Floor** | `SF-001` blocks any disposition other than `REJECT_QUARANTINE` on a `CRITICAL` breach; `SF-002` blocks `PASS` on any `WARN`, `MISSING`, or multi-lot drift finding. Cannot be overridden by any LLM output. | `Hallucinated PASS -> Safety Floor Block` |
| **Citation & Action Verification** | `CIT-001`–`CIT-004` reject uncited or hallucinated SOP IDs and unflagged analyte references; `ACT-001`–`ACT-003` reject missing containment/corrective actions or vague steps (`<25` chars). | `Weak/Uncited CAPA v1 -> Reviewer Loop` |
| **Bounded Reviewer Retry Loop** | Gatekeeper routes blocked drafts back to CAPA Drafter up to `REVIEWER_MAX_RETRIES=2`, injecting structured critique; if still blocked, escalates to Human QA while enforcing the safe disposition. | `Weak/Uncited CAPA v1 -> Reviewer Loop` |
| **Timeouts, Backoff & Model Fallback** | `GeminiLLMClient` enforces `LLM_TIMEOUT_SECONDS=18`, exponential backoff retries, and automatic failover from `gemini-flash-lite-latest` to `gemini-3.1-flash-lite` on 429/5xx/timeouts. | `Primary 429 Rate Limit -> Model Fallback` |
| **Total LLM Outage Safe Mode** | If all LLM calls fail, deterministic safe-mode CAPA generation takes over and enforces `HOLD_QA_REVIEW` or `REJECT_QUARANTINE` with Human QA escalation — never a silent `PASS`. | `Total LLM Outage -> Safe HOLD Escalation` |
| **Deterministic Unit Conversion & Schema Repair** | Strict Pydantic v2 validation with schema-repair retry and deterministic CSV/text fallback; `unit_converter.py` normalizes `°F -> °C`, `g/L -> % lactic acid`, `°SH / °D -> % lactic acid`, `ug/L -> ppb`, `CFU/100mL -> CFU/mL`, and `ND / <1 -> 0.0` outside the LLM. | `Malformed JSON -> Schema Repair` |

---

## Run Locally, Tests & Environment Variables

### 1. Backend (FastAPI + Python 3.10+)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + TypeScript + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

### 3. Automated Tests
```bash
cd backend
.venv/bin/pytest -v
```
Verified **10/10 tests passing** covering deterministic unit conversion & messy COA parsing, Clean Pass, Multi-Batch Drift Warning, Critical Reject, Reviewer Rejection & Revision Loop, Safety Floor blocking hallucinated `PASS`, Total LLM Outage safe `HOLD`, Primary 429 Model Fallback, FastAPI upload/checkpoint/sign-off/JSON/PDF endpoints, and OCR of scanned (image-only) PDFs.

### 4. Environment Variables

| Variable | Scope | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEY` | Backend | *(empty)* | Google Gemini API key. If omitted, backend still runs in deterministic safe mode. |
| `DATABASE_URL` | Backend | *(unset)* | Optional PostgreSQL URL (`postgresql://...`) to enable persistent `pgvector` storage instead of SQLite fallback. |
| `SQLITE_PATH` | Backend | `./qc_lab_copilot.db` | Local SQLite file path when `DATABASE_URL` is unset. |
| `GEMINI_PRIMARY_MODEL` | Backend | `gemini-flash-lite-latest` | Primary Gemini model for extraction, CAPA drafting, and semantic review. |
| `GEMINI_FALLBACK_MODEL` | Backend | `gemini-3.1-flash-lite` | Automatic fallback model on 429/5xx/timeout. |
| `LLM_TIMEOUT_SECONDS` | Backend | `18.0` | Per-call HTTP timeout for Gemini requests. |
| `LLM_MAX_RETRIES` | Backend | `1` | Backoff retries per model before failing over. |
| `REVIEWER_MAX_RETRIES` | Backend | `2` | Maximum Gatekeeper -> CAPA Drafter revision loops before Human QA escalation. |
| `CORS_ORIGINS` | Backend | `http://localhost:5173,...` | Comma-separated allowed frontend origins. |
| `VITE_API_BASE_URL` | Frontend | *(empty / Vite proxy)* | Deployed backend URL (e.g. `https://qc-lab-copilot-api.onrender.com`). |

---

## Limitations & Upgrading Persistence

- **Ephemeral SQLite on Render Free Tier:** Because `DATABASE_URL` is currently unset on the live $0 deployment, the backend uses SQLite with exact 768-dimensional cosine vector similarity. On Render free-tier web services, the ephemeral filesystem **resets on service restarts or spin-down**, clearing newly created runs and sign-offs. On every startup, FastAPI's lifespan hook automatically seeds all **8 HACCP SOP/CAPA documents** and **7 historical dairy lots** so the live demo works cleanly from every cold start.
- **One-Variable Switch to PostgreSQL + `pgvector`:** To persist runs, checkpoints, and lot history across restarts, provision any PostgreSQL database with `pgvector` (e.g. Neon free tier), set `DATABASE_URL=postgresql://...` on the Render backend service, and redeploy. No code changes are required — `StorageRepository.init_db()` automatically runs `CREATE EXTENSION IF NOT EXISTS vector`, creates the `pgvector` schema, and seeds initial SOPs and historical lots idempotently.

---

## Third-Party Libraries & APIs Credits

All core state-graph orchestration, agent logic, deterministic QC tools, storage adapters, and UI components were written from scratch in December 2026 for the Zyrelyx Global AI Hackathon. The following open-source libraries and APIs are used and credited:

- **Google Gemini API** (`gemini-flash-lite-latest`, `gemini-3.1-flash-lite`, `text-embedding-004`) — structured JSON generation, multimodal COA extraction, and optional embeddings.
- **FastAPI** & **Uvicorn** — async Python API server and SSE event streaming.
- **Pydantic v2** & **pydantic-settings** — strict schema validation and configuration.
- **HTTPX** — async HTTP client for Gemini REST calls.
- **psycopg (v3)** & **pgvector** — PostgreSQL and vector similarity driver.
- **pypdf** — deterministic PDF text extraction for uploaded COAs; scanned PDFs with no text layer fall back to Gemini OCR.
- **ReportLab** — deterministic PDF audit packet generation.
- **pytest** & **pytest-asyncio** — automated backend test suite.
- **React**, **TypeScript**, **Vite**, **Tailwind CSS**, and **Lucide React** — frontend UI and icons.
