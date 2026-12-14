import React from 'react'
import {
  ArrowRight,
  CheckCircle2,
  FileSearch,
  FlaskConical,
  Loader2,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  ClipboardCheck,
} from 'lucide-react'
import type { RunState, TraceEvent } from '../types'

interface Props {
  run: RunState | null
  liveEvents: TraceEvent[]
}

const NODES = [
  {
    key: 'ingestion',
    label: '1. Ingestion',
    sub: 'Parse + Unit Conv.',
    icon: FileSearch,
  },
  {
    key: 'spec_compliance',
    label: '2. Spec & Drift',
    sub: 'Deterministic Math',
    icon: FlaskConical,
  },
  {
    key: 'capa_drafter',
    label: '3. CAPA Drafter',
    sub: 'SOP Vector Memory',
    icon: ClipboardCheck,
  },
  {
    key: 'gatekeeper_reviewer',
    label: '4. Gatekeeper',
    sub: 'Safety Floor Blocker',
    icon: ShieldCheck,
  },
  {
    key: 'audit_escalation',
    label: '5. Audit Commit',
    sub: 'SHA-256 & History',
    icon: ShieldAlert,
  },
]

export const AgentGraph: React.FC<Props> = ({ run, liveEvents }) => {
  const events = run?.trace_events?.length ? run.trace_events : liveEvents

  const nodeStatus = (key: string): 'idle' | 'active' | 'done' | 'skipped' | 'blocked' => {
    const started = events.some((e) => e.node === key && e.event_type === 'node_started')
    const completed = events.some((e) => e.node === key && e.event_type === 'node_completed')
    const rejected = events.some(
      (e) => e.node === key && (e.event_type === 'reviewer_rejected' || e.event_type === 'safety_floor_blocked'),
    )

    if (run?.current_node === key && run.status === 'RUNNING') return 'active'
    if (completed) return rejected && key === 'gatekeeper_reviewer' && !run?.reviewer_decisions.at(-1)?.approved ? 'blocked' : 'done'
    if (started) return 'active'
    if (run?.status === 'COMPLETED' && !started) return 'skipped'
    return 'idle'
  }

  const nodeLatency = (key: string): number | null => {
    const comp = [...events].reverse().find((e) => e.node === key && e.event_type === 'node_completed')
    return comp?.latency_ms ?? null
  }

  const retries = run?.reviewer_retries ?? events.filter((e) => e.node === 'gatekeeper_reviewer' && e.event_type === 'retry_scheduled').length
  const safetyBlocked = events.some((e) => e.event_type === 'safety_floor_blocked')

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Multi-Agent State-Graph Orchestrator
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {retries > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 font-medium text-amber-300">
              <RotateCcw className="h-3 w-3" />
              Reviewer -&gt; Drafter Loop ({retries}x)
            </span>
          )}
          {safetyBlocked && (
            <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/40 bg-rose-500/10 px-2.5 py-0.5 font-medium text-rose-300">
              <ShieldAlert className="h-3 w-3" />
              Safety Floor Enforced
            </span>
          )}
          {run?.fallbacks_triggered ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-0.5 font-medium text-cyan-300">
              Model Fallback ({run.fallbacks_triggered}x)
            </span>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-2 md:grid-cols-5">
        {NODES.map((n, idx) => {
          const st = nodeStatus(n.key)
          const ms = nodeLatency(n.key)
          const Icon = n.icon

          const styleMap = {
            idle: 'border-slate-800 bg-slate-950/60 text-slate-500',
            active: 'border-cyan-400 bg-cyan-950/40 text-cyan-200 ring-1 ring-cyan-400/40',
            done: 'border-emerald-500/40 bg-emerald-950/20 text-emerald-200',
            blocked: 'border-rose-500/50 bg-rose-950/30 text-rose-200',
            skipped: 'border-slate-800/70 bg-slate-950/30 text-slate-600 border-dashed',
          }[st]

          return (
            <div key={n.key} className="relative flex items-center">
              <div className={`w-full rounded-lg border p-3 transition-all ${styleMap}`}>
                <div className="flex items-center justify-between">
                  <Icon className="h-4 w-4 shrink-0" />
                  {st === 'active' && <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-300" />}
                  {st === 'done' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />}
                  {st === 'skipped' && <span className="text-[10px] uppercase">Skipped</span>}
                </div>
                <div className="mt-2 text-xs font-semibold leading-tight">{n.label}</div>
                <div className="mt-0.5 text-[11px] opacity-75">{n.sub}</div>
                <div className="mt-1.5 text-[10px] font-mono opacity-70">
                  {ms !== null ? `${ms.toFixed(0)} ms` : st === 'active' ? 'running...' : '—'}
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
