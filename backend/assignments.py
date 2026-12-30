from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from auth import get_current_user, get_current_user_or_n8n
from database import engine
from events import emit_event

router = APIRouter(prefix="/assignments", tags=["Assignments"])


class AssignmentCreate(BaseModel):
    teaching_assignment_id: int = Field(gt=0)
    lesson_id: Optional[int] = Field(default=None, gt=0)
    title: str = Field(min_length=1)
    description: str | None = None
    attachment_url: str | None = None
    assigned_date: date
    due_date: date
    max_score: Decimal | None = Field(default=None, ge=0)
    priority: Literal["Low", "Normal", "High"] = "Normal"
    distribution_type: Literal["Whole_Class", "Selected_Students"]
    selected_student_ids: list[int] | None = None

    @field_validator("selected_student_ids")
    @classmethod
    def validate_student_ids(cls, value):
        if value is not None:
            if any(student_id <= 0 for student_id in value):
                raise ValueError("Student IDs must be positive")
            if len(value) != len(set(value)):
                raise ValueError("Duplicate student IDs are not allowed")
        return value


class AssignmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1)
    description: str | None = None
    attachment_url: str | None = None
    assigned_date: date | None = None
    due_date: date | None = None
    max_score: Decimal | None = Field(default=None, ge=0)
    priority: Literal["Low", "Normal", "High"] | None = None


class SubmissionCreate(BaseModel):
    file_url: str = Field(min_length=1)


class SubmissionGrade(BaseModel):
    grade: Decimal = Field(ge=0)
    teacher_feedback: Optional[str] = None


def get_assignment_by_id(connection, assignment_id: int):
    result = connection.execute(
        text("""
            SELECT assignment_id, teaching_assignment_id, lesson_id, title, description,
                   attachment_url, assigned_date, due_date, max_score, distribution_type, priority
            FROM assignment
            WHERE assignment_id = :assignment_id
        """),
        {"assignment_id": assignment_id},
    )
    row = result.mappings().first()
    return dict(row) if row else None


def handle_database_error(error):
    error_code = getattr(getattr(error, "orig", None), "sqlstate", None)
    if error_code == "23503":
        raise HTTPException(status_code=409, detail="Related record does not exist or is being used")
    if error_code == "23505":
        raise HTTPException(status_code=409, detail="Duplicate record")
    raise HTTPException(status_code=400, detail="Database operation failed")


def authorize_assignment(connection, assignment, user, manage=False):
    account_type = user["account_type"]
    user_id = user["user_id"]

    if account_type in ("Admin", "System"):
        return
    if account_type == "Teacher":
        allowed = connection.execute(
            text("SELECT 1 FROM teachingassignment WHERE teaching_assignment_id = :ta_id AND teacher_id = :teacher_id"),
            {"ta_id": assignment["teaching_assignment_id"], "teacher_id": user_id},
        ).first()
        if allowed:
            return
        raise HTTPException(status_code=403, detail="You are not assigned to this class/subject")
    if account_type == "Student" and not manage:
        allowed = connection.execute(
            text("SELECT 1 FROM studenttask WHERE assignment_id = :aid AND student_id = :sid"),
            {"aid": assignment["assignment_id"], "sid": user_id},
        ).first()
        if allowed:
            return
        raise HTTPException(status_code=403, detail="You can only access your own assignments")
    raise HTTPException(status_code=403, detail="Not authorized")


@router.get("/")
def get_assignments(current_user: dict = Depends(get_current_user_or_n8n)):
    with engine.connect() as connection:
        if current_user["account_type"] in ("Admin", "System"):
            result = connection.execute(text("""
                SELECT assignment_id, teaching_assignment_id, lesson_id, title, description,
                       attachment_url, assigned_date, due_date, max_score, distribution_type, priority
                FROM assignment ORDER BY assignment_id
            """))
        elif current_user["account_type"] == "Teacher":
            result = connection.execute(
                text("""
                    SELECT a.assignment_id, a.teaching_assignment_id, a.lesson_id, a.title, a.description,
                           a.attachment_url, a.assigned_date, a.due_date, a.max_score, a.distribution_type, a.priority
                    FROM assignment a
                    JOIN teachingassignment ta ON ta.teaching_assignment_id = a.teaching_assignment_id
                    WHERE ta.teacher_id = :user_id
                    ORDER BY a.assignment_id
                """),
                {"user_id": current_user["user_id"]},
            )
        else:
            result = connection.execute(
                text("""
                    SELECT a.assignment_id, a.teaching_assignment_id, a.lesson_id, a.title, a.description,
                           a.attachment_url, a.assigned_date, a.due_date, a.max_score, a.distribution_type, a.priority,
                           st.student_task_id, st.status AS task_status
                    FROM assignment a
                    JOIN studenttask st ON st.assignment_id = a.assignment_id
                    WHERE st.student_id = :user_id
                    ORDER BY a.due_date
                """),
                {"user_id": current_user["user_id"]},
            )
        return [dict(row) for row in result.mappings().all()]


@router.get("/{assignment_id}")
def get_assignment(assignment_id: int, current_user: dict = Depends(get_current_user_or_n8n)):
    with engine.connect() as connection:
        assignment = get_assignment_by_id(connection, assignment_id)
        if assignment is None:
            raise HTTPException(status_code=404, detail="Assignment not found")
        authorize_assignment(connection, assignment, current_user)

        ta_info = connection.execute(
            text("SELECT teacher_id, subject_id, class_id FROM teachingassignment WHERE teaching_assignment_id = :ta_id"),
            {"ta_id": assignment["teaching_assignment_id"]},
        ).mappings().first()

        student_tasks = [
            dict(row)
            for row in connection.execute(
                text("""
                    SELECT student_task_id, student_id, status, assigned_at, completed_at, completion_source
                    FROM studenttask WHERE assignment_id = :assignment_id ORDER BY student_id
                """),
                {"assignment_id": assignment_id},
            ).mappings().all()
        ]
        if current_user["account_type"] == "Student":
            student_tasks = [r for r in student_tasks if r["student_id"] == current_user["user_id"]]

    if ta_info:
        assignment.update(dict(ta_info))
    assignment["students"] = student_tasks
    return assignment


@router.post("/", status_code=201)
def create_assignment(assignment: AssignmentCreate, current_user: dict = Depends(get_current_user)):
    """Workflow 03: Creates assignment, distributes StudentTask records, and emits 'assignment.created'."""
    try:
        with engine.begin() as connection:
            ta = connection.execute(
                text("SELECT teaching_assignment_id, class_id, teacher_id, subject_id FROM teachingassignment WHERE teaching_assignment_id = :ta_id"),
                {"ta_id": assignment.teaching_assignment_id},
            ).mappings().first()
            if ta is None:
                raise HTTPException(status_code=404, detail="Teaching assignment not found")

            if current_user["account_type"] == "Teacher":
                if ta["teacher_id"] != current_user["user_id"]:
                    raise HTTPException(status_code=403, detail="You cannot create assignments for another teacher's class")
            elif current_user["account_type"] != "Admin":
                raise HTTPException(status_code=403, detail="Only Admin or assigned Teacher can create assignments")

            if assignment.due_date < assignment.assigned_date:
                raise HTTPException(status_code=422, detail="Due date cannot be before assigned date")

            class_id = ta["class_id"]
            if assignment.distribution_type == "Whole_Class":
                if assignment.selected_student_ids:
                    raise HTTPException(status_code=422, detail="Do not send selected_student_ids for Whole_Class")
                student_ids = [
                    r.student_id
                    for r in connection.execute(
                        text("SELECT student_id FROM student WHERE class_id = :cid AND account_status = 'Active' ORDER BY student_id"),
                        {"cid": class_id},
                    )
                ]
                if not student_ids:
                    raise HTTPException(status_code=400, detail="No active students found in this class")
            else:
                if not assignment.selected_student_ids:
                    raise HTTPException(status_code=422, detail="Select at least one student")
                student_ids = assignment.selected_student_ids
                valid = {
                    r.student_id
                    for r in connection.execute(
                        text("SELECT student_id FROM student WHERE class_id = :cid AND student_id IN :sids").bindparams(
                            bindparam("sids", expanding=True)
                        ),
                        {"cid": class_id, "sids": student_ids},
                    )
                }
                if valid != set(student_ids):
                    raise HTTPException(status_code=400, detail="One or more students do not belong to this class")

            assignment_id = connection.execute(
                text("""
                    INSERT INTO assignment (
                        teaching_assignment_id, lesson_id, title, description, attachment_url,
                        assigned_date, due_date, max_score, distribution_type, priority
                    )
                    VALUES (
                        :ta_id, :lesson_id, :title, :description, :attachment_url,
                        :assigned_date, :due_date, :max_score, :distribution_type, :priority
                    )
                    RETURNING assignment_id
                """),
                {
                    "ta_id": assignment.teaching_assignment_id,
                    "lesson_id": assignment.lesson_id,
                    "title": assignment.title,
                    "description": assignment.description,
                    "attachment_url": assignment.attachment_url,
                    "assigned_date": assignment.assigned_date,
                    "due_date": assignment.due_date,
                    "max_score": assignment.max_score,
                    "distribution_type": assignment.distribution_type,
                    "priority": assignment.priority,
                },
            ).scalar_one()

            connection.execute(
                text("INSERT INTO studenttask (assignment_id, student_id) VALUES (:aid, :sid)"),
                [{"aid": assignment_id, "sid": sid} for sid in student_ids],
            )

            new_assignment = get_assignment_by_id(connection, assignment_id)

            emit_event(
                connection,
                event_type="assignment.created",
                entity_type="assignment",
                entity_id=assignment_id,
                payload={
                    "assignment_id": assignment_id,
                    "teacher_id": ta["teacher_id"],
                    "subject_id": ta["subject_id"],
                    "class_id": class_id,
                    "title": assignment.title,
                    "due_date": str(assignment.due_date),
                    "student_ids": student_ids,
                },
                idempotency_key=f"assignment.created:{assignment_id}",
            )

        return {
            "message": "Assignment created and distributed successfully",
            "assignment": new_assignment,
            "distributed_to": student_ids,
        }
    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while creating assignment")


@router.post("/{assignment_id}/submit", status_code=201)
def submit_assignment(
    assignment_id: int,
    body: SubmissionCreate,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 03 & 12: Student submits an assignment -> marks task Completed & emits 'assignment.submitted'."""
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can submit assignments")

    student_id = current_user["user_id"]
    with engine.begin() as connection:
        st = connection.execute(
            text("SELECT student_task_id, status FROM studenttask WHERE assignment_id = :aid AND student_id = :sid"),
            {"aid": assignment_id, "sid": student_id},
        ).mappings().first()
        if not st:
            raise HTTPException(status_code=404, detail="Assigned task not found for this student")

        sub = connection.execute(
            text("""
                INSERT INTO submission (student_task_id, file_url, upload_status)
                VALUES (:stid, :file_url, 'Uploaded')
                RETURNING submission_id, submitted_at
            """),
            {"stid": st["student_task_id"], "file_url": body.file_url},
        ).mappings().first()

        connection.execute(
            text("""
                UPDATE studenttask
                SET status = 'Completed', completed_at = CURRENT_TIMESTAMP, completion_source = 'Submission'
                WHERE student_task_id = :stid
            """),
            {"stid": st["student_task_id"]},
        )

        connection.execute(
            text("""
                INSERT INTO taskstatushistory (student_task_id, old_status, new_status, change_source, related_submission_id)
                VALUES (:stid, :old_status, 'Completed', 'Student_Submission', :sub_id)
            """),
            {"stid": st["student_task_id"], "old_status": st["status"], "sub_id": sub["submission_id"]},
        )

        connection.execute(
            text("""
                INSERT INTO learningactivitylog (student_id, activity_type, entity_type, entity_id)
                VALUES (:sid, 'assignment.submitted', 'submission', :sub_id)
            """),
            {"sid": student_id, "sub_id": sub["submission_id"]},
        )

        emit_event(
            connection,
            event_type="assignment.submitted",
            entity_type="submission",
            entity_id=sub["submission_id"],
            payload={
                "student_id": student_id,
                "assignment_id": assignment_id,
                "submission_id": sub["submission_id"],
                "submitted_at": str(sub["submitted_at"]),
            },
        )

    return {"message": "Assignment submitted successfully", "submission_id": sub["submission_id"]}


@router.patch("/submissions/{submission_id}/grade")
def grade_submission(
    submission_id: int,
    body: SubmissionGrade,
    current_user: dict = Depends(get_current_user),
):
    """Teacher grades a submission -> emits 'student.progress_updated'."""
    if current_user["account_type"] not in ("Admin", "Teacher"):
        raise HTTPException(status_code=403, detail="Only Admin or Teacher can grade submissions")

    with engine.begin() as connection:
        row = connection.execute(
            text("""
                SELECT sub.submission_id, st.student_id, a.max_score, ta.teacher_id
                FROM submission sub
                JOIN studenttask st ON st.student_task_id = sub.student_task_id
                JOIN assignment a ON a.assignment_id = st.assignment_id
                JOIN teachingassignment ta ON ta.teaching_assignment_id = a.teaching_assignment_id
                WHERE sub.submission_id = :sub_id
            """),
            {"sub_id": submission_id},
        ).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Submission not found")
        if current_user["account_type"] == "Teacher" and row["teacher_id"] != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="You cannot grade another teacher's assignment")
        if row["max_score"] is not None and body.grade > row["max_score"]:
            raise HTTPException(status_code=422, detail="Grade cannot exceed max_score")

        updated = connection.execute(
            text("""
                UPDATE submission
                SET grade = :grade, teacher_feedback = :feedback
                WHERE submission_id = :sub_id
                RETURNING submission_id, grade, teacher_feedback
            """),
            {"sub_id": submission_id, "grade": body.grade, "feedback": body.teacher_feedback},
        ).mappings().first()

        emit_event(
            connection,
            event_type="student.progress_updated",
            entity_type="student",
            entity_id=row["student_id"],
            payload={"student_id": row["student_id"], "source": "assignment_graded", "submission_id": submission_id},
        )

    return {"message": "Submission graded", "submission": dict(updated)}


@router.patch("/{assignment_id}")
def update_assignment(assignment_id: int, assignment: AssignmentUpdate, current_user: dict = Depends(get_current_user)):
    update_data = assignment.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No data provided for update")

    try:
        with engine.begin() as connection:
            current_assignment = get_assignment_by_id(connection, assignment_id)
            if current_assignment is None:
                raise HTTPException(status_code=404, detail="Assignment not found")
            authorize_assignment(connection, current_assignment, current_user, manage=True)

            new_assigned = update_data.get("assigned_date", current_assignment["assigned_date"])
            new_due = update_data.get("due_date", current_assignment["due_date"])
            if new_due < new_assigned:
                raise HTTPException(status_code=422, detail="Due date cannot be before assigned date")

            set_clause = ", ".join(f"{col} = :{col}" for col in update_data)
            update_data["assignment_id"] = assignment_id
            updated = connection.execute(
                text(f"UPDATE assignment SET {set_clause} WHERE assignment_id = :assignment_id RETURNING *"),
                update_data,
            ).mappings().first()

        return {"message": "Assignment updated successfully", "assignment": dict(updated)}
    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)


@router.delete("/{assignment_id}")
def delete_assignment(assignment_id: int, current_user: dict = Depends(get_current_user)):
    try:
        with engine.begin() as connection:
            current_assignment = get_assignment_by_id(connection, assignment_id)
            if current_assignment is None:
                raise HTTPException(status_code=404, detail="Assignment not found")
            authorize_assignment(connection, current_assignment, current_user, manage=True)
            connection.execute(text("DELETE FROM assignment WHERE assignment_id = :aid"), {"aid": assignment_id})
        return {"message": "Assignment deleted successfully", "assignment_id": assignment_id}
    except HTTPException:
        raise
    except IntegrityError as error:
        handle_database_error(error)
