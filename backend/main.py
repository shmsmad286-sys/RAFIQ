import os
import random
import string
from datetime import date
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pwdlib import PasswordHash
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from auth import get_current_user, require_admin, router as auth_router
from assignments import router as assignments_router
from attendance import router as attendance_router
from classes import router as classes_router
from database import engine
from exams import router as exams_router
from materials import router as materials_router
from parents import router as parents_router
from specialists import router as specialists_router
from student_support import router as student_support_router
from study_planner import router as study_planner_router
from subjects import router as subjects_router
from teachers import router as teachers_router
from teaching_assignments import router as teaching_assignments_router

# New Workflow Routers
from events import router as events_router
from lessons import router as lessons_router
from ai_workflows import router as ai_workflows_router
from notifications import router as notifications_router
from reports_and_warnings import router as reports_and_warnings_router

app = FastAPI(title="RAFIQ API v2.0")

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(events_router)
app.include_router(teachers_router)
app.include_router(classes_router)
app.include_router(attendance_router)
app.include_router(subjects_router)
app.include_router(teaching_assignments_router)
app.include_router(lessons_router)
app.include_router(assignments_router)
app.include_router(exams_router)
app.include_router(study_planner_router)
app.include_router(ai_workflows_router)
app.include_router(notifications_router)
app.include_router(reports_and_warnings_router)
app.include_router(parents_router)
app.include_router(student_support_router)
app.include_router(specialists_router)
app.include_router(materials_router)

password_hash = PasswordHash.recommended()


class StudentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=150)
    class_id: Optional[int] = None
    phone_number: Optional[str] = Field(default=None, max_length=20)
    date_of_birth: Optional[date] = None
    profile_picture: Optional[str] = None


class StudentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[str] = Field(default=None, min_length=5, max_length=150)
    class_id: Optional[int] = None
    phone_number: Optional[str] = Field(default=None, max_length=20)
    date_of_birth: Optional[date] = None
    profile_picture: Optional[str] = None
    account_status: Optional[str] = Field(default=None, pattern="^(Active|Inactive)$")


def generate_code(prefix="STU"):
    return f"{prefix}-{''.join(random.choices(string.digits, k=4))}"


def get_student_by_id(student_id: int):
    with engine.connect() as connection:
        return (
            connection.execute(
                text("""
                    SELECT student_id, student_code, name, email, class_id,
                           phone_number, date_of_birth, profile_picture, account_status
                    FROM student WHERE student_id = :student_id
                """),
                {"student_id": student_id},
            )
            .mappings()
            .first()
        )


def check_student_access(student_id: int, current_user: dict):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]
    if account_type == "Admin":
        return True
    if account_type == "Student":
        if student_id != user_id:
            raise HTTPException(status_code=403, detail="You can only access your own profile")
        return True
    if account_type == "Teacher":
        with engine.connect() as connection:
            allowed = connection.execute(
                text("""
                    SELECT 1 FROM student s
                    JOIN teachingassignment ta ON ta.class_id = s.class_id
                    WHERE s.student_id = :student_id AND ta.teacher_id = :teacher_id LIMIT 1
                """),
                {"student_id": student_id, "teacher_id": user_id},
            ).first()
            if not allowed:
                raise HTTPException(status_code=403, detail="You cannot access this student")
        return True
    raise HTTPException(status_code=403, detail="You do not have permission to access students")


@app.get("/")
def home():
    return {"message": "Welcome to RAFIQ", "status": "Backend is running", "version": "2.0"}


@app.get("/students")
@app.get("/students/")
def get_students(current_user: dict = Depends(get_current_user)):
    account_type = current_user["account_type"]
    user_id = current_user["user_id"]

    if account_type == "Admin":
        query = text("""
            SELECT student_id, student_code, name, email, class_id,
                   phone_number, date_of_birth, profile_picture, account_status
            FROM student ORDER BY student_id
        """)
        values = {}
    elif account_type == "Teacher":
        query = text("""
            SELECT DISTINCT s.student_id, s.student_code, s.name, s.email, s.class_id,
                            s.phone_number, s.date_of_birth, s.profile_picture, s.account_status
            FROM student s
            JOIN teachingassignment ta ON ta.class_id = s.class_id
            WHERE ta.teacher_id = :user_id ORDER BY s.student_id
        """)
        values = {"user_id": user_id}
    elif account_type == "Student":
        query = text("""
            SELECT student_id, student_code, name, email, class_id,
                   phone_number, date_of_birth, profile_picture, account_status
            FROM student WHERE student_id = :user_id
        """)
        values = {"user_id": user_id}
    else:
        raise HTTPException(status_code=403, detail="You do not have permission to access students")

    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query, values).mappings()]


@app.get("/students/{student_id}")
def get_student(student_id: int, current_user: dict = Depends(get_current_user)):
    check_student_access(student_id, current_user)
    student = get_student_by_id(student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return dict(student)


@app.post("/students", status_code=201)
def create_student(student: StudentCreate, current_user: dict = Depends(require_admin)):
    student_code = generate_code("STU")
    dummy_password = password_hash.hash(student_code)

    try:
        with engine.begin() as connection:
            new_student = connection.execute(
                text("""
                    INSERT INTO student (
                        student_code, name, email, password_hash, class_id,
                        phone_number, date_of_birth, profile_picture, account_status
                    )
                    VALUES (
                        :student_code, :name, :email, :password_hash, :class_id,
                        :phone_number, :date_of_birth, :profile_picture, 'Active'
                    )
                    RETURNING student_id, student_code, name, email, class_id,
                              phone_number, date_of_birth, profile_picture, account_status
                """),
                {
                    "student_code": student_code,
                    "name": student.name,
                    "email": student.email,
                    "password_hash": dummy_password,
                    "class_id": student.class_id,
                    "phone_number": student.phone_number,
                    "date_of_birth": student.date_of_birth,
                    "profile_picture": student.profile_picture,
                },
            ).mappings().first()
        return dict(new_student)
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists or class_id is invalid")
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error while creating student")


@app.patch("/students/{student_id}")
def update_student(student_id: int, student: StudentUpdate, current_user: dict = Depends(require_admin)):
    if get_student_by_id(student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found")
    update_data = student.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No data provided for update")

    set_clause = ", ".join(f"{col} = :{col}" for col in update_data)
    update_data["student_id"] = student_id
    try:
        with engine.begin() as connection:
            updated = connection.execute(
                text(f"""
                    UPDATE student SET {set_clause} WHERE student_id = :student_id
                    RETURNING student_id, student_code, name, email, class_id,
                              phone_number, date_of_birth, profile_picture, account_status
                """),
                update_data,
            ).mappings().first()
        return dict(updated)
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists or class_id is invalid")


@app.delete("/students/{student_id}")
def delete_student(student_id: int, current_user: dict = Depends(require_admin)):
    with engine.begin() as connection:
        deleted = connection.execute(
            text("DELETE FROM student WHERE student_id = :student_id RETURNING student_id"),
            {"student_id": student_id},
        ).fetchone()
    if deleted is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return {"message": "Student deleted successfully", "student_id": deleted.student_id}
