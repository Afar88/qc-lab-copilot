import React from 'react'
import { BookOpen, CheckCircle2, ShieldAlert, XCircle } from 'lucide-react'
import type { CAPADraft, ReviewerDecision, SOPCitation } from '../types'

interface Props {
  drafts: CAPADraft[]
  decisions: ReviewerDecision[]
  sops: SOPCitation[]
}

export const CapaReviewerDiff: React.FC<Props> = ({ drafts, decisions, sops }) => {
  if (!drafts.length) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-center text-sm text-slate-400">
        No deviation or CAPA required — batch passed all deterministic specification and drift checks.
      </div>
    )
  }

  return (
    <div className="space-y-5">
      {/* Retrieved SOP Vector Memory */}
      {sops.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="mb-2.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
            <BookOpen className="h-4 w-4" />
            Retrieved HACCP SOP & Historical CAPA Memory ({sops.length})
          </div>
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
            {sops.map((s) => (
              <div key={s.doc_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-cyan-300">
                    {s.doc_id}
                  </span>
                  <span className="font-mono text-[10px] text-slate-500">
                    sim {(s.similarity * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="mt-1.5 font-semibold text-slate-200">{s.title}</div>
                <div className="mt-0.5 text-[11px] text-slate-500">{s.section}</div>
                <p className="mt-1.5 line-clamp-3 text-slate-400">{s.snippet}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Version-by-version CAPA + Gatekeeper Reviewer Audit */}
      <div className="space-y-4">
        {drafts.map((draft, idx) => {
          const decision = decisions[idx]
          const isRevision = idx > 0
          return (
            <div
              key={draft.version}
              className={`rounded-xl border p-4 ${
                decision?.approved
                  ? 'border-emerald-500/40 bg-slate-900/70'
                  : 'border-rose-500/40 bg-rose-950/15'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <div className="flex items-center gap-2">
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 font-mono text-xs font-semibold text-slate-200">
                    CAPA Draft v{draft.version}
                  </span>
                  {isRevision && (
                    <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300">
                      Revised after Gatekeeper critique
                    </span>
                  )}
                  <span className="font-mono text-[11px] text-slate-400">
                    model: {draft.model_used}
                  </span>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-slate-300">
                    Rec: {draft.recommended_disposition}
                  </span>
                  {decision && (
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-semibold ${
                        decision.approved
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : 'bg-rose-500/20 text-rose-300'
                      }`}
                    >
                      {decision.approved ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <XCircle className="h-3.5 w-3.5" />
                      )}
                      {decision.approved ? 'APPROVED' : 'BLOCKED'}
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-3">
                <div className="space-y-3 lg:col-span-2">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Deviation Summary ({draft.severity})
                    </div>
                    <p className="mt-1 text-xs text-slate-200">{draft.deviation_summary}</p>
                  </div>

                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Root-Cause Hypotheses
                    </div>
                    <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-300">
                      {draft.root_cause_hypotheses.map((rc, i) => (
                        <li key={i}>{rc}</li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      CAPA Action Items
                    </div>
                    <div className="mt-1.5 space-y-2">
                      {draft.actions.map((act, i) => (
                        <div
                          key={i}
                          className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] uppercase text-cyan-300">
                              {act.action_type.replace('_', ' ')}
                            </span>
                            <div className="flex items-center gap-2 font-mono text-[10px] text-slate-400">
                              <span>{act.owner_role}</span>
                              <span>• {act.target_hours}h</span>
                              <span className="text-cyan-300">{act.cited_sop_id}</span>
                              <span className="text-amber-300">{act.cited_analyte}</span>
                            </div>
                          </div>
                          <p className="mt-1.5 text-slate-200">{act.description}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Gatekeeper Reviewer Column */}
                {decision && (
                  <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold uppercase tracking-wider text-slate-300">
                        Gatekeeper Review #{decision.attempt}
                      </span>
                      {decision.safety_floor_triggered && (
                        <span className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">
                          <ShieldAlert className="h-3 w-3" />
                          SAFETY FLOOR
                        </span>
                      )}
                    </div>
                    <p className="mt-2 text-slate-300">{decision.critique}</p>
                    {decision.violations.length > 0 && (
                      <div className="mt-2.5 space-y-1.5">
                        {decision.violations.map((v, vi) => (
                          <div
                            key={vi}
                            className="rounded border border-rose-500/30 bg-rose-950/40 p-2 text-[11px] text-rose-200"
                          >
                            <span className="font-mono font-bold text-rose-300">[{v.rule_id}]</span>{' '}
                            {v.message}
                          </div>
                        ))}
                      </div>
                    )}
                    <div className="mt-3 border-t border-slate-800 pt-2 font-mono text-[10px] text-slate-500">
                      Verifier: {decision.model_used}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
