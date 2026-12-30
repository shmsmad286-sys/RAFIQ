
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from database import engine
from auth import get_current_user


router = APIRouter(
    prefix="/teaching-assignments",
    tags=["Teaching Assignments"]
)


# =========================
# Pydantic Models
# =========================

class TeachingAssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    teacher_id: int | None = None
    subject_id: int
    class_id: int
    academic_year: str


class TeachingAssignmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: int | None = None
    class_id: int | None = None
    academic_year: str | None = None


# =========================
# Helper Functions
# =========================

def require_admin(current_user):
    if current_user["account_type"] != "Admin":
        raise HTTPException(
            status_code=403,
            detail="Only Admin can perform this action"
        )


def require_teacher_or_admin(current_user):
    if current_user["account_type"] not in ["Teacher", "Admin"]:
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )


def check_teacher_class_access(connection, teacher_id, class_id):
    result = connection.execute(
        text("""
            SELECT 1
            FROM teachingassignment
            WHERE teacher_id = :teacher_id
              AND class_id = :class_id
            LIMIT 1
        """),
        {
            "teacher_id": teacher_id,
            "class_id": class_id
        }
    ).first()

    if not result:
        raise HTTPException(
            status_code=403,
            detail="You cannot manage assignments for this class"
        )


def get_assignment(connection, assignment_id):
    result = connection.execute(
        text("""
            SELECT
                teaching_assignment_id,
                teacher_id,
                subject_id,
                class_id,
                academic_year
            FROM teachingassignment
            WHERE teaching_assignment_id = :assignment_id
        """),
        {"assignment_id": assignment_id}
    ).mappings().first()

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Teaching assignment not found"
        )

    return dict(result)


def check_assignment_access(assignment, current_user):
    account_type = current_user["account_type"]

    if account_type == "Admin":
        return

    if account_type == "Teacher":
        if assignment["teacher_id"] != current_user["user_id"]:
            raise HTTPException(
                status_code=403,
                detail="You cannot access another teacher's assignment"
            )
        return

    raise HTTPException(
        status_code=403,
        detail="Access denied"
    )


# =========================
# GET All Teaching Assignments
# =========================

@router.get("/")
def get_teaching_assignments(
    current_user=Depends(get_current_user)
):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]

    try:
        with engine.connect() as connection:

            if account_type == "Admin":
                query = """
                    SELECT
                        teaching_assignment_id,
                        teacher_id,
                        subject_id,
                        class_id,
                        academic_year
                    FROM teachingassignment
                    ORDER BY teaching_assignment_id
                """
                params = {}

            elif account_type == "Teacher":
                query = """
                    SELECT
                        teaching_assignment_id,
                        teacher_id,
                        subject_id,
                        class_id,
                        academic_year
                    FROM teachingassignment
                    WHERE teacher_id = :user_id
                    ORDER BY teaching_assignment_id
                """
                params = {"user_id": user_id}

            elif account_type == "Student":
                query = """
                    SELECT
                        ta.teaching_assignment_id,
                        ta.teacher_id,
                        ta.subject_id,
                        ta.class_id,
                        ta.academic_year
                    FROM teachingassignment ta
                    JOIN student s
                        ON s.class_id = ta.class_id
                    WHERE s.student_id = :user_id
                    ORDER BY ta.teaching_assignment_id
                """
                params = {"user_id": user_id}

            else:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied"
                )

            result = connection.execute(
                text(query), params
            ).mappings().all()

            return [dict(row) for row in result]

    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error"
        )


# =========================
# GET Assignment By ID
# =========================

@router.get("/{assignment_id}")
def get_teaching_assignment(
    assignment_id: int,
    current_user=Depends(get_current_user)
):
    try:
        with engine.connect() as connection:

            assignment = get_assignment(
                connection, assignment_id
            )

            account_type = current_user["account_type"]

            if account_type == "Student":
                result = connection.execute(
                    text("""
                        SELECT 1
                        FROM student
                        WHERE student_id = :student_id
                          AND class_id = :class_id
                    """),
                    {
                        "student_id": current_user["user_id"],
                        "class_id": assignment["class_id"]
                    }
                ).first()

                if not result:
                    raise HTTPException(
                        status_code=404,
                        detail="Teaching assignment not found"
                    )

            else:
                check_assignment_access(
                    assignment, current_user
                )

            return assignment

    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error"
        )


# =========================
# CREATE Teaching Assignment
# =========================

@router.post("/")
def create_teaching_assignment(
    assignment: TeachingAssignmentCreate,
    current_user=Depends(get_current_user)
):
    require_teacher_or_admin(current_user)

    account_type = current_user["account_type"]

    if account_type == "Admin":
        if assignment.teacher_id is None:
            raise HTTPException(
                status_code=400,
                detail="teacher_id is required for Admin"
            )
        teacher_id = assignment.teacher_id

    else:
        # Teacher ID comes from JWT, not request body
        teacher_id = current_user["user_id"]

    try:
        with engine.begin() as connection:

            if account_type == "Teacher":
                check_teacher_class_access(
                    connection,
                    teacher_id,
                    assignment.class_id
                )

            result = connection.execute(
                text("""
                    INSERT INTO teachingassignment (
                        teacher_id,
                        subject_id,
                        class_id,
                        academic_year
                    )
                    VALUES (
                        :teacher_id,
                        :subject_id,
                        :class_id,
                        :academic_year
                    )
                    RETURNING
                        teaching_assignment_id,
                        teacher_id,
                        subject_id,
                        class_id,
                        academic_year
                """),
                {
                    "teacher_id": teacher_id,
                    "subject_id": assignment.subject_id,
                    "class_id": assignment.class_id,
                    "academic_year": assignment.academic_year
                }
            ).mappings().first()

            return dict(result)

    except HTTPException:
        raise
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Invalid reference or this assignment already exists"
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error"
        )


# =========================
# UPDATE Teaching Assignment
# =========================

@router.patch("/{assignment_id}")
def update_teaching_assignment(
    assignment_id: int,
    assignment: TeachingAssignmentUpdate,
    current_user=Depends(get_current_user)
):
    require_teacher_or_admin(current_user)

    updates = assignment.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No data provided for update"
        )

    # These fields cannot be set to NULL
    for field in ["subject_id", "class_id", "academic_year"]:
        if field in updates and updates[field] is None:
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be null"
            )

    try:
        with engine.begin() as connection:

            old_assignment = get_assignment(
                connection, assignment_id
            )

            check_assignment_access(
                old_assignment, current_user
            )

            new_class_id = updates.get(
                "class_id", old_assignment["class_id"]
            )

            if current_user["account_type"] == "Teacher":
                check_teacher_class_access(
                    connection,
                    current_user["user_id"],
                    new_class_id
                )

            updates["assignment_id"] = assignment_id

            set_clause = ", ".join(
                f"{field} = :{field}"
                for field in updates
                if field != "assignment_id"
            )

            result = connection.execute(
                text(f"""
                    UPDATE teachingassignment
                    SET {set_clause}
                    WHERE teaching_assignment_id = :assignment_id
                    RETURNING
                        teaching_assignment_id,
                        teacher_id,
                        subject_id,
                        class_id,
                        academic_year
                """),
                updates
            ).mappings().first()

            if not result:
                raise HTTPException(
                    status_code=404,
                    detail="Teaching assignment not found"
                )

            return dict(result)

    except HTTPException:
        raise
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Invalid reference or duplicate assignment"
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error"
        )


# =========================
# DELETE Teaching Assignment
# =========================

@router.delete("/{assignment_id}")
def delete_teaching_assignment(
    assignment_id: int,
    current_user=Depends(get_current_user)
):
    require_teacher_or_admin(current_user)

    try:
        with engine.begin() as connection:

            assignment = get_assignment(
                connection, assignment_id
            )

            check_assignment_access(
                assignment, current_user
            )

            connection.execute(
                text("""
                    DELETE FROM teachingassignment
                    WHERE teaching_assignment_id = :assignment_id
                """),
                {"assignment_id": assignment_id}
            )

            return {
                "message": "Teaching assignment deleted successfully"
            }

    except HTTPException:
        raise
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete assignment because it is used by other records"
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error"
        )
