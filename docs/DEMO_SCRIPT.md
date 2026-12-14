# QC Lab Copilot — Walkthrough Video Script (2:30–3:00)

- **Silent Screen Recording:** [`docs/demo/qc-lab-copilot-walkthrough.mp4`](demo/qc-lab-copilot-walkthrough.mp4) (2:00 live capture on `https://qc-lab-copilot.onrender.com`, 1280×960 H.264, ready for voice-over)
- **Live URL:** https://qc-lab-copilot.onrender.com
- **API Health:** https://qc-lab-copilot-api.onrender.com/api/health

> **Voice-over pacing tip:** The included MP4 covers the live UI walkthrough in 2:00 with clean pauses on every verdict, unit conversion table, Safety Floor rejection, and execution trace. Record your voice-over across the timestamps below (hold briefly on the README Mermaid diagram for the final 25–30 seconds to land cleanly at 2:45).

---

## Timestamped Script

### `0:00 – 0:25` · The Problem & Live Overview
- **On screen:** Clean landing page at `https://qc-lab-copilot.onrender.com` — top header badges (`sqlite+vector-fallback` and `gemini-flash-lite-latest -> gemini-3.1-flash-lite`), 5 dairy lab presets, COA file uploader, and the 5-node state-graph panel.
- **Narration:**
  > "Food and dairy quality labs release thousands of lots a week under strict HACCP and Codex safety limits. One missed coliform breach or unspotted multi-lot acidity drift can trigger a recall — yet you can't just hand batch release to a single LLM prompt, because LLMs hallucinate math and rubber-stamp unsafe drafts.
  >
  > This is **QC Lab Copilot**, running live on Render. It's a 5-agent async state-graph orchestrator that separates deterministic food-safety math from LLM reasoning, backs CAPA drafting with SOP vector memory, and puts a hard-blocking Gatekeeper reviewer in front of every batch disposition."

---

### `0:25 – 1:00` · Live Run 1: Critical Reject — Coliform & Temp (`LOT-2026-1209`)
- **On screen:** Click **Critical Reject — Coliform & Temp**. Watch all 5 nodes execute live over SSE (`1. Ingestion` -> `2. Spec & Drift` -> `3. CAPA Drafter` -> `4. Gatekeeper` -> `5. Audit Commit`). Inspect the red **`REJECT_QUARANTINE`** verdict banner (`LOT-2026-1209`), the 4 **Multi-Batch Drift Detected** cards (`#1101 -> #1209`), and scroll down to the deterministic analyte table.
- **Narration:**
  > "Let's run a realistic UHT Whole Milk critical failure — Lot 1209. Watch the state graph stream live over Server-Sent Events: Ingestion normalizes the readings in under a millisecond, then Spec & Drift evaluates all 7 analytes deterministically in Python — zero LLM arithmetic.
  >
  > It immediately flags five critical breaches — including coliform at 14 CFU/mL against a zero-tolerance UHT spec and cold-holding temp at 8.4°C — plus four consecutive-lot drift trends pulled from historical batch memory. Agent 3 retrieves matching HACCP SOPs from vector memory and drafts a cited CAPA, Agent 4 verifies it, and Agent 5 commits **`REJECT_QUARANTINE`** with a SHA-256 audit hash and downloadable JSON and PDF packets."

---

### `1:00 – 1:35` · Live Run 2: Messy COA — Mixed Units (`LOT-2026-1214`)
- **On screen:** Click **Messy COA — Mixed Units (°F, ug/L)**. Wait for completion, then scroll down the **Spec & Drift Compliance** table to highlight the three cyan conversion badges: `1.52 g/L -> 0.152 % lactic acid`, `47.3 °F -> 8.5 °C`, and `5.2 ug/L -> 5.2 ppb (1:1)`.
- **Narration:**
  > "Real lab certificates rarely arrive in clean JSON. Here's an unstructured COA with mixed units — Fahrenheit temperatures, grams per liter acidity, and micrograms per liter antibiotic residue.
  >
  > Agent 1 uses Gemini for structured extraction into a strict Pydantic schema, then hands the values to a deterministic unit converter before any spec check runs. Look at the cyan audit badges: 1.52 g/L becomes 0.152% lactic acid, 47.3°F becomes 8.5°C — 1.5 degrees above the critical max — and 5.2 ug/L becomes 5.2 ppb, breaching the 4 ppb Codex beta-lactam limit. Both trigger mandatory quarantine."

---

### `1:35 – 2:20` · Live Run 3: Fault-Injection Reviewer Loop & Safety Floor
- **On screen:** Scroll to **Fault Injection & Guardrail Testing**, enable **`Weak/Uncited CAPA v1 -> Reviewer Loop`**, and re-run **Critical Reject — Coliform & Temp**. Point out the top-right badges **`Reviewer -> Drafter Loop (1x)`** and **`Safety Floor Enforced`**. Open **CAPA & Reviewer Diff (2)** to show **CAPA Draft v1** (`BLOCKED`) + **Gatekeeper Review #1** (`SAFETY FLOOR`, 6 violations: `SF-001`, `CIT-001`, `ACT-001`, `ACT-003`, `CIT-003`, `CIT-004`), then scroll to **CAPA Draft v2** (`APPROVED`) and open **Live Execution Trace (25)**.
- **Narration:**
  > "Now let's try to break it. In the Fault Injection panel, I'll turn on **Weak/Uncited CAPA v1** — simulating a careless LLM that recommends a soft hold instead of quarantine, invents an invalid SOP ID, and writes a vague action: 'Check again later.'
  >
  > Watch what happens: the **Deterministic Safety Floor** physically blocks Draft v1 with six concrete violations — `SF-001` catches the unsafe disposition, `CIT-001`, `CIT-003`, and `CIT-004` catch the missing and hallucinated citations, and `ACT-001` and `ACT-003` reject the missing containment step and vague wording.
  >
  > The orchestrator automatically loops back to the CAPA Drafter with that structured critique. Gemini revises Draft v2 citing `SOP-MICRO-01`, `SOP-TEMP-03`, and `SOP-ACID-02` with concrete containment, corrective, and preventive steps — and Gatekeeper Review #2 approves it. Every step, latency, and safety-floor event is recorded in the Live Execution Trace."

---

### `2:20 – 2:50` · Architecture, Guardrails & Closing
- **On screen:** Hold on the **Live Execution Trace** (or switch briefly to the README Mermaid architecture diagram).
- **Narration:**
  > "Under the hood, QC Lab Copilot is a custom typed async state-graph in FastAPI and React — with per-node database checkpointing, automatic failover from `gemini-flash-lite-latest` to `gemini-3.1-flash-lite` on 429s or timeouts, a deterministic safe `HOLD`/`REJECT` fallback if all LLMs go dark, and a one-variable `DATABASE_URL` switch from SQLite vector fallback to PostgreSQL with `pgvector`.
  >
  > All 9 automated tests pass, and you can try every preset and fault-injection toggle live right now at `qc-lab-copilot.onrender.com`. Thanks for watching."
