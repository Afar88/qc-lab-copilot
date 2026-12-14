from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AnalyteStatus(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    CRITICAL = "CRITICAL"
    MISSING = "MISSING"


class Disposition(str, Enum):
    PASS = "PASS"
    HOLD_QA_REVIEW = "HOLD_QA_REVIEW"
    REJECT_QUARANTINE = "REJECT_QUARANTINE"


class NodeName(str, Enum):
    INGESTION = "ingestion"
    SPEC_COMPLIANCE = "spec_compliance"
    CAPA_DRAFTER = "capa_drafter"
    GATEKEEPER_REVIEWER = "gatekeeper_reviewer"
    AUDIT_ESCALATION = "audit_escalation"


class FaultInjectionConfig(BaseModel):
    simulate_primary_rate_limit: bool = False
    simulate_all_llm_outage: bool = False
    simulate_malformed_ingestion_once: bool = False
    simulate_weak_capa_once: bool = False
    simulate_hallucinated_pass: bool = False


class RawAnalyteReading(BaseModel):
    name: str
    value: float | str | None = None
    unit: str | None = None
    method: str | None = None


class NormalizedAnalyte(BaseModel):
    analyte_key: str
    display_name: str
    raw_value: float | str | None = None
    raw_unit: str | None = None
    value: float | None = None
    unit: str
    conversion_applied: str | None = None
    warning: str | None = None


class AnalyteSpec(BaseModel):
    analyte_key: str
    display_name: str
    unit: str
    warn_min: float | None = None
    warn_max: float | None = None
    critical_min: float | None = None
    critical_max: float | None = None
    standard_ref: str
    is_critical_safety: bool = True


class ProductSpec(BaseModel):
    product_code: str
    product_name: str
    category: str
    standard_basis: str
    analytes: list[AnalyteSpec]


class SpecCheckResult(BaseModel):
    analyte_key: str
    display_name: str
    value: float | None
    unit: str
    status: AnalyteStatus
    warn_band: str
    critical_band: str
    standard_ref: str
    margin_note: str
    is_critical_safety: bool = True


class DriftFinding(BaseModel):
    analyte_key: str
    display_name: str
    direction: Literal["upward", "downward"]
    consecutive_steps: int
    recent_values: list[float]
    recent_lots: list[str]
    critical_limit: float | None = None
    summary: str


class SOPCitation(BaseModel):
    doc_id: str
    title: str
    section: str
    snippet: str
    similarity: float


class CAPAAction(BaseModel):
    action_type: Literal["immediate_containment", "corrective", "preventive"]
    description: str
    owner_role: str
    target_hours: int
    cited_sop_id: str
    cited_analyte: str


class CAPADraft(BaseModel):
    version: int = 1
    deviation_summary: str
    severity: Literal["MINOR", "MAJOR", "CRITICAL"]
    recommended_disposition: Disposition
    root_cause_hypotheses: list[str]
    actions: list[CAPAAction]
    cited_sop_ids: list[str]
    cited_historical_lots: list[str] = Field(default_factory=list)
    model_used: str = "deterministic"


class ReviewerViolation(BaseModel):
    rule_id: str
    severity: Literal["BLOCKING", "ADVISORY"]
    message: str


class ReviewerDecision(BaseModel):
    attempt: int
    approved: bool
    safety_floor_triggered: bool = False
    enforced_disposition: Disposition | None = None
    violations: list[ReviewerViolation] = Field(default_factory=list)
    critique: str
    model_used: str = "deterministic"


class TraceEvent(BaseModel):
    timestamp: str = Field(default_factory=utc_now_iso)
    run_id: str
    node: str
    event_type: Literal[
        "run_started",
        "node_started",
        "tool_called",
        "model_fallback",
        "retry_scheduled",
        "reviewer_rejected",
        "safety_floor_blocked",
        "node_completed",
        "node_failed",
        "run_completed",
    ]
    message: str
    latency_ms: float | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class QASignOff(BaseModel):
    reviewer_name: str
    decision: Literal["APPROVE_DISPOSITION", "OVERRIDE_HOLD", "CONFIRM_QUARANTINE"]
    notes: str
    signed_at: str = Field(default_factory=utc_now_iso)


class BatchSubmission(BaseModel):
    lot_id: str = Field(..., min_length=2, max_length=64)
    product_code: str
    production_line: str = "Line-A1"
    sampled_at: str = Field(default_factory=utc_now_iso)
    raw_text: str | None = None
    readings: list[RawAnalyteReading] = Field(default_factory=list)
    source_filename: str | None = None
    fault_injection: FaultInjectionConfig = Field(default_factory=FaultInjectionConfig)


class RunState(BaseModel):
    run_id: str
    lot_id: str
    product_code: str
    product_name: str = ""
    production_line: str = "Line-A1"
    sampled_at: str = Field(default_factory=utc_now_iso)
    status: Literal["RUNNING", "COMPLETED", "FAILED"] = "RUNNING"
    current_node: str | None = None
    completed_nodes: list[str] = Field(default_factory=list)

    # Inputs
    raw_text: str | None = None
    raw_readings: list[RawAnalyteReading] = Field(default_factory=list)
    source_filename: str | None = None
    attachment_base64: str | None = None
    attachment_mime: str | None = None
    fault_injection: FaultInjectionConfig = Field(default_factory=FaultInjectionConfig)

    # Node 1 outputs
    normalized_analytes: list[NormalizedAnalyte] = Field(default_factory=list)
    ingestion_warnings: list[str] = Field(default_factory=list)
    ingestion_model: str | None = None

    # Node 2 outputs
    spec_results: list[SpecCheckResult] = Field(default_factory=list)
    drift_findings: list[DriftFinding] = Field(default_factory=list)
    has_critical_breach: bool = False
    has_warning_or_drift: bool = False

    # Node 3 outputs (supports multiple versions across reviewer retries)
    retrieved_sops: list[SOPCitation] = Field(default_factory=list)
    capa_drafts: list[CAPADraft] = Field(default_factory=list)

    # Node 4 outputs
    reviewer_decisions: list[ReviewerDecision] = Field(default_factory=list)
    reviewer_retries: int = 0
    escalated_to_human: bool = False

    # Node 5 outputs
    final_disposition: Disposition | None = None
    disposition_reason: str = ""
    audit_hash: str = ""
    qa_signoff: QASignOff | None = None

    # Observability
    trace_events: list[TraceEvent] = Field(default_factory=list)
    models_used: list[str] = Field(default_factory=list)
    fallbacks_triggered: int = 0
    started_at: str = Field(default_factory=utc_now_iso)
    completed_at: str | None = None
    total_latency_ms: float | None = None
    error: str | None = None
