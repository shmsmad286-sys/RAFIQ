from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from datetime import date, time
from typing import Literal

from ai_engine import generate_ai_study_plan_for_student
from database import engine
from auth import get_current_user, get_current_user_or_n8n


router = APIRouter(
    prefix="/study-planner",
    tags=["Study Planner"]
)


# ==================================================
# PYDANTIC MODELS
# ==================================================

class StudyPlanCreate(BaseModel):
    student_id: int = Field(gt=0)
    week_start_date: date
    week_end_date: date


class StudyPlanUpdate(BaseModel):
    week_start_date: date | None = None
    week_end_date: date | None = None
    plan_status: Literal["Active", "Completed", "Archived"] | None = None


class RevisionCreate(BaseModel):
    change_reason: str | None = None
    revision_summary: str | None = None


class StudyPlanBlockCreate(BaseModel):
    revision_id: int = Field(gt=0)
    student_task_id: int | None = Field(default=None, gt=0)
    exam_id: int | None = Field(default=None, gt=0)
    activity_title: str = Field(min_length=1)
    activity_type: Literal[
        "Task", "Exam", "Study", "Revision", "Other"
    ]
    scheduled_date: date
    start_time: time
    end_time: time


class StudyPlanBlockUpdate(BaseModel):
    activity_title: str | None = Field(default=None, min_length=1)
    activity_type: Literal[
        "Task", "Exam", "Study", "Revision", "Other"
    ] | None = None
    scheduled_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    status: Literal["Pending", "Completed", "Skipped"] | None = None


class AvailabilityCreate(BaseModel):
    student_id: int = Field(gt=0)
    day_of_week: Literal[
        "Saturday", "Sunday", "Monday", "Tuesday",
        "Wednesday", "Thursday", "Friday"
    ]
    available_from: time
    available_to: time


class AvailabilityUpdate(BaseModel):
    day_of_week: Literal[
        "Saturday", "Sunday", "Monday", "Tuesday",
        "Wednesday", "Thursday", "Friday"
    ] | None = None
    available_from: time | None = None
    available_to: time | None = None


# ==================================================
# BASIC HELPER FUNCTIONS
# ==================================================

def get_study_plan(connection, study_plan_id):
    result = connection.execute(
        text("""
            SELECT *
            FROM studyplan
            WHERE study_plan_id = :study_plan_id
        """),
        {"study_plan_id": study_plan_id}
    )
    row = result.mappings().first()
    return dict(row) if row else None


def get_revision(connection, revision_id):
    result = connection.execute(
        text("""
            SELECT *
            FROM planrevision
            WHERE revision_id = :revision_id
        """),
        {"revision_id": revision_id}
    )
    row = result.mappings().first()
    return dict(row) if row else None


def get_block(connection, block_id):
    result = connection.execute(
        text("""
            SELECT *
            FROM studyplanblock
            WHERE block_id = :block_id
        """),
        {"block_id": block_id}
    )
    row = result.mappings().first()
    return dict(row) if row else None


def handle_database_error(error):
    error_code = getattr(
        getattr(error, "orig", None),
        "sqlstate",
        None
    )

    if error_code == "23503":
        raise HTTPException(
            status_code=409,
            detail="Related record does not exist or is being used"
        )

    if error_code == "23505":
        raise HTTPException(
            status_code=409,
            detail="Duplicate record already exists"
        )

    if error_code == "23514":
        raise HTTPException(
            status_code=400,
            detail="Data violates a database constraint"
        )

    raise HTTPException(
        status_code=400,
        detail="Database operation failed"
    )


def check_time_range(start_time, end_time):
    if end_time <= start_time:
        raise HTTPException(
            status_code=400,
            detail="End time must be after start time"
        )


# ==================================================
# AUTHORIZATION HELPER FUNCTIONS
# ==================================================

def check_student_access(connection, current_user, student_id):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]

    if account_type == "Student":
        if user_id == student_id:
            return
        raise HTTPException(
            status_code=403,
            detail="You can only access your own study planner"
        )

    if account_type == "Teacher":
        assigned_student = connection.execute(
            text("""
                SELECT s.student_id
                FROM student s
                JOIN teachingassignment ta
                    ON s.class_id = ta.class_id
                WHERE s.student_id = :student_id
                AND ta.teacher_id = :teacher_id
                LIMIT 1
            """),
            {
                "student_id": student_id,
                "teacher_id": user_id
            }
        ).first()

        if assigned_student is not None:
            return

        raise HTTPException(
            status_code=403,
            detail="You can only view students in your assigned classes"
        )

    raise HTTPException(
        status_code=403,
        detail="You are not allowed to access the Study Planner"
    )


def check_student_write_permission(current_user, student_id):
    if (
        current_user["account_type"] != "Student"
        or current_user["user_id"] != student_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Only students can manage their own study planner"
        )


def get_plan_for_user(connection, study_plan_id, current_user):
    plan = get_study_plan(connection, study_plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Study plan not found")
    check_student_access(connection, current_user, plan["student_id"])
    return plan


def get_revision_for_user(connection, revision_id, current_user):
    revision = get_revision(connection, revision_id)
    if revision is None:
        raise HTTPException(status_code=404, detail="Revision not found")
    get_plan_for_user(connection, revision["study_plan_id"], current_user)
    return revision


def get_block_for_user(connection, block_id, current_user):
    block = get_block(connection, block_id)
    if block is None:
        raise HTTPException(status_code=404, detail="Block not found")
    get_revision_for_user(connection, block["revision_id"], current_user)
    return block


# ==================================================
# STUDY PLAN ENDPOINTS
# ==================================================

@router.get("/plans")
def get_study_plans(
    student_id: int | None = None,
    current_user: dict = Depends(get_current_user)
):
    with engine.connect() as connection:
        if current_user["account_type"] == "Student":
            query = text("""
                SELECT *
                FROM studyplan
                WHERE student_id = :student_id
                ORDER BY week_start_date DESC
            """)
            params = {"student_id": current_user["user_id"]}

        elif current_user["account_type"] == "Teacher":
            query = text("""
                SELECT DISTINCT sp.*
                FROM studyplan sp
                JOIN student s
                    ON sp.student_id = s.student_id
                JOIN teachingassignment ta
                    ON s.class_id = ta.class_id
                WHERE ta.teacher_id = :teacher_id
                AND (
                    CAST(:student_id AS INTEGER) IS NULL
                    OR sp.student_id = :student_id
                )
                ORDER BY sp.week_start_date DESC
            """)
            params = {
                "teacher_id": current_user["user_id"],
                "student_id": student_id
            }
        else:
            raise HTTPException(
                status_code=403,
                detail="You are not allowed to access the Study Planner"
            )

        result = connection.execute(query, params)
        return [dict(row) for row in result.mappings().all()]


@router.get("/plans/{study_plan_id}")
def get_study_plan_details(
    study_plan_id: int,
    current_user: dict = Depends(get_current_user)
):
    with engine.connect() as connection:
        plan = get_plan_for_user(connection, study_plan_id, current_user)

        revisions_result = connection.execute(
            text("""
                SELECT *
                FROM planrevision
                WHERE study_plan_id = :study_plan_id
                ORDER BY revision_number
            """),
            {"study_plan_id": study_plan_id}
        )
        revisions = [dict(row) for row in revisions_result.mappings().all()]

        blocks_result = connection.execute(
            text("""
                SELECT b.*
                FROM studyplanblock b
                JOIN planrevision r
                    ON b.revision_id = r.revision_id
                WHERE r.study_plan_id = :study_plan_id
                ORDER BY b.scheduled_date, b.start_time
            """),
            {"study_plan_id": study_plan_id}
        )
        blocks = [dict(row) for row in blocks_result.mappings().all()]

    return {
        "study_plan": plan,
        "revisions": revisions,
        "blocks": blocks
    }


@router.post("/plans", status_code=201)
def create_study_plan(
    plan: StudyPlanCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can create their own study plans")

    student_id = current_user["user_id"]
    if plan.week_end_date < plan.week_start_date:
        raise HTTPException(status_code=400, detail="Week end date must be after or equal to start date")

    try:
        with engine.begin() as connection:
            student = connection.execute(
                text("SELECT student_id FROM student WHERE student_id = :student_id"),
                {"student_id": student_id}
            ).first()

            if student is None:
                raise HTTPException(status_code=404, detail="Student not found")

            study_plan_id = connection.execute(
                text("""
                    INSERT INTO studyplan (student_id, week_start_date, week_end_date)
                    VALUES (:student_id, :week_start_date, :week_end_date)
                    RETURNING study_plan_id
                """),
                {
                    "student_id": student_id,
                    "week_start_date": plan.week_start_date,
                    "week_end_date": plan.week_end_date
                }
            ).scalar_one()

            revision_id = connection.execute(
                text("""
                    INSERT INTO planrevision (
                        study_plan_id, revision_number, change_reason, revision_summary
                    )
                    VALUES (
                        :study_plan_id, 1, 'Initial plan', 'Initial study plan created'
                    )
                    RETURNING revision_id
                """),
                {"study_plan_id": study_plan_id}
            ).scalar_one()

            new_plan = get_study_plan(connection, study_plan_id)
            new_revision = get_revision(connection, revision_id)

        return {
            "message": "Study plan created successfully",
            "study_plan": new_plan,
            "initial_revision": new_revision
        }

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while creating study plan")


@router.patch("/plans/{study_plan_id}")
def update_study_plan(
    study_plan_id: int,
    plan: StudyPlanUpdate,
    current_user: dict = Depends(get_current_user)
):
    data = plan.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="No data provided for update")
    if any(value is None for value in data.values()):
        raise HTTPException(status_code=422, detail="Study plan fields cannot be null")

    try:
        with engine.begin() as connection:
            current_plan = get_study_plan(connection, study_plan_id)
            if current_plan is None:
                raise HTTPException(status_code=404, detail="Study plan not found")

            check_student_write_permission(current_user, current_plan["student_id"])

            new_start = data.get("week_start_date", current_plan["week_start_date"])
            new_end = data.get("week_end_date", current_plan["week_end_date"])
            if new_end < new_start:
                raise HTTPException(status_code=400, detail="Week end date must be after or equal to start date")

            result = connection.execute(
                text("""
                    UPDATE studyplan
                    SET week_start_date = :week_start_date,
                        week_end_date = :week_end_date,
                        plan_status = :plan_status,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE study_plan_id = :study_plan_id
                    RETURNING *
                """),
                {
                    "study_plan_id": study_plan_id,
                    "week_start_date": new_start,
                    "week_end_date": new_end,
                    "plan_status": data.get("plan_status", current_plan["plan_status"])
                }
            )
            updated_plan = dict(result.mappings().first())

        return {"message": "Study plan updated successfully", "study_plan": updated_plan}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while updating study plan")


@router.delete("/plans/{study_plan_id}")
def delete_study_plan(
    study_plan_id: int,
    current_user: dict = Depends(get_current_user)
):
    try:
        with engine.begin() as connection:
            current_plan = get_study_plan(connection, study_plan_id)
            if current_plan is None:
                raise HTTPException(status_code=404, detail="Study plan not found")

            check_student_write_permission(current_user, current_plan["student_id"])

            deleted = connection.execute(
                text("DELETE FROM studyplan WHERE study_plan_id = :study_plan_id RETURNING study_plan_id"),
                {"study_plan_id": study_plan_id}
            ).first()

        return {"message": "Study plan deleted successfully", "study_plan_id": deleted.study_plan_id}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while deleting study plan")


# ==================================================
# PLAN REVISION ENDPOINTS
# ==================================================

@router.get("/plans/{study_plan_id}/revisions")
def get_plan_revisions(
    study_plan_id: int,
    current_user: dict = Depends(get_current_user)
):
    with engine.connect() as connection:
        get_plan_for_user(connection, study_plan_id, current_user)
        result = connection.execute(
            text("""
                SELECT *
                FROM planrevision
                WHERE study_plan_id = :study_plan_id
                ORDER BY revision_number
            """),
            {"study_plan_id": study_plan_id}
        )
        return [dict(row) for row in result.mappings().all()]


@router.post("/plans/{study_plan_id}/revisions", status_code=201)
def create_revision(
    study_plan_id: int,
    revision: RevisionCreate,
    current_user: dict = Depends(get_current_user)
):
    try:
        with engine.begin() as connection:
            plan = get_study_plan(connection, study_plan_id)
            if plan is None:
                raise HTTPException(status_code=404, detail="Study plan not found")

            check_student_write_permission(current_user, plan["student_id"])

            last_revision = connection.execute(
                text("SELECT MAX(revision_number) FROM planrevision WHERE study_plan_id = :study_plan_id"),
                {"study_plan_id": study_plan_id}
            ).scalar()
            next_number = (last_revision or 0) + 1

            revision_id = connection.execute(
                text("""
                    INSERT INTO planrevision (
                        study_plan_id, revision_number, change_reason, revision_summary
                    )
                    VALUES (
                        :study_plan_id, :revision_number, :change_reason, :revision_summary
                    )
                    RETURNING revision_id
                """),
                {
                    "study_plan_id": study_plan_id,
                    "revision_number": next_number,
                    "change_reason": revision.change_reason,
                    "revision_summary": revision.revision_summary
                }
            ).scalar_one()

            new_revision = get_revision(connection, revision_id)

        return {"message": "Revision created successfully", "revision": new_revision}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while creating revision")


# ==================================================
# STUDY PLAN BLOCK ENDPOINTS
# ==================================================

@router.get("/plans/{study_plan_id}/blocks")
def get_plan_blocks(
    study_plan_id: int,
    current_user: dict = Depends(get_current_user)
):
    with engine.connect() as connection:
        get_plan_for_user(connection, study_plan_id, current_user)
        result = connection.execute(
            text("""
                SELECT b.*
                FROM studyplanblock b
                JOIN planrevision r
                    ON b.revision_id = r.revision_id
                WHERE r.study_plan_id = :study_plan_id
                ORDER BY b.scheduled_date, b.start_time
            """),
            {"study_plan_id": study_plan_id}
        )
        return [dict(row) for row in result.mappings().all()]


@router.post("/blocks", status_code=201)
def create_block(
    block: StudyPlanBlockCreate,
    current_user: dict = Depends(get_current_user)
):
    if block.student_task_id is not None and block.exam_id is not None:
        raise HTTPException(status_code=400, detail="A block cannot contain both a student task and an exam")
    if block.activity_type == "Task" and block.student_task_id is None:
        raise HTTPException(status_code=400, detail="Task activity requires student_task_id")
    if block.activity_type == "Exam" and block.exam_id is None:
        raise HTTPException(status_code=400, detail="Exam activity requires exam_id")

    check_time_range(block.start_time, block.end_time)

    try:
        with engine.begin() as connection:
            revision = get_revision(connection, block.revision_id)
            if revision is None:
                raise HTTPException(status_code=404, detail="Revision not found")

            plan = get_study_plan(connection, revision["study_plan_id"])
            if plan is None:
                raise HTTPException(status_code=404, detail="Study plan not found")

            check_student_write_permission(current_user, plan["student_id"])

            if not (plan["week_start_date"] <= block.scheduled_date <= plan["week_end_date"]):
                raise HTTPException(status_code=400, detail="Scheduled date must be inside the study plan week")

            if block.student_task_id is not None:
                task = connection.execute(
                    text("""
                        SELECT student_task_id
                        FROM studenttask
                        WHERE student_task_id = :student_task_id AND student_id = :student_id
                    """),
                    {"student_task_id": block.student_task_id, "student_id": plan["student_id"]}
                ).first()
                if task is None:
                    raise HTTPException(status_code=400, detail="Student task does not belong to this student")

            if block.exam_id is not None:
                exam = connection.execute(
                    text("""
                        SELECT e.exam_id
                        FROM exam e
                        JOIN teachingassignment ta ON e.teaching_assignment_id = ta.teaching_assignment_id
                        JOIN student s ON s.class_id = ta.class_id
                        WHERE e.exam_id = :exam_id AND s.student_id = :student_id
                    """),
                    {"exam_id": block.exam_id, "student_id": plan["student_id"]}
                ).first()
                if exam is None:
                    raise HTTPException(status_code=400, detail="Exam is not assigned to this student's class")

            overlap = connection.execute(
                text("""
                    SELECT block_id
                    FROM studyplanblock
                    WHERE revision_id = :revision_id
                    AND scheduled_date = :scheduled_date
                    AND start_time < :end_time
                    AND end_time > :start_time
                """),
                {
                    "revision_id": block.revision_id,
                    "scheduled_date": block.scheduled_date,
                    "start_time": block.start_time,
                    "end_time": block.end_time
                }
            ).first()
            if overlap:
                raise HTTPException(status_code=409, detail="This time overlaps with another block")

            block_id = connection.execute(
                text("""
                    INSERT INTO studyplanblock (
                        revision_id, student_task_id, exam_id, activity_title,
                        activity_type, scheduled_date, start_time, end_time
                    )
                    VALUES (
                        :revision_id, :student_task_id, :exam_id, :activity_title,
                        :activity_type, :scheduled_date, :start_time, :end_time
                    )
                    RETURNING block_id
                """),
                {
                    "revision_id": block.revision_id,
                    "student_task_id": block.student_task_id,
                    "exam_id": block.exam_id,
                    "activity_title": block.activity_title,
                    "activity_type": block.activity_type,
                    "scheduled_date": block.scheduled_date,
                    "start_time": block.start_time,
                    "end_time": block.end_time
                }
            ).scalar_one()

            new_block = get_block(connection, block_id)

        return {"message": "Study plan block created successfully", "block": new_block}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while creating block")


@router.get("/blocks/{block_id}")
def get_block_details(
    block_id: int,
    current_user: dict = Depends(get_current_user)
):
    with engine.connect() as connection:
        block = get_block_for_user(connection, block_id, current_user)
    return block


@router.patch("/blocks/{block_id}")
def update_block(
    block_id: int,
    block: StudyPlanBlockUpdate,
    current_user: dict = Depends(get_current_user)
):
    data = block.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="No data provided for update")
    if any(value is None for value in data.values()):
        raise HTTPException(status_code=422, detail="Block fields cannot be null")

    try:
        with engine.begin() as connection:
            current = get_block(connection, block_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Block not found")

            revision = get_revision(connection, current["revision_id"])
            if revision is None:
                raise HTTPException(status_code=404, detail="Revision not found")

            plan = get_study_plan(connection, revision["study_plan_id"])
            if plan is None:
                raise HTTPException(status_code=404, detail="Study plan not found")

            check_student_write_permission(current_user, plan["student_id"])

            new_start = data.get("start_time", current["start_time"])
            new_end = data.get("end_time", current["end_time"])
            check_time_range(new_start, new_end)

            new_date = data.get("scheduled_date", current["scheduled_date"])
            if not (plan["week_start_date"] <= new_date <= plan["week_end_date"]):
                raise HTTPException(status_code=400, detail="Scheduled date must be inside the study plan week")

            overlap = connection.execute(
                text("""
                    SELECT block_id
                    FROM studyplanblock
                    WHERE revision_id = :revision_id
                    AND scheduled_date = :scheduled_date
                    AND block_id <> :block_id
                    AND start_time < :end_time
                    AND end_time > :start_time
                """),
                {
                    "revision_id": current["revision_id"],
                    "scheduled_date": new_date,
                    "block_id": block_id,
                    "start_time": new_start,
                    "end_time": new_end
                }
            ).first()
            if overlap:
                raise HTTPException(status_code=409, detail="This time overlaps with another block")

            result = connection.execute(
                text("""
                    UPDATE studyplanblock
                    SET activity_title = :activity_title,
                        activity_type = :activity_type,
                        scheduled_date = :scheduled_date,
                        start_time = :start_time,
                        end_time = :end_time,
                        status = :status
                    WHERE block_id = :block_id
                    RETURNING *
                """),
                {
                    "block_id": block_id,
                    "activity_title": data.get("activity_title", current["activity_title"]),
                    "activity_type": data.get("activity_type", current["activity_type"]),
                    "scheduled_date": new_date,
                    "start_time": new_start,
                    "end_time": new_end,
                    "status": data.get("status", current["status"])
                }
            )
            updated_block = dict(result.mappings().first())

        return {"message": "Block updated successfully", "block": updated_block}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while updating block")


@router.delete("/blocks/{block_id}")
def delete_block(
    block_id: int,
    current_user: dict = Depends(get_current_user)
):
    try:
        with engine.begin() as connection:
            current = get_block(connection, block_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Block not found")

            revision = get_revision(connection, current["revision_id"])
            if revision is None:
                raise HTTPException(status_code=404, detail="Revision not found")

            plan = get_study_plan(connection, revision["study_plan_id"])
            if plan is None:
                raise HTTPException(status_code=404, detail="Study plan not found")

            check_student_write_permission(current_user, plan["student_id"])

            deleted = connection.execute(
                text("DELETE FROM studyplanblock WHERE block_id = :block_id RETURNING block_id"),
                {"block_id": block_id}
            ).first()

        return {"message": "Block deleted successfully", "block_id": deleted.block_id}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while deleting block")


# ==================================================
# STUDENT AVAILABILITY ENDPOINTS
# ==================================================

@router.get("/availability/{student_id}")
def get_student_availability(
    student_id: int,
    current_user: dict = Depends(get_current_user)
):
    with engine.connect() as connection:
        student = connection.execute(
            text("SELECT student_id FROM student WHERE student_id = :student_id"),
            {"student_id": student_id}
        ).first()
        if student is None:
            raise HTTPException(status_code=404, detail="Student not found")

        check_student_access(connection, current_user, student_id)

        result = connection.execute(
            text("""
                SELECT *
                FROM studentavailability
                WHERE student_id = :student_id
                ORDER BY
                    CASE day_of_week
                        WHEN 'Saturday' THEN 1
                        WHEN 'Sunday' THEN 2
                        WHEN 'Monday' THEN 3
                        WHEN 'Tuesday' THEN 4
                        WHEN 'Wednesday' THEN 5
                        WHEN 'Thursday' THEN 6
                        WHEN 'Friday' THEN 7
                    END,
                    available_from
            """),
            {"student_id": student_id}
        )
        return [dict(row) for row in result.mappings().all()]


@router.post("/availability", status_code=201)
def create_availability(
    availability: AvailabilityCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can manage their availability")

    student_id = current_user["user_id"]
    check_time_range(availability.available_from, availability.available_to)

    try:
        with engine.begin() as connection:
            student = connection.execute(
                text("SELECT student_id FROM student WHERE student_id = :student_id"),
                {"student_id": student_id}
            ).first()
            if student is None:
                raise HTTPException(status_code=404, detail="Student not found")

            result = connection.execute(
                text("""
                    INSERT INTO studentavailability (
                        student_id, day_of_week, available_from, available_to
                    )
                    VALUES (
                        :student_id, :day_of_week, :available_from, :available_to
                    )
                    RETURNING *
                """),
                {
                    "student_id": student_id,
                    "day_of_week": availability.day_of_week,
                    "available_from": availability.available_from,
                    "available_to": availability.available_to
                }
            )
            new_availability = dict(result.mappings().first())

        return {"message": "Availability created successfully", "availability": new_availability}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while creating availability")


@router.patch("/availability/{availability_id}")
def update_availability(
    availability_id: int,
    availability: AvailabilityUpdate,
    current_user: dict = Depends(get_current_user)
):
    data = availability.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="No data provided for update")
    if any(value is None for value in data.values()):
        raise HTTPException(status_code=422, detail="Availability fields cannot be null")

    try:
        with engine.begin() as connection:
            current_row = connection.execute(
                text("SELECT * FROM studentavailability WHERE availability_id = :availability_id"),
                {"availability_id": availability_id}
            ).mappings().first()
            if current_row is None:
                raise HTTPException(status_code=404, detail="Availability not found")

            current = dict(current_row)
            check_student_write_permission(current_user, current["student_id"])

            new_from = data.get("available_from", current["available_from"])
            new_to = data.get("available_to", current["available_to"])
            check_time_range(new_from, new_to)

            result = connection.execute(
                text("""
                    UPDATE studentavailability
                    SET day_of_week = :day_of_week,
                        available_from = :available_from,
                        available_to = :available_to
                    WHERE availability_id = :availability_id
                    RETURNING *
                """),
                {
                    "availability_id": availability_id,
                    "day_of_week": data.get("day_of_week", current["day_of_week"]),
                    "available_from": new_from,
                    "available_to": new_to
                }
            )
            updated = dict(result.mappings().first())

        return {"message": "Availability updated successfully", "availability": updated}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while updating availability")


@router.delete("/availability/{availability_id}")
def delete_availability(
    availability_id: int,
    current_user: dict = Depends(get_current_user)
):
    try:
        with engine.begin() as connection:
            current_row = connection.execute(
                text("SELECT * FROM studentavailability WHERE availability_id = :availability_id"),
                {"availability_id": availability_id}
            ).mappings().first()
            if current_row is None:
                raise HTTPException(status_code=404, detail="Availability not found")

            current = dict(current_row)
            check_student_write_permission(current_user, current["student_id"])

            deleted = connection.execute(
                text("DELETE FROM studentavailability WHERE availability_id = :availability_id RETURNING availability_id"),
                {"availability_id": availability_id}
            ).first()

        return {"message": "Availability deleted successfully", "availability_id": deleted.availability_id}

    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while deleting availability")


# ==================================================
# WORKFLOW 06: GEMINI AI SMART STUDY PLANNER
# ==================================================

class AIPlanRequest(BaseModel):
    week_start_date: date
    week_end_date: date


@router.post("/request-ai-plan", status_code=201)
def request_ai_study_plan(
    body: AIPlanRequest,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 06: Generates an AI Study Plan immediately using Gemini API."""
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can request AI study plans")

    if body.week_end_date < body.week_start_date:
        raise HTTPException(status_code=400, detail="week_end_date must be >= week_start_date")

    try:
        plan_result = generate_ai_study_plan_for_student(
            student_id=current_user["user_id"],
            week_start_date=body.week_start_date,
            week_end_date=body.week_end_date,
        )
        return {
            "message": "AI study plan generated successfully",
            "generated_by": "Gemini AI",
            **plan_result,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate AI study plan: {str(exc)}")


@router.get("/agent-context/{student_id}")
def get_study_planner_agent_context(
    student_id: int,
    current_user: dict = Depends(get_current_user_or_n8n),
):
    """Workflow 06: Provides all AI Agent context data (tasks, exams, timetable, availability, progress, previous plan)."""
    if current_user["account_type"] == "Student" and current_user["user_id"] != student_id:
        raise HTTPException(status_code=403, detail="Access denied")

    with engine.connect() as connection:
        tasks = [dict(r) for r in connection.execute(text("""
            SELECT st.student_task_id, st.status, a.title, a.due_date, a.priority, ta.subject_id
            FROM studenttask st
            JOIN assignment a ON a.assignment_id = st.assignment_id
            JOIN teachingassignment ta ON ta.teaching_assignment_id = a.teaching_assignment_id
            WHERE st.student_id = :sid AND st.status <> 'Completed'
            ORDER BY a.due_date ASC
        """), {"sid": student_id}).mappings().all()]

        exams = [dict(r) for r in connection.execute(text("""
            SELECT e.exam_id, e.exam_title, e.exam_date, e.start_time, e.duration, ta.subject_id
            FROM exam e
            JOIN teachingassignment ta ON ta.teaching_assignment_id = e.teaching_assignment_id
            JOIN student s ON s.class_id = ta.class_id
            WHERE s.student_id = :sid AND e.exam_date >= CURRENT_DATE
            ORDER BY e.exam_date ASC
        """), {"sid": student_id}).mappings().all()]

        timetable = [dict(r) for r in connection.execute(text("""
            SELECT cs.day_of_week, cs.start_time, cs.end_time, cs.room, sub.subject_name
            FROM classschedule cs
            JOIN teachingassignment ta ON ta.teaching_assignment_id = cs.teaching_assignment_id
            JOIN subject sub ON sub.subject_id = ta.subject_id
            JOIN student s ON s.class_id = ta.class_id
            WHERE s.student_id = :sid
        """), {"sid": student_id}).mappings().all()]

        availability = [dict(r) for r in connection.execute(text("""
            SELECT day_of_week, available_from, available_to
            FROM studentavailability WHERE student_id = :sid
        """), {"sid": student_id}).mappings().all()]

        previous_plan = connection.execute(text("""
            SELECT * FROM studyplan WHERE student_id = :sid ORDER BY week_start_date DESC LIMIT 1
        """), {"sid": student_id}).mappings().first()

        latest_snapshot = connection.execute(text("""
            SELECT * FROM performancesnapshot WHERE student_id = :sid ORDER BY period_end DESC LIMIT 1
        """), {"sid": student_id}).mappings().first()

    return {
        "student_id": student_id,
        "tasks": tasks,
        "exams": exams,
        "timetable": timetable,
        "availability": availability,
        "previous_plan": dict(previous_plan) if previous_plan else None,
        "student_progress": dict(latest_snapshot) if latest_snapshot else None,
    }


@router.post("/plans/{study_plan_id}/approve")
def approve_study_plan(
    study_plan_id: int,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 06: Student approves draft plan."""
    with engine.begin() as connection:
        plan = get_study_plan(connection, study_plan_id)
        if not plan:
            raise HTTPException(status_code=404, detail="Study plan not found")
        check_student_write_permission(current_user, plan["student_id"])

        updated = connection.execute(
            text("""
                UPDATE studyplan
                SET approval_status = 'Approved', approved_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE study_plan_id = :pid
                RETURNING *
            """),
            {"pid": study_plan_id},
        ).mappings().first()

    return {"message": "Study plan approved", "study_plan": dict(updated)}