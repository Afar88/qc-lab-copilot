import React from 'react'
import {
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  FileSearch,
  FlaskConical,
  Loader2,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import type { RunState, TraceEvent } from '../types'

interface Props {
  run: RunState | null
  liveEvents: TraceEvent[]
}

const NODES = [
  {
    key: 'ingestion',
    step: 'Step 1',
    label: 'Ingestion',
    sub: 'Parse & unit convert',
    icon: FileSearch,
  },
  {
    key: 'spec_compliance',
    step: 'Step 2',
    label: 'Spec & Drift',
    sub: 'Deterministic math',
    icon: FlaskConical,
  },
  {
    key: 'capa_drafter',
    step: 'Step 3',
    label: 'CAPA Drafter',
    sub: 'SOP vector memory',
    icon: ClipboardCheck,
  },
  {
    key: 'gatekeeper_reviewer',
    step: 'Step 4',
    label: 'Gatekeeper',
    sub: 'Safety floor check',
    icon: ShieldCheck,
  },
  {
    key: 'audit_escalation',
    step: 'Step 5',
    label: 'Audit Commit',
    sub: 'SHA-256 & history',
    icon: ShieldAlert,
  },
]

export const AgentGraph: React.FC<Props> = ({ run, liveEvents }) => {
  const events = run?.trace_events?.length ? run.trace_events : liveEvents

  const nodeStatus = (key: string): 'idle' | 'active' | 'done' | 'skipped' | 'blocked' => {
    const started = events.some((e) => e.node === key && e.event_type === 'node_started')
    const completed = events.some((e) => e.node === key && e.event_type === 'node_completed')
    const rejected = events.some(
      (e) =>
        e.node === key &&
        (e.event_type === 'reviewer_rejected' || e.event_type === 'safety_floor_blocked'),
    )

    if (run?.current_node === key && run.status === 'RUNNING') return 'active'
    if (completed)
      return rejected && key === 'gatekeeper_reviewer' && !run?.reviewer_decisions.at(-1)?.approved
        ? 'blocked'
        : 'done'
    if (started) return 'active'
    if (run?.status === 'COMPLETED' && !started) return 'skipped'
    return 'idle'
  }

  const nodeLatency = (key: string): number | null => {
    const comp = [...events]
      .reverse()
      .find((e) => e.node === key && e.event_type === 'node_completed')
    return comp?.latency_ms ?? null
  }

  const retries =
    run?.reviewer_retries ??
    events.filter((e) => e.node === 'gatekeeper_reviewer' && e.event_type === 'retry_scheduled')
      .length
  const safetyBlocked = events.some((e) => e.event_type === 'safety_floor_blocked')

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-4 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
            5-Agent QC Pipeline
          </h2>
          <p className="text-[11px] text-slate-400">
            Live state-graph progress with deterministic safety checks
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {retries > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 font-semibold text-amber-200">
              <RotateCcw className="h-3 w-3" />
              Reviewer -&gt; Drafter Loop ({retries}x)
            </span>
          )}
          {safetyBlocked && (
            <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/50 bg-rose-500/15 px-2.5 py-0.5 font-semibold text-rose-200">
              <ShieldAlert className="h-3 w-3" />
              Safety Floor Enforced
            </span>
          )}
          {run?.fallbacks_triggered ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-0.5 font-semibold text-cyan-200">
              Model Fallback ({run.fallbacks_triggered}x)
            </span>
          ) : null}
        </div>
      </div>

      {/* Responsive: 1-col compact stepper rows on phones, 5-col horizontal pipeline on md+ */}
      <div className="grid grid-cols-1 gap-2 md:grid-cols-5">
        {NODES.map((n, idx) => {
          const st = nodeStatus(n.key)
          const ms = nodeLatency(n.key)
          const Icon = n.icon

          const styleMap = {
            idle: 'border-slate-800 bg-slate-950/60 text-slate-400',
            active: 'border-cyan-400 bg-cyan-950/50 text-cyan-100 ring-1 ring-cyan-400/50',
            done: 'border-emerald-500/40 bg-emerald-950/25 text-emerald-100',
            blocked: 'border-rose-500/50 bg-rose-950/35 text-rose-100',
            skipped: 'border-slate-800/70 bg-slate-950/30 text-slate-500 border-dashed',
          }[st]

          const statusText = {
            idle: 'Waiting',
            active: 'Running...',
            done: ms !== null ? `${ms.toFixed(0)} ms` : 'Done',
            blocked: 'Blocked',
            skipped: 'Skipped',
          }[st]

          return (
            <div key={n.key} className="relative flex items-center">
              <div
                className={`flex w-full items-center justify-between gap-3 rounded-xl border px-3 py-2.5 transition-all md:block md:p-3 ${styleMap}`}
              >
                <div className="flex items-center gap-2.5 md:justify-between">
                  <div className="flex items-center gap-2">
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="text-[10px] font-semibold uppercase tracking-wider opacity-75">
                      {n.step}
                    </span>
                  </div>
                  <div className="hidden md:block">
                    {st === 'active' && <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-300" />}
                    {st === 'done' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />}
                    {st === 'blocked' && <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />}
                  </div>
                </div>

                <div className="min-w-0 flex-1 md:mt-2">
                  <div className="truncate text-xs font-bold leading-tight">{n.label}</div>
                  <div className="truncate text-[11px] opacity-75">{n.sub}</div>
                </div>

                <div className="flex shrink-0 items-center gap-1.5 font-mono text-[11px] opacity-85 md:mt-2 md:justify-between">
                  <span>{statusText}</span>
                  <span className="md:hidden">
                    {st === 'active' && <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-300" />}
                    {st === 'done' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />}
                    {st === 'blocked' && <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />}
                  </span>
                </div>
              </div>
              {idx < NODES.length - 1 && (
                <ArrowRight className="mx-0.5 hidden h-3.5 w-3.5 shrink-0 text-slate-600 md:block" />
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
