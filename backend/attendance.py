from datetime import date, time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from auth import get_current_user, get_current_user_or_n8n
from database import engine
from events import emit_event

router = APIRouter(prefix="/attendance", tags=["Attendance"])

CONFIDENCE_THRESHOLD = 0.85


# =====================================
# PYDANTIC MODELS
# =====================================

class SessionCreate(BaseModel):
    class_id: int
    session_date: date
    start_time: time = time(8, 0)
    end_time: Optional[time] = None
    session_type: str = "Daily"
    school_start_time: Optional[time] = None
    late_cutoff_time: Optional[time] = None
    school_end_time: Optional[time] = None


class CheckInRequest(BaseModel):
    session_id: int
    student_id: int
    recording_method: str = Field(pattern="^(Camera|Manual)$")


class CameraCheckInRequest(BaseModel):
    device_id: str
    student_code: Optional[str] = None
    student_id: Optional[int] = None
    confidence_score: float = Field(ge=0.0, le=1.0)
    captured_image_url: Optional[str] = None
    session_date: Optional[date] = None


class CheckOutRequest(BaseModel):
    session_id: int
    student_id: int
    recording_method: str = Field(pattern="^(Camera|Manual)$")


class AttendanceReviewItem(BaseModel):
    attendance_id: Optional[int] = None
    session_id: int
    student_id: int
    final_status: str = Field(pattern="^(Present|Late|Absent|Excused)$")


class ConfirmReviewRequest(BaseModel):
    reviews: list[AttendanceReviewItem]


# =====================================
# HELPER FUNCTIONS
# =====================================

def get_session(session_id: int):
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT * FROM attendancesession WHERE session_id = :session_id"),
            {"session_id": session_id},
        ).fetchone()


def get_student(student_id: int):
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT student_id, student_code, name, class_id FROM student WHERE student_id = :student_id"),
            {"student_id": student_id},
        ).fetchone()


def validate_session_student(session_id: int, student_id: int):
    with engine.connect() as connection:
        return connection.execute(
            text("""
                SELECT s.session_id, s.class_id, s.session_type, st.student_id
                FROM attendancesession AS s
                JOIN student AS st ON st.class_id = s.class_id
                WHERE s.session_id = :session_id AND st.student_id = :student_id
            """),
            {"session_id": session_id, "student_id": student_id},
        ).fetchone()


def handle_database_error(exc: DBAPIError):
    if getattr(exc.orig, "sqlstate", None) == "P0001":
        raise HTTPException(status_code=409, detail=str(exc.orig).splitlines()[0])
    raise exc


def authorize_class(connection, class_id: int, current_user: dict):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]
    if account_type in ("Admin", "System"):
        return
    if account_type == "Teacher":
        allowed = connection.execute(
            text("SELECT 1 FROM teachingassignment WHERE teacher_id = :user_id AND class_id = :class_id LIMIT 1"),
            {"user_id": user_id, "class_id": class_id},
        ).first()
    elif account_type == "Student":
        allowed = connection.execute(
            text("SELECT 1 FROM student WHERE student_id = :user_id AND class_id = :class_id"),
            {"user_id": user_id, "class_id": class_id},
        ).first()
    else:
        allowed = None
    if not allowed:
        raise HTTPException(status_code=403, detail="You do not have access to this class")


def authorize_student(connection, student_id: int, current_user: dict):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]
    if account_type in ("Admin", "System"):
        return
    if account_type == "Student":
        if student_id == user_id:
            return
        raise HTTPException(status_code=403, detail="You can only access your own attendance")
    if account_type == "Teacher":
        allowed = connection.execute(
            text("""
                SELECT 1 FROM student s
                JOIN teachingassignment ta ON ta.class_id = s.class_id
                WHERE s.student_id = :student_id AND ta.teacher_id = :user_id
                LIMIT 1
            """),
            {"student_id": student_id, "user_id": user_id},
        ).first()
        if allowed:
            return
    raise HTTPException(status_code=403, detail="You cannot access this student")


# =====================================
# SESSIONS
# =====================================

@router.get("/sessions")
def get_sessions(
    class_id: Optional[int] = Query(default=None),
    session_date: Optional[date] = Query(default=None),
    current_user: dict = Depends(get_current_user_or_n8n),
):
    with engine.connect() as connection:
        if current_user["account_type"] in ("Admin", "System"):
            result = connection.execute(
                text("""
                    SELECT * FROM attendancesession
                    WHERE (CAST(:class_id AS INTEGER) IS NULL OR class_id = :class_id)
                      AND (CAST(:session_date AS DATE) IS NULL OR session_date = :session_date)
                    ORDER BY session_date DESC, session_id DESC
                """),
                {"class_id": class_id, "session_date": session_date},
            )
        elif current_user["account_type"] == "Teacher":
            result = connection.execute(
                text("""
                    SELECT DISTINCT s.* FROM attendancesession s
                    JOIN teachingassignment ta ON ta.class_id = s.class_id
                    WHERE ta.teacher_id = :user_id
                      AND (CAST(:class_id AS INTEGER) IS NULL OR s.class_id = :class_id)
                      AND (CAST(:session_date AS DATE) IS NULL OR s.session_date = :session_date)
                    ORDER BY s.session_date DESC, s.session_id DESC
                """),
                {"user_id": current_user["user_id"], "class_id": class_id, "session_date": session_date},
            )
        else:
            result = connection.execute(
                text("""
                    SELECT s.* FROM attendancesession s
                    JOIN student st ON st.class_id = s.class_id
                    WHERE st.student_id = :user_id
                      AND (CAST(:class_id AS INTEGER) IS NULL OR s.class_id = :class_id)
                      AND (CAST(:session_date AS DATE) IS NULL OR s.session_date = :session_date)
                    ORDER BY s.session_date DESC, s.session_id DESC
                """),
                {"user_id": current_user["user_id"], "class_id": class_id, "session_date": session_date},
            )
        return [dict(row._mapping) for row in result]


@router.get("/sessions/{session_id}")
def get_session_by_id(session_id: int, current_user: dict = Depends(get_current_user)):
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Attendance session not found")
    with engine.connect() as connection:
        authorize_class(connection, session.class_id, current_user)
    return dict(session._mapping)


@router.post("/sessions", status_code=201)
def create_session(session: SessionCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can create attendance sessions")
    if session.session_type not in ["Daily", "Class"]:
        raise HTTPException(status_code=400, detail="Session type must be Daily or Class")
    if session.end_time is not None and session.end_time <= session.start_time:
        raise HTTPException(status_code=400, detail="End time must be later than start time")

    try:
        with engine.begin() as connection:
            # Pull latest AttendancePolicy if times were not explicitly passed
            policy = connection.execute(
                text("""
                    SELECT school_start_time, late_cutoff_time, school_end_time
                    FROM attendancepolicy
                    WHERE (class_id = :class_id OR class_id IS NULL)
                      AND effective_from <= :session_date
                    ORDER BY class_id NULLS LAST, effective_from DESC
                    LIMIT 1
                """),
                {"class_id": session.class_id, "session_date": session.session_date},
            ).mappings().first()

            s_start = session.school_start_time or (policy["school_start_time"] if policy else time(8, 0))
            l_cutoff = session.late_cutoff_time or (policy["late_cutoff_time"] if policy else time(8, 15))
            s_end = session.school_end_time or (policy["school_end_time"] if policy else time(15, 30))

            new_session = connection.execute(
                text("""
                    INSERT INTO attendancesession (
                        class_id, session_date, start_time, end_time, session_type,
                        school_start_time, late_cutoff_time, school_end_time
                    )
                    VALUES (
                        :class_id, :session_date, :start_time, :end_time, :session_type,
                        :school_start_time, :late_cutoff_time, :school_end_time
                    )
                    RETURNING *
                """),
                {
                    "class_id": session.class_id,
                    "session_date": session.session_date,
                    "start_time": session.start_time,
                    "end_time": session.end_time,
                    "session_type": session.session_type,
                    "school_start_time": s_start,
                    "late_cutoff_time": l_cutoff,
                    "school_end_time": s_end,
                },
            ).fetchone()
        return dict(new_session._mapping)
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Session could not be created. Check class and duplicate date.")


# =====================================
# WORKFLOW 01: SMART CAMERA CHECK-IN
# =====================================

@router.post("/camera-check-in", status_code=201)
def camera_check_in(
    data: CameraCheckInRequest,
    current_user: dict = Depends(get_current_user_or_n8n),
):
    """
    Workflow 01: Backend Verification after Face Recognition.
    - Verifies active camera device, active student, class session.
    - Low confidence -> Needs_Review (never records unverified attendance as Present).
    - High confidence -> Confirmed + Check-in movement + emits 'attendance.recorded' to Workflow 00.
    """
    target_date = data.session_date or date.today()

    try:
        with engine.begin() as connection:
            device = connection.execute(
                text("SELECT device_id, is_active FROM attendancedevice WHERE device_id = :device_id"),
                {"device_id": data.device_id},
            ).mappings().first()
            if not device or not device["is_active"]:
                raise HTTPException(status_code=403, detail="Attendance camera device is unrecognized or inactive")

            if data.student_id:
                student = connection.execute(
                    text("SELECT student_id, student_code, class_id, account_status FROM student WHERE student_id = :sid"),
                    {"sid": data.student_id},
                ).mappings().first()
            elif data.student_code:
                student = connection.execute(
                    text("SELECT student_id, student_code, class_id, account_status FROM student WHERE UPPER(student_code) = :code"),
                    {"code": data.student_code.strip().upper()},
                ).mappings().first()
            else:
                raise HTTPException(status_code=422, detail="Provide student_id or student_code")

            if not student or student["account_status"] != "Active" or not student["class_id"]:
                raise HTTPException(status_code=404, detail="Active student with assigned class not found")

            session = connection.execute(
                text("""
                    SELECT session_id FROM attendancesession
                    WHERE class_id = :class_id AND session_date = :sdate AND session_type = 'Daily'
                """),
                {"class_id": student["class_id"], "sdate": target_date},
            ).mappings().first()
            if not session:
                raise HTTPException(status_code=404, detail="No Daily attendance session found for student's class today")

            is_confident = data.confidence_score >= CONFIDENCE_THRESHOLD
            verification_status = "Confirmed" if is_confident else "Needs_Review"

            att = connection.execute(
                text("""
                    INSERT INTO attendance (
                        session_id, student_id, status, verification_status,
                        confidence_score, device_id, captured_image_url, recording_method
                    )
                    VALUES (
                        :session_id, :student_id, 'Pending', :verification_status,
                        :confidence_score, :device_id, :captured_image_url, 'Camera'
                    )
                    ON CONFLICT (session_id, student_id) DO UPDATE SET
                        confidence_score = EXCLUDED.confidence_score,
                        device_id = EXCLUDED.device_id,
                        captured_image_url = COALESCE(EXCLUDED.captured_image_url, attendance.captured_image_url)
                    RETURNING attendance_id, status, verification_status
                """),
                {
                    "session_id": session["session_id"],
                    "student_id": student["student_id"],
                    "verification_status": verification_status,
                    "confidence_score": data.confidence_score,
                    "device_id": data.device_id,
                    "captured_image_url": data.captured_image_url,
                },
            ).mappings().first()

            if not is_confident:
                return {
                    "message": "Low recognition confidence; routed to human review",
                    "verification_status": "Needs_Review",
                    "attendance_id": att["attendance_id"],
                }

            # Confident: record Check-in movement (trigger updates check_in_time & status Present/Late)
            movement = connection.execute(
                text("""
                    INSERT INTO attendancemovement (attendance_id, movement_type, recording_method)
                    VALUES (:attendance_id, 'Check-in', 'Camera')
                    RETURNING movement_id, movement_time
                """),
                {"attendance_id": att["attendance_id"]},
            ).mappings().first()

            updated_att = connection.execute(
                text("SELECT status, check_in_time FROM attendance WHERE attendance_id = :aid"),
                {"aid": att["attendance_id"]},
            ).mappings().first()

            emit_event(
                connection,
                event_type="attendance.recorded",
                entity_type="attendance",
                entity_id=att["attendance_id"],
                payload={
                    "student_id": student["student_id"],
                    "student_code": student["student_code"],
                    "session_id": session["session_id"],
                    "timestamp": str(movement["movement_time"]),
                    "status": updated_att["status"].lower(),
                    "verification_status": "Confirmed",
                    "recording_method": "Camera",
                },
                idempotency_key=f"attendance.recorded:{session['session_id']}:{student['student_id']}:checkin",
            )

        return {
            "message": "Camera check-in confirmed",
            "verification_status": "Confirmed",
            "attendance_id": att["attendance_id"],
            "status": updated_att["status"],
            "check_in_time": updated_att["check_in_time"],
        }
    except DBAPIError as exc:
        handle_database_error(exc)


# =====================================
# MANUAL CHECK-IN / CHECK-OUT
# =====================================

@router.post("/check-in", status_code=201)
def check_in(data: CheckInRequest, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] not in ("Admin", "Teacher"):
        raise HTTPException(status_code=403, detail="Students cannot record attendance movements themselves")

    session = validate_session_student(data.session_id, data.student_id)
    with engine.connect() as connection:
        authorize_student(connection, data.student_id, current_user)

    if session is None:
        raise HTTPException(status_code=404, detail="Session or student not found, or class mismatch")
    if session.session_type != "Daily":
        raise HTTPException(status_code=400, detail="Check-in endpoint is for daily attendance sessions")

    try:
        with engine.begin() as connection:
            connection.execute(
                text("""
                    INSERT INTO attendance (session_id, student_id, status, verification_status, recording_method)
                    VALUES (:session_id, :student_id, 'Pending', 'Confirmed', :recording_method)
                    ON CONFLICT (session_id, student_id) DO NOTHING
                """),
                {"session_id": data.session_id, "student_id": data.student_id, "recording_method": data.recording_method},
            )
            movement = connection.execute(
                text("""
                    INSERT INTO attendancemovement (attendance_id, movement_type, recording_method)
                    SELECT attendance_id, 'Check-in', :recording_method
                    FROM attendance WHERE session_id = :session_id AND student_id = :student_id
                    RETURNING movement_id, attendance_id, movement_type, movement_time, recording_method
                """),
                {"session_id": data.session_id, "student_id": data.student_id, "recording_method": data.recording_method},
            ).fetchone()

            attendance = connection.execute(
                text("SELECT attendance_id, status, check_in_time, check_out_time FROM attendance WHERE session_id = :sid AND student_id = :stid"),
                {"sid": data.session_id, "stid": data.student_id},
            ).fetchone()

            emit_event(
                connection,
                event_type="attendance.recorded",
                entity_type="attendance",
                entity_id=attendance.attendance_id,
                payload={
                    "student_id": data.student_id,
                    "session_id": data.session_id,
                    "timestamp": str(movement.movement_time),
                    "status": attendance.status.lower(),
                    "recording_method": data.recording_method,
                },
            )
        return {
            "message": "Check-in recorded successfully",
            "movement": dict(movement._mapping),
            "attendance": dict(attendance._mapping),
        }
    except DBAPIError as exc:
        handle_database_error(exc)


@router.post("/check-out", status_code=201)
def check_out(data: CheckOutRequest, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] not in ("Admin", "Teacher"):
        raise HTTPException(status_code=403, detail="Students cannot record attendance movements themselves")

    with engine.connect() as connection:
        authorize_student(connection, data.student_id, current_user)
    session = validate_session_student(data.session_id, data.student_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session or student not found, or class mismatch")

    try:
        with engine.begin() as connection:
            movement = connection.execute(
                text("""
                    INSERT INTO attendancemovement (attendance_id, movement_type, recording_method)
                    SELECT attendance_id, 'Check-out', :recording_method
                    FROM attendance WHERE session_id = :session_id AND student_id = :student_id
                    RETURNING movement_id, attendance_id, movement_type, movement_time, recording_method
                """),
                {"session_id": data.session_id, "student_id": data.student_id, "recording_method": data.recording_method},
            ).fetchone()
            if movement is None:
                raise HTTPException(status_code=409, detail="Student has no attendance record. Check-in must happen first.")
            attendance = connection.execute(
                text("SELECT status, check_in_time, check_out_time FROM attendance WHERE session_id = :sid AND student_id = :stid"),
                {"sid": data.session_id, "stid": data.student_id},
            ).fetchone()
        return {
            "message": "Check-out recorded successfully",
            "movement": dict(movement._mapping),
            "attendance": dict(attendance._mapping),
        }
    except DBAPIError as exc:
        handle_database_error(exc)


# =====================================
# WORKFLOW 02: END-OF-DAY ATTENDANCE REVIEW
# =====================================

@router.get("/pending-review")
def get_pending_attendance_review(
    session_date: Optional[date] = Query(default=None),
    class_id: Optional[int] = Query(default=None),
    current_user: dict = Depends(get_current_user_or_n8n),
):
    """Workflow 02: Returns all students without confirmed attendance for the target date."""
    if current_user["account_type"] not in ("Admin", "System"):
        raise HTTPException(status_code=403, detail="Only Admin or automation can view pending review list")

    target_date = session_date or date.today()
    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT
                    s.session_id,
                    s.session_date,
                    s.class_id,
                    st.student_id,
                    st.student_code,
                    st.name AS student_name,
                    a.attendance_id,
                    COALESCE(a.status, 'Pending') AS current_status,
                    COALESCE(a.verification_status, 'Needs_Review') AS verification_status,
                    a.confidence_score,
                    a.captured_image_url
                FROM attendancesession s
                JOIN student st ON st.class_id = s.class_id AND st.account_status = 'Active'
                LEFT JOIN attendance a ON a.session_id = s.session_id AND a.student_id = st.student_id
                WHERE s.session_date = :target_date
                  AND s.session_type = 'Daily'
                  AND (CAST(:class_id AS INTEGER) IS NULL OR s.class_id = :class_id)
                  AND (
                      a.attendance_id IS NULL
                      OR a.verification_status = 'Needs_Review'
                      OR a.status = 'Pending'
                  )
                ORDER BY s.class_id, st.student_id
            """),
            {"target_date": target_date, "class_id": class_id},
        ).mappings().all()
    return {"session_date": target_date, "pending_cases": [dict(r) for r in rows]}


@router.post("/confirm-review")
def confirm_attendance_review(
    payload: ConfirmReviewRequest,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 02: Admin confirms final attendance statuses. Emits 'attendance.absence_confirmed' for Absent students."""
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can confirm end-of-day attendance review")

    confirmed = []
    with engine.begin() as connection:
        for item in payload.reviews:
            row = connection.execute(
                text("""
                    INSERT INTO attendance (
                        session_id, student_id, status, verification_status,
                        recording_method, reviewed_by_admin_id, reviewed_at
                    )
                    VALUES (
                        :session_id, :student_id, :final_status, 'Confirmed',
                        'Manual', :admin_id, CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (session_id, student_id) DO UPDATE SET
                        status = EXCLUDED.status,
                        verification_status = 'Confirmed',
                        reviewed_by_admin_id = EXCLUDED.reviewed_by_admin_id,
                        reviewed_at = CURRENT_TIMESTAMP
                    RETURNING attendance_id, session_id, student_id, status
                """),
                {
                    "session_id": item.session_id,
                    "student_id": item.student_id,
                    "final_status": item.final_status,
                    "admin_id": current_user["user_id"],
                },
            ).mappings().first()

            session_info = connection.execute(
                text("SELECT session_date, class_id FROM attendancesession WHERE session_id = :sid"),
                {"sid": item.session_id},
            ).mappings().first()

            if item.final_status == "Absent":
                emit_event(
                    connection,
                    event_type="attendance.absence_confirmed",
                    entity_type="attendance",
                    entity_id=row["attendance_id"],
                    payload={
                        "student_id": item.student_id,
                        "class_id": session_info["class_id"] if session_info else None,
                        "absence_date": str(session_info["session_date"]) if session_info else None,
                        "session_id": item.session_id,
                        "attendance_id": row["attendance_id"],
                    },
                    idempotency_key=f"attendance.absence_confirmed:{item.session_id}:{item.student_id}",
                )
            confirmed.append(dict(row))

    return {"message": "Attendance review confirmed", "confirmed": confirmed}


# =====================================
# STUDENT HISTORY & MOVEMENTS
# =====================================

@router.get("/students/{student_id}")
def get_student_attendance(student_id: int, current_user: dict = Depends(get_current_user)):
    if get_student(student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found")
    with engine.connect() as connection:
        authorize_student(connection, student_id, current_user)
        result = connection.execute(
            text("""
                SELECT a.attendance_id, a.session_id, a.student_id, a.status,
                       a.verification_status, a.check_in_time, a.check_out_time,
                       a.recording_method, s.session_date, s.session_type
                FROM attendance AS a
                JOIN attendancesession AS s ON s.session_id = a.session_id
                WHERE a.student_id = :student_id
                ORDER BY s.session_date DESC
            """),
            {"student_id": student_id},
        )
        return [dict(row._mapping) for row in result]


@router.get("/students/{student_id}/movements")
def get_student_movements(student_id: int, current_user: dict = Depends(get_current_user)):
    if get_student(student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found")
    with engine.connect() as connection:
        authorize_student(connection, student_id, current_user)
        result = connection.execute(
            text("""
                SELECT m.movement_id, m.movement_type, m.movement_time, m.recording_method,
                       a.attendance_id, a.session_id
                FROM attendancemovement AS m
                JOIN attendance AS a ON a.attendance_id = m.attendance_id
                WHERE a.student_id = :student_id
                ORDER BY m.movement_time DESC, m.movement_id DESC
            """),
            {"student_id": student_id},
        )
        return [dict(row._mapping) for row in result]


@router.get("/current-location/{student_id}")
def get_current_location(student_id: int, session_id: int, current_user: dict = Depends(get_current_user)):
    if get_student(student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found")
    with engine.connect() as connection:
        authorize_student(connection, student_id, current_user)
        movement = connection.execute(
            text("""
                SELECT m.movement_type, m.movement_time
                FROM attendancemovement AS m
                JOIN attendance AS a ON a.attendance_id = m.attendance_id
                WHERE a.student_id = :student_id AND a.session_id = :session_id
                ORDER BY m.movement_time DESC, m.movement_id DESC LIMIT 1
            """),
            {"student_id": student_id, "session_id": session_id},
        ).fetchone()

    if movement is None:
        return {"student_id": student_id, "session_id": session_id, "location": "Unknown"}

    return {
        "student_id": student_id,
        "session_id": session_id,
        "location": "Inside School" if movement.movement_type == "Check-in" else "Outside School",
        "last_movement": movement.movement_type,
        "movement_time": movement.movement_time,
    }


@router.post("/close-session/{session_id}")
def close_attendance_session(session_id: int, current_user: dict = Depends(get_current_user_or_n8n)):
    if current_user["account_type"] not in ("Admin", "System"):
        raise HTTPException(status_code=403, detail="Only Admin or automation can close attendance sessions")
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Attendance session not found")
    if session.session_type != "Daily":
        raise HTTPException(status_code=400, detail="Only daily attendance sessions can be closed")

    with engine.begin() as connection:
        connection.execute(text("SELECT close_daily_attendance(:session_id)"), {"session_id": session_id})
    return {"message": "Daily attendance session prepared for end-of-day review", "session_id": session_id}


# =====================================
# ATTENDANCE DEVICES & POLICIES (Workflow 01)
# =====================================

class DeviceCreate(BaseModel):
    device_id: str = Field(min_length=2, max_length=100)
    device_name: str = Field(min_length=2, max_length=100)
    location: Optional[str] = None
    is_active: bool = True


class PolicyCreate(BaseModel):
    class_id: Optional[int] = None
    school_start_time: time = time(8, 0)
    late_cutoff_time: time = time(8, 15)
    school_end_time: time = time(15, 30)
    effective_from: Optional[date] = None


@router.get("/devices")
def list_attendance_devices(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can view devices")
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT * FROM attendancedevice ORDER BY created_at DESC")).mappings().all()
    return [dict(r) for r in rows]


@router.post("/devices", status_code=201)
def register_attendance_device(body: DeviceCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can register devices")
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO attendancedevice (device_id, device_name, location, is_active)
                VALUES (:did, :dname, :loc, :active)
                ON CONFLICT (device_id) DO UPDATE SET
                    device_name = EXCLUDED.device_name,
                    location = EXCLUDED.location,
                    is_active = EXCLUDED.is_active
                RETURNING *
            """),
            {"did": body.device_id, "dname": body.device_name, "loc": body.location, "active": body.is_active},
        ).mappings().first()
    return dict(row)


@router.get("/policies")
def list_attendance_policies(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can view attendance policies")
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT * FROM attendancepolicy ORDER BY effective_from DESC, policy_id DESC")).mappings().all()
    return [dict(r) for r in rows]


@router.post("/policies", status_code=201)
def create_attendance_policy(body: PolicyCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can create attendance policies")
    if not (body.late_cutoff_time >= body.school_start_time and body.school_end_time > body.late_cutoff_time):
        raise HTTPException(status_code=422, detail="Invalid policy time ordering")
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO attendancepolicy (
                    class_id, school_start_time, late_cutoff_time, school_end_time, effective_from, created_by_admin_id
                )
                VALUES (
                    :cid, :sstart, :lcut, :send, COALESCE(:efrom, CURRENT_DATE), :aid
                )
                RETURNING *
            """),
            {
                "cid": body.class_id,
                "sstart": body.school_start_time,
                "lcut": body.late_cutoff_time,
                "send": body.school_end_time,
                "efrom": body.effective_from,
                "aid": current_user["user_id"],
            },
        ).mappings().first()
    return dict(row)
