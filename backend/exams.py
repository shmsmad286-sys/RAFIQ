
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from datetime import date, time
from decimal import Decimal

from database import engine
from auth import get_current_user
from events import emit_event


router = APIRouter(
    prefix="/exams",
    tags=["Exams"]
)


# =========================
# Pydantic Models
# =========================

class ExamCreate(BaseModel):
    teaching_assignment_id: int = Field(gt=0)
    exam_title: str = Field(min_length=1)
    exam_date: date
    start_time: time | None = None
    duration: int | None = Field(default=None, gt=0)
    max_score: Decimal | None = Field(default=None, ge=0)
    description: str | None = None


class ExamUpdate(BaseModel):
    exam_title: str | None = Field(default=None, min_length=1)
    exam_date: date | None = None
    start_time: time | None = None
    duration: int | None = Field(default=None, gt=0)
    max_score: Decimal | None = Field(default=None, ge=0)
    description: str | None = None


# =========================
# Helper Functions
# =========================

def get_exam_by_id(connection, exam_id: int):

    result = connection.execute(
        text("""
            SELECT
                exam_id,
                teaching_assignment_id,
                exam_title,
                exam_date,
                start_time,
                duration,
                max_score,
                description
            FROM exam
            WHERE exam_id = :exam_id
        """),
        {"exam_id": exam_id}
    )

    exam = result.mappings().first()

    return dict(exam) if exam else None


def get_exam_access_condition(current_user: dict):

    account_type = current_user["account_type"]
    user_id = current_user["user_id"]

    if account_type == "Admin":
        return "", {}

    elif account_type == "Teacher":
        return """
            JOIN teachingassignment ta
                ON ta.teaching_assignment_id =
                   e.teaching_assignment_id
            WHERE ta.teacher_id = :user_id
        """, {"user_id": user_id}

    elif account_type == "Student":
        return """
            JOIN teachingassignment ta
                ON ta.teaching_assignment_id =
                   e.teaching_assignment_id
            JOIN student s
                ON s.class_id = ta.class_id
            WHERE s.student_id = :user_id
        """, {"user_id": user_id}

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to access exams"
    )


def check_exam_management_access(
    connection,
    teaching_assignment_id: int,
    current_user: dict
):

    account_type = current_user["account_type"]

    # Admin can manage all exams
    if account_type == "Admin":
        return

    # Students cannot manage exams
    if account_type != "Teacher":
        raise HTTPException(
            status_code=403,
            detail="Only Admin or Teacher can manage exams"
        )

    # Teacher can manage exams only for their own assignments
    result = connection.execute(
        text("""
            SELECT teaching_assignment_id
            FROM teachingassignment
            WHERE teaching_assignment_id = :teaching_assignment_id
              AND teacher_id = :teacher_id
        """),
        {
            "teaching_assignment_id": teaching_assignment_id,
            "teacher_id": current_user["user_id"]
        }
    )

    if result.first() is None:
        raise HTTPException(
            status_code=403,
            detail="You cannot manage exams for this teaching assignment"
        )


def get_accessible_exam(
    connection,
    exam_id: int,
    current_user: dict
):

    condition, values = get_exam_access_condition(current_user)

    query = f"""
        SELECT DISTINCT
            e.exam_id,
            e.teaching_assignment_id,
            e.exam_title,
            e.exam_date,
            e.start_time,
            e.duration,
            e.max_score,
            e.description
        FROM exam e
        {condition}
        {"AND" if condition else "WHERE"} e.exam_id = :exam_id
    """

    values["exam_id"] = exam_id

    result = connection.execute(
        text(query),
        values
    )

    exam = result.mappings().first()

    return dict(exam) if exam else None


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
            detail="Duplicate record"
        )

    raise HTTPException(
        status_code=400,
        detail="Database operation failed"
    )


# =========================
# GET All Exams
# =========================

@router.get("/")
def get_exams(
    current_user: dict = Depends(get_current_user)
):

    condition, values = get_exam_access_condition(current_user)

    query = text(f"""
        SELECT DISTINCT
            e.exam_id,
            e.teaching_assignment_id,
            e.exam_title,
            e.exam_date,
            e.start_time,
            e.duration,
            e.max_score,
            e.description
        FROM exam e
        {condition}
        ORDER BY e.exam_id
    """)

    try:
        with engine.connect() as connection:

            result = connection.execute(
                query,
                values
            )

            exams = result.mappings().all()

        return [dict(exam) for exam in exams]

    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while retrieving exams"
        )


# =========================
# GET Exam By ID
# =========================

@router.get("/{exam_id}")
def get_exam(
    exam_id: int,
    current_user: dict = Depends(get_current_user)
):

    try:
        with engine.connect() as connection:

            exam = get_accessible_exam(
                connection,
                exam_id,
                current_user
            )

        if exam is None:
            raise HTTPException(
                status_code=404,
                detail="Exam not found or you do not have access to it"
            )

        return exam

    except HTTPException:
        raise

    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while retrieving exam"
        )


# =========================
# CREATE Exam
# Admin and Assigned Teacher Only
# =========================

@router.post("/", status_code=201)
def create_exam(
    exam: ExamCreate,
    current_user: dict = Depends(get_current_user)
):

    try:

        with engine.begin() as connection:

            # 1. Check permissions
            check_exam_management_access(
                connection,
                exam.teaching_assignment_id,
                current_user
            )

            # 2. Check TeachingAssignment
            teaching_result = connection.execute(
                text("""
                    SELECT teaching_assignment_id
                    FROM teachingassignment
                    WHERE teaching_assignment_id =
                          :teaching_assignment_id
                """),
                {
                    "teaching_assignment_id":
                    exam.teaching_assignment_id
                }
            )

            teaching_assignment = teaching_result.first()

            if teaching_assignment is None:
                raise HTTPException(
                    status_code=404,
                    detail="Teaching assignment not found"
                )

            # 3. Create Exam
            result = connection.execute(
                text("""
                    INSERT INTO exam (
                        teaching_assignment_id,
                        exam_title,
                        exam_date,
                        start_time,
                        duration,
                        max_score,
                        description
                    )
                    VALUES (
                        :teaching_assignment_id,
                        :exam_title,
                        :exam_date,
                        :start_time,
                        :duration,
                        :max_score,
                        :description
                    )
                    RETURNING exam_id
                """),
                {
                    "teaching_assignment_id":
                    exam.teaching_assignment_id,
                    "exam_title": exam.exam_title,
                    "exam_date": exam.exam_date,
                    "start_time": exam.start_time,
                    "duration": exam.duration,
                    "max_score": exam.max_score,
                    "description": exam.description
                }
            )

            exam_id = result.scalar_one()

            # 4. Get Created Exam
            new_exam = get_exam_by_id(
                connection,
                exam_id
            )

            emit_event(
                connection,
                event_type="exam.created",
                entity_type="exam",
                entity_id=exam_id,
                payload={
                    "exam_id": exam_id,
                    "teaching_assignment_id": exam.teaching_assignment_id,
                    "exam_title": exam.exam_title,
                    "exam_date": str(exam.exam_date),
                },
                idempotency_key=f"exam.created:{exam_id}",
            )

        return {
            "message": "Exam created successfully",
            "exam": new_exam
        }

    except HTTPException:
        raise

    except IntegrityError as error:
        handle_database_error(error)

    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while creating exam"
        )


# =========================
# UPDATE Exam
# Admin and Assigned Teacher Only
# =========================

@router.patch("/{exam_id}")
def update_exam(
    exam_id: int,
    exam: ExamUpdate,
    current_user: dict = Depends(get_current_user)
):

    update_data = exam.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No data provided for update"
        )

    # Required fields cannot be null
    required_fields = {
        "exam_title",
        "exam_date"
    }

    if any(
        update_data.get(field) is None
        for field in required_fields
        if field in update_data
    ):
        raise HTTPException(
            status_code=422,
            detail="Exam title and date cannot be null"
        )

    try:

        with engine.begin() as connection:

            # 1. Check Exam
            current_exam = get_exam_by_id(
                connection,
                exam_id
            )

            if current_exam is None:
                raise HTTPException(
                    status_code=404,
                    detail="Exam not found"
                )

            # 2. Check permissions
            check_exam_management_access(
                connection,
                current_exam["teaching_assignment_id"],
                current_user
            )

            # 3. Update Exam
            result = connection.execute(
                text("""
                    UPDATE exam
                    SET
                        exam_title = COALESCE(
                            :exam_title,
                            exam_title
                        ),

                        exam_date = COALESCE(
                            :exam_date,
                            exam_date
                        ),

                        start_time = CASE
                            WHEN :start_time_provided
                            THEN :start_time
                            ELSE start_time
                        END,

                        duration = CASE
                            WHEN :duration_provided
                            THEN :duration
                            ELSE duration
                        END,

                        max_score = CASE
                            WHEN :max_score_provided
                            THEN :max_score
                            ELSE max_score
                        END,

                        description = CASE
                            WHEN :description_provided
                            THEN :description
                            ELSE description
                        END

                    WHERE exam_id = :exam_id

                    RETURNING
                        exam_id,
                        teaching_assignment_id,
                        exam_title,
                        exam_date,
                        start_time,
                        duration,
                        max_score,
                        description
                """),
                {
                    "exam_id": exam_id,
                    "exam_title": update_data.get("exam_title"),
                    "exam_date": update_data.get("exam_date"),

                    "start_time": update_data.get("start_time"),
                    "start_time_provided": "start_time" in update_data,

                    "duration": update_data.get("duration"),
                    "duration_provided": "duration" in update_data,

                    "max_score": update_data.get("max_score"),
                    "max_score_provided": "max_score" in update_data,

                    "description": update_data.get("description"),
                    "description_provided": "description" in update_data
                }
            )

            updated_exam = dict(
                result.mappings().first()
            )

        return {
            "message": "Exam updated successfully",
            "exam": updated_exam
        }

    except HTTPException:
        raise

    except IntegrityError as error:
        handle_database_error(error)

    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while updating exam"
        )


# =========================
# DELETE Exam
# Admin and Assigned Teacher Only
# =========================

@router.delete("/{exam_id}")
def delete_exam(
    exam_id: int,
    current_user: dict = Depends(get_current_user)
):

    try:

        with engine.begin() as connection:

            # 1. Check Exam
            current_exam = get_exam_by_id(
                connection,
                exam_id
            )

            if current_exam is None:
                raise HTTPException(
                    status_code=404,
                    detail="Exam not found"
                )

            # 2. Check permissions
            check_exam_management_access(
                connection,
                current_exam["teaching_assignment_id"],
                current_user
            )

            # 3. Delete Exam
            result = connection.execute(
                text("""
                    DELETE FROM exam
                    WHERE exam_id = :exam_id
                    RETURNING exam_id
                """),
                {"exam_id": exam_id}
            )

            deleted_exam = result.first()

        return {
            "message": "Exam deleted successfully",
            "exam_id": deleted_exam.exam_id
        }

    except HTTPException:
        raise

    except IntegrityError as error:
        handle_database_error(error)

    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while deleting exam"
        )
