
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from database import engine
from auth import get_current_user


router = APIRouter(
    prefix="/subjects",
    tags=["Subjects"]
)


# ==================================================
# PYDANTIC MODELS
# ==================================================

class SubjectCreate(BaseModel):
    subject_name: str = Field(min_length=1)
    subject_code: str = Field(min_length=1)


class SubjectUpdate(BaseModel):
    subject_name: str | None = Field(default=None, min_length=1)
    subject_code: str | None = Field(default=None, min_length=1)


# ==================================================
# AUTHORIZATION HELPER
# ==================================================

def check_admin_permission(current_user):

    if current_user["account_type"] != "Admin":
        raise HTTPException(
            status_code=403,
            detail="Only Admin can manage subjects"
        )


# ==================================================
# GET: GET ALL SUBJECTS
# ==================================================

@router.get("/")
def get_subjects(
    current_user: dict = Depends(get_current_user)
):

    account_type = current_user["account_type"]
    user_id = current_user["user_id"]

    with engine.connect() as connection:

        if account_type == "Admin":

            query = text("""
                SELECT subject_id, subject_name, subject_code
                FROM subject
                ORDER BY subject_id
            """)

            params = {}

        elif account_type == "Teacher":

            query = text("""
                SELECT DISTINCT s.subject_id,
                       s.subject_name,
                       s.subject_code
                FROM subject s
                JOIN teachingassignment ta
                    ON s.subject_id = ta.subject_id
                WHERE ta.teacher_id = :teacher_id
                ORDER BY s.subject_id
            """)

            params = {
                "teacher_id": user_id
            }

        elif account_type == "Student":

            query = text("""
                SELECT DISTINCT sub.subject_id,
                       sub.subject_name,
                       sub.subject_code
                FROM subject sub
                JOIN teachingassignment ta
                    ON sub.subject_id = ta.subject_id
                JOIN student st
                    ON st.class_id = ta.class_id
                WHERE st.student_id = :student_id
                ORDER BY sub.subject_id
            """)

            params = {
                "student_id": user_id
            }

        else:

            raise HTTPException(
                status_code=403,
                detail="You are not allowed to access subjects"
            )

        result = connection.execute(
            query,
            params
        )

        subjects = result.mappings().all()

    return [
        dict(subject)
        for subject in subjects
    ]


# ==================================================
# GET: GET SUBJECT BY ID
# ==================================================

@router.get("/{subject_id}")
def get_subject(
    subject_id: int,
    current_user: dict = Depends(get_current_user)
):

    account_type = current_user["account_type"]
    user_id = current_user["user_id"]

    with engine.connect() as connection:

        if account_type == "Admin":

            query = text("""
                SELECT subject_id, subject_name, subject_code
                FROM subject
                WHERE subject_id = :subject_id
            """)

            params = {
                "subject_id": subject_id
            }

        elif account_type == "Teacher":

            query = text("""
                SELECT DISTINCT s.subject_id,
                       s.subject_name,
                       s.subject_code
                FROM subject s
                JOIN teachingassignment ta
                    ON s.subject_id = ta.subject_id
                WHERE s.subject_id = :subject_id
                AND ta.teacher_id = :teacher_id
            """)

            params = {
                "subject_id": subject_id,
                "teacher_id": user_id
            }

        elif account_type == "Student":

            query = text("""
                SELECT DISTINCT sub.subject_id,
                       sub.subject_name,
                       sub.subject_code
                FROM subject sub
                JOIN teachingassignment ta
                    ON sub.subject_id = ta.subject_id
                JOIN student st
                    ON st.class_id = ta.class_id
                WHERE sub.subject_id = :subject_id
                AND st.student_id = :student_id
            """)

            params = {
                "subject_id": subject_id,
                "student_id": user_id
            }

        else:

            raise HTTPException(
                status_code=403,
                detail="You are not allowed to access subjects"
            )

        result = connection.execute(
            query,
            params
        )

        subject = result.mappings().first()

    if subject is None:
        raise HTTPException(
            status_code=404,
            detail="Subject not found or you do not have access to it"
        )

    return dict(subject)


# ==================================================
# POST: CREATE SUBJECT
# ADMIN ONLY
# ==================================================

@router.post("/", status_code=201)
def create_subject(
    subject: SubjectCreate,
    current_user: dict = Depends(get_current_user)
):

    check_admin_permission(current_user)

    try:

        with engine.begin() as connection:

            result = connection.execute(
                text("""
                    INSERT INTO subject (
                        subject_name,
                        subject_code
                    )
                    VALUES (
                        :subject_name,
                        :subject_code
                    )
                    RETURNING
                        subject_id,
                        subject_name,
                        subject_code
                """),
                {
                    "subject_name": subject.subject_name,
                    "subject_code": subject.subject_code
                }
            )

            new_subject = result.mappings().first()

        return dict(new_subject)

    except IntegrityError:

        raise HTTPException(
            status_code=409,
            detail="Subject code already exists"
        )

    except SQLAlchemyError:

        raise HTTPException(
            status_code=500,
            detail="Database error while creating subject"
        )


# ==================================================
# PATCH: UPDATE SUBJECT
# ADMIN ONLY
# ==================================================

@router.patch("/{subject_id}")
def update_subject(
    subject_id: int,
    subject: SubjectUpdate,
    current_user: dict = Depends(get_current_user)
):

    check_admin_permission(current_user)

    update_data = subject.model_dump(
        exclude_unset=True
    )

    if not update_data:

        raise HTTPException(
            status_code=400,
            detail="No data provided for update"
        )

    if any(value is None for value in update_data.values()):

        raise HTTPException(
            status_code=422,
            detail="Subject fields cannot be null"
        )

    try:

        with engine.begin() as connection:

            result = connection.execute(
                text("""
                    UPDATE subject
                    SET
                        subject_name = COALESCE(
                            :subject_name,
                            subject_name
                        ),
                        subject_code = COALESCE(
                            :subject_code,
                            subject_code
                        )
                    WHERE subject_id = :subject_id
                    RETURNING
                        subject_id,
                        subject_name,
                        subject_code
                """),
                {
                    "subject_id": subject_id,
                    "subject_name": update_data.get("subject_name"),
                    "subject_code": update_data.get("subject_code")
                }
            )

            updated_subject = result.mappings().first()

        if updated_subject is None:

            raise HTTPException(
                status_code=404,
                detail="Subject not found"
            )

        return dict(updated_subject)

    except HTTPException:
        raise

    except IntegrityError:

        raise HTTPException(
            status_code=409,
            detail="Subject code already exists"
        )

    except SQLAlchemyError:

        raise HTTPException(
            status_code=500,
            detail="Database error while updating subject"
        )


# ==================================================
# DELETE: DELETE SUBJECT
# ADMIN ONLY
# ==================================================

@router.delete("/{subject_id}")
def delete_subject(
    subject_id: int,
    current_user: dict = Depends(get_current_user)
):

    check_admin_permission(current_user)

    try:

        with engine.begin() as connection:

            result = connection.execute(
                text("""
                    DELETE FROM subject
                    WHERE subject_id = :subject_id
                    RETURNING subject_id
                """),
                {"subject_id": subject_id}
            )

            deleted_subject = result.first()

        if deleted_subject is None:

            raise HTTPException(
                status_code=404,
                detail="Subject not found"
            )

        return {
            "message": "Subject deleted successfully",
            "subject_id": deleted_subject.subject_id
        }

    except HTTPException:
        raise

    except IntegrityError:

        raise HTTPException(
            status_code=409,
            detail="Subject is linked to other records and cannot be deleted"
        )

    except SQLAlchemyError:

        raise HTTPException(
            status_code=500,
            detail="Database error while deleting subject"
        )
