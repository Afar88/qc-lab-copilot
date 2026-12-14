import React from 'react'
import type { TraceEvent } from '../types'

interface Props {
  events: TraceEvent[]
}

const eventStyle: Record<string, string> = {
  run_started: 'text-cyan-300',
  node_started: 'text-slate-300',
  tool_called: 'text-indigo-300',
  model_fallback: 'text-amber-300',
  retry_scheduled: 'text-amber-300',
  reviewer_rejected: 'text-rose-300',
  safety_floor_blocked: 'text-rose-400 font-semibold',
  node_completed: 'text-emerald-300',
  node_failed: 'text-rose-400 font-semibold',
  run_completed: 'text-emerald-400 font-semibold',
}

export const TraceViewer: React.FC<Props> = ({ events }) => {
  if (!events.length) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-center text-xs text-slate-500">
        No trace events yet. Run a preset batch or upload a lab sheet to stream live agent events.
      </div>
    )
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/90 p-3 font-mono text-xs">
      <div className="max-h-[460px] space-y-1.5 overflow-y-auto pr-1">
        {events.map((e, i) => (
          <div
            key={`${e.timestamp}-${i}`}
            className="flex flex-wrap items-baseline gap-2 rounded border border-slate-900 bg-slate-900/50 px-2.5 py-1.5"
          >
            <span className="text-[10px] text-slate-500">
              {new Date(e.timestamp).toLocaleTimeString()}
            </span>
            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
              {e.node}
            </span>
            <span className={`text-[11px] ${eventStyle[e.event_type] || 'text-slate-300'}`}>
              [{e.event_type}]
            </span>
            <span className="flex-1 text-slate-200">{e.message}</span>
            {e.latency_ms !== null && (
              <span className="text-[10px] text-slate-500">{e.latency_ms.toFixed(1)}ms</span>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
