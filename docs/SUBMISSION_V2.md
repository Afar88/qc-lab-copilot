# QC Lab Copilot — Devpost Submission v2 (killer-stat-first rewrite)

## Tagline
The dairy QA reviewer that can't be talked into passing a bad batch — safety enforced in deterministic code, proven by live fault injection.

---

## The one number that explains everything

**47.3 °F.**

That's a real value on the demo Certificate of Analysis. Read as-is, it looks like a pass — cold holding limits are single digits. But it's Fahrenheit. Converted: **8.5 °C — 1.5 °C over the legal 7.0 °C cold-holding limit.** A batch of milk that passes every eyeball test fails the law, and a language model reading that PDF has no idea it's looking at a trap. QC Lab Copilot converts units deterministically, in code, before any judgment happens — and quarantines the batch.

Then we go further: **we sabotage our own agent, live, in front of you.** The Fault Injection panel force-feeds the system a weak, uncited, unsafe CAPA draft — the kind a single-prompt LLM wrapper would happily ship. The Gatekeeper blocks it with **6 cited violations** (`SF-001`, `CIT-001`, `ACT-001`, `ACT-003`, `CIT-003`, `CIT-004`), loops it back to the drafter, and only the corrected draft — citing real SOPs — passes. You can flip every sabotage toggle yourself on the live app.

## Inspiration

A food recall costs a company **$10M+ on average in direct costs** — and most start as a lab sheet somebody misread: a unit mismatch, a slow upward drift across four lots that nobody connected, a coliform spike filed under "probably fine."

QA technicians in dairy plants review Certificates of Analysis against HACCP, Codex Alimentarius, FDA PMO, and 21 CFR 133 — under time pressure, across hundreds of lots. Meanwhile, the obvious shortcut — hand batch release to one LLM prompt — is genuinely dangerous: language models make arithmetic errors, hallucinate plausible-looking SOP citations, and can be nudged into approving out-of-spec batches.

The right answer isn't "no AI" and it isn't "AI with a careful prompt." It's AI where every safety-critical invariant lives in deterministic code the model cannot override. That's QC Lab Copilot.

## What it does

QC Lab Copilot takes a dairy lab sheet or COA (preset, CSV, JSON, TXT, PDF, or scanned image) and produces an audited batch disposition — `PASS`, `HOLD_QA_REVIEW`, or `REJECT_QUARANTINE` — through a 5-node async state graph:

1. **Ingestion & Normalizer** — strict schema validation plus deterministic unit conversion (`°F→°C`, `g/L→% lactic acid`, `°SH/°D→%`, `ug/L→ppb`, `CFU/100mL→CFU/mL`, `ND/<1→0.0`). Zero LLM math.
2. **Spec & Trend Compliance** — evaluates every analyte against real dairy specs (UHT milk, Greek yogurt, aged cheddar — Codex, FDA PMO, EU 2073/2005, 21 CFR 133) and queries lot history for **multi-lot drift**: consecutive monotonic trends heading toward a breach *before* any single lot fails.
3. **Deviation & CAPA Drafter** — retrieves relevant HACCP SOPs and historical CAPAs by vector similarity and drafts structured corrective actions. Clean batches skip this node entirely (full run in **~50 ms**).
4. **Gatekeeper / Reviewer** — the load-bearing wall. A **deterministic safety floor** (`SF-001`/`SF-002`) makes unsafe dispositions *physically impossible*: any `CRITICAL` breach forces `REJECT_QUARANTINE`; any `WARN`/`MISSING`/drift blocks `PASS` — no LLM output can override it. Citation verification (`CIT-001`–`004`) rejects hallucinated SOP IDs; action verification (`ACT-001`–`003`) rejects vague "monitor the situation" non-actions. Blocked drafts loop back to the Drafter (max 2) before escalating to human QA.
5. **Audit & Escalation** — SHA-256 audit digest, immutable lot history, human QA sign-off, downloadable JSON/PDF audit packets.

## Proof, not promises

Everything below is verifiable on the live deployment right now:

| Claim | Evidence |
|---|---|
| Unsafe dispositions are impossible, not unlikely | Flip `Hallucinated PASS → Safety Floor Block` on the live app: the injected `PASS` on a 5-critical-breach lot is overridden to `REJECT_QUARANTINE` by `SF-001` |
| The reviewer loop actually fixes bad drafts | `Weak/Uncited CAPA v1` toggle: Review #1 blocks with 6 violations → drafter loop (1×) → v2 cites `SOP-MICRO-01`, `SOP-TEMP-03`, `SOP-ACID-02` → approved |
| Units are traps and we defuse them | `Messy COA` preset: `47.3 °F→8.5 °C` CRITICAL, `1.52 g/L→0.152 %` conversion badges visible in the compliance table |
| It degrades safely, never silently | Total-LLM-outage test enforces `HOLD_QA_REVIEW`/`REJECT_QUARANTINE` — never a silent PASS; primary-model 429 fails over live to the fallback model (observed in production) |
| Drift is caught before the breach | `Drift Warning` preset: 4 consecutive lots trending up in titratable acidity — all individually in-spec — held on trend |
| Tested, not just demoed | 10/10 backend tests pass (`pytest -v`): unit conversion, clean pass, drift, critical reject, reviewer loop, hallucinated-PASS floor, total outage safe-hold, 429 fallback, upload/sign-off/export endpoints, scanned-PDF OCR |

## How it's built

- **Custom typed async state-graph orchestrator** (FastAPI/Python): explicit routing, per-node checkpointing, live SSE trace streaming — every transition, tool call, retry and block inspectable in real time.
- **Deterministic QC tools** (Pydantic v2): `unit_converter.py`, `spec_engine.py`, `drift_detector.py` — all safety math outside the LLM.
- **Dual-backend vector memory**: pgvector cosine when `DATABASE_URL` is set; seamless SQLite fallback with exact 768-dim cosine on the free tier. Startup seeding (8 HACCP SOPs, 7 historical lots) makes every cold start demo-ready.
- **Resilient LLM router** (Gemini): primary `gemini-flash-lite-latest` + automatic failover on 429/5xx/timeout, 18 s timeout with exponential backoff, deterministic safe-mode CAPA as final fallback.
- **Frontend** (React/TS/Vite/Tailwind): 1-click presets, COA upload, live 5-node graph visualizer, unit-conversion badges, side-by-side CAPA v1/v2 reviewer diff, timestamped execution trace, human sign-off, JSON/PDF export.
- Runs entirely on **$0 infrastructure** (Render free tier).

## Challenges

- **LLM rubber-stamping:** prompt-only verification misses subtle disposition downgrades and hallucinated citations. Solution: mandatory deterministic rule layer *before* any semantic review — the model advises, the code decides.
- **Free-tier reality:** model aliases 404ing, cold starts wiping state. Solution: live-verified model failover chain + idempotent startup seeding.

## What I learned

Deterministic tools + LLM reasoning beats prompt engineering, every time. And the fastest way to make reliability *tangible* is to ship the sabotage panel with the product — let the judge break it themselves.

## What's next

- Persistent PostgreSQL+pgvector (Neon) via existing `DATABASE_URL` — zero code change needed
- LIMS/ERP webhook connectors (SAP QM, LabWare) for automated warehouse quarantine
- Expanded spec catalog: infant formula, pasteurized cream, butter, cold-chain receiving

## Links
- **Live App:** https://qc-lab-copilot.onrender.com
- **GitHub:** https://github.com/Afar88/qc-lab-copilot
- **Walkthrough video (2:58):** in repo `docs/demo/qc-lab-copilot-walkthrough.mp4`
