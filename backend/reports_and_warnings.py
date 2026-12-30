import json
from datetime import date
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from ai_engine import generate_admin_ai_insights, generate_parent_weekly_summary
from auth import get_current_user, get_current_user_or_n8n
from database import engine
from events import emit_event

router = APIRouter(tags=["Progress, Reports & Early Warnings"])


# =====================================
# WORKFLOW 12: LEARNING PROGRESS MONITORING
# =====================================

class ProgressLogRequest(BaseModel):
    student_id: int = Field(gt=0)
    activity_type: Literal[
        "lesson.started", "lesson.completed", "quiz.completed",
        "assignment.submitted", "chat.session.completed",
        "catchup.lesson_completed", "attendance.recorded"
    ]
    entity_type: Optional[str] = None
    entity_id: Optional[int] = None
    metadata: Optional[dict[str, Any]] = None


class SnapshotComputeRequest(BaseModel):
    student_id: int = Field(gt=0)
    period_type: Literal["Weekly", "Monthly"] = "Weekly"
    period_start: date
    period_end: date


@router.post("/progress/log", status_code=201)
def log_learning_activity(body: ProgressLogRequest, current_user: dict = Depends(get_current_user_or_n8n)):
    """Workflow 12: Records student learning activity and emits progress event."""
    if current_user["account_type"] == "Student" and current_user["user_id"] != body.student_id:
        raise HTTPException(status_code=403, detail="Students can only log their own activity")

    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO learningactivitylog (student_id, activity_type, entity_type, entity_id, metadata)
                VALUES (:sid, :atype, :etype, :eid, CAST(:meta AS jsonb))
                RETURNING *
            """),
            {
                "sid": body.student_id,
                "atype": body.activity_type,
                "etype": body.entity_type,
                "eid": body.entity_id,
                "meta": json.dumps(body.metadata or {}),
            },
        ).mappings().first()

        emit_event(
            connection,
            event_type=body.activity_type,
            entity_type=body.entity_type or "learningactivity",
            entity_id=row["activity_id"],
            payload={"student_id": body.student_id, "entity_type": body.entity_type, "entity_id": body.entity_id},
        )
    return dict(row)


@router.post("/progress/snapshot", status_code=201)
def compute_student_snapshot(body: SnapshotComputeRequest, current_user: dict = Depends(get_current_user_or_n8n)):
    """Workflow 12 & 14: Computes performance snapshot and evaluates early warning rules."""
    if current_user["account_type"] not in ("Admin", "System"):
        raise HTTPException(status_code=403, detail="Admin or automation required")

    with engine.begin() as connection:
        snapshot_id = connection.execute(
            text("SELECT compute_performance_snapshot(:sid, :ptype, :pstart, :pend)"),
            {
                "sid": body.student_id,
                "ptype": body.period_type,
                "pstart": body.period_start,
                "pend": body.period_end,
            },
        ).scalar_one()

        alerts_created = connection.execute(
            text("SELECT generate_early_warning_alerts(:snap_id)"),
            {"snap_id": snapshot_id},
        ).scalar_one()

        snap = connection.execute(
            text("SELECT * FROM performancesnapshot WHERE snapshot_id = :sid"),
            {"sid": snapshot_id},
        ).mappings().first()

        if alerts_created > 0:
            emit_event(
                connection,
                event_type="student.risk_indicator_detected",
                entity_type="performancesnapshot",
                entity_id=snapshot_id,
                payload={"student_id": body.student_id, "snapshot_id": snapshot_id, "alerts_created": alerts_created},
            )

    return {"snapshot": dict(snap), "alerts_created": alerts_created}


# =====================================
# WORKFLOW 10: ADMIN INSIGHTS & REPORTS (GEMINI AI)
# =====================================

class DashboardReportCreate(BaseModel):
    report_type: Literal["Daily", "Weekly", "Monthly", "Custom"]
    report_category: Literal["General", "Academic", "Parent_Engagement", "Support_Overview"] = "General"
    period_start: date
    period_end: date
    generated_by: Literal["System", "Gemini", "Admin"] = "Gemini"
    summary: dict[str, Any]
    ai_insights: Optional[str] = None


@router.get("/reports/admin-insights")
def get_admin_insights_live(
    period_start: Optional[date] = Query(default=None),
    period_end: Optional[date] = Query(default=None),
    include_ai: bool = Query(default=True),
    current_user: dict = Depends(get_current_user_or_n8n),
):
    """Workflow 10: Live non-sensitive aggregated metrics + Gemini AI Executive Insights."""
    if current_user["account_type"] not in ("Admin", "System"):
        raise HTTPException(status_code=403, detail="Only Admin or automation can access admin insights")

    with engine.connect() as connection:
        academic = connection.execute(text("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'Present') AS present_count,
                COUNT(*) FILTER (WHERE status = 'Late') AS late_count,
                COUNT(*) FILTER (WHERE status = 'Absent') AS absent_count,
                COUNT(*) FILTER (WHERE verification_status = 'Needs_Review') AS needs_review_count
            FROM attendance
        """)).mappings().first()

        parent_eng = connection.execute(text("""
            SELECT
                COUNT(*) AS total_weekly_reports,
                COUNT(*) FILTER (WHERE status IN ('Sent', 'Viewed')) AS sent_reports,
                COUNT(*) FILTER (WHERE status = 'Viewed') AS viewed_reports
            FROM parentweeklyreport
        """)).mappings().first()

        support_overview = connection.execute(text("""
            SELECT
                COUNT(*) FILTER (WHERE status IN ('new', 'pending_review')) AS new_or_pending_requests,
                COUNT(*) FILTER (WHERE assigned_to_specialist_id IS NOT NULL AND status <> 'resolved') AS assigned_to_specialists,
                COUNT(*) FILTER (WHERE status = 'resolved') AS resolved_cases
            FROM supportcase
        """)).mappings().first()

    metrics = {
        "academic": dict(academic),
        "parent_engagement": dict(parent_eng),
        "support_overview": dict(support_overview),
    }

    ai_insights_text = None
    if include_ai:
        try:
            ai_insights_text = generate_admin_ai_insights(metrics)
        except Exception as exc:
            ai_insights_text = f"AI summary unavailable: {str(exc)}"

    return {
        **metrics,
        "ai_insights": ai_insights_text,
    }


@router.post("/reports/admin-insights/save", status_code=201)
def save_admin_report(body: DashboardReportCreate, current_user: dict = Depends(get_current_user_or_n8n)):
    if current_user["account_type"] not in ("Admin", "System"):
        raise HTTPException(status_code=403, detail="Only Admin or automation can save reports")

    insights = body.ai_insights
    if not insights:
        try:
            insights = generate_admin_ai_insights(body.summary)
        except Exception:
            insights = None

    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO dashboardreport (
                    report_type, report_category, period_start, period_end, generated_by, summary, ai_insights
                )
                VALUES (
                    :rtype, :rcat, :pstart, :pend, :genby, CAST(:summary AS jsonb), :insights
                )
                ON CONFLICT (report_type, report_category, period_start) DO UPDATE SET
                    period_end = EXCLUDED.period_end,
                    summary = EXCLUDED.summary,
                    ai_insights = EXCLUDED.ai_insights
                RETURNING *
            """),
            {
                "rtype": body.report_type,
                "rcat": body.report_category,
                "pstart": body.period_start,
                "pend": body.period_end,
                "genby": body.generated_by,
                "summary": json.dumps(body.summary),
                "insights": insights,
            },
        ).mappings().first()
    return dict(row)


# =====================================
# WORKFLOW 13: WEEKLY PARENT PROGRESS REPORT (GEMINI AI)
# =====================================

class ParentWeeklyReportCreate(BaseModel):
    student_id: int = Field(gt=0)
    parent_id: int = Field(gt=0)
    week_start_date: date
    week_end_date: date
    summary: Optional[dict[str, Any]] = None


@router.post("/reports/parent-weekly", status_code=201)
def create_parent_weekly_report(body: ParentWeeklyReportCreate, current_user: dict = Depends(get_current_user_or_n8n)):
    """Workflow 13: Generates weekly parent report via Gemini AI (if summary omitted) and saves it."""
    if current_user["account_type"] not in ("Admin", "System", "Parent"):
        raise HTTPException(status_code=403, detail="Access denied")

    with engine.begin() as connection:
        linked = connection.execute(
            text("SELECT 1 FROM studentparent WHERE student_id = :sid AND parent_id = :pid"),
            {"sid": body.student_id, "pid": body.parent_id},
        ).first()
        if not linked:
            raise HTTPException(status_code=400, detail="Parent is not linked to this student")

        report_summary = body.summary
        if not report_summary:
            report_summary = generate_parent_weekly_summary(
                student_id=body.student_id,
                week_start_date=body.week_start_date,
                week_end_date=body.week_end_date,
            )

        report = connection.execute(
            text("""
                INSERT INTO parentweeklyreport (
                    student_id, parent_id, week_start_date, week_end_date, summary, status, sent_at
                )
                VALUES (
                    :sid, :pid, :wstart, :wend, CAST(:summary AS jsonb), 'Sent', CURRENT_TIMESTAMP
                )
                ON CONFLICT (student_id, parent_id, week_start_date) DO UPDATE SET
                    week_end_date = EXCLUDED.week_end_date,
                    summary = EXCLUDED.summary
                RETURNING *
            """),
            {
                "sid": body.student_id,
                "pid": body.parent_id,
                "wstart": body.week_start_date,
                "wend": body.week_end_date,
                "summary": json.dumps(report_summary),
            },
        ).mappings().first()

        emit_event(
            connection,
            event_type="parent.weekly_report_generated",
            entity_type="parentweeklyreport",
            entity_id=report["report_id"],
            payload={
                "report_id": report["report_id"],
                "student_id": body.student_id,
                "parent_id": body.parent_id,
                "week_start_date": str(body.week_start_date),
            },
            idempotency_key=f"parent.weekly_report_generated:{report['report_id']}",
        )
    return dict(report)


# =====================================
# WORKFLOW 14: EARLY WARNING & ADMIN REVIEW
# =====================================

class EarlyWarningReviewRequest(BaseModel):
    status: Literal["Under Review", "Dismissed", "Escalated"]
    action_taken: Literal["Contact_Parent", "Contact_Teacher", "Refer_Specialist", "Monitor_Only", "Dismissed"]
    review_note: Optional[str] = None


@router.get("/early-warnings")
def list_early_warnings(
    status: Optional[str] = Query(default=None),
    current_user: dict = Depends(get_current_user),
):
    if current_user["account_type"] not in ("Admin", "Specialist"):
        raise HTTPException(status_code=403, detail="Only Admin or Specialist can view early warnings")

    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT ewa.*, s.name AS student_name, s.student_code, r.rule_code, r.metric
                FROM earlywarningalert ewa
                JOIN student s ON s.student_id = ewa.student_id
                JOIN earlywarningrule r ON r.rule_id = ewa.rule_id
                WHERE (CAST(:status AS TEXT) IS NULL OR ewa.status = :status)
                ORDER BY ewa.created_at DESC
            """),
            {"status": status},
        ).mappings().all()
    return [dict(r) for r in rows]


@router.patch("/early-warnings/{alert_id}/review")
def review_early_warning(
    alert_id: int,
    body: EarlyWarningReviewRequest,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 14: Mandatory human review of early warning alert before any parent/specialist action."""
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can review early warning alerts")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE earlywarningalert
                SET status = :status,
                    action_taken = :action,
                    review_note = :note,
                    reviewed_by_admin_id = :admin_id,
                    reviewed_at = CURRENT_TIMESTAMP
                WHERE alert_id = :aid
                RETURNING *
            """),
            {
                "aid": alert_id,
                "status": body.status,
                "action": body.action_taken,
                "note": body.review_note,
                "admin_id": current_user["user_id"],
            },
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Early warning alert not found")
    return {"message": "Early warning reviewed", "alert": dict(updated)}