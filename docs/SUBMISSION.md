# QC Lab Copilot — Devpost Submission Draft

> **Note:** Draft copy for the Zyrelyx Global AI Hackathon on Devpost (solo student entry). Live-deployment claims below are limited to flows run on `https://qc-lab-copilot.onrender.com`; local automated test results are explicitly labeled as local.

---

## Project Title
**QC Lab Copilot**

## Tagline
5-agent food & dairy QA orchestrator with deterministic HACCP spec math, multi-lot drift memory, and a hard-blocking Gatekeeper reviewer.

---

## Inspiration
Quality assurance labs in food and dairy plants review laboratory sheets and Certificates of Analysis (COAs) under strict food-safety frameworks like HACCP, Codex Alimentarius, FDA PMO, and 21 CFR 133. Missing a post-incubation coliform spike, a Fahrenheit-to-Celsius unit mismatch, or a 4-lot upward drift in titratable acidity can lead to contaminated shipments or expensive recalls.

At the same time, handing batch release to a single LLM prompt is unsafe: language models make arithmetic mistakes, hallucinate SOP citations, and can be nudged into approving out-of-spec batches. I built **QC Lab Copilot** to demonstrate production-grade multi-agent orchestration where food-safety invariants are enforced in deterministic code and verified end to end.

---

## What It Does
QC Lab Copilot automates dairy batch disposition and deviation/CAPA drafting through an explicit **5-agent async state-graph** with live Server-Sent Events (SSE) observability:

1. **Ingestion & Normalizer Agent:** Accepts preset batches or uploaded lab sheets (CSV, JSON, TXT, PDF, PNG/JPG; scanned PDFs with no text layer are read by Gemini OCR), validates readings into strict Pydantic v2 schemas, and normalizes mixed units deterministically (`°F -> °C`, `g/L -> % lactic acid`, `°SH / °D -> % lactic acid`, `ug/L -> ppb`, `CFU/100mL -> CFU/mL`, `ND / <1 -> 0.0`).
2. **Spec & Trend Compliance Agent:** Evaluates every analyte deterministically against realistic dairy product specifications (UHT Whole Milk, Plain Strained Greek Yogurt, Aged Cheddar Cheese — zero LLM math) and queries historical lot memory to detect consecutive multi-lot drift trends before they breach critical limits.
3. **Deviation & CAPA Drafter Agent:** Retrieves relevant HACCP SOPs and historical CAPAs via vector similarity search and drafts structured deviation reports with `immediate_containment`, `corrective`, and `preventive` actions grounded in real SOP IDs and flagged analytes. Clean-pass batches bypass this node automatically.
4. **Gatekeeper / Reviewer Agent:** Enforces a **Deterministic Safety Floor** (`SF-001` / `SF-002`) that physically blocks unsafe dispositions (e.g., blocking `PASS` or `HOLD_QA_REVIEW` when a `CRITICAL` breach exists), verifies SOP/analyte citations (`CIT-001`–`CIT-004`) and action specificity (`ACT-001`–`ACT-003`), and loops blocked drafts back to the Drafter up to 2 times before escalating to Human QA.
5. **Audit & Escalation Agent:** Re-verifies final safety invariants, computes a SHA-256 audit digest, persists lot history for future drift detection, supports Human QA Sign-Off, and exports downloadable **JSON** and **PDF** audit packets.

Judges can run all 5 built-in dairy presets and try the **Fault Injection & Guardrail Testing** panel directly on the live app.

---

## How I Built It
- **Custom Typed Async State-Graph Orchestrator (`FastAPI` + `Python`):** Built from scratch with explicit graph routing, per-node step checkpointing (`run_checkpoints`), and live SSE trace streaming (`TraceEvent`) so every node transition, tool call, retry, and safety-floor block is inspectable in real time.
- **Deterministic QC Tools (`Pydantic v2`):** Unit conversion (`unit_converter.py`), band evaluation (`spec_engine.py`), and monotonic multi-lot trend detection (`drift_detector.py`) all execute outside the LLM.
- **Dual-Backend Vector Memory (`SQLite` fallback + `PostgreSQL / pgvector`):** Supports `pgvector` cosine distance (`<=>`) when `DATABASE_URL` is configured, and falls back seamlessly to local SQLite with exact 768-dim cosine similarity on Render's free tier. Startup lifespan hooks automatically seed 8 HACCP SOP/CAPA documents and 7 historical dairy lots so the live demo works cleanly from every cold start.
- **Resilient LLM Router (`HTTPX` + `Google Gemini API`):** Uses `gemini-flash-lite-latest` as primary and automatically fails over to `gemini-3.1-flash-lite` on 429 rate limits, 5xx errors, or timeouts (18 s timeout + exponential backoff). If all LLMs are unreachable, deterministic safe-mode CAPA generation enforces `HOLD_QA_REVIEW` or `REJECT_QUARANTINE` — never a silent `PASS`.
- **Frontend (`React` + `TypeScript` + `Vite` + `Tailwind CSS`):** Features 1-click presets, COA file upload, a live 5-node state-graph visualizer, Spec & Drift compliance table with unit-conversion badges, side-by-side CAPA v1/v2 Reviewer Diff, timestamped Live Execution Trace, Human QA Sign-Off, and JSON/PDF audit downloads.

---

## Challenges I Ran Into
- **Preventing LLM rubber-stamping on safety-critical decisions:** Prompt-only verification can miss subtle disposition downgrades or hallucinated SOP IDs. Splitting Gatekeeper review into a mandatory deterministic rule layer (`SF-*`, `CIT-*`, `ACT-*`) followed by semantic LLM verification ensured unsafe releases are blocked in code regardless of model output.
- **Model availability & free-tier latency:** Older Gemini model aliases returned 404 on my API key; inspecting live model availability led me to wire `gemini-flash-lite-latest` with `gemini-3.1-flash-lite` fallback, which I verified on the live deployment.
- **Cold-start readiness on $0 hosting:** Render's free-tier web service uses an ephemeral filesystem that resets on spin-down. I added idempotent startup seeding in FastAPI's lifespan hook so the 8 HACCP SOPs and 7 historical lots are always present immediately after a cold start, while keeping a zero-code-change upgrade path to persistent PostgreSQL + `pgvector` via `DATABASE_URL`.

---

## Accomplishments That I'm Proud Of
- **Live end-to-end verification on Render free tier ($0):** I ran all 5 presets on the public URL (`Clean Pass` in 50 ms bypassing CAPA/Gatekeeper; `Drift Warning` and `Greek Yogurt` holding on multi-lot trends; `Critical Reject` quarantining 5 critical breaches; `Messy COA` normalizing `47.3 °F -> 8.5 °C`, `1.52 g/L -> 0.152 % lactic acid`, and `5.2 ug/L -> 5.2 ppb` — including an observed live failover from `gemini-flash-lite-latest` to `gemini-3.1-flash-lite`).
- **Live fault-injection verification (`Weak/Uncited CAPA v1 -> Reviewer Loop`):** Enabling the `Weak/Uncited CAPA v1 -> Reviewer Loop` toggle on the live URL triggered Gatekeeper Review #1 (`SAFETY FLOOR` + 6 violations: `SF-001`, `CIT-001`, `ACT-001`, `ACT-003`, `CIT-003`, `CIT-004`), routed back to the Drafter (`Reviewer -> Drafter Loop (1x)`), and produced an approved CAPA v2 citing `SOP-MICRO-01`, `SOP-TEMP-03`, and `SOP-ACID-02`. Judges can also try the other fault-injection toggles in the live panel.
- **Local automated test suite:** All **10/10 backend tests pass locally** (`pytest -v`) covering unit conversion, clean pass, multi-batch drift, critical reject, reviewer revision loop, hallucinated-PASS safety floor, total LLM outage safe HOLD, primary 429 model fallback, FastAPI upload/sign-off/JSON/PDF export endpoints, and OCR of scanned (image-only) PDFs.

---

## What I Learned
- **Deterministic tools + LLM reasoning beats prompt engineering:** Putting unit math, spec thresholds, drift detection, and safety-floor checks in pure Python makes the multi-agent loop auditable, fast, and immune to numeric hallucinations.
- **Built-in fault injection makes reliability tangible:** Exposing the guardrail toggles directly in the UI lets anyone test the Reviewer retry loop and Safety Floor live in seconds rather than taking failure handling on faith.

---

## What's Next
- Connect a persistent **PostgreSQL + `pgvector`** database (e.g., Neon) via the existing `DATABASE_URL` environment variable so historical lots, audit hashes, and QA sign-offs persist across restarts.
- Add LIMS/ERP webhook connectors (SAP QM, LabWare) for automated quarantine holds on warehouse management systems.
- Expand the dairy and food specification catalog (infant formula, pasteurized cream, butter, cold-chain receiving logs) and add role-based authentication for QA Lead sign-off.

---

## Built With
`python`, `fastapi`, `uvicorn`, `pydantic`, `httpx`, `google-gemini-api`, `sqlite`, `postgresql`, `pgvector`, `psycopg`, `pypdf`, `reportlab`, `pytest`, `react`, `typescript`, `vite`, `tailwindcss`, `lucide-react`, `render`

---

## Links
- **Live App:** https://qc-lab-copilot.onrender.com
- **API Health:** https://qc-lab-copilot-api.onrender.com/api/health
- **GitHub Repository:** https://github.com/Afar88/qc-lab-copilot
- **README:** https://github.com/Afar88/qc-lab-copilot/blob/main/README.md
- **Walkthrough Video Script:** https://github.com/Afar88/qc-lab-copilot/blob/main/docs/DEMO_SCRIPT.md
- **Narrated Walkthrough Video (MP4, 2:58 with burned-in captions):** https://github.com/Afar88/qc-lab-copilot/blob/main/docs/demo/qc-lab-copilot-walkthrough.mp4
