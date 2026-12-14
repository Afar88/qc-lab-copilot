export type AnalyteStatus = 'PASS' | 'WARN' | 'CRITICAL' | 'MISSING'
export type Disposition = 'PASS' | 'HOLD_QA_REVIEW' | 'REJECT_QUARANTINE'

export interface FaultInjectionConfig {
  simulate_primary_rate_limit: boolean
  simulate_all_llm_outage: boolean
  simulate_malformed_ingestion_once: boolean
  simulate_weak_capa_once: boolean
  simulate_hallucinated_pass: boolean
}

export interface NormalizedAnalyte {
  analyte_key: string
  display_name: string
  raw_value: number | string | null
  raw_unit: string | null
  value: number | null
  unit: string
  conversion_applied: string | null
  warning: string | null
}

export interface SpecCheckResult {
  analyte_key: string
  display_name: string
  value: number | null
  unit: string
  status: AnalyteStatus
  warn_band: string
  critical_band: string
  standard_ref: string
  margin_note: string
  is_critical_safety: boolean
}

export interface DriftFinding {
  analyte_key: string
  display_name: string
  direction: 'upward' | 'downward'
  consecutive_steps: number
  recent_values: number[]
  recent_lots: string[]
  critical_limit: number | null
  summary: string
}

export interface SOPCitation {
  doc_id: string
  title: string
  section: string
  snippet: string
  similarity: number
}

export interface CAPAAction {
  action_type: 'immediate_containment' | 'corrective' | 'preventive'
  description: string
  owner_role: string
  target_hours: number
  cited_sop_id: string
  cited_analyte: string
}

export interface CAPADraft {
  version: number
  deviation_summary: string
  severity: 'MINOR' | 'MAJOR' | 'CRITICAL'
  recommended_disposition: Disposition
  root_cause_hypotheses: string[]
  actions: CAPAAction[]
  cited_sop_ids: string[]
  cited_historical_lots: string[]
  model_used: string
}

export interface ReviewerViolation {
  rule_id: string
  severity: 'BLOCKING' | 'ADVISORY'
  message: string
}

export interface ReviewerDecision {
  attempt: number
  approved: boolean
  safety_floor_triggered: boolean
  enforced_disposition: Disposition | null
  violations: ReviewerViolation[]
  critique: string
  model_used: string
}

export interface TraceEvent {
  timestamp: string
  run_id: string
  node: string
  event_type:
    | 'run_started'
    | 'node_started'
    | 'tool_called'
    | 'model_fallback'
    | 'retry_scheduled'
    | 'reviewer_rejected'
    | 'safety_floor_blocked'
    | 'node_completed'
    | 'node_failed'
    | 'run_completed'
  message: string
  latency_ms: number | null
  details: Record<string, unknown>
}

export interface QASignOff {
  reviewer_name: string
  decision: 'APPROVE_DISPOSITION' | 'OVERRIDE_HOLD' | 'CONFIRM_QUARANTINE'
  notes: string
  signed_at?: string
}

export interface RunState {
  run_id: string
  lot_id: string
  product_code: string
  product_name: string
  production_line: string
  sampled_at: string
  status: 'RUNNING' | 'COMPLETED' | 'FAILED'
  current_node: string | null
  completed_nodes: string[]
  source_filename: string | null
  fault_injection: FaultInjectionConfig
  normalized_analytes: NormalizedAnalyte[]
  ingestion_warnings: string[]
  ingestion_model: string | null
  spec_results: SpecCheckResult[]
  drift_findings: DriftFinding[]
  has_critical_breach: boolean
  has_warning_or_drift: boolean
  retrieved_sops: SOPCitation[]
  capa_drafts: CAPADraft[]
  reviewer_decisions: ReviewerDecision[]
  reviewer_retries: number
  escalated_to_human: boolean
  final_disposition: Disposition | null
  disposition_reason: string
  audit_hash: string
  qa_signoff: QASignOff | null
  trace_events: TraceEvent[]
  models_used: string[]
  fallbacks_triggered: number
  started_at: string
  completed_at: string | null
  total_latency_ms: number | null
  error: string | null
}

export interface PresetBatch {
  id: string
  label: string
  description: string
  expected_outcome: Disposition
  submission: {
    lot_id: string
    product_code: string
    production_line: string
    source_filename?: string
    raw_text?: string
    readings?: Array<{ name: string; value: number | string; unit?: string; method?: string }>
  }
}

export interface ProductSpec {
  product_code: string
  product_name: string
  category: string
  standard_basis: string
}

export interface HealthInfo {
  status: string
  app: string
  version: string
  storage_backend: string
  llm_configured: boolean
  primary_model: string
  fallback_model: string
}

export interface RunSummary {
  run_id: string
  lot_id: string
  product_code: string
  status: string
  final_disposition: Disposition | null
  created_at: string
}
