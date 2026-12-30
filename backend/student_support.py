from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from auth import get_current_user, get_current_user_or_n8n
from database import engine
from events import emit_event

router = APIRouter(prefix="/support-cases", tags=["Student Support, Plans & Safeguarding"])


class SupportCaseCreate(BaseModel):
    student_id: int = Field(gt=0)
    source_type: Literal["Student_Request", "Teacher_Referral", "Admin_Referral", "Early_Warning"] = "Admin_Referral"
    case_type: Literal["Academic", "Attendance", "Wellbeing", "Other"] = "Wellbeing"
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium"
    is_confidential: bool = True
    summary: Optional[str] = None


class SupportCaseAssign(BaseModel):
    specialist_id: Optional[int] = Field(default=None, gt=0)
    admin_id: Optional[int] = Field(default=None, gt=0)
    teacher_id: Optional[int] = Field(default=None, gt=0)
    status: Literal[
        "new", "pending_review", "under_review", "assigned",
        "session_scheduled", "support_plan_active", "follow_up_required",
        "resolved", "referred_to_specialist"
    ] = "assigned"
    closure_reason: Optional[str] = None


class SupportSessionCreate(BaseModel):
    session_date: datetime
    session_type: Literal["Initial_Assessment", "Counseling", "Follow_up", "Crisis_Support", "Other"] = "Counseling"


class SupportSessionComplete(BaseModel):
    session_status: Literal["Completed", "Cancelled", "No_Show"] = "Completed"
    professional_notes: Optional[str] = None
    recommended_next_step: Optional[str] = None


class SupportPlanCreate(BaseModel):
    support_goals: str = Field(min_length=2)
    recommended_actions: str = Field(min_length=2)
    followup_schedule: Optional[str] = None
    review_date: Optional[date] = None
    next_followup_date: Optional[date] = None


class SupportFollowupCreate(BaseModel):
    student_progress_notes: Optional[str] = None
    current_plan_status: Literal["Active", "Modified", "Completed", "Closed"] = "Active"
    decision: Literal[
        "Continue Current Plan", "Modify Support Plan",
        "Schedule Another Session", "Refer to Another Qualified Professional",
        "Resolve Case"
    ]
    next_followup_date: Optional[date] = None


class UrgentEscalationCreate(BaseModel):
    student_id: int = Field(gt=0)
    case_id: Optional[int] = None
    priority: Literal["High", "Urgent", "Critical"] = "Urgent"
    reason: str = Field(min_length=3)
    assigned_officer_id: Optional[int] = None


class EscalationUpdate(BaseModel):
    status: Literal["Acknowledged", "In_Intervention", "Resolved"]
    actions_taken: Optional[str] = None
    outcome: Optional[str] = None


def log_sensitive_access(connection, user: dict, action: str, entity_type: str, entity_id: int):
    connection.execute(
        text("""
            INSERT INTO sensitiveaccesslog (user_id, user_role, action, entity_type, entity_id)
            VALUES (:uid, :role, :action, :etype, :eid)
        """),
        {
            "uid": user["user_id"],
            "role": user["account_type"],
            "action": action,
            "etype": entity_type,
            "eid": entity_id,
        },
    )


# =====================================
# WORKFLOW 16: SUPPORT CASES
# =====================================

@router.post("/", status_code=201)
def create_support_case(body: SupportCaseCreate, current_user: dict = Depends(get_current_user)):
    """Workflow 16: Student, Teacher, Admin, or Specialist can initiate a support case."""
    role = current_user["account_type"]
    if role == "Parent":
        raise HTTPException(status_code=403, detail="Parents cannot directly open support cases")
    if role == "Student" and body.student_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Students can only request support for themselves")

    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO supportcase (
                    student_id, source_type, created_by_user_id, created_by_role,
                    opened_by_admin_id, case_type, priority, status, is_confidential, summary
                )
                VALUES (
                    :sid, :src, :uid, :role,
                    :admin_id, :ctype, :prio, 'new', :conf, :summary
                )
                RETURNING *
            """),
            {
                "sid": body.student_id,
                "src": "Student_Request" if role == "Student" else body.source_type,
                "uid": current_user["user_id"],
                "role": role,
                "admin_id": current_user["user_id"] if role == "Admin" else None,
                "ctype": body.case_type,
                "prio": body.priority,
                "conf": body.is_confidential,
                "summary": body.summary,
            },
        ).mappings().first()

        log_sensitive_access(connection, current_user, "CREATE", "supportcase", row["case_id"])

        ev_type = "student.support_requested" if role == "Student" else "support.case_created"
        emit_event(
            connection,
            event_type=ev_type,
            entity_type="supportcase",
            entity_id=row["case_id"],
            payload={
                "case_id": row["case_id"],
                "student_id": body.student_id,
                "case_type": body.case_type,
                "priority": body.priority,
            },
        )
    return {"message": "Support case created", "case": dict(row)}


@router.get("/")
def list_support_cases(current_user: dict = Depends(get_current_user)):
    """Workflow 16 Privacy: Specialists see assigned cases; Admin sees non-confidential overview; Teachers/Parents blocked from details."""
    role = current_user["account_type"]
    uid = current_user["user_id"]

    with engine.connect() as connection:
        if role == "Admin":
            rows = connection.execute(
                text("""
                    SELECT case_id, student_id, source_type, case_type, priority, status,
                           assigned_to_specialist_id, is_confidential, opened_at, closed_at
                    FROM supportcase ORDER BY opened_at DESC
                """)
            ).mappings().all()
        elif role == "Specialist":
            rows = connection.execute(
                text("""
                    SELECT * FROM supportcase
                    WHERE assigned_to_specialist_id = :uid OR status IN ('new', 'pending_review')
                    ORDER BY opened_at DESC
                """),
                {"uid": uid},
            ).mappings().all()
        elif role == "Student":
            rows = connection.execute(
                text("SELECT case_id, case_type, status, opened_at FROM supportcase WHERE student_id = :uid ORDER BY opened_at DESC"),
                {"uid": uid},
            ).mappings().all()
        else:
            raise HTTPException(status_code=403, detail="Not authorized to view support cases")

        return [dict(r) for r in rows]


@router.patch("/{case_id}/assign")
def assign_or_update_case(case_id: int, body: SupportCaseAssign, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] not in ("Admin", "Specialist"):
        raise HTTPException(status_code=403, detail="Only Admin or Specialist can update support cases")

    assignees = [body.admin_id, body.teacher_id, body.specialist_id]
    if sum(x is not None for x in assignees) > 1:
        raise HTTPException(status_code=422, detail="Only one assignee (specialist, admin, or teacher) allowed")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE supportcase
                SET assigned_to_specialist_id = COALESCE(:spid, assigned_to_specialist_id),
                    assigned_to_admin_id = COALESCE(:aid, assigned_to_admin_id),
                    assigned_to_teacher_id = COALESCE(:tid, assigned_to_teacher_id),
                    status = :status,
                    closed_at = CASE WHEN :status = 'resolved' THEN CURRENT_TIMESTAMP ELSE NULL END,
                    closure_reason = COALESCE(:creason, closure_reason)
                WHERE case_id = :cid
                RETURNING *
            """),
            {
                "cid": case_id,
                "spid": body.specialist_id,
                "aid": body.admin_id,
                "tid": body.teacher_id,
                "status": body.status,
                "creason": body.closure_reason,
            },
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Support case not found")

        log_sensitive_access(connection, current_user, "UPDATE", "supportcase", case_id)

        if body.specialist_id:
            emit_event(
                connection,
                event_type="support.case_assigned",
                entity_type="supportcase",
                entity_id=case_id,
                payload={"case_id": case_id, "specialist_id": body.specialist_id, "student_id": updated["student_id"]},
            )
        elif body.status == "resolved":
            emit_event(
                connection,
                event_type="support.case_resolved",
                entity_type="supportcase",
                entity_id=case_id,
                payload={"case_id": case_id, "student_id": updated["student_id"]},
            )
    return dict(updated)


# =====================================
# WORKFLOW 17: SUPPORT SESSIONS & PLANS
# =====================================

@router.post("/{case_id}/sessions", status_code=201)
def schedule_support_session(case_id: int, body: SupportSessionCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Specialist":
        raise HTTPException(status_code=403, detail="Only Specialist can schedule support sessions")

    with engine.begin() as connection:
        case = connection.execute(text("SELECT student_id FROM supportcase WHERE case_id = :cid"), {"cid": case_id}).mappings().first()
        if not case:
            raise HTTPException(status_code=404, detail="Support case not found")

        sess = connection.execute(
            text("""
                INSERT INTO supportsession (case_id, student_id, specialist_id, session_date, session_type, session_status)
                VALUES (:cid, :sid, :spid, :sdate, :stype, 'Scheduled')
                RETURNING session_id, case_id, student_id, specialist_id, session_date, session_type, session_status
            """),
            {
                "cid": case_id,
                "sid": case["student_id"],
                "spid": current_user["user_id"],
                "sdate": body.session_date,
                "stype": body.session_type,
            },
        ).mappings().first()

        connection.execute(text("UPDATE supportcase SET status = 'session_scheduled' WHERE case_id = :cid"), {"cid": case_id})

        emit_event(
            connection,
            event_type="support.session_scheduled",
            entity_type="supportsession",
            entity_id=sess["session_id"],
            payload={"session_id": sess["session_id"], "case_id": case_id, "student_id": case["student_id"], "session_date": str(body.session_date)},
        )
    return dict(sess)


@router.patch("/sessions/{session_id}/complete")
def complete_support_session(session_id: int, body: SupportSessionComplete, current_user: dict = Depends(get_current_user)):
    """Workflow 17: Only the Specialist records confidential professional_notes."""
    if current_user["account_type"] != "Specialist":
        raise HTTPException(status_code=403, detail="Only Specialist can record session notes")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE supportsession
                SET session_status = :status,
                    professional_notes = COALESCE(:notes, professional_notes),
                    recommended_next_step = COALESCE(:next_step, recommended_next_step),
                    completed_at = CURRENT_TIMESTAMP
                WHERE session_id = :sess_id AND specialist_id = :spid
                RETURNING session_id, case_id, student_id, session_status, completed_at
            """),
            {
                "sess_id": session_id,
                "spid": current_user["user_id"],
                "status": body.session_status,
                "notes": body.professional_notes,
                "next_step": body.recommended_next_step,
            },
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Support session not found or unauthorized")

        log_sensitive_access(connection, current_user, "UPDATE", "supportsession", session_id)
        emit_event(
            connection,
            event_type="support.session_completed",
            entity_type="supportsession",
            entity_id=session_id,
            payload={"session_id": session_id, "case_id": updated["case_id"], "student_id": updated["student_id"]},
        )
    return dict(updated)


@router.post("/{case_id}/plans", status_code=201)
def create_support_plan(case_id: int, body: SupportPlanCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Specialist":
        raise HTTPException(status_code=403, detail="Only Specialist can create support plans")

    with engine.begin() as connection:
        case = connection.execute(text("SELECT student_id FROM supportcase WHERE case_id = :cid"), {"cid": case_id}).mappings().first()
        if not case:
            raise HTTPException(status_code=404, detail="Support case not found")

        plan = connection.execute(
            text("""
                INSERT INTO supportplan (
                    case_id, student_id, specialist_id, support_goals, recommended_actions,
                    followup_schedule, review_date, next_followup_date, plan_status
                )
                VALUES (
                    :cid, :sid, :spid, :goals, :actions, :sched, :rdate, :nfdate, 'Active'
                )
                RETURNING *
            """),
            {
                "cid": case_id,
                "sid": case["student_id"],
                "spid": current_user["user_id"],
                "goals": body.support_goals,
                "actions": body.recommended_actions,
                "sched": body.followup_schedule,
                "rdate": body.review_date,
                "nfdate": body.next_followup_date,
            },
        ).mappings().first()

        connection.execute(text("UPDATE supportcase SET status = 'support_plan_active' WHERE case_id = :cid"), {"cid": case_id})

        emit_event(
            connection,
            event_type="support.plan_created",
            entity_type="supportplan",
            entity_id=plan["plan_id"],
            payload={"plan_id": plan["plan_id"], "case_id": case_id, "student_id": case["student_id"], "next_followup_date": str(body.next_followup_date)},
        )
    return dict(plan)


# =====================================
# WORKFLOW 18: FOLLOW-UP MONITORING
# =====================================

@router.get("/followups/due")
def get_due_followups(current_user: dict = Depends(get_current_user_or_n8n)):
    if current_user["account_type"] not in ("Admin", "Specialist", "System"):
        raise HTTPException(status_code=403, detail="Access denied")

    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT sp.plan_id, sp.case_id, sp.student_id, sp.specialist_id, sp.next_followup_date, sp.plan_status
                FROM supportplan sp
                WHERE sp.plan_status IN ('Active', 'Modified')
                  AND sp.next_followup_date IS NOT NULL
                  AND sp.next_followup_date <= CURRENT_DATE
                ORDER BY sp.next_followup_date ASC
            """)
        ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/plans/{plan_id}/followups", status_code=201)
def record_followup(plan_id: int, body: SupportFollowupCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Specialist":
        raise HTTPException(status_code=403, detail="Only Specialist can record follow-ups")

    with engine.begin() as connection:
        plan = connection.execute(text("SELECT case_id, student_id FROM supportplan WHERE plan_id = :pid"), {"pid": plan_id}).mappings().first()
        if not plan:
            raise HTTPException(status_code=404, detail="Support plan not found")

        fu = connection.execute(
            text("""
                INSERT INTO supportfollowup (
                    plan_id, case_id, specialist_id, student_progress_notes,
                    current_plan_status, decision, next_followup_date
                )
                VALUES (:pid, :cid, :spid, :notes, :pstatus, :decision, :nfdate)
                RETURNING *
            """),
            {
                "pid": plan_id,
                "cid": plan["case_id"],
                "spid": current_user["user_id"],
                "notes": body.student_progress_notes,
                "pstatus": body.current_plan_status,
                "decision": body.decision,
                "nfdate": body.next_followup_date,
            },
        ).mappings().first()

        new_plan_status = "Completed" if body.decision == "Resolve Case" else ("Modified" if body.decision == "Modify Support Plan" else body.current_plan_status)
        connection.execute(
            text("UPDATE supportplan SET plan_status = :ps, next_followup_date = :nf, updated_at = CURRENT_TIMESTAMP WHERE plan_id = :pid"),
            {"ps": new_plan_status, "nf": body.next_followup_date, "pid": plan_id},
        )

        if body.decision == "Resolve Case":
            connection.execute(
                text("UPDATE supportcase SET status = 'resolved', closed_at = CURRENT_TIMESTAMP WHERE case_id = :cid"),
                {"cid": plan["case_id"]},
            )
            emit_event(
                connection,
                event_type="support.case_resolved",
                entity_type="supportcase",
                entity_id=plan["case_id"],
                payload={"case_id": plan["case_id"], "student_id": plan["student_id"]},
            )

    return dict(fu)


# =====================================
# WORKFLOW 19: URGENT SAFEGUARDING ESCALATION
# =====================================

@router.post("/escalations", status_code=201)
def trigger_urgent_escalation(body: UrgentEscalationCreate, current_user: dict = Depends(get_current_user)):
    """Workflow 19: Immediate safeguarding escalation (no schedule trigger, no waiting for parent)."""
    role = current_user["account_type"]
    if role not in ("Admin", "Specialist", "Teacher"):
        raise HTTPException(status_code=403, detail="Only authorized staff can trigger urgent escalation")

    with engine.begin() as connection:
        esc = connection.execute(
            text("""
                INSERT INTO urgentescalation (
                    case_id, student_id, triggered_by_user_id, triggered_by_role,
                    priority, reason, assigned_officer_id, status
                )
                VALUES (
                    :cid, :sid, :uid, :role, :prio, :reason, :officer, 'Triggered'
                )
                RETURNING *
            """),
            {
                "cid": body.case_id,
                "sid": body.student_id,
                "uid": current_user["user_id"],
                "role": role,
                "prio": body.priority,
                "reason": body.reason,
                "officer": body.assigned_officer_id,
            },
        ).mappings().first()

        log_sensitive_access(connection, current_user, "ESCALATE", "urgentescalation", esc["escalation_id"])

        emit_event(
            connection,
            event_type="support.urgent_escalation",
            entity_type="urgentescalation",
            entity_id=esc["escalation_id"],
            payload={
                "escalation_id": esc["escalation_id"],
                "case_id": body.case_id,
                "student_id": body.student_id,
                "priority": body.priority,
                "assigned_officer_id": body.assigned_officer_id,
            },
            idempotency_key=f"support.urgent_escalation:{esc['escalation_id']}",
        )
    return {"message": "Urgent safeguarding escalation triggered", "escalation": dict(esc)}


@router.patch("/escalations/{escalation_id}")
def update_escalation(escalation_id: int, body: EscalationUpdate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] not in ("Admin", "Specialist"):
        raise HTTPException(status_code=403, detail="Only Admin or Specialist can update escalations")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE urgentescalation
                SET status = :status,
                    acknowledged_at = CASE WHEN :status = 'Acknowledged' AND acknowledged_at IS NULL THEN CURRENT_TIMESTAMP ELSE acknowledged_at END,
                    actions_taken = COALESCE(:actions, actions_taken),
                    outcome = COALESCE(:outcome, outcome),
                    resolved_at = CASE WHEN :status = 'Resolved' THEN CURRENT_TIMESTAMP ELSE resolved_at END
                WHERE escalation_id = :eid
                RETURNING *
            """),
            {"eid": escalation_id, "status": body.status, "actions": body.actions_taken, "outcome": body.outcome},
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Escalation not found")

        log_sensitive_access(connection, current_user, "UPDATE", "urgentescalation", escalation_id)
    return dict(updated)


class WellbeingCheckinCreate(BaseModel):
    mood_rating: int = Field(ge=1, le=5)
    notes: Optional[str] = None
    needs_support: bool = False


@router.post("/wellbeing-checkin", status_code=201)
def submit_wellbeing_checkin(body: WellbeingCheckinCreate, current_user: dict = Depends(get_current_user)):
    """Workflow 00 & 16: Student submits a wellbeing check-in -> emits 'student.wellbeing_checkin_submitted'."""
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can submit wellbeing check-ins")

    with engine.begin() as connection:
        ev = emit_event(
            connection,
            event_type="student.wellbeing_checkin_submitted",
            entity_type="student",
            entity_id=current_user["user_id"],
            payload={
                "student_id": current_user["user_id"],
                "mood_rating": body.mood_rating,
                "needs_support": body.needs_support,
            },
        )
    return {"message": "Wellbeing check-in submitted", "event": ev}
