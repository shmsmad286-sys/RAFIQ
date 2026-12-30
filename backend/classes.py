
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from datetime import time
from typing import Literal, Optional

from database import engine
from auth import get_current_user, require_admin


router = APIRouter(
    prefix="/classes",
    tags=["Classes"]
)


# =========================
# Pydantic Models
# =========================

class ClassCreate(BaseModel):
    class_name: str = Field(min_length=2, max_length=100)
    grade_level: str = Field(min_length=1, max_length=50)
    section: Optional[str] = Field(default=None, max_length=20)


class ClassUpdate(BaseModel):
    class_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    grade_level: Optional[str] = Field(default=None, min_length=1, max_length=50)
    section: Optional[str] = Field(default=None, max_length=20)


# =========================
# Helper Functions
# =========================

def get_class_query_for_user(current_user: dict):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]

    if account_type == "Admin":
        return """
            SELECT c.class_id, c.class_name, c.grade_level, c.section
            FROM class c
        """, {}

    elif account_type == "Teacher":
        return """
            SELECT DISTINCT c.class_id, c.class_name,
                            c.grade_level, c.section
            FROM class c
            JOIN teachingassignment ta
                ON ta.class_id = c.class_id
            WHERE ta.teacher_id = :user_id
        """, {"user_id": user_id}

    elif account_type == "Student":
        return """
            SELECT c.class_id, c.class_name, c.grade_level, c.section
            FROM class c
            JOIN student s
                ON s.class_id = c.class_id
            WHERE s.student_id = :user_id
        """, {"user_id": user_id}

    else:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to access classes"
        )


def find_class(class_id: int):
    query = text("""
        SELECT class_id, class_name, grade_level, section
        FROM class
        WHERE class_id = :class_id
    """)

    with engine.connect() as connection:
        result = connection.execute(
            query,
            {"class_id": class_id}
        )

        return result.fetchone()


def check_class_access(class_id: int, current_user: dict):
    query, values = get_class_query_for_user(current_user)

    query += " AND c.class_id = :class_id" if current_user["account_type"] != "Admin" else " WHERE c.class_id = :class_id"

    values["class_id"] = class_id

    with engine.connect() as connection:
        result = connection.execute(text(query), values)
        class_data = result.fetchone()

    if class_data is None:
        raise HTTPException(
            status_code=404,
            detail="Class not found or you do not have access to it"
        )

    return class_data


# =========================
# GET: All Classes
# =========================

@router.get("/")
def get_classes(
    current_user: dict = Depends(get_current_user)
):
    query, values = get_class_query_for_user(current_user)

    query += " ORDER BY c.class_id"

    with engine.connect() as connection:
        result = connection.execute(text(query), values)

        classes = [
            dict(row._mapping)
            for row in result
        ]

    return classes


# =========================
# GET: Class By ID
# =========================

@router.get("/{class_id}")
def get_class(
    class_id: int,
    current_user: dict = Depends(get_current_user)
):
    class_data = check_class_access(class_id, current_user)

    return dict(class_data._mapping)


# =========================
# POST: Create Class (Admin Only)
# =========================

@router.post("/", status_code=201)
def create_class(
    class_data: ClassCreate,
    current_user: dict = Depends(require_admin)
):
    query = text("""
        INSERT INTO class
        (class_name, grade_level, section)
        VALUES
        (:class_name, :grade_level, :section)
        RETURNING class_id, class_name, grade_level, section
    """)

    values = {
        "class_name": class_data.class_name,
        "grade_level": class_data.grade_level,
        "section": class_data.section
    }

    try:
        with engine.begin() as connection:
            result = connection.execute(query, values)
            new_class = result.fetchone()

        return dict(new_class._mapping)

    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Cannot create class because of a database constraint"
        )


# =========================
# PATCH: Update Class (Admin Only)
# =========================

@router.patch("/{class_id}")
def update_class(
    class_id: int,
    class_data: ClassUpdate,
    current_user: dict = Depends(require_admin)
):
    existing_class = find_class(class_id)

    if existing_class is None:
        raise HTTPException(
            status_code=404,
            detail="Class not found"
        )

    update_data = class_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No data provided for update"
        )

    allowed_columns = {
        "class_name",
        "grade_level",
        "section"
    }

    if not set(update_data).issubset(allowed_columns):
        raise HTTPException(
            status_code=400,
            detail="Invalid update fields"
        )

    set_clause = ", ".join(
        f"{column} = :{column}"
        for column in update_data
    )

    query = text(f"""
        UPDATE class
        SET {set_clause}
        WHERE class_id = :class_id
        RETURNING class_id, class_name, grade_level, section
    """)

    update_data["class_id"] = class_id

    try:
        with engine.begin() as connection:
            result = connection.execute(query, update_data)
            updated_class = result.fetchone()

        return dict(updated_class._mapping)

    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Cannot update class because of a database constraint"
        )


# =========================
# DELETE: Delete Class (Admin Only)
# =========================

@router.delete("/{class_id}")
def delete_class(
    class_id: int,
    current_user: dict = Depends(require_admin)
):
    query = text("""
        DELETE FROM class
        WHERE class_id = :class_id
        RETURNING class_id
    """)

    try:
        with engine.begin() as connection:
            result = connection.execute(
                query,
                {"class_id": class_id}
            )

            deleted_class = result.fetchone()

        if deleted_class is None:
            raise HTTPException(
                status_code=404,
                detail="Class not found"
            )

        return {
            "message": "Class deleted successfully",
            "class_id": deleted_class.class_id
        }

    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this class because students or other records are linked to it"
        )


# =========================
# TIMETABLE / CLASS SCHEDULE (Workflows 05 & 06)
# =========================

class ClassScheduleCreate(BaseModel):
    teaching_assignment_id: int = Field(gt=0)
    day_of_week: Literal["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    start_time: time
    end_time: time
    room: Optional[str] = Field(default=None, max_length=50)


@router.get("/{class_id}/schedule")
def get_class_schedule(class_id: int, current_user: dict = Depends(get_current_user)):
    check_class_access(class_id, current_user)
    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT cs.schedule_id, cs.teaching_assignment_id, cs.day_of_week,
                       cs.start_time, cs.end_time, cs.room,
                       sub.subject_name, t.name AS teacher_name
                FROM classschedule cs
                JOIN teachingassignment ta ON ta.teaching_assignment_id = cs.teaching_assignment_id
                JOIN subject sub ON sub.subject_id = ta.subject_id
                JOIN teacher t ON t.teacher_id = ta.teacher_id
                WHERE ta.class_id = :cid
                ORDER BY cs.day_of_week, cs.start_time
            """),
            {"cid": class_id},
        ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/{class_id}/schedule", status_code=201)
def create_class_schedule(
    class_id: int,
    body: ClassScheduleCreate,
    current_user: dict = Depends(require_admin),
):
    if body.end_time <= body.start_time:
        raise HTTPException(status_code=400, detail="end_time must be after start_time")

    with engine.begin() as connection:
        ta = connection.execute(
            text("SELECT 1 FROM teachingassignment WHERE teaching_assignment_id = :ta_id AND class_id = :cid"),
            {"ta_id": body.teaching_assignment_id, "cid": class_id},
        ).first()
        if not ta:
            raise HTTPException(status_code=404, detail="Teaching assignment not found for this class")

        row = connection.execute(
            text("""
                INSERT INTO classschedule (teaching_assignment_id, day_of_week, start_time, end_time, room)
                VALUES (:ta_id, :dow, :stime, :etime, :room)
                RETURNING *
            """),
            {
                "ta_id": body.teaching_assignment_id,
                "dow": body.day_of_week,
                "stime": body.start_time,
                "etime": body.end_time,
                "room": body.room,
            },
        ).mappings().first()
    return dict(row)


@router.delete("/schedule/{schedule_id}")
def delete_class_schedule(schedule_id: int, current_user: dict = Depends(require_admin)):
    with engine.begin() as connection:
        deleted = connection.execute(
            text("DELETE FROM classschedule WHERE schedule_id = :sid RETURNING schedule_id"),
            {"sid": schedule_id},
        ).fetchone()
        if not deleted:
            raise HTTPException(status_code=404, detail="Schedule entry not found")
    return {"message": "Schedule deleted", "schedule_id": schedule_id}
