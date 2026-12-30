import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ai_engine import generate_ai_chat_reply, generate_ai_practice_quiz
from auth import get_current_user, get_current_user_or_n8n
from database import engine
from events import emit_event

router = APIRouter(tags=["AI Chatbot & Quick Quizzes"])


# =====================================
# WORKFLOW 07: AI LEARNING ASSISTANT CHATBOT
# =====================================

class ChatStartRequest(BaseModel):
    lesson_id: Optional[int] = Field(default=None, gt=0)
    subject_id: Optional[int] = Field(default=None, gt=0)
    catchup_id: Optional[int] = Field(default=None, gt=0)
    title: Optional[str] = Field(default=None, max_length=150)
    initial_message: Optional[str] = None


class ChatMessageCreate(BaseModel):
    sender: Literal["user", "assistant"] = "user"
    content: str = Field(min_length=1)
    sources: Optional[list[dict]] = None


@router.post("/ai/chat/start", status_code=201)
def start_ai_chat(body: ChatStartRequest, current_user: dict = Depends(get_current_user)):
    """Workflow 07: Starts an AI learning session and generates an immediate Gemini reply if initial_message is sent."""
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can start student assistant chats")

    student_id = current_user["user_id"]
    with engine.begin() as connection:
        if body.lesson_id:
            allowed = connection.execute(
                text("""
                    SELECT 1 FROM lesson l
                    JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                    JOIN student s ON s.class_id = ta.class_id
                    WHERE l.lesson_id = :lid AND s.student_id = :sid AND l.status = 'Published'
                """),
                {"lid": body.lesson_id, "sid": student_id},
            ).first()
            if not allowed:
                raise HTTPException(status_code=403, detail="Lesson not accessible or not published")

        conv = connection.execute(
            text("""
                INSERT INTO aiconversation (
                    student_id, lesson_id, subject_id, catchup_id, agent_type, title, status
                )
                VALUES (
                    :sid, :lid, :subid, :cid, 'Student Assistant', :title, 'Active'
                )
                RETURNING *
            """),
            {
                "sid": student_id,
                "lid": body.lesson_id,
                "subid": body.subject_id,
                "cid": body.catchup_id,
                "title": body.title or "Lesson Explanation",
            },
        ).mappings().first()

        user_msg = None
        if body.initial_message:
            user_msg = connection.execute(
                text("INSERT INTO aimessage (conversation_id, sender, content) VALUES (:conv_id, 'user', :content) RETURNING *"),
                {"conv_id": conv["conversation_id"], "content": body.initial_message},
            ).mappings().first()

    assistant_msg = None
    if body.initial_message:
        try:
            assistant_msg = generate_ai_chat_reply(
                conversation_id=conv["conversation_id"],
                user_message=body.initial_message,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Gemini AI chat error: {str(exc)}")

    return {
        "conversation": dict(conv),
        "user_message": dict(user_msg) if user_msg else None,
        "assistant_message": assistant_msg,
    }


@router.get("/ai/chat/{conversation_id}/messages")
def get_chat_messages(conversation_id: int, current_user: dict = Depends(get_current_user_or_n8n)):
    with engine.connect() as connection:
        conv = connection.execute(
            text("SELECT * FROM aiconversation WHERE conversation_id = :cid AND deleted_at IS NULL"),
            {"cid": conversation_id},
        ).mappings().first()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        if current_user["account_type"] == "Student" and conv["student_id"] != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="Not your conversation")

        msgs = connection.execute(
            text("SELECT * FROM aimessage WHERE conversation_id = :cid ORDER BY created_at ASC, message_id ASC"),
            {"cid": conversation_id},
        ).mappings().all()
    return {"conversation": dict(conv), "messages": [dict(m) for m in msgs]}


@router.post("/ai/chat/{conversation_id}/messages", status_code=201)
def add_chat_message(
    conversation_id: int,
    body: ChatMessageCreate,
    current_user: dict = Depends(get_current_user_or_n8n),
):
    """Saves user message and automatically generates Gemini AI assistant reply when sender == 'user'."""
    with engine.begin() as connection:
        conv = connection.execute(
            text("SELECT student_id FROM aiconversation WHERE conversation_id = :cid AND deleted_at IS NULL"),
            {"cid": conversation_id},
        ).mappings().first()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        if current_user["account_type"] == "Student" and conv["student_id"] != current_user["user_id"]:
            raise HTTPException(status_code=403, detail="Not your conversation")

        msg = connection.execute(
            text("""
                INSERT INTO aimessage (conversation_id, sender, content, sources)
                VALUES (:cid, :sender, :content, CAST(:sources AS jsonb))
                RETURNING *
            """),
            {
                "cid": conversation_id,
                "sender": body.sender,
                "content": body.content,
                "sources": json.dumps(body.sources) if body.sources is not None else None,
            },
        ).mappings().first()

        connection.execute(
            text("UPDATE aiconversation SET last_message_at = CURRENT_TIMESTAMP WHERE conversation_id = :cid"),
            {"cid": conversation_id},
        )

    if body.sender == "user":
        try:
            assistant_msg = generate_ai_chat_reply(
                conversation_id=conversation_id,
                user_message=body.content,
            )
            return {
                "user_message": dict(msg),
                "assistant_message": assistant_msg,
            }
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Gemini AI reply failed: {str(exc)}")

    return dict(msg)


@router.post("/ai/chat/{conversation_id}/complete")
def complete_chat_session(conversation_id: int, current_user: dict = Depends(get_current_user_or_n8n)):
    """Workflow 07 & 12: Marks chat session completed and emits 'chat.session.completed'."""
    with engine.begin() as connection:
        conv = connection.execute(
            text("UPDATE aiconversation SET status = 'Completed' WHERE conversation_id = :cid RETURNING *"),
            {"cid": conversation_id},
        ).mappings().first()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")

        if conv["student_id"]:
            connection.execute(
                text("""
                    INSERT INTO learningactivitylog (student_id, activity_type, entity_type, entity_id)
                    VALUES (:sid, 'chat.session.completed', 'aiconversation', :cid)
                """),
                {"sid": conv["student_id"], "cid": conversation_id},
            )
            emit_event(
                connection,
                event_type="chat.session.completed",
                entity_type="aiconversation",
                entity_id=conversation_id,
                payload={"student_id": conv["student_id"], "lesson_id": conv["lesson_id"], "conversation_id": conversation_id},
                idempotency_key=f"chat.session.completed:{conversation_id}",
            )
    return {"message": "Chat session completed", "conversation": dict(conv)}


# =====================================
# WORKFLOW 08: AI QUICK QUIZ GENERATOR
# =====================================

class QuizRequestPayload(BaseModel):
    lesson_id: int = Field(gt=0)
    question_count: int = Field(default=5, ge=1, le=20)


class QuizQuestionCreate(BaseModel):
    question_text: str = Field(min_length=1)
    question_type: Literal["Multiple Choice", "True or False", "Short Answer"]
    options: Optional[list[str]] = None
    correct_answer: str
    explanation: Optional[str] = None
    marks: float = Field(default=1.0, gt=0)


class QuizCreatePayload(BaseModel):
    teaching_assignment_id: int = Field(gt=0)
    lesson_id: Optional[int] = None
    created_by_student_id: Optional[int] = None
    quiz_title: str = Field(min_length=1, max_length=150)
    description: Optional[str] = None
    is_practice: bool = True
    questions: list[QuizQuestionCreate]


class QuizAnswerItem(BaseModel):
    question_id: int
    student_answer: str
    ai_explanation: Optional[str] = None


class QuizAttemptSubmit(BaseModel):
    answers: list[QuizAnswerItem]


@router.post("/quizzes/request", status_code=201)
def request_practice_quiz(body: QuizRequestPayload, current_user: dict = Depends(get_current_user)):
    """Workflow 08: Generates an AI practice quiz immediately via Gemini API and returns the quiz + questions."""
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can request practice quizzes")

    try:
        quiz_data = generate_ai_practice_quiz(
            student_id=current_user["user_id"],
            lesson_id=body.lesson_id,
            question_count=body.question_count,
        )
        return {
            "message": "Practice quiz generated successfully",
            "generated_by": "Gemini AI",
            "quiz": quiz_data,
        }
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate practice quiz: {str(exc)}")


@router.post("/quizzes", status_code=201)
def create_quiz(body: QuizCreatePayload, current_user: dict = Depends(get_current_user_or_n8n)):
    """Workflow 08: Saves generated quiz & questions from AI or Teacher."""
    if current_user["account_type"] not in ("Admin", "Teacher", "System"):
        raise HTTPException(status_code=403, detail="Not authorized to create quizzes")

    total_marks = sum(q.marks for q in body.questions)
    if total_marks <= 0:
        raise HTTPException(status_code=422, detail="Quiz must have at least one question with positive marks")

    with engine.begin() as connection:
        quiz = connection.execute(
            text("""
                INSERT INTO quiz (
                    teaching_assignment_id, lesson_id, created_by_student_id,
                    quiz_title, description, total_marks, is_practice, is_official_approved
                )
                VALUES (
                    :ta_id, :lid, :sid, :title, :desc, :total, :is_practice, :approved
                )
                RETURNING *
            """),
            {
                "ta_id": body.teaching_assignment_id,
                "lid": body.lesson_id,
                "sid": body.created_by_student_id,
                "title": body.quiz_title,
                "desc": body.description,
                "total": total_marks,
                "is_practice": body.is_practice,
                "approved": (not body.is_practice),
            },
        ).mappings().first()

        for q in body.questions:
            connection.execute(
                text("""
                    INSERT INTO quizquestion (
                        quiz_id, question_text, question_type, options, correct_answer, explanation, marks
                    )
                    VALUES (
                        :qid, :qtext, :qtype, CAST(:opts AS jsonb), :ans, :exp, :marks
                    )
                """),
                {
                    "qid": quiz["quiz_id"],
                    "qtext": q.question_text,
                    "qtype": q.question_type,
                    "opts": json.dumps(q.options) if q.options is not None else None,
                    "ans": q.correct_answer,
                    "exp": q.explanation,
                    "marks": q.marks,
                },
            )
    return {"message": "Quiz created successfully", "quiz": dict(quiz)}


@router.get("/quizzes/{quiz_id}")
def get_quiz_details(quiz_id: int, current_user: dict = Depends(get_current_user_or_n8n)):
    with engine.connect() as connection:
        quiz = connection.execute(text("SELECT * FROM quiz WHERE quiz_id = :qid"), {"qid": quiz_id}).mappings().first()
        if not quiz:
            raise HTTPException(status_code=404, detail="Quiz not found")

        extra_cols = ", correct_answer, explanation" if current_user["account_type"] != "Student" else ""
        questions = connection.execute(
            text(f"""
                SELECT question_id, quiz_id, question_text, question_type, options, marks {extra_cols}
                FROM quizquestion WHERE quiz_id = :qid ORDER BY question_id
            """),
            {"qid": quiz_id},
        ).mappings().all()
        res = dict(quiz)
        res["questions"] = [dict(q) for q in questions]
        return res


@router.post("/quizzes/{quiz_id}/submit", status_code=201)
def submit_quiz_attempt(
    quiz_id: int,
    body: QuizAttemptSubmit,
    current_user: dict = Depends(get_current_user),
):
    """Workflow 08 & 12: Grades objective questions, records attempt, and emits 'quiz.completed'."""
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only students can submit quiz attempts")

    student_id = current_user["user_id"]
    with engine.begin() as connection:
        quiz = connection.execute(text("SELECT * FROM quiz WHERE quiz_id = :qid"), {"qid": quiz_id}).mappings().first()
        if not quiz:
            raise HTTPException(status_code=404, detail="Quiz not found")

        last_num = connection.execute(
            text("SELECT COALESCE(MAX(attempt_number), 0) FROM quizattempt WHERE quiz_id = :qid AND student_id = :sid"),
            {"qid": quiz_id, "sid": student_id},
        ).scalar()

        attempt = connection.execute(
            text("""
                INSERT INTO quizattempt (quiz_id, student_id, attempt_number, submitted_at, attempt_status)
                VALUES (:qid, :sid, :num, CURRENT_TIMESTAMP, 'Graded')
                RETURNING attempt_id
            """),
            {"qid": quiz_id, "sid": student_id, "num": last_num + 1},
        ).mappings().first()

        q_rows = {
            r["question_id"]: dict(r)
            for r in connection.execute(
                text("SELECT * FROM quizquestion WHERE quiz_id = :qid"), {"qid": quiz_id}
            ).mappings().all()
        }

        total_score = 0.0
        graded_details = []
        for ans in body.answers:
            q = q_rows.get(ans.question_id)
            if not q:
                continue
            is_correct = None
            marks_awarded = 0.0
            if q["question_type"] in ("Multiple Choice", "True or False") and q["correct_answer"] is not None:
                is_correct = ans.student_answer.strip().lower() == q["correct_answer"].strip().lower()
                marks_awarded = float(q["marks"]) if is_correct else 0.0
                total_score += marks_awarded

            connection.execute(
                text("""
                    INSERT INTO quizanswer (attempt_id, question_id, student_answer, is_correct, marks_awarded, ai_explanation)
                    VALUES (:aid, :qid, :sans, :isc, :marks, :exp)
                """),
                {
                    "aid": attempt["attempt_id"],
                    "qid": ans.question_id,
                    "sans": ans.student_answer,
                    "isc": is_correct,
                    "marks": marks_awarded,
                    "exp": ans.ai_explanation or (None if is_correct else q.get("explanation")),
                },
            )
            graded_details.append({
                "question_id": ans.question_id,
                "is_correct": is_correct,
                "marks_awarded": marks_awarded,
                "explanation": q.get("explanation"),
            })

        connection.execute(
            text("UPDATE quizattempt SET score = :score WHERE attempt_id = :aid"),
            {"score": total_score, "aid": attempt["attempt_id"]},
        )

        connection.execute(
            text("""
                INSERT INTO learningactivitylog (student_id, activity_type, entity_type, entity_id, metadata)
                VALUES (:sid, 'quiz.completed', 'quizattempt', :aid, CAST(:meta AS jsonb))
            """),
            {
                "sid": student_id,
                "aid": attempt["attempt_id"],
                "meta": json.dumps({"quiz_id": quiz_id, "score": total_score, "total_marks": float(quiz["total_marks"]), "is_practice": quiz["is_practice"]}),
            },
        )

        emit_event(
            connection,
            event_type="quiz.completed",
            entity_type="quizattempt",
            entity_id=attempt["attempt_id"],
            payload={
                "student_id": student_id,
                "quiz_id": quiz_id,
                "lesson_id": quiz["lesson_id"],
                "attempt_id": attempt["attempt_id"],
                "score": total_score,
                "total_marks": float(quiz["total_marks"]),
                "is_practice": quiz["is_practice"],
            },
            idempotency_key=f"quiz.completed:{attempt['attempt_id']}",
        )

    return {
        "attempt_id": attempt["attempt_id"],
        "score": total_score,
        "total_marks": float(quiz["total_marks"]),
        "is_practice": quiz["is_practice"],
        "results": graded_details,
    }


@router.patch("/quizzes/{quiz_id}/approve")
def approve_quiz_official(quiz_id: int, current_user: dict = Depends(get_current_user)):
    """Workflow 08: Teacher approves a practice quiz to count toward official grades."""
    if current_user["account_type"] not in ("Admin", "Teacher"):
        raise HTTPException(status_code=403, detail="Only Teacher or Admin can approve quizzes")

    with engine.begin() as connection:
        row = connection.execute(
            text("UPDATE quiz SET is_official_approved = true WHERE quiz_id = :qid RETURNING quiz_id, is_practice, is_official_approved"),
            {"qid": quiz_id},
        ).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Quiz not found")
    return {"message": "Quiz approved for official grading", "quiz": dict(row)}