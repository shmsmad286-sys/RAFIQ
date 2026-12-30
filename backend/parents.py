from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from pwdlib import PasswordHash
from auth import get_current_user
_ph = PasswordHash.recommended()
from database import engine
from events import emit_event

router = APIRouter(prefix="/parent-portal", tags=["Parent Portal"])


class CommunicationRequestCreate(BaseModel):
    student_id: int = Field(gt=0)
    parent_id: int = Field(gt=0)
    case_id: Optional[int] = None
    report_id: Optional[int] = None
    reason: str = Field(min_length=2)
    priority: Literal["Low", "Medium", "High"] = "Medium"
    contact_method: Literal["Phone", "Email", "In-Person", "In-App"] = "In-App"
    response_due_date: Optional[date] = None
    notes: Optional[str] = None


class ParentContactRespond(BaseModel):
    response_text: str = Field(min_length=1)


class ContactStatusUpdate(BaseModel):
    contact_status: Literal["pending", "contacted", "responded", "meeting_scheduled", "no_response", "follow_up_required"]
    notes: Optional[str] = None
    next_step: Optional[str] = None


@router.get("/children")
def get_my_children(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Parent":
        raise HTTPException(status_code=403, detail="Only parents can access this portal")

    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT s.student_id, s.student_code, s.name, s.email, s.phone_number,
                       c.class_name, c.grade_level
                FROM studentparent sp
                JOIN student s ON s.student_id = sp.student_id
                LEFT JOIN class c ON c.class_id = s.class_id
                WHERE sp.parent_id = :parent_id
            """),
            {"parent_id": current_user["user_id"]},
        ).mappings().all()
    return {"children": [dict(row) for row in rows]}


@router.get("/reports")
def get_my_weekly_reports(current_user: dict = Depends(get_current_user)):
    """Workflow 13: Parent views their weekly progress reports."""
    if current_user["account_type"] != "Parent":
        raise HTTPException(status_code=403, detail="Only parents can access weekly reports")

    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT r.*, s.name AS student_name
                FROM parentweeklyreport r
                JOIN student s ON s.student_id = r.student_id
                WHERE r.parent_id = :pid
                ORDER BY r.week_start_date DESC
            """),
            {"pid": current_user["user_id"]},
        ).mappings().all()
    return {"reports": [dict(r) for r in rows]}


@router.patch("/reports/{report_id}/viewed")
def mark_report_viewed(report_id: int, current_user: dict = Depends(get_current_user)):
    """Workflow 13: Engagement tracking -> sets status='Viewed' and emits 'parent.report_viewed'."""
    if current_user["account_type"] != "Parent":
        raise HTTPException(status_code=403, detail="Only parents can mark reports viewed")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE parentweeklyreport
                SET status = 'Viewed',
                    viewed_at = COALESCE(viewed_at, CURRENT_TIMESTAMP)
                WHERE report_id = :rid AND parent_id = :pid
                RETURNING *
            """),
            {"rid": report_id, "pid": current_user["user_id"]},
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Weekly report not found")

        emit_event(
            connection,
            event_type="parent.report_viewed",
            entity_type="parentweeklyreport",
            entity_id=report_id,
            payload={"report_id": report_id, "parent_id": current_user["user_id"], "student_id": updated["student_id"]},
            idempotency_key=f"parent.report_viewed:{report_id}",
        )
    return dict(updated)


@router.post("/contacts", status_code=201)
def create_communication_request(body: CommunicationRequestCreate, current_user: dict = Depends(get_current_user)):
    """Workflow 15: Admin or Specialist creates a parent communication request (non-sensitive summary only)."""
    role = current_user["account_type"]
    if role not in ("Admin", "Specialist"):
        raise HTTPException(status_code=403, detail="Only Admin or Specialist can initiate parent communication")

    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO parentcontact (
                    case_id, student_id, parent_id, report_id,
                    contacted_by_admin_id, contacted_by_specialist_id,
                    reason, priority, contact_method, contact_status, response_due_date, notes
                )
                VALUES (
                    :cid, :sid, :pid, :rid,
                    :aid, :spid,
                    :reason, :priority, :method, 'pending', :due, :notes
                )
                RETURNING *
            """),
            {
                "cid": body.case_id,
                "sid": body.student_id,
                "pid": body.parent_id,
                "rid": body.report_id,
                "aid": current_user["user_id"] if role == "Admin" else None,
                "spid": current_user["user_id"] if role == "Specialist" else None,
                "reason": body.reason,
                "priority": body.priority,
                "method": body.contact_method,
                "due": body.response_due_date,
                "notes": body.notes,
            },
        ).mappings().first()

        emit_event(
            connection,
            event_type="parent.communication_requested",
            entity_type="parentcontact",
            entity_id=row["contact_id"],
            payload={
                "contact_id": row["contact_id"],
                "student_id": body.student_id,
                "parent_id": body.parent_id,
                "priority": body.priority,
            },
        )
    return {"message": "Communication request created", "contact": dict(row)}


@router.patch("/contacts/{contact_id}/respond")
def parent_respond_to_contact(
    contact_id: int,
    body: ParentContactRespond,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 15: Parent responds to a communication request -> emits 'parent.response_received'."""
    if current_user["account_type"] != "Parent":
        raise HTTPException(status_code=403, detail="Only parents can respond")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE parentcontact
                SET contact_status = 'responded',
                    parent_response = :resp,
                    updated_at = CURRENT_TIMESTAMP
                WHERE contact_id = :cid AND parent_id = :pid
                RETURNING *
            """),
            {"cid": contact_id, "pid": current_user["user_id"], "resp": body.response_text},
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Communication request not found or unauthorized")

        emit_event(
            connection,
            event_type="parent.response_received",
            entity_type="parentcontact",
            entity_id=contact_id,
            payload={"contact_id": contact_id, "parent_id": current_user["user_id"], "student_id": updated["student_id"]},
        )
    return {"message": "Response recorded successfully", "contact": dict(updated)}


@router.patch("/contacts/{contact_id}/status")
def update_contact_status(
    contact_id: int,
    body: ContactStatusUpdate,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 15: Admin updates communication status (e.g. contacted, meeting_scheduled, no_response)."""
    if current_user["account_type"] not in ("Admin", "Specialist"):
        raise HTTPException(status_code=403, detail="Only Admin or Specialist can update communication status")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE parentcontact
                SET contact_status = :status,
                    notes = COALESCE(:notes, notes),
                    next_step = COALESCE(:next_step, next_step),
                    contact_date = CASE WHEN :status = 'contacted' AND contact_date IS NULL THEN CURRENT_TIMESTAMP ELSE contact_date END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE contact_id = :cid
                RETURNING *
            """),
            {"cid": contact_id, "status": body.contact_status, "notes": body.notes, "next_step": body.next_step},
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Communication request not found")

        if body.contact_status == "contacted":
            emit_event(
                connection,
                event_type="parent.communication_sent",
                entity_type="parentcontact",
                entity_id=contact_id,
                payload={"contact_id": contact_id, "student_id": updated["student_id"], "parent_id": updated["parent_id"]},
            )
        elif body.contact_status == "no_response":
            emit_event(
                connection,
                event_type="parent.no_response_recorded",
                entity_type="parentcontact",
                entity_id=contact_id,
                payload={"contact_id": contact_id, "student_id": updated["student_id"], "parent_id": updated["parent_id"]},
            )
    return {"message": "Contact status updated", "contact": dict(updated)}


class StudentParentLinkCreate(BaseModel):
    student_id: int = Field(gt=0)
    parent_id: int = Field(gt=0)
    relationship: Literal["Father", "Mother", "Guardian", "Other"]
    is_primary_contact: bool = False


@router.post("/link", status_code=201)
def link_student_parent(body: StudentParentLinkCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can link students and parents")
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO studentparent (student_id, parent_id, relationship, is_primary_contact)
                VALUES (:sid, :pid, :rel, :prim)
                ON CONFLICT (student_id, parent_id) DO UPDATE SET
                    relationship = EXCLUDED.relationship,
                    is_primary_contact = EXCLUDED.is_primary_contact
                RETURNING *
            """),
            {"sid": body.student_id, "pid": body.parent_id, "rel": body.relationship, "prim": body.is_primary_contact},
        ).mappings().first()
    return dict(row)


class ParentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=8)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    preferred_contact_method: Optional[Literal["Phone", "Email", "In-App", "In-Person"]] = "In-App"


@router.get("/parents")
def list_parents(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can list parents")
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT parent_id, name, email, phone_number, preferred_contact_method, account_status FROM parent ORDER BY parent_id")
        ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/parents", status_code=201)
def create_parent(body: ParentCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can create parents")
    hashed = _ph.hash(body.password)
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO parent (name, email, password_hash, phone_number, preferred_contact_method, account_status)
                VALUES (:name, :email, :ph, :phone, :method, 'Active')
                RETURNING parent_id, name, email, phone_number, preferred_contact_method, account_status
            """),
            {
                "name": body.name,
                "email": body.email,
                "ph": hashed,
                "phone": body.phone_number,
                "method": body.preferred_contact_method,
            },
        ).mappings().first()
    return dict(row)
