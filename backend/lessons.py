import json
from datetime import date
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ai_engine import generate_absence_catchup, generate_lesson_ai_draft
from auth import get_current_user, get_current_user_or_n8n
from database import engine
from events import emit_event

router = APIRouter(tags=["Lessons & Absence Recovery"])


class LessonCreate(BaseModel):
    teaching_assignment_id: int = Field(gt=0)
    lesson_title: str = Field(min_length=1, max_length=150)
    lesson_date: date
    description: Optional[str] = None
    material_url: Optional[str] = None
    summary: Optional[str] = None
    learning_objectives: Optional[str] = None


class LessonMaterialCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    material_type: Literal["File", "Link", "Video", "Note"] = "File"
    file_url: str = Field(min_length=1)


class LessonAIDraft(BaseModel):
    ai_draft_summary: Optional[str] = None
    learning_objectives: Optional[str] = None
    ai_review_questions: Optional[Any] = None


class LessonPublishApprove(BaseModel):
    summary: Optional[str] = None
    learning_objectives: Optional[str] = None


class RagStatusUpdate(BaseModel):
    rag_indexed: bool
    material_id: Optional[int] = None
    rag_status: Optional[Literal["Pending", "Indexed", "Failed"]] = None
    chunk_count: Optional[int] = None


class CatchupGenerateRequest(BaseModel):
    student_id: int = Field(gt=0)
    absence_date: date
    attendance_id: Optional[int] = None


class CatchupProgressUpdate(BaseModel):
    status: Literal["Viewed", "In_Progress", "Completed"]


# =====================================
# WORKFLOW 04 & 09: LESSONS
# =====================================

@router.get("/lessons")
def get_lessons(current_user: dict = Depends(get_current_user_or_n8n)):
    role = current_user["account_type"]
    uid = current_user["user_id"]
    with engine.connect() as connection:
        if role in ("Admin", "System"):
            rows = connection.execute(text("SELECT * FROM lesson ORDER BY lesson_date DESC, lesson_id DESC")).mappings().all()
        elif role == "Teacher":
            rows = connection.execute(
                text("""
                    SELECT l.* FROM lesson l
                    JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                    WHERE ta.teacher_id = :uid
                    ORDER BY l.lesson_date DESC, l.lesson_id DESC
                """),
                {"uid": uid},
            ).mappings().all()
        elif role == "Student":
            rows = connection.execute(
                text("""
                    SELECT l.* FROM lesson l
                    JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                    JOIN student s ON s.class_id = ta.class_id
                    WHERE s.student_id = :uid AND l.status = 'Published'
                    ORDER BY l.lesson_date DESC, l.lesson_id DESC
                """),
                {"uid": uid},
            ).mappings().all()
        else:
            raise HTTPException(status_code=403, detail="Not authorized to view lessons")
        return [dict(r) for r in rows]


@router.get("/lessons/{lesson_id}")
def get_lesson_details(lesson_id: int, current_user: dict = Depends(get_current_user_or_n8n)):
    with engine.connect() as connection:
        lesson = connection.execute(
            text("""
                SELECT l.*, ta.teacher_id, ta.subject_id, ta.class_id
                FROM lesson l
                JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                WHERE l.lesson_id = :lid
            """),
            {"lid": lesson_id},
        ).mappings().first()
        if not lesson:
            raise HTTPException(status_code=404, detail="Lesson not found")

        if current_user["account_type"] == "Student":
            if lesson["status"] != "Published":
                raise HTTPException(status_code=403, detail="Lesson is not published yet")
            in_class = connection.execute(
                text("SELECT 1 FROM student WHERE student_id = :sid AND class_id = :cid"),
                {"sid": current_user["user_id"], "cid": lesson["class_id"]},
            ).first()
            if not in_class:
                raise HTTPException(status_code=403, detail="Not enrolled in this class")

        materials = [
            dict(r)
            for r in connection.execute(
                text("SELECT * FROM lessonmaterial WHERE lesson_id = :lid ORDER BY material_id"),
                {"lid": lesson_id},
            ).mappings().all()
        ]
        result = dict(lesson)
        result["materials"] = materials
        return result


@router.post("/lessons", status_code=201)
def create_lesson(body: LessonCreate, current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] not in ("Admin", "Teacher"):
        raise HTTPException(status_code=403, detail="Only Teacher or Admin can create lessons")

    with engine.begin() as connection:
        ta = connection.execute(
            text("SELECT teacher_id FROM teachingassignment WHERE teaching_assignment_id = :ta_id"),
            {"ta_id": body.teaching_assignment_id},
        ).mappings().first()
        if not ta:
            raise HTTPException(status_code=404, detail="Teaching assignment not found")
        if current_user["account_type"] == "Teacher" and ta["teacher_id"] != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="Not your teaching assignment")

        row = connection.execute(
            text("""
                INSERT INTO lesson (
                    teaching_assignment_id, lesson_title, lesson_date, description,
                    material_url, summary, learning_objectives, status
                )
                VALUES (
                    :ta_id, :title, :ldate, :desc, :murl, :summary, :obj, 'Draft'
                )
                RETURNING *
            """),
            {
                "ta_id": body.teaching_assignment_id,
                "title": body.lesson_title,
                "ldate": body.lesson_date,
                "desc": body.description,
                "murl": body.material_url,
                "summary": body.summary,
                "obj": body.learning_objectives,
            },
        ).mappings().first()
    return dict(row)


@router.post("/lessons/{lesson_id}/materials", status_code=201)
def add_lesson_material(
    lesson_id: int,
    body: LessonMaterialCreate,
    current_user: dict = Depends(get_current_user),
):
    if current_user["account_type"] not in ("Admin", "Teacher"):
        raise HTTPException(status_code=403, detail="Only Teacher or Admin can add lesson materials")

    with engine.begin() as connection:
        row = connection.execute(
            text("""
                INSERT INTO lessonmaterial (lesson_id, title, material_type, file_url)
                VALUES (:lid, :title, :mtype, :furl)
                RETURNING *
            """),
            {"lid": lesson_id, "title": body.title, "mtype": body.material_type, "furl": body.file_url},
        ).mappings().first()
    return dict(row)


@router.post("/lessons/{lesson_id}/ai-assist")
def save_ai_teacher_assistant_draft(
    lesson_id: int,
    body: Optional[LessonAIDraft] = None,
    current_user: dict = Depends(get_current_user_or_n8n),
):
    """Workflow 09: Generates or saves AI summary/objectives/questions using Gemini API."""
    if current_user["account_type"] not in ("Admin", "Teacher", "System"):
        raise HTTPException(status_code=403, detail="Access denied")

    # إذا لم يرسل المعلم مسودة جاهزة، يقوم Gemini بتوليدها تلقائياً من بيانات الدرس
    if body is None or (
        body.ai_draft_summary is None
        and body.learning_objectives is None
        and body.ai_review_questions is None
    ):
        try:
            updated_lesson = generate_lesson_ai_draft(lesson_id)
            return {
                "message": "AI draft generated by Gemini for teacher review (not yet published)",
                "lesson": updated_lesson,
            }
        except ValueError:
            raise HTTPException(status_code=404, detail="Lesson not found")
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Gemini AI draft generation failed: {str(exc)}")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE lesson
                SET ai_draft_summary = COALESCE(:draft, ai_draft_summary),
                    learning_objectives = COALESCE(:obj, learning_objectives),
                    ai_review_questions = COALESCE(CAST(:qs AS jsonb), ai_review_questions),
                    status = CASE WHEN status = 'Draft' THEN 'AI_Reviewed' ELSE status END
                WHERE lesson_id = :lid
                RETURNING *
            """),
            {
                "lid": lesson_id,
                "draft": body.ai_draft_summary,
                "obj": body.learning_objectives,
                "qs": json.dumps(body.ai_review_questions) if body.ai_review_questions is not None else None,
            },
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Lesson not found")
    return {"message": "AI draft saved for teacher review (not yet published)", "lesson": dict(updated)}


@router.post("/lessons/{lesson_id}/publish")
def publish_lesson(
    lesson_id: int,
    body: Optional[LessonPublishApprove] = None,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 04 & 09: Teacher approves and publishes lesson -> emits 'lesson.published'."""
    if current_user["account_type"] not in ("Admin", "Teacher"):
        raise HTTPException(status_code=403, detail="Only Teacher or Admin can publish lessons")

    with engine.begin() as connection:
        ta = connection.execute(
            text("""
                SELECT l.lesson_id, l.lesson_title, l.lesson_date, ta.teacher_id, ta.subject_id, ta.class_id
                FROM lesson l
                JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                WHERE l.lesson_id = :lid
            """),
            {"lid": lesson_id},
        ).mappings().first()
        if not ta:
            raise HTTPException(status_code=404, detail="Lesson not found")
        if current_user["account_type"] == "Teacher" and ta["teacher_id"] != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="You cannot publish another teacher's lesson")

        updated = connection.execute(
            text("""
                UPDATE lesson
                SET status = 'Published',
                    summary = COALESCE(:summary, summary, ai_draft_summary),
                    learning_objectives = COALESCE(:obj, learning_objectives),
                    published_at = CURRENT_TIMESTAMP
                WHERE lesson_id = :lid
                RETURNING *
            """),
            {
                "lid": lesson_id,
                "summary": body.summary if body else None,
                "obj": body.learning_objectives if body else None,
            },
        ).mappings().first()

        emit_event(
            connection,
            event_type="lesson.published",
            entity_type="lesson",
            entity_id=lesson_id,
            payload={
                "lesson_id": lesson_id,
                "teacher_id": ta["teacher_id"],
                "subject_id": ta["subject_id"],
                "class_id": ta["class_id"],
                "lesson_title": ta["lesson_title"],
                "lesson_date": str(ta["lesson_date"]),
            },
            idempotency_key=f"lesson.published:{lesson_id}",
        )

    return {"message": "Lesson published and students notified", "lesson": dict(updated)}


@router.patch("/lessons/{lesson_id}/rag-status")
def update_rag_status(
    lesson_id: int,
    body: RagStatusUpdate,
    current_user: dict = Depends(get_current_user_or_n8n),
):
    if current_user["account_type"] not in ("Admin", "System"):
        raise HTTPException(status_code=403, detail="Admin or system required")

    with engine.begin() as connection:
        connection.execute(
            text("UPDATE lesson SET rag_indexed = :idx WHERE lesson_id = :lid"),
            {"idx": body.rag_indexed, "lid": lesson_id},
        )
        if body.material_id and body.rag_status:
            connection.execute(
                text("""
                    UPDATE lessonmaterial
                    SET rag_status = :rstatus, chunk_count = COALESCE(:cnt, chunk_count)
                    WHERE material_id = :mid
                """),
                {"rstatus": body.rag_status, "cnt": body.chunk_count, "mid": body.material_id},
            )
    return {"message": "RAG indexing status updated"}


# =====================================
# WORKFLOW 05: ABSENCE RECOVERY (CATCH-UP)
# =====================================

@router.post("/catchup/generate", status_code=201)
def generate_catchup_package(
    body: CatchupGenerateRequest,
    current_user: dict = Depends(get_current_user_or_n8n),
):
    """Workflow 05: Builds My Missed Lessons package using Gemini AI."""
    if current_user["account_type"] not in ("Admin", "System", "Teacher", "Student"):
        raise HTTPException(status_code=403, detail="Access denied")

    if current_user["account_type"] == "Student" and current_user["user_id"] != body.student_id:
        raise HTTPException(status_code=403, detail="Students can only generate catch-up for themselves")

    try:
        created_items = generate_absence_catchup(
            student_id=body.student_id,
            absence_date=body.absence_date,
            attendance_id=body.attendance_id,
        )
        return {
            "student_id": body.student_id,
            "absence_date": str(body.absence_date),
            "generated_by": "Gemini AI",
            "catchup_lessons": created_items,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate catch-up package: {str(exc)}")


@router.get("/catchup/my-missed-lessons")
def get_my_missed_lessons(current_user: dict = Depends(get_current_user)):
    """Workflow 05: Student views their 'My Missed Lessons' catch-up workspace."""
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can access their missed lessons")

    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT lc.catchup_id, lc.absence_date, lc.status, lc.summary_text,
                       l.lesson_id, l.lesson_title, l.lesson_date, l.description,
                       sub.subject_id, sub.subject_name
                FROM lessoncatchup lc
                JOIN lesson l ON l.lesson_id = lc.lesson_id
                JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                JOIN subject sub ON sub.subject_id = ta.subject_id
                WHERE lc.student_id = :sid
                ORDER BY lc.absence_date DESC NULLS LAST, lc.catchup_id DESC
            """),
            {"sid": current_user["user_id"]},
        ).mappings().all()
    return {"missed_lessons": [dict(r) for r in rows]}


@router.patch("/catchup/{catchup_id}/progress")
def update_catchup_progress(
    catchup_id: int,
    body: CatchupProgressUpdate,
    current_user: dict = Depends(get_current_user),
):
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can update catch-up progress")

    with engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE lessoncatchup
                SET status = :status,
                    viewed_at = CASE WHEN :status = 'Viewed' AND viewed_at IS NULL THEN CURRENT_TIMESTAMP ELSE viewed_at END,
                    started_at = CASE WHEN :status = 'In_Progress' AND started_at IS NULL THEN CURRENT_TIMESTAMP ELSE started_at END,
                    completed_at = CASE WHEN :status = 'Completed' THEN CURRENT_TIMESTAMP ELSE completed_at END
                WHERE catchup_id = :cid AND student_id = :sid
                RETURNING *
            """),
            {"cid": catchup_id, "sid": current_user["user_id"], "status": body.status},
        ).mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Catch-up record not found")

        if body.status == "Completed":
            connection.execute(
                text("""
                    INSERT INTO learningactivitylog (student_id, activity_type, entity_type, entity_id)
                    VALUES (:sid, 'catchup.lesson_completed', 'lessoncatchup', :cid)
                """),
                {"sid": current_user["user_id"], "cid": catchup_id},
            )
            emit_event(
                connection,
                event_type="catchup.lesson_completed",
                entity_type="lessoncatchup",
                entity_id=catchup_id,
                payload={"student_id": current_user["user_id"], "lesson_id": updated["lesson_id"], "catchup_id": catchup_id},
                idempotency_key=f"catchup.lesson_completed:{catchup_id}",
            )
    return {"message": "Catch-up progress updated", "catchup": dict(updated)}