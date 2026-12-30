from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from auth import get_current_user, get_current_user_or_n8n
from database import engine

router = APIRouter(prefix="/notifications", tags=["Notifications"])

RECIPIENT_COLUMNS = {
    "Student": "student_id",
    "Teacher": "teacher_id",
    "Admin": "admin_id",
    "Parent": "parent_id",
    "Specialist": "specialist_id",
}


class NotificationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    message: str = Field(min_length=1)
    notification_type: str = Field(min_length=1, max_length=50)
    channel: Literal["In-App", "Push", "Email"] = "In-App"
    recipient_role: Literal["Student", "Teacher", "Admin", "Parent", "Specialist"]
    recipient_id: int = Field(gt=0)
    idempotency_key: Optional[str] = None
    related_entity: Optional[str] = None
    related_record_id: Optional[int] = None


class PreferenceUpdate(BaseModel):
    push_enabled: Optional[bool] = None
    email_enabled: Optional[bool] = None
    in_app_enabled: Optional[bool] = None


@router.post("/", status_code=201)
def create_notification(body: NotificationCreate, current_user: dict = Depends(get_current_user_or_n8n)):
    """Workflow 11: Idempotent notification creation respecting user preferences."""
    if current_user["account_type"] not in ("Admin", "System"):
        raise HTTPException(status_code=403, detail="Only Admin or automation can dispatch notifications")

    col = RECIPIENT_COLUMNS[body.recipient_role]
    with engine.begin() as connection:
        # Check preferences
        pref = connection.execute(
            text("SELECT push_enabled, email_enabled, in_app_enabled FROM notificationpreference WHERE user_id = :uid AND user_role = :role"),
            {"uid": body.recipient_id, "role": body.recipient_role},
        ).mappings().first()

        if pref:
            if body.channel == "Push" and not pref["push_enabled"]:
                return {"skipped": True, "reason": "Push disabled by user preference"}
            if body.channel == "Email" and not pref["email_enabled"]:
                return {"skipped": True, "reason": "Email disabled by user preference"}
            if body.channel == "In-App" and not pref["in_app_enabled"]:
                return {"skipped": True, "reason": "In-App disabled by user preference"}

        if body.idempotency_key:
            existing = connection.execute(
                text("SELECT notification_id FROM notification WHERE idempotency_key = :key"),
                {"key": body.idempotency_key},
            ).first()
            if existing:
                return {"duplicate": True, "notification_id": existing.notification_id}

        notif = connection.execute(
            text("""
                INSERT INTO notification (
                    title, message, notification_type, channel, idempotency_key, related_entity, related_record_id
                )
                VALUES (:title, :message, :ntype, :channel, :ikey, :rent, :rid)
                RETURNING notification_id, created_at
            """),
            {
                "title": body.title,
                "message": body.message,
                "ntype": body.notification_type,
                "channel": body.channel,
                "ikey": body.idempotency_key,
                "rent": body.related_entity,
                "rid": body.related_record_id,
            },
        ).mappings().first()

        rec = connection.execute(
            text(f"""
                INSERT INTO notificationrecipient (notification_id, {col}, delivery_status)
                VALUES (:nid, :uid, 'Sent')
                RETURNING recipient_id, delivery_status
            """),
            {"nid": notif["notification_id"], "uid": body.recipient_id},
        ).mappings().first()

    return {"notification_id": notif["notification_id"], "recipient_id": rec["recipient_id"], "delivery_status": rec["delivery_status"]}


@router.get("/my")
def get_my_notifications(current_user: dict = Depends(get_current_user)):
    col = RECIPIENT_COLUMNS.get(current_user["account_type"])
    if not col:
        raise HTTPException(status_code=403, detail="Unsupported role")

    with engine.connect() as connection:
        rows = connection.execute(
            text(f"""
                SELECT nr.recipient_id, nr.is_read, nr.read_at, nr.delivery_status,
                       n.notification_id, n.title, n.message, n.notification_type,
                       n.channel, n.related_entity, n.related_record_id, n.created_at
                FROM notificationrecipient nr
                JOIN notification n ON n.notification_id = nr.notification_id
                WHERE nr.{col} = :uid
                ORDER BY n.created_at DESC
            """),
            {"uid": current_user["user_id"]},
        ).mappings().all()
    return [dict(r) for r in rows]


@router.patch("/{recipient_id}/read")
def mark_notification_read(recipient_id: int, current_user: dict = Depends(get_current_user)):
    col = RECIPIENT_COLUMNS.get(current_user["account_type"])
    if not col:
        raise HTTPException(status_code=403, detail="Unsupported role")

    with engine.begin() as connection:
        updated = connection.execute(
            text(f"""
                UPDATE notificationrecipient
                SET is_read = true, read_at = COALESCE(read_at, CURRENT_TIMESTAMP)
                WHERE recipient_id = :rid AND {col} = :uid
                RETURNING recipient_id, is_read, read_at
            """),
            {"rid": recipient_id, "uid": current_user["user_id"]},
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Notification not found")
    return dict(updated)


@router.put("/preferences")
def update_preferences(body: PreferenceUpdate, current_user: dict = Depends(get_current_user)):
    role = current_user["account_type"]
    uid = current_user["user_id"]
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO notificationpreference (user_id, user_role, push_enabled, email_enabled, in_app_enabled)
                VALUES (:uid, :role, COALESCE(:push, true), COALESCE(:email, true), COALESCE(:in_app, true))
                ON CONFLICT (user_id, user_role) DO UPDATE SET
                    push_enabled = COALESCE(:push, notificationpreference.push_enabled),
                    email_enabled = COALESCE(:email, notificationpreference.email_enabled),
                    in_app_enabled = COALESCE(:in_app, notificationpreference.in_app_enabled)
                RETURNING *
            """),
            {"uid": uid, "role": role, "push": body.push_enabled, "email": body.email_enabled, "in_app": body.in_app_enabled},
        ).mappings().first()
    return dict(row)
