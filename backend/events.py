import json
import threading
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ai_engine import process_automation_event
from auth import get_current_user
from database import engine

router = APIRouter(prefix="/events", tags=["Central Event Dispatcher"])

# Fields that must NEVER be forwarded inside general event payloads
SENSITIVE_KEYS = {
    "professional_notes",
    "password_hash",
    "student_progress_notes",
    "confidential_notes",
}


def sanitize_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    if not payload:
        return {}
    return {k: v for k, v in payload.items() if k not in SENSITIVE_KEYS}


def emit_event(
    connection,
    event_type: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
    payload: Optional[dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
    source: str = "Backend",
) -> dict[str, Any]:
    """
    Persist an automation event (idempotent) and process it in the background using Gemini AI.
    Sensitive psychological notes are stripped before storage/processing.
    """
    safe_payload = sanitize_payload(payload)
    key = idempotency_key or f"{event_type}:{entity_type}:{entity_id}:{uuid.uuid4().hex[:12]}"

    row = (
        connection.execute(
            text("""
                INSERT INTO automationevent (
                    idempotency_key, event_type, source, entity_type, entity_id, payload, status
                )
                VALUES (
                    :idempotency_key, :event_type, :source, :entity_type, :entity_id,
                    CAST(:payload AS jsonb), 'Pending'
                )
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING event_id, idempotency_key, event_type, source, entity_type, entity_id, payload, status, created_at
            """),
            {
                "idempotency_key": key,
                "event_type": event_type,
                "source": source,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "payload": json.dumps(safe_payload, default=str),
            },
        )
        .mappings()
        .first()
    )

    if row is None:
        return {"duplicate": True, "idempotency_key": key}

    event_dict = dict(row)

    # Non-blocking background execution via Gemini AI Engine
    worker = threading.Thread(
        target=process_automation_event,
        args=(
            event_dict["event_id"],
            event_dict["event_type"],
            event_dict["entity_type"],
            event_dict["entity_id"],
            safe_payload,
        ),
        daemon=True,
    )
    worker.start()

    return event_dict


class EventStatusUpdate(BaseModel):
    status: str  # Pending | Processing | Done | Failed
    error_message: Optional[str] = None


@router.get("/pending")
def get_pending_events(
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
):
    if current_user.get("account_type") != "Admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text("""
                    SELECT event_id, idempotency_key, event_type, source,
                           entity_type, entity_id, payload, status, attempts, created_at
                    FROM automationevent
                    WHERE status IN ('Pending', 'Failed')
                    ORDER BY created_at DESC
                    LIMIT :limit
                """),
                {"limit": limit},
            ).mappings().all()
            return [dict(r) for r in rows]
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while fetching pending events")


@router.patch("/{event_id}/status")
def update_event_status(
    event_id: int,
    body: EventStatusUpdate,
    current_user: dict = Depends(get_current_user),
):
    if current_user.get("account_type") != "Admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    if body.status not in ("Pending", "Processing", "Done", "Failed"):
        raise HTTPException(status_code=422, detail="Invalid event status")

    with engine.begin() as connection:
        updated = (
            connection.execute(
                text("""
                    UPDATE automationevent
                    SET status = :status,
                        attempts = attempts + 1,
                        processed_at = CASE WHEN :status IN ('Done', 'Failed') THEN CURRENT_TIMESTAMP ELSE processed_at END,
                        error_message = :error_message
                    WHERE event_id = :event_id
                    RETURNING event_id, status, attempts, processed_at
                """),
                {
                    "event_id": event_id,
                    "status": body.status,
                    "error_message": body.error_message,
                },
            )
            .mappings()
            .first()
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Event not found")
        return dict(updated)


@router.post("/{event_id}/retry")
def retry_event(
    event_id: int,
    current_user: dict = Depends(get_current_user),
):
    if current_user.get("account_type") != "Admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    with engine.connect() as connection:
        ev = connection.execute(
            text("SELECT * FROM automationevent WHERE event_id = :id"),
            {"id": event_id},
        ).mappings().first()
        if not ev:
            raise HTTPException(status_code=404, detail="Event not found")

    worker = threading.Thread(
        target=process_automation_event,
        args=(
            ev["event_id"],
            ev["event_type"],
            ev["entity_type"],
            ev["entity_id"],
            ev["payload"] or {},
        ),
        daemon=True,
    )
    worker.start()
    return {"message": "Event re-triggered with Gemini AI", "event_id": event_id}