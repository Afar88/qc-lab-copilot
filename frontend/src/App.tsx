import React, { useEffect, useRef, useState } from 'react'
import {
  Activity,
  CheckCircle2,
  Database,
  Download,
  FileJson,
  FileText,
  FlaskConical,
  Play,
  ShieldAlert,
  Upload,
  UserCheck,
  Zap,
} from 'lucide-react'
import {
  apiUrl,
  getHealth,
  getPresets,
  getRun,
  getSpecs,
  listRuns,
  startPresetRun,
  startUploadRun,
  submitSignOff,
  subscribeRunStream,
} from './api'
import { AgentGraph } from './components/AgentGraph'
import { CapaReviewerDiff } from './components/CapaReviewerDiff'
import { SpecDriftTable } from './components/SpecDriftTable'
import { TraceViewer } from './components/TraceViewer'
import type {
  FaultInjectionConfig,
  HealthInfo,
  PresetBatch,
  ProductSpec,
  QASignOff,
  RunState,
  RunSummary,
  TraceEvent,
} from './types'

const DEFAULT_FAULTS: FaultInjectionConfig = {
  simulate_primary_rate_limit: false,
  simulate_all_llm_outage: false,
  simulate_malformed_ingestion_once: false,
  simulate_weak_capa_once: false,
  simulate_hallucinated_pass: false,
}

const dispositionStyle: Record<string, string> = {
  PASS: 'border-emerald-500/50 bg-emerald-950/40 text-emerald-200',
  HOLD_QA_REVIEW: 'border-amber-500/50 bg-amber-950/40 text-amber-200',
  REJECT_QUARANTINE: 'border-rose-500/60 bg-rose-950/40 text-rose-200',
}

export default function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null)
  const [specs, setSpecs] = useState<ProductSpec[]>([])
  const [presets, setPresets] = useState<PresetBatch[]>([])
  const [history, setHistory] = useState<RunSummary[]>([])

  const [activeRun, setActiveRun] = useState<RunState | null>(null)
  const [liveEvents, setLiveEvents] = useState<TraceEvent[]>([])
  const [isRunning, setIsRunning] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [tab, setTab] = useState<'specs' | 'capa' | 'trace' | 'signoff'>('specs')

  // Upload form state
  const [uploadFile, setUploadFile] = useState<File | null>(null)
  const [lotId, setLotId] = useState('LOT-2026-1299')
  const [productCode, setProductCode] = useState('uht_whole_milk')
  const [productionLine, setProductionLine] = useState('Line-A1')

  // Fault injection toggles
  const [faults, setFaults] = useState<FaultInjectionConfig>(DEFAULT_FAULTS)

  // QA signoff form
  const [qaName, setQaName] = useState('Dr. Amara Okafor')
  const [qaDecision, setQaDecision] = useState<QASignOff['decision']>('APPROVE_DISPOSITION')
  const [qaNotes, setQaNotes] = useState('')
  const [signingOff, setSigningOff] = useState(false)

  const unsubRef = useRef<(() => void) | null>(null)

  const refreshHistory = async () => {
    try {
      const runs = await listRuns()
      setHistory(runs)
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    Promise.all([getHealth(), getSpecs(), getPresets(), listRuns()])
      .then(([h, s, p, r]) => {
        setHealth(h)
        setSpecs(s)
        setPresets(p)
        setHistory(r)
      })
      .catch((e) => setErrorMsg(`Backend unreachable: ${e.message}`))
    return () => {
      if (unsubRef.current) unsubRef.current()
    }
  }, [])

  const attachStream = (runId: string) => {
    if (unsubRef.current) unsubRef.current()
    setLiveEvents([])
    setIsRunning(true)
    setErrorMsg(null)

    unsubRef.current = subscribeRunStream(
      runId,
      (evt) => {
        setLiveEvents((prev) => [...prev, evt])
      },
      (finalState) => {
        setActiveRun(finalState)
        setLiveEvents(finalState.trace_events)
        setIsRunning(false)
        refreshHistory()
      },
      async () => {
        try {
          const fallbackState = await getRun(runId)
          setActiveRun(fallbackState)
          setLiveEvents(fallbackState.trace_events)
        } catch {
          setErrorMsg('Lost SSE connection to backend.')
        } finally {
          setIsRunning(false)
          refreshHistory()
        }
      },
    )
  }

  const handleRunPreset = async (preset: PresetBatch) => {
    try {
      setActiveRun(null)
      const { run_id } = await startPresetRun(preset.submission, faults)
      attachStream(run_id)
    } catch (e: unknown) {
      setErrorMsg(e instanceof Error ? e.message : 'Failed to start preset run')
    }
  }

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!uploadFile) {
      setErrorMsg('Choose a CSV, JSON, TXT, PDF, or image COA file first.')
      return
    }
    try {
      setActiveRun(null)
      const { run_id } = await startUploadRun(
        uploadFile,
        lotId,
        productCode,
        productionLine,
        faults,
      )
      attachStream(run_id)
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Upload failed')
    }
  }

  const handleSelectHistory = async (runId: string) => {
    try {
      if (unsubRef.current) unsubRef.current()
      const state = await getRun(runId)
      setActiveRun(state)
      setLiveEvents(state.trace_events)
      setIsRunning(state.status === 'RUNNING')
      setErrorMsg(null)
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load run')
    }
  }

  const handleSignOff = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!activeRun) return
    setSigningOff(true)
    try {
      const updated = await submitSignOff(activeRun.run_id, {
        reviewer_name: qaName,
        decision: qaDecision,
        notes: qaNotes || 'Reviewed deterministic spec results and CAPA actions.',
      })
      setActiveRun(updated)
      setQaNotes('')
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Sign-off failed')
    } finally {
      setSigningOff(false)
    }
  }

  const toggleFault = (key: keyof FaultInjectionConfig) => {
    setFaults((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-cyan-500/15 text-cyan-400 ring-1 ring-cyan-500/30">
              <FlaskConical className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-white">QC Lab Copilot</h1>
              <p className="text-[11px] text-slate-400">
                Multi-Agent Food &amp; Dairy Quality Assurance Orchestrator
              </p>
            </div>
          </div>

          {health && (
            <div className="flex flex-wrap items-center gap-2 text-[11px]">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-300">
                <Database className="h-3 w-3 text-cyan-400" />
                {health.storage_backend}
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                  health.llm_configured
                    ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                    : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                }`}
              >
                <Activity className="h-3 w-3" />
                {health.llm_configured
                  ? `${health.primary_model} -> ${health.fallback_model}`
                  : 'Deterministic Safe Mode (no API key)'}
              </span>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl grid-cols-1 gap-5 px-4 py-5 lg:grid-cols-12">
        {/* Left Sidebar */}
        <aside className="space-y-4 lg:col-span-4">
          {/* Preset Batches */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              1-Click Dairy Lab Presets
            </div>
            <div className="space-y-2">
              {presets.map((p) => (
                <button
                  key={p.id}
                  disabled={isRunning}
                  onClick={() => handleRunPreset(p)}
                  className="group w-full rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-left transition hover:border-cyan-500/50 hover:bg-slate-900 disabled:opacity-50"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-100 group-hover:text-cyan-300">
                      {p.label}
                    </span>
                    <Play className="h-3.5 w-3.5 shrink-0 text-slate-500 group-hover:text-cyan-400" />
                  </div>
                  <p className="mt-1 text-[11px] leading-snug text-slate-400">{p.description}</p>
                </button>
              ))}
            </div>
          </section>

          {/* Upload Lab Sheet */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <Upload className="h-3.5 w-3.5" />
              Upload Lab Sheet / COA
            </div>
            <form onSubmit={handleUploadSubmit} className="space-y-2.5 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-[10px] text-slate-400">Lot ID</label>
                  <input
                    value={lotId}
                    onChange={(e) => setLotId(e.target.value)}
                    className="mt-0.5 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
                    required
                  />
                </div>
                <div>
                  <label className="text-[10px] text-slate-400">Line</label>
                  <input
                    value={productionLine}
                    onChange={(e) => setProductionLine(e.target.value)}
                    className="mt-0.5 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
                    required
                  />
                </div>
              </div>
              <div>
                <label className="text-[10px] text-slate-400">Dairy Product Spec</label>
                <select
                  value={productCode}
                  onChange={(e) => setProductCode(e.target.value)}
                  className="mt-0.5 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
                >
                  {specs.map((s) => (
                    <option key={s.product_code} value={s.product_code}>
                      {s.product_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-[10px] text-slate-400">
                  File (CSV, JSON, TXT, PDF, PNG/JPG)
                </label>
                <input
                  type="file"
                  accept=".csv,.json,.txt,.pdf,.png,.jpg,.jpeg"
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                  className="mt-0.5 block w-full text-[11px] text-slate-300 file:mr-2 file:rounded file:border-0 file:bg-slate-800 file:px-2.5 file:py-1 file:text-xs file:text-cyan-300 hover:file:bg-slate-700"
                />
              </div>
              <button
                type="submit"
                disabled={isRunning || !uploadFile}
                className="w-full rounded-lg bg-cyan-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {isRunning ? 'Executing Agent Graph...' : 'Run QC Analysis on File'}
              </button>
            </form>
          </section>

          {/* Fault Injection Panel */}
          <section className="rounded-xl border border-amber-500/25 bg-slate-900/60 p-4">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-amber-300">
              <Zap className="h-3.5 w-3.5" />
              Fault Injection &amp; Guardrail Testing
            </div>
            <div className="space-y-1.5 text-xs">
              {(
                [
                  ['simulate_weak_capa_once', 'Weak/Uncited CAPA v1 -> Reviewer Loop'],
                  ['simulate_hallucinated_pass', 'Hallucinated PASS -> Safety Floor Block'],
                  ['simulate_primary_rate_limit', 'Primary 429 Rate Limit -> Model Fallback'],
                  ['simulate_malformed_ingestion_once', 'Malformed JSON -> Schema Repair'],
                  ['simulate_all_llm_outage', 'Total LLM Outage -> Safe HOLD Escalation'],
                ] as Array<[keyof FaultInjectionConfig, string]>
              ).map(([key, label]) => (
                <label
                  key={key}
                  className="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 hover:bg-slate-800/50"
                >
                  <input
                    type="checkbox"
                    checked={faults[key]}
                    onChange={() => toggleFault(key)}
                    className="rounded border-slate-600 bg-slate-950 text-amber-500"
                  />
                  <span className="text-slate-300">{label}</span>
                </label>
              ))}
            </div>
          </section>

          {/* Recent Runs */}
          {history.length > 0 && (
            <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Recent Runs ({history.length})
              </div>
              <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1 text-xs">
                {history.map((h) => (
                  <button
                    key={h.run_id}
                    onClick={() => handleSelectHistory(h.run_id)}
                    className={`flex w-full items-center justify-between rounded-lg border px-2.5 py-1.5 text-left transition ${
                      activeRun?.run_id === h.run_id
                        ? 'border-cyan-500/50 bg-cyan-950/30'
                        : 'border-slate-800 bg-slate-950/60 hover:bg-slate-900'
                    }`}
                  >
                    <div>
                      <div className="font-mono font-medium text-slate-200">{h.lot_id}</div>
                      <div className="text-[10px] text-slate-500">{h.product_code}</div>
                    </div>
                    <span className="font-mono text-[10px] text-slate-300">
                      {h.final_disposition || h.status}
                    </span>
                  </button>
                ))}
              </div>
            </section>
          )}
        </aside>

        {/* Main Workspace */}
        <section className="space-y-4 lg:col-span-8">
          {errorMsg && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 px-4 py-2.5 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}

          {/* Live 5-Agent DAG */}
          <AgentGraph run={activeRun} liveEvents={liveEvents} />

          {/* Disposition Banner */}
          {activeRun?.final_disposition && (
            <div
              className={`rounded-xl border p-4 ${
                dispositionStyle[activeRun.final_disposition] || 'border-slate-700 bg-slate-900'
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-lg font-bold tracking-tight">
                      {activeRun.final_disposition}
                    </span>
                    <span className="rounded bg-black/25 px-2 py-0.5 font-mono text-xs">
                      {activeRun.lot_id} • {activeRun.product_name}
                    </span>
                    {activeRun.escalated_to_human && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/30 px-2.5 py-0.5 text-[11px] font-semibold">
                        <ShieldAlert className="h-3 w-3" />
                        Human QA Escalation Required
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-xs opacity-90">{activeRun.disposition_reason}</p>
                  <div className="mt-2 flex flex-wrap gap-3 font-mono text-[10px] opacity-75">
                    <span>Audit SHA-256: {activeRun.audit_hash.slice(0, 16)}...</span>
                    {activeRun.total_latency_ms !== null && (
                      <span>Total: {activeRun.total_latency_ms.toFixed(0)} ms</span>
                    )}
                    {activeRun.models_used.length > 0 && (
                      <span>Models: {activeRun.models_used.join(', ')}</span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <a
                    href={apiUrl(`/api/runs/${activeRun.run_id}/export/json`)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-white/20 bg-black/25 px-3 py-1.5 text-xs font-medium hover:bg-black/40"
                  >
                    <FileJson className="h-3.5 w-3.5" />
                    JSON
                  </a>
                  <a
                    href={apiUrl(`/api/runs/${activeRun.run_id}/export/pdf`)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-white/20 bg-black/25 px-3 py-1.5 text-xs font-medium hover:bg-black/40"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    PDF Packet
                  </a>
                </div>
              </div>
            </div>
          )}

          {/* Workspace Tabs */}
          <div className="flex flex-wrap gap-1.5 border-b border-slate-800 pb-2 text-xs">
            {(
              [
                ['specs', 'Spec & Drift Compliance'],
                ['capa', `CAPA & Reviewer Diff (${activeRun?.capa_drafts.length ?? 0})`],
                ['trace', `Live Execution Trace (${liveEvents.length})`],
                ['signoff', 'Human QA Sign-Off'],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`rounded-lg px-3 py-1.5 font-medium transition ${
                  tab === key
                    ? 'bg-cyan-500/15 text-cyan-300 ring-1 ring-cyan-500/30'
                    : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Tab Panels */}
          {tab === 'specs' && (
            activeRun ? (
              <SpecDriftTable
                specResults={activeRun.spec_results}
                normalized={activeRun.normalized_analytes}
                driftFindings={activeRun.drift_findings}
                warnings={activeRun.ingestion_warnings}
              />
            ) : (
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-400">
                Select a 1-click dairy lab preset or upload a COA file to run the 5-agent QC workflow.
              </div>
            )
          )}

          {tab === 'capa' && (
            <CapaReviewerDiff
              drafts={activeRun?.capa_drafts ?? []}
              decisions={activeRun?.reviewer_decisions ?? []}
              sops={activeRun?.retrieved_sops ?? []}
            />
          )}

          {tab === 'trace' && <TraceViewer events={liveEvents} />}

          {tab === 'signoff' && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
              {!activeRun ? (
                <div className="text-slate-400">Run a batch first to record Human QA sign-off.</div>
              ) : (
                <div className="space-y-4">
                  {activeRun.qa_signoff && (
                    <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-3 text-emerald-200">
                      <div className="flex items-center gap-1.5 font-semibold">
                        <CheckCircle2 className="h-4 w-4" />
                        Signed off by {activeRun.qa_signoff.reviewer_name} ({activeRun.qa_signoff.decision})
                      </div>
                      <p className="mt-1 text-emerald-100/80">{activeRun.qa_signoff.notes}</p>
                      <div className="mt-1 font-mono text-[10px] opacity-70">
                        {activeRun.qa_signoff.signed_at}
                      </div>
                    </div>
                  )}

                  <form onSubmit={handleSignOff} className="space-y-3">
                    <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                      <UserCheck className="h-4 w-4 text-cyan-400" />
                      Record QA Lead Disposition Sign-Off
                    </div>
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      <div>
                        <label className="text-[11px] text-slate-400">QA Reviewer Name</label>
                        <input
                          value={qaName}
                          onChange={(e) => setQaName(e.target.value)}
                          required
                          className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="text-[11px] text-slate-400">Sign-Off Decision</label>
                        <select
                          value={qaDecision}
                          onChange={(e) => setQaDecision(e.target.value as QASignOff['decision'])}
                          className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                        >
                          <option value="APPROVE_DISPOSITION">Approve Disposition</option>
                          <option value="CONFIRM_QUARANTINE">Confirm Quarantine</option>
                          <option value="OVERRIDE_HOLD">Override Hold (with justification)</option>
                        </select>
                      </div>
                    </div>
                    <div>
                      <label className="text-[11px] text-slate-400">Audit Notes</label>
                      <textarea
                        value={qaNotes}
                        onChange={(e) => setQaNotes(e.target.value)}
                        rows={3}
                        placeholder="Document physical inspection, CIP verification, or disposition rationale..."
                        className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={signingOff}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
                    >
                      <Download className="h-3.5 w-3.5" />
                      {signingOff ? 'Saving Sign-Off...' : 'Commit QA Sign-Off to Audit Record'}
                    </button>
                  </form>
                </div>
              )}
            </div>
          )}
        </section>
      </main>
    </div>
  )
}
