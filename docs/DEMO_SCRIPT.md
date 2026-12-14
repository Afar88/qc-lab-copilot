# QC Lab Copilot — Walkthrough Video Script (2:58)

- **Narrated Video (MP4 with burned-in captions):** [`docs/demo/qc-lab-copilot-walkthrough.mp4`](./demo/qc-lab-copilot-walkthrough.mp4) (2:58 live capture on `https://qc-lab-copilot.onrender.com`, 1280×960 H.264 + AAC voice-over via free `edge-tts`)
- **Live URL:** https://qc-lab-copilot.onrender.com
- **API Health:** https://qc-lab-copilot-api.onrender.com/api/health

---

## Timestamped Script

### `0:00 – 0:23` · The Problem & Live Overview
- **On screen:** Clean landing page at `https://qc-lab-copilot.onrender.com` — top header badges (`sqlite+vector-fallback` and `gemini-flash-lite-latest -> gemini-3.1-flash-lite`), 5 dairy lab presets, COA file uploader, and the 5-node state-graph panel.
- **Narration:**
  > "Food and dairy quality labs release thousands of lots a week under strict HACCP and Codex limits. One missed coliform breach or unit mismatch can trigger a recall, yet you cannot trust batch release to a single LLM prompt. This is QC Lab Copilot, live on Render — a five-agent async state-graph orchestrator pairing deterministic safety math with SOP vector memory and a hard-blocking Gatekeeper reviewer."

---

### `0:23 – 1:00` · Live Run 1: Critical Reject — Coliform & Temp (`LOT-2026-1209`)
- **On screen:** Click **Critical Reject — Coliform & Temp**. Watch all 5 nodes execute live over SSE (`1. Ingestion` -> `2. Spec & Drift` -> `3. CAPA Drafter` -> `4. Gatekeeper` -> `5. Audit Commit`). Inspect the red **`REJECT_QUARANTINE`** verdict banner (`LOT-2026-1209`), the 4 **Multi-Batch Drift Detected** cards (`#1101 -> #1209`), the deterministic analyte table, and the approved CAPA with SOP citations.
- **Narration:**
  > "Let's run Critical Reject, Lot 1209. Watch all five nodes stream live over Server-Sent Events. Agent 1 normalizes readings in under a millisecond, and Agent 2 evaluates all seven analytes deterministically in Python with zero LLM math. It flags five critical breaches — including coliform at 14 CFU per milliliter and silo temperature at 8.4 degrees Celsius — plus four consecutive-lot drift trends from batch memory. Agent 3 drafts a cited CAPA from SOP memory, Agent 4 verifies it, and Agent 5 commits REJECT_QUARANTINE with a SHA-256 hash and JSON or PDF audit packets."

---

### `1:00 – 1:39` · Live Run 2: Messy COA — Mixed Units (`LOT-2026-1214`)
- **On screen:** Click **Messy COA — Mixed Units (°F, ug/L)**. Wait for completion, inspect the **Spec & Drift Compliance** table highlighting the three cyan conversion badges: `1.52 g/L -> 0.152 % lactic acid`, `47.3 °F -> 8.5 °C`, and `5.2 ug/L -> 5.2 ppb (1:1)`.
- **Narration:**
  > "Real Certificates of Analysis rarely arrive in clean JSON. Here is Messy COA, Lot 1214, with Fahrenheit temperature, grams per liter acidity, and micrograms per liter antibiotic residue. Agent 1 extracts the readings into a strict Pydantic schema, then runs a deterministic unit converter before spec checks. Look at the cyan conversion badges: 1.52 grams per liter becomes 0.152 percent lactic acid, 47.3 Fahrenheit becomes 8.5 Celsius, and 5.2 micrograms per liter becomes 5.2 ppb — breaching the 4 ppb Codex limit and triggering mandatory quarantine."

---

### `1:39 – 2:22` · Live Run 3: Fault-Injection Reviewer Loop & Safety Floor
- **On screen:** Enable **`Weak/Uncited CAPA v1 -> Reviewer Loop`** in **Fault Injection & Guardrail Testing**, re-run **Critical Reject — Coliform & Temp**, observe **`Reviewer -> Drafter Loop (1x)`** and **`Safety Floor Enforced`**, open **CAPA & Reviewer Diff (2)** to inspect **CAPA Draft v1** (`BLOCKED`) + **Gatekeeper Review #1** (`SAFETY FLOOR`, 6 violations: `SF-001`, `CIT-001`, `ACT-001`, `ACT-003`, `CIT-003`, `CIT-004`), then scroll to **CAPA Draft v2** (`APPROVED`).
- **Narration:**
  > "Now let's test the guardrails live. In Fault Injection, I enable Weak or Uncited CAPA v1 and re-run Lot 1209, simulating a careless LLM that recommends a soft hold, invents an invalid SOP ID, and writes Check again later. The Deterministic Safety Floor blocks Draft v1 with six concrete violations: SF-001 catches the unsafe hold on a critical breach, CIT rules catch missing and invalid citations, and ACT rules reject vague wording. The orchestrator automatically loops back to the CAPA Drafter. Gemini revises Draft v2 citing SOP-MICRO-01, SOP-TEMP-03, and SOP-ACID-02, and Gatekeeper Review 2 approves it."

---

### `2:22 – 2:58` · Live Execution Trace, Architecture & Closing
- **On screen:** Open **Live Execution Trace (25)** and scroll through the timestamped SSE trace events (`[reviewer_rejected]`, `[retry_scheduled]`, `capa_drafter attempt 2`, `gatekeeper_reviewer attempt 2`, `[run_completed]`).
- **Narration:**
  > "In the Live Execution Trace, every node transition, tool call, latency, safety-floor block, and SHA-256 commit is logged and checkpointed. Under the hood, FastAPI and React coordinate automatic failover from gemini-flash-lite-latest to gemini-3.1-flash-lite, a safe hold fallback if all LLMs fail, and a one-variable DATABASE_URL switch from SQLite vector fallback to PostgreSQL with pgvector. All nine automated backend tests pass locally, and you can try the live build at qc-lab-copilot.onrender.com. Thanks for watching."
