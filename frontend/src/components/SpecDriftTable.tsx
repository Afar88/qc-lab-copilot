import React from 'react'
import { AlertTriangle, TrendingDown, TrendingUp } from 'lucide-react'
import type { DriftFinding, NormalizedAnalyte, SpecCheckResult } from '../types'

interface Props {
  specResults: SpecCheckResult[]
  normalized: NormalizedAnalyte[]
  driftFindings: DriftFinding[]
  warnings: string[]
}

const statusBadge: Record<string, string> = {
  PASS: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  WARN: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
  CRITICAL: 'border-rose-500/50 bg-rose-500/15 text-rose-300 font-semibold',
  MISSING: 'border-slate-500/40 bg-slate-500/10 text-slate-300',
}

export const SpecDriftTable: React.FC<Props> = ({
  specResults,
  normalized,
  driftFindings,
  warnings,
}) => {
  const normByKey = new Map(normalized.map((n) => [n.analyte_key, n]))

  return (
    <div className="space-y-4">
      {driftFindings.length > 0 && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-300">
            <AlertTriangle className="h-4 w-4" />
            Multi-Batch Drift Detected ({driftFindings.length})
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {driftFindings.map((d) => (
              <div
                key={d.analyte_key}
                className="rounded-lg border border-amber-500/20 bg-slate-950/60 p-3 text-xs"
              >
                <div className="flex items-center justify-between font-semibold text-amber-200">
                  <span>{d.display_name}</span>
                  <span className="inline-flex items-center gap-1 font-mono text-[11px]">
                    {d.direction === 'upward' ? (
                      <TrendingUp className="h-3.5 w-3.5 text-amber-400" />
                    ) : (
                      <TrendingDown className="h-3.5 w-3.5 text-amber-400" />
                    )}
                    {d.consecutive_steps} consecutive lots
                  </span>
                </div>
                <p className="mt-1 text-slate-300">{d.summary}</p>
                <div className="mt-2 flex flex-wrap items-center gap-1 font-mono text-[11px] text-slate-400">
                  {d.recent_values.map((v, i) => (
                    <span
                      key={`${d.recent_lots[i]}-${i}`}
                      className={`rounded px-1.5 py-0.5 ${
                        i === d.recent_values.length - 1
                          ? 'bg-amber-500/20 text-amber-200 font-semibold'
                          : 'bg-slate-800/80 text-slate-300'
                      }`}
                    >
                      {d.recent_lots[i]?.replace('LOT-2026-', '#')}: {v}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 bg-slate-950/80 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Analyte</th>
              <th className="px-4 py-3">Measured</th>
              <th className="px-4 py-3">Warn Band</th>
              <th className="px-4 py-3">Critical Band</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Deterministic Margin Note</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {specResults.map((r) => {
              const norm = normByKey.get(r.analyte_key)
              return (
                <tr key={r.analyte_key} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-100">{r.display_name}</div>
                    <div className="text-[10px] text-slate-500">{r.standard_ref}</div>
                  </td>
                  <td className="px-4 py-3 font-mono">
                    <div className="text-slate-100">
                      {r.value !== null ? `${r.value} ${r.unit}` : 'MISSING'}
                    </div>
                    {norm?.conversion_applied && (
                      <div className="mt-0.5 inline-block rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] text-cyan-300">
                        {norm.conversion_applied}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-400">{r.warn_band}</td>
                  <td className="px-4 py-3 font-mono text-slate-400">{r.critical_band}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] ${
                        statusBadge[r.status] || statusBadge.MISSING
                      }`}
                    >
                      {r.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-300">{r.margin_note}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {warnings.length > 0 && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs text-slate-400">
          <div className="font-semibold text-slate-300">Ingestion Notes:</div>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
