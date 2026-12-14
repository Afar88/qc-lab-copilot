from __future__ import annotations

import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import RunState


def build_audit_pdf(state: RunState) -> bytes:
    """Generate an immutable, audit-ready PDF disposition & CAPA report."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=16, spaceAfter=6, textColor=colors.HexColor("#0f172a"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=4, textColor=colors.HexColor("#1e293b"))
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#334155"))

    elements = [
        Paragraph("QC Lab Copilot — Food & Dairy Quality Audit Packet", h1),
        Paragraph(
            f"<b>Run ID:</b> {state.run_id} &nbsp;|&nbsp; <b>Lot ID:</b> {state.lot_id} &nbsp;|&nbsp; "
            f"<b>Product:</b> {state.product_name or state.product_code} &nbsp;|&nbsp; <b>Line:</b> {state.production_line}",
            body,
        ),
        Paragraph(
            f"<b>Final Disposition:</b> {state.final_disposition.value if state.final_disposition else 'PENDING'} &nbsp;|&nbsp; "
            f"<b>Audit SHA-256:</b> {state.audit_hash[:16]}... &nbsp;|&nbsp; <b>Completed:</b> {state.completed_at or 'In Progress'}",
            body,
        ),
        Spacer(1, 8),
        Paragraph(f"<b>Disposition Rationale:</b> {state.disposition_reason}", body),
    ]

    # Spec Check Table
    elements.append(Paragraph("1. Deterministic Specification Compliance", h2))
    table_data = [["Analyte", "Measured", "Warn Band", "Critical Band", "Status"]]
    for r in state.spec_results:
        val_str = f"{r.value} {r.unit}" if r.value is not None else "MISSING"
        table_data.append([r.display_name, val_str, r.warn_band, r.critical_band, r.status.value])

    t = Table(table_data, colWidths=[1.8 * inch, 1.15 * inch, 1.45 * inch, 1.45 * inch, 0.85 * inch])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(t)

    # Drift Findings
    if state.drift_findings:
        elements.append(Paragraph("2. Multi-Batch Drift Findings", h2))
        for d in state.drift_findings:
            elements.append(Paragraph(f"- {d.summary} (Lots: {', '.join(d.recent_lots)})", body))

    # Final CAPA Draft
    if state.capa_drafts:
        latest = state.capa_drafts[-1]
        elements.append(Paragraph(f"3. Deviation & CAPA Plan (Version {latest.version})", h2))
        elements.append(Paragraph(f"<b>Severity:</b> {latest.severity} | <b>Summary:</b> {latest.deviation_summary}", body))
        elements.append(Paragraph("<b>Root-Cause Hypotheses:</b>", body))
        for rc in latest.root_cause_hypotheses:
            elements.append(Paragraph(f"  • {rc}", body))
        elements.append(Paragraph("<b>Action Items:</b>", body))
        for act in latest.actions:
            elements.append(
                Paragraph(
                    f"  • [{act.action_type.upper()}] {act.description} "
                    f"(Owner: {act.owner_role}, Target: {act.target_hours}h, Ref: {act.cited_sop_id} / {act.cited_analyte})",
                    body,
                )
            )

    # Reviewer Decisions
    if state.reviewer_decisions:
        elements.append(Paragraph("4. Gatekeeper / Reviewer Audit Trail", h2))
        for dec in state.reviewer_decisions:
            status = "APPROVED" if dec.approved else "BLOCKED / REJECTED"
            sf = " [SAFETY FLOOR TRIGGERED]" if dec.safety_floor_triggered else ""
            elements.append(Paragraph(f"<b>Attempt {dec.attempt} — {status}{sf}:</b> {dec.critique}", body))
            for v in dec.violations:
                elements.append(Paragraph(f"    - [{v.rule_id}] ({v.severity}) {v.message}", body))

    # Human QA Sign-Off
    if state.qa_signoff:
        elements.append(Paragraph("5. Human QA Sign-Off", h2))
        elements.append(
            Paragraph(
                f"<b>Reviewer:</b> {state.qa_signoff.reviewer_name} | <b>Decision:</b> {state.qa_signoff.decision} | "
                f"<b>Signed:</b> {state.qa_signoff.signed_at}<br/><b>Notes:</b> {state.qa_signoff.notes}",
                body,
            )
        )

    doc.build(elements)
    return buf.getvalue()
