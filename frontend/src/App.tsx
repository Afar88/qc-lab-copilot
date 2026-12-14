import React, { useEffect, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  FileJson,
  FileText,
  FlaskConical,
  Play,
  ShieldAlert,
  Sparkles,
  Upload,
  UserCheck,
  XOctagon,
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

const PRESET_BADGE: Record<string, { text: string; cls: string }> = {
  clean_pass: {
    text: 'PASS',
    cls: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  },
  drift_warning: {
    text: 'HOLD',
    cls: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  },
  critical_coliform: {
    text: 'REJECT',
    cls: 'border-rose-500/50 bg-rose-500/15 text-rose-300',
  },
  messy_coa_units: {
    text: 'UNITS + REJECT',
    cls: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200',
  },
  yogurt_yeast_warn: {
    text: 'HOLD',
    cls: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  },
}

const VERDICT_CONFIG: Record<
  string,
  {
    headline: string
    sublabel: string
    container: string
    pill: string
    icon: React.ComponentType<{ className?: string }>
  }
> = {
  PASS: {
    headline: 'PASS — RELEASE LOT',
    sublabel: 'All analytes within Codex/PMO limits with no drift',
    container: 'border-emerald-500/60 bg-emerald-950/50 text-emerald-100',
    pill: 'bg-emerald-500 text-slate-950',
    icon: CheckCircle2,
  },
  HOLD_QA_REVIEW: {
    headline: 'HOLD — QA REVIEW',
    sublabel: 'Warning band or multi-batch drift requires QA review before release',
    container: 'border-amber-500/60 bg-amber-950/45 text-amber-100',
    pill: 'bg-amber-400 text-slate-950',
    icon: AlertTriangle,
  },
  REJECT_QUARANTINE: {
    headline: 'REJECT — QUARANTINE',
    sublabel: 'Critical food-safety breach — lot blocked from release',
    container: 'border-rose-500/70 bg-rose-950/55 text-rose-100',
    pill: 'bg-rose-500 text-white',
    icon: XOctagon,
  },
}

export default function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null)
  const [specs, setSpecs] = useState<ProductSpec[]>([])
  const [presets, setPresets] = useState<PresetBatch[]>([])
  const [history, setHistory] = useState<RunSummary[]>([])

  const [activeRun, setActiveRun] = useState<RunState | null>(null)
  const [activePresetId, setActivePresetId] = useState<string | null>(null)
  const [liveEvents, setLiveEvents] = useState<TraceEvent[]>([])
  const [isRunning, setIsRunning] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [tab, setTab] = useState<'specs' | 'capa' | 'trace' | 'signoff'>('specs')

  // Collapsible secondary drawers for clean mobile + laptop focus
  const [showUpload, setShowUpload] = useState(false)
  const [showHistory, setShowHistory] = useState(false)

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
  const workspaceRef = useRef<HTMLElement | null>(null)

  const activeFaultCount = Object.values(faults).filter(Boolean).length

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

  const scrollToWorkspace = () => {
    if (window.innerWidth < 1024) {
      workspaceRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  const attachStream = (runId: string) => {
    if (unsubRef.current) unsubRef.current()
    setLiveEvents([])
    setIsRunning(true)
    setErrorMsg(null)
    scrollToWorkspace()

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
      setActivePresetId(preset.id)
      setActiveRun(null)
      setTab('specs')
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
      setActivePresetId(null)
      setActiveRun(null)
      setTab('specs')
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
      scrollToWorkspace()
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

  const primaryPreset =
    presets.find((p) => p.id === 'critical_coliform') || presets[0] || null

  const verdictMeta = activeRun?.final_disposition
    ? VERDICT_CONFIG[activeRun.final_disposition]
    : null
  const VerdictIcon = verdictMeta?.icon || ShieldAlert

  const criticalCount =
    activeRun?.spec_results.filter((r) => r.status === 'CRITICAL').length ?? 0
  const warnCount =
    activeRun?.spec_results.filter((r) => r.status === 'WARN').length ?? 0

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Compact Header */}
      <header className="sticky top-0 z-20 border-b border-slate-800/90 bg-slate-900/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2.5 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-cyan-500/15 text-cyan-400 ring-1 ring-cyan-500/30">
              <FlaskConical className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-white sm:text-base">
                QC Lab Copilot
              </h1>
              <p className="text-[11px] text-slate-400">
                Multi-Agent Food &amp; Dairy QA Orchestrator
              </p>
            </div>
          </div>

          {health && (
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-300">
                <Database className="h-3 w-3 text-cyan-400" />
                {health.storage_backend}
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                  health.llm_configured
                    ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                    : 'border-amber-500/35 bg-amber-500/10 text-amber-300'
                }`}
              >
                <Activity className="h-3 w-3" />
                <span className="hidden sm:inline">
                  {health.llm_configured
                    ? `${health.primary_model} -> ${health.fallback_model}`
                    : 'Deterministic Safe Mode'}
                </span>
                <span className="sm:hidden">
                  {health.llm_configured ? 'Gemini Live' : 'Safe Mode'}
                </span>
              </span>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl grid-cols-1 gap-5 px-4 py-5 lg:grid-cols-12">
        {/* Main Workspace FIRST on mobile so analyst immediately sees Start CTA, Pipeline & Verdict */}
        <section
          ref={workspaceRef}
          className="order-1 space-y-4 lg:order-2 lg:col-span-8"
        >
          {errorMsg && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-950/50 px-4 py-3 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}

          {/* Clear First-Time Analyst Landing Card (shown before first run) */}
          {!activeRun && !isRunning && (
            <div className="rounded-2xl border border-cyan-500/30 bg-gradient-to-br from-slate-900 via-slate-900 to-cyan-950/30 p-5 sm:p-6">
              <div className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-cyan-300">
                <Sparkles className="h-3 w-3" />
                Start Here — 1-Click Batch Inspection
              </div>
              <h2 className="mt-2.5 text-lg font-bold tracking-tight text-white sm:text-xl">
                Verify a dairy batch against HACCP specs in seconds
              </h2>
              <p className="mt-1 max-w-2xl text-xs leading-relaxed text-slate-300 sm:text-sm">
                Five agents parse mixed lab units, run deterministic Codex/PMO spec math and
                multi-lot drift checks, draft cited CAPAs from SOP memory, and enforce a
                hard-blocking Safety Floor before release.
              </p>

              <div className="mt-4 flex flex-wrap items-center gap-2.5">
                {primaryPreset && (
                  <button
                    disabled={isRunning}
                    onClick={() => handleRunPreset(primaryPreset)}
                    className="inline-flex items-center gap-2 rounded-xl bg-cyan-500 px-4 py-2.5 text-sm font-bold text-slate-950 shadow-lg shadow-cyan-500/20 transition hover:bg-cyan-400 disabled:opacity-50"
                  >
                    <Play className="h-4 w-4 fill-current" />
                    Run Sample Critical Reject (LOT-2026-1209)
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setShowUpload((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/80 px-3.5 py-2.5 text-xs font-semibold text-slate-200 transition hover:border-slate-500 hover:bg-slate-800"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Upload Lab COA
                </button>
              </div>
            </div>
          )}

          {/* Big, Unmistakable Color-Coded Verdict Banner */}
          {activeRun?.final_disposition && verdictMeta && (
            <div className={`rounded-2xl border-2 p-4 sm:p-5 shadow-lg ${verdictMeta.container}`}>
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1 text-base font-extrabold tracking-tight sm:text-xl ${verdictMeta.pill}`}
                    >
                      <VerdictIcon className="h-5 w-5 shrink-0" />
                      {verdictMeta.headline}
                    </span>
                    <span className="rounded-lg bg-black/30 px-2.5 py-1 font-mono text-xs font-semibold">
                      {activeRun.lot_id} • {activeRun.product_name}
                    </span>
                    {activeRun.escalated_to_human && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/35 px-2.5 py-0.5 text-xs font-semibold text-white">
                        <ShieldAlert className="h-3.5 w-3.5" />
                        Human QA Escalation
                      </span>
                    )}
                  </div>

                  <p className="mt-2.5 text-sm font-medium leading-snug">
                    {activeRun.disposition_reason}
                  </p>

                  <div className="mt-3 flex flex-wrap items-center gap-2 font-mono text-[11px] opacity-90">
                    <span className="rounded bg-black/25 px-2 py-0.5">
                      {criticalCount} Critical · {warnCount} Warn · {activeRun.drift_findings.length} Drift
                    </span>
                    {activeRun.total_latency_ms !== null && (
                      <span className="rounded bg-black/25 px-2 py-0.5">
                        {activeRun.total_latency_ms.toFixed(0)} ms
                      </span>
                    )}
                    <span className="rounded bg-black/25 px-2 py-0.5">
                      SHA-256: {activeRun.audit_hash.slice(0, 12)}...
                    </span>
                    {activeRun.models_used.length > 0 && (
                      <span className="rounded bg-black/25 px-2 py-0.5">
                        {activeRun.models_used.join(' -> ')}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <a
                    href={apiUrl(`/api/runs/${activeRun.run_id}/export/json`)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-white/25 bg-black/30 px-3 py-2 text-xs font-semibold transition hover:bg-black/45"
                  >
                    <FileJson className="h-3.5 w-3.5" />
                    JSON
                  </a>
                  <a
                    href={apiUrl(`/api/runs/${activeRun.run_id}/export/pdf`)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-white/25 bg-black/30 px-3 py-2 text-xs font-semibold transition hover:bg-black/45"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    PDF Packet
                  </a>
                </div>
              </div>
            </div>
          )}

          {/* Live 5-Agent Pipeline */}
          <AgentGraph run={activeRun} liveEvents={liveEvents} />

          {/* Inspector Tabs (shown once a run starts or finishes) */}
          {(activeRun || isRunning) && (
            <>
              <div className="flex flex-wrap gap-1.5 border-b border-slate-800 pb-2 text-xs">
                {(
                  [
                    ['specs', 'Spec & Drift'],
                    ['capa', `CAPA & Reviewer (${activeRun?.capa_drafts.length ?? 0})`],
                    ['trace', `Live Trace (${liveEvents.length})`],
                    ['signoff', 'QA Sign-Off'],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    onClick={() => setTab(key)}
                    className={`rounded-lg px-3 py-2 font-semibold transition ${
                      tab === key
                        ? 'bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-500/40'
                        : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {tab === 'specs' &&
                (activeRun ? (
                  <SpecDriftTable
                    specResults={activeRun.spec_results}
                    normalized={activeRun.normalized_analytes}
                    driftFindings={activeRun.drift_findings}
                    warnings={activeRun.ingestion_warnings}
                  />
                ) : (
                  <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-xs text-slate-300">
                    Running deterministic specification &amp; multi-batch drift analysis...
                  </div>
                ))}

              {tab === 'capa' && (
                <CapaReviewerDiff
                  drafts={activeRun?.capa_drafts ?? []}
                  decisions={activeRun?.reviewer_decisions ?? []}
                  sops={activeRun?.retrieved_sops ?? []}
                />
              )}

              {tab === 'trace' && <TraceViewer events={liveEvents} />}

              {tab === 'signoff' && (
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                  {!activeRun ? (
                    <p className="text-xs text-slate-400">
                      Run a batch first to record Human QA Sign-Off.
                    </p>
                  ) : (
                    <div className="space-y-4">
                      <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                        <UserCheck className="h-4 w-4 text-cyan-400" />
                        Human QA Sign-Off for {activeRun.lot_id}
                      </div>

                      {activeRun.qa_signoff && (
                        <div className="rounded-xl border border-emerald-500/35 bg-emerald-950/25 p-3.5 text-xs text-emerald-100">
                          <div className="flex items-center gap-1.5 font-semibold">
                            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                            Signed off by {activeRun.qa_signoff.reviewer_name} —{' '}
                            {activeRun.qa_signoff.decision}
                          </div>
                          <p className="mt-1 text-emerald-200/85">
                            {activeRun.qa_signoff.notes}
                          </p>
                        </div>
                      )}

                      <form onSubmit={handleSignOff} className="space-y-3 text-xs">
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <div>
                            <label className="text-[11px] font-medium text-slate-300">
                              QA Reviewer Name
                            </label>
                            <input
                              value={qaName}
                              onChange={(e) => setQaName(e.target.value)}
                              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                              required
                            />
                          </div>
                          <div>
                            <label className="text-[11px] font-medium text-slate-300">
                              Final QA Action
                            </label>
                            <select
                              value={qaDecision}
                              onChange={(e) =>
                                setQaDecision(e.target.value as QASignOff['decision'])
                              }
                              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                            >
                              <option value="APPROVE_DISPOSITION">Approve Agent Disposition</option>
                              <option value="KEEP_ON_HOLD">Keep on QA Hold</option>
                              <option value="CONFIRM_QUARANTINE">Confirm Lot Quarantine</option>
                            </select>
                          </div>
                        </div>
                        <div>
                          <label className="text-[11px] font-medium text-slate-300">
                            QA Notes / Deviation Ticket Ref
                          </label>
                          <textarea
                            rows={3}
                            value={qaNotes}
                            onChange={(e) => setQaNotes(e.target.value)}
                            placeholder="e.g. Verified SCADA silo temp log and initiated pallet hold tag #QH-402."
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                          />
                        </div>
                        <button
                          type="submit"
                          disabled={signingOff}
                          className="rounded-xl bg-cyan-500 px-4 py-2 text-xs font-bold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                        >
                          {signingOff ? 'Recording Sign-Off...' : 'Record QA Sign-Off'}
                        </button>
                      </form>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </section>

        {/* Left Control Rail (below Workspace on mobile, left sidebar on desktop) */}
        <aside className="order-2 space-y-4 lg:order-1 lg:col-span-4">
          {/* 1-Click Dairy Lab Presets */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                1-Click Dairy Lab Presets
              </h2>
              <span className="text-[11px] text-slate-400">Tap to run</span>
            </div>
            <div className="space-y-2">
              {presets.map((p) => {
                const badge = PRESET_BADGE[p.id]
                const selected = activePresetId === p.id
                return (
                  <button
                    key={p.id}
                    disabled={isRunning}
                    onClick={() => handleRunPreset(p)}
                    className={`group w-full rounded-xl border p-3 text-left transition disabled:opacity-50 ${
                      selected
                        ? 'border-cyan-400/70 bg-cyan-950/35'
                        : 'border-slate-800 bg-slate-950/75 hover:border-cyan-500/50 hover:bg-slate-900'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-100 group-hover:text-cyan-200">
                        {p.label}
                      </span>
                      <div className="flex shrink-0 items-center gap-1.5">
                        {badge && (
                          <span
                            className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${badge.cls}`}
                          >
                            {badge.text}
                          </span>
                        )}
                        <Play className="h-3.5 w-3.5 text-slate-400 group-hover:text-cyan-300" />
                      </div>
                    </div>
                    <p className="mt-1 text-[11px] leading-snug text-slate-400">
                      {p.description}
                    </p>
                  </button>
                )
              })}
            </div>
          </section>

          {/* Fault Injection & Guardrail Testing */}
          <section className="rounded-2xl border border-amber-500/30 bg-slate-900/70 p-4">
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-amber-300">
                <Zap className="h-3.5 w-3.5" />
                Fault Injection &amp; Guardrails
              </div>
              {activeFaultCount > 0 && (
                <span className="rounded-full bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-200">
                  {activeFaultCount} active
                </span>
              )}
            </div>
            <p className="mb-2.5 text-[11px] text-slate-400">
              Toggle a failure mode, then run any preset above to verify recovery live.
            </p>
            <div className="space-y-1 text-xs">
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
                  className={`flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 transition ${
                    faults[key]
                      ? 'bg-amber-500/15 text-amber-100'
                      : 'text-slate-300 hover:bg-slate-800/60'
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={faults[key]}
                    onChange={() => toggleFault(key)}
                    className="h-4 w-4 rounded border-slate-600 bg-slate-950 text-amber-500"
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </section>

          {/* Collapsible Upload Lab Sheet / COA */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/70">
            <button
              type="button"
              onClick={() => setShowUpload((v) => !v)}
              className="flex w-full items-center justify-between px-4 py-3 text-left"
            >
              <span className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
                <Upload className="h-3.5 w-3.5 text-cyan-400" />
                Upload Custom Lab Sheet / COA
              </span>
              {showUpload ? (
                <ChevronUp className="h-4 w-4 text-slate-400" />
              ) : (
                <ChevronDown className="h-4 w-4 text-slate-400" />
              )}
            </button>
            {showUpload && (
              <form
                onSubmit={handleUploadSubmit}
                className="space-y-2.5 border-t border-slate-800 p-4 text-xs"
              >
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-[11px] text-slate-400">Lot ID</label>
                    <input
                      value={lotId}
                      onChange={(e) => setLotId(e.target.value)}
                      className="mt-0.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                      required
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-slate-400">Line</label>
                    <input
                      value={productionLine}
                      onChange={(e) => setProductionLine(e.target.value)}
                      className="mt-0.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                      required
                    />
                  </div>
                </div>
                <div>
                  <label className="text-[11px] text-slate-400">Dairy Product Spec</label>
                  <select
                    value={productCode}
                    onChange={(e) => setProductCode(e.target.value)}
                    className="mt-0.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                  >
                    {specs.map((s) => (
                      <option key={s.product_code} value={s.product_code}>
                        {s.product_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-[11px] text-slate-400">
                    File (CSV, JSON, TXT, PDF, PNG/JPG)
                  </label>
                  <input
                    type="file"
                    accept=".csv,.json,.txt,.pdf,.png,.jpg,.jpeg"
                    onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                    className="mt-1 block w-full text-[11px] text-slate-300 file:mr-2 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-cyan-300 hover:file:bg-slate-700"
                  />
                </div>
                <button
                  type="submit"
                  disabled={isRunning || !uploadFile}
                  className="w-full rounded-xl bg-cyan-500 px-3 py-2 text-xs font-bold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {isRunning ? 'Executing Agent Graph...' : 'Run QC Analysis on File'}
                </button>
              </form>
            )}
          </section>

          {/* Collapsible Recent Runs */}
          {history.length > 0 && (
            <section className="rounded-2xl border border-slate-800 bg-slate-900/70">
              <button
                type="button"
                onClick={() => setShowHistory((v) => !v)}
                className="flex w-full items-center justify-between px-4 py-3 text-left"
              >
                <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
                  Recent Runs ({history.length})
                </span>
                {showHistory ? (
                  <ChevronUp className="h-4 w-4 text-slate-400" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-slate-400" />
                )}
              </button>
              {showHistory && (
                <div className="max-h-48 space-y-1.5 overflow-y-auto border-t border-slate-800 p-3 text-xs">
                  {history.map((h) => (
                    <button
                      key={h.run_id}
                      onClick={() => handleSelectHistory(h.run_id)}
                      className={`flex w-full items-center justify-between rounded-lg border px-2.5 py-2 text-left transition ${
                        activeRun?.run_id === h.run_id
                          ? 'border-cyan-500/50 bg-cyan-950/30'
                          : 'border-slate-800 bg-slate-950/60 hover:bg-slate-900'
                      }`}
                    >
                      <div>
                        <div className="font-mono font-semibold text-slate-200">{h.lot_id}</div>
                        <div className="text-[10px] text-slate-400">{h.product_code}</div>
                      </div>
                      <span className="font-mono text-[10px] font-semibold text-slate-300">
                        {h.final_disposition || h.status}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </section>
          )}
        </aside>
      </main>
    </div>
  )
}
