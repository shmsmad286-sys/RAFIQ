import random
import string
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pwdlib import PasswordHash
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from auth import get_current_user
from database import engine

router = APIRouter(prefix="/teachers", tags=["Teachers"])
password_hash = PasswordHash.recommended()


class TeacherCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=150)
    password: Optional[str] = Field(default=None, min_length=8)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    profile_picture: Optional[str] = None


class TeacherUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[str] = Field(default=None, min_length=5, max_length=150)
    password: Optional[str] = Field(default=None, min_length=8)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    profile_picture: Optional[str] = None
    account_status: Optional[str] = Field(default=None, pattern="^(Active|Inactive)$")


def generate_teacher_code():
    return "TCH-" + "".join(random.choices(string.digits, k=4))


def require_admin(current_user):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can perform this action")


def find_teacher(connection, teacher_id):
    return (
        connection.execute(
            text("""
                SELECT teacher_id, teacher_code, name, email, phone_number, profile_picture, account_status
                FROM teacher WHERE teacher_id = :teacher_id
            """),
            {"teacher_id": teacher_id},
        )
        .mappings()
        .first()
    )


def check_teacher_access(teacher_id, current_user):
    account_type = current_user["account_type"]
    if account_type == "Admin":
        return
    if account_type == "Teacher":
        if teacher_id != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="You can only access your own profile")
        return
    raise HTTPException(status_code=403, detail="Access denied")


@router.get("/")
def get_teachers(current_user=Depends(get_current_user)):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]
    try:
        with engine.connect() as connection:
            if account_type == "Admin":
                result = connection.execute(text("""
                    SELECT teacher_id, teacher_code, name, email, phone_number, profile_picture, account_status
                    FROM teacher ORDER BY teacher_id
                """))
            elif account_type == "Teacher":
                result = connection.execute(
                    text("""
                        SELECT teacher_id, teacher_code, name, email, phone_number, profile_picture, account_status
                        FROM teacher WHERE teacher_id = :teacher_id
                    """),
                    {"teacher_id": user_id},
                )
            elif account_type == "Student":
                result = connection.execute(
                    text("""
                        SELECT DISTINCT t.teacher_id, t.teacher_code, t.name, t.email, t.phone_number, t.profile_picture
                        FROM teacher t
                        JOIN teachingassignment ta ON ta.teacher_id = t.teacher_id
                        JOIN student s ON s.class_id = ta.class_id
                        WHERE s.student_id = :student_id
                        ORDER BY t.teacher_id
                    """),
                    {"student_id": user_id},
                )
            else:
                raise HTTPException(status_code=403, detail="Access denied")
            return [dict(row) for row in result.mappings().all()]
    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


@router.get("/{teacher_id}")
def get_teacher(teacher_id: int, current_user=Depends(get_current_user)):
    try:
        with engine.connect() as connection:
            teacher = find_teacher(connection, teacher_id)
            if teacher is None:
                raise HTTPException(status_code=404, detail="Teacher not found")
            if current_user["account_type"] == "Student":
                allowed = connection.execute(
                    text("""
                        SELECT 1 FROM teachingassignment ta
                        JOIN student s ON s.class_id = ta.class_id
                        WHERE ta.teacher_id = :tid AND s.student_id = :sid LIMIT 1
                    """),
                    {"tid": teacher_id, "sid": current_user["user_id"]},
                ).first()
                if not allowed:
                    raise HTTPException(status_code=404, detail="Teacher not found")
            else:
                check_teacher_access(teacher_id, current_user)
            return dict(teacher)
    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


@router.post("/", status_code=201)
def create_teacher(teacher: TeacherCreate, current_user=Depends(get_current_user)):
    require_admin(current_user)
    teacher_code = generate_teacher_code()
    hashed_password = password_hash.hash(teacher.password or teacher_code)

    try:
        with engine.begin() as connection:
            new_teacher = connection.execute(
                text("""
                    INSERT INTO teacher (teacher_code, name, email, password_hash, phone_number, profile_picture, account_status)
                    VALUES (:teacher_code, :name, :email, :password_hash, :phone_number, :profile_picture, 'Active')
                    RETURNING teacher_id, teacher_code, name, email, phone_number, profile_picture, account_status
                """),
                {
                    "teacher_code": teacher_code,
                    "name": teacher.name,
                    "email": teacher.email,
                    "password_hash": hashed_password,
                    "phone_number": teacher.phone_number,
                    "profile_picture": teacher.profile_picture,
                },
            ).mappings().first()
        return dict(new_teacher)
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists")
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


@router.patch("/{teacher_id}")
def update_teacher(teacher_id: int, teacher: TeacherUpdate, current_user=Depends(get_current_user)):
    check_teacher_access(teacher_id, current_user)
    update_data = teacher.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No data provided for update")
    if "password" in update_data:
        update_data["password_hash"] = password_hash.hash(update_data.pop("password"))

    set_clause = ", ".join(f"{col} = :{col}" for col in update_data)
    update_data["teacher_id"] = teacher_id
    try:
        with engine.begin() as connection:
            updated = connection.execute(
                text(f"""
                    UPDATE teacher SET {set_clause} WHERE teacher_id = :teacher_id
                    RETURNING teacher_id, teacher_code, name, email, phone_number, profile_picture, account_status
                """),
                update_data,
            ).mappings().first()
            if updated is None:
                raise HTTPException(status_code=404, detail="Teacher not found")
        return dict(updated)
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists")
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


@router.delete("/{teacher_id}")
def delete_teacher(teacher_id: int, current_user=Depends(get_current_user)):
    require_admin(current_user)
    try:
        with engine.begin() as connection:
            deleted = connection.execute(
                text("DELETE FROM teacher WHERE teacher_id = :tid RETURNING teacher_id"),
                {"tid": teacher_id},
            ).fetchone()
            if deleted is None:
                raise HTTPException(status_code=404, detail="Teacher not found")
        return {"message": "Teacher deleted successfully", "teacher_id": deleted.teacher_id}
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Cannot delete this teacher because related records exist")
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")
