import json
import os
import traceback
from datetime import date
from typing import Any, Optional

from google import genai
from google.genai import types
from sqlalchemy import text

from database import engine

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None
MODEL_NAME = "gemini-2.5-flash"


def _call_gemini_json(system_instruction: str, prompt: str) -> dict[str, Any]:
    """استدعاء Gemini API وإرجاع النتيجة بصيغة JSON مضمونة."""
    if not client:
        raise RuntimeError("GEMINI_API_KEY is not configured in environment variables.")

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            temperature=0.4,
        ),
    )
    return json.loads(response.text)


def _create_notification(
    connection,
    user_id: int,
    notif_type: str,
    title: str,
    message: str,
    link_url: Optional[str] = None,
):
    """إنشاء إشعار داخلي للمستخدم."""
    connection.execute(
        text("""
            INSERT INTO notification (user_id, type, title, message, link_url, is_read)
            VALUES (:user_id, :type, :title, :message, :link_url, FALSE)
        """),
        {
            "user_id": user_id,
            "type": notif_type,
            "title": title,
            "message": message,
            "link_url": link_url,
        },
    )


# ==============================================================================
# 1. WORKFLOW 06: توليد خطة المذاكرة الذكية (Study Plan + Revision + Blocks)
# ==============================================================================
def generate_ai_study_plan_for_student(
    student_id: int,
    week_start_date: date,
    week_end_date: date,
) -> dict[str, Any]:
    with engine.begin() as conn:
        student = conn.execute(
            text("SELECT student_id, name, class_id FROM student WHERE student_id = :sid"),
            {"sid": student_id},
        ).mappings().first()

        if not student:
            raise ValueError("Student not found")

        tasks = [
            dict(r)
            for r in conn.execute(
                text("""
                    SELECT st.student_task_id, st.status, a.title, a.due_date, a.priority, sub.subject_name
                    FROM studenttask st
                    JOIN assignment a ON a.assignment_id = st.assignment_id
                    JOIN teachingassignment ta ON ta.teaching_assignment_id = a.teaching_assignment_id
                    JOIN subject sub ON sub.subject_id = ta.subject_id
                    WHERE st.student_id = :sid AND st.status <> 'Completed'
                    ORDER BY a.due_date ASC
                """),
                {"sid": student_id},
            ).mappings().all()
        ]

        exams = [
            dict(r)
            for r in conn.execute(
                text("""
                    SELECT e.exam_id, e.exam_title, e.exam_date, e.start_time, e.duration, sub.subject_name
                    FROM exam e
                    JOIN teachingassignment ta ON ta.teaching_assignment_id = e.teaching_assignment_id
                    JOIN subject sub ON sub.subject_id = ta.subject_id
                    WHERE ta.class_id = :cid AND e.exam_date >= :wstart
                    ORDER BY e.exam_date ASC
                """),
                {"cid": student["class_id"], "wstart": week_start_date},
            ).mappings().all()
        ]

        availability = [
            dict(r)
            for r in conn.execute(
                text("""
                    SELECT day_of_week, available_from, available_to
                    FROM studentavailability
                    WHERE student_id = :sid
                """),
                {"sid": student_id},
            ).mappings().all()
        ]

        timetable = [
            dict(r)
            for r in conn.execute(
                text("""
                    SELECT cs.day_of_week, cs.start_time, cs.end_time, sub.subject_name
                    FROM classschedule cs
                    JOIN teachingassignment ta ON ta.teaching_assignment_id = cs.teaching_assignment_id
                    JOIN subject sub ON sub.subject_id = ta.subject_id
                    WHERE ta.class_id = :cid
                """),
                {"cid": student["class_id"]},
            ).mappings().all()
        ]

        system_prompt = (
            "أنت مخطط دراسي ذكي في منصة RAFIQ التعليمية. صمم جدول مذاكرة أسبوعي عملي للطالب "
            "يراعي أوقات فراغه وجدول حصصه والواجبات والاختبارات القادمة بدون أي تعارض زمني.\n"
            "أرجع النتيجة بصيغة JSON فقط بالهيكل التالي:\n"
            '{"revision_summary": "ملخص الخطة الذكية", '
            '"blocks": [{"student_task_id": int_or_null, "exam_id": int_or_null, '
            '"activity_title": "عنوان الجلسة", "activity_type": "Task|Exam|Study|Revision|Other", '
            '"scheduled_date": "YYYY-MM-DD", "start_time": "HH:MM:SS", "end_time": "HH:MM:SS"}]}'
        )

        user_prompt = (
            f"الطالب: {student['name']}\n"
            f"بداية الأسبوع: {week_start_date} | نهاية الأسبوع: {week_end_date}\n"
            f"المهام غير المكتملة: {json.dumps(tasks, default=str)}\n"
            f"الاختبارات القادمة: {json.dumps(exams, default=str)}\n"
            f"أوقات التفرغ المتاحة: {json.dumps(availability, default=str)}\n"
            f"جدول الحصص المدرسي (تجنب التعارض معه): {json.dumps(timetable, default=str)}\n"
            "أنشئ جلسات مذاكرة متوازنة داخل نطاق تواريخ الأسبوع فقط، وتأكد أن end_time بعد start_time."
        )

        ai_data = _call_gemini_json(system_prompt, user_prompt)

        study_plan_id = conn.execute(
            text("""
                INSERT INTO studyplan (student_id, week_start_date, week_end_date, plan_status)
                VALUES (:sid, :wstart, :wend, 'Active')
                RETURNING study_plan_id
            """),
            {"sid": student_id, "wstart": week_start_date, "wend": week_end_date},
        ).scalar_one()

        revision_id = conn.execute(
            text("""
                INSERT INTO planrevision (study_plan_id, revision_number, change_reason, revision_summary)
                VALUES (:pid, 1, 'AI Generated Plan', :summary)
                RETURNING revision_id
            """),
            {
                "pid": study_plan_id,
                "summary": ai_data.get("revision_summary", "خطة مذاكرة ذكية مولّدة بواسطة Gemini AI"),
            },
        ).scalar_one()

        created_blocks = []
        for blk in ai_data.get("blocks", []):
            atype = blk.get("activity_type", "Study")
            if atype not in ("Task", "Exam", "Study", "Revision", "Other"):
                atype = "Study"

            task_id = blk.get("student_task_id") if atype == "Task" else None
            exam_id = blk.get("exam_id") if atype == "Exam" else None
            if atype == "Task" and not task_id:
                atype = "Study"
            if atype == "Exam" and not exam_id:
                atype = "Revision"

            inserted = conn.execute(
                text("""
                    INSERT INTO studyplanblock (
                        revision_id, student_task_id, exam_id, activity_title,
                        activity_type, scheduled_date, start_time, end_time, status
                    )
                    VALUES (
                        :rev_id, :task_id, :exam_id, :title,
                        :atype, :sdate, :stime, :etime, 'Pending'
                    )
                    RETURNING *
                """),
                {
                    "rev_id": revision_id,
                    "task_id": task_id,
                    "exam_id": exam_id,
                    "title": blk.get("activity_title", "جلسة مذاكرة"),
                    "atype": atype,
                    "sdate": blk.get("scheduled_date", str(week_start_date)),
                    "stime": blk.get("start_time", "16:00:00"),
                    "etime": blk.get("end_time", "17:00:00"),
                },
            ).mappings().first()
            created_blocks.append(dict(inserted))

        _create_notification(
            conn,
            user_id=student_id,
            notif_type="StudyPlan",
            title="خطتك الدراسية الأسبوعية جاهزة!",
            message="قام المساعد الذكي بإعداد جدول مذاكرتك الأسبوعي بناءً على مهامك واختباراتك.",
            link_url=f"/study-planner/plans/{study_plan_id}",
        )

        return {
            "study_plan_id": study_plan_id,
            "revision_id": revision_id,
            "revision_summary": ai_data.get("revision_summary"),
            "blocks": created_blocks,
        }


# ==============================================================================
# 2. WORKFLOW 07: شات بوت المساعد التعليمي (AI Learning Assistant Chatbot)
# ==============================================================================
def generate_ai_chat_reply(conversation_id: int, user_message: str) -> dict[str, Any]:
    """يولد رداً تعليمياً ذكياً للطالب بالاعتماد على سياق الدرس والرسائل السابقة."""
    with engine.begin() as conn:
        conv = conn.execute(
            text("""
                SELECT c.*, l.lesson_title, l.description AS lesson_desc,
                       l.summary AS lesson_summary, l.learning_objectives,
                       sub.subject_name
                FROM aiconversation c
                LEFT JOIN lesson l ON l.lesson_id = c.lesson_id
                LEFT JOIN subject sub ON sub.subject_id = c.subject_id
                WHERE c.conversation_id = :cid
            """),
            {"cid": conversation_id},
        ).mappings().first()

        if not conv:
            raise ValueError("Conversation not found")

        history = conn.execute(
            text("""
                SELECT sender, content
                FROM aimessage
                WHERE conversation_id = :cid
                ORDER BY created_at DESC, message_id DESC
                LIMIT 10
            """),
            {"cid": conversation_id},
        ).mappings().all()
        history_ordered = list(reversed([dict(h) for h in history]))

        lesson_context = ""
        sources = []
        if conv["lesson_id"]:
            lesson_context = (
                f"المادة: {conv['subject_name'] or 'غير محددة'}\n"
                f"عنوان الدرس: {conv['lesson_title']}\n"
                f"الأهداف: {conv['learning_objectives'] or ''}\n"
                f"ملخص الدرس: {conv['lesson_summary'] or conv['lesson_desc'] or ''}\n"
            )
            sources.append({
                "type": "lesson",
                "lesson_id": conv["lesson_id"],
                "title": conv["lesson_title"],
            })

        system_prompt = (
            "أنت 'رفيق' (RAFIQ)، مساعد تعليمي ذكي وودود للطلاب. اشرح المفاهيم بوضوح وبساطة، "
            "استخدم أمثلة تطبيقية، ولا تعطِ إجابات الواجبات الجاهزة مباشرة بل وجّه الطالب للفهم.\n"
            "أرجع JSON فقط بالهيكل التالي:\n"
            '{"reply": "نص الرد التعليمي المنسق باللغة العربية", "follow_up_suggestion": "سؤال أو خطوة تالية مقترحة للطالب"}'
        )

        user_prompt = (
            f"سياق الدرس الحالي:\n{lesson_context or 'محادثة تعليمية عامة'}\n\n"
            f"سجل المحادثة السابق:\n{json.dumps(history_ordered, ensure_ascii=False)}\n\n"
            f"رسالة الطالب الجديدة:\n{user_message}"
        )

        ai_res = _call_gemini_json(system_prompt, user_prompt)
        reply_text = ai_res.get("reply", "أهلاً بك! كيف يمكنني مساعدتك في فهم هذا الدرس؟")
        if ai_res.get("follow_up_suggestion"):
            reply_text += f"\n\n💡 **اقتراح للمتابعة:** {ai_res['follow_up_suggestion']}"

        assistant_msg = conn.execute(
            text("""
                INSERT INTO aimessage (conversation_id, sender, content, sources)
                VALUES (:cid, 'assistant', :content, CAST(:sources AS jsonb))
                RETURNING *
            """),
            {
                "cid": conversation_id,
                "content": reply_text,
                "sources": json.dumps(sources) if sources else None,
            },
        ).mappings().first()

        conn.execute(
            text("UPDATE aiconversation SET last_message_at = CURRENT_TIMESTAMP WHERE conversation_id = :cid"),
            {"cid": conversation_id},
        )

        return dict(assistant_msg)


# ==============================================================================
# 3. WORKFLOW 08: مولد الاختبارات التدريبية القصيرة (AI Quick Quiz Generator)
# ==============================================================================
def generate_ai_practice_quiz(
    student_id: int,
    lesson_id: int,
    question_count: int = 5,
) -> dict[str, Any]:
    """يولد اختباراً تدريبياً من محتوى الدرس عبر Gemini ويحفظه في quiz و quizquestion."""
    with engine.begin() as conn:
        lesson = conn.execute(
            text("""
                SELECT l.lesson_id, l.teaching_assignment_id, l.lesson_title,
                       l.description, l.summary, l.learning_objectives,
                       sub.subject_name
                FROM lesson l
                JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                JOIN subject sub ON sub.subject_id = ta.subject_id
                JOIN student s ON s.class_id = ta.class_id
                WHERE l.lesson_id = :lid AND s.student_id = :sid AND l.status = 'Published'
            """),
            {"lid": lesson_id, "sid": student_id},
        ).mappings().first()

        if not lesson:
            raise ValueError("Published lesson not found for this student's class")

        system_prompt = (
            "أنت خبير تقييم تربوي. أنشئ اختباراً تدريبياً تفاعلياً للطالب بناءً على محتوى الدرس باللغة العربية.\n"
            "يجب أن يكون نوع كل سؤال حصراً أحد القيم التالية: 'Multiple Choice' أو 'True or False' أو 'Short Answer'.\n"
            "في حال 'Multiple Choice' ضع 4 خيارات في قائمة options، وفي حال 'True or False' ضع ['صح', 'خطأ'].\n"
            "أرجع JSON فقط بالهيكل التالي:\n"
            '{"quiz_title": "عنوان الاختبار", "description": "وصف قصير", '
            '"questions": [{"question_text": "نص السؤال", "question_type": "Multiple Choice", '
            '"options": ["خيار 1", "خيار 2", "خيار 3", "خيار 4"], '
            '"correct_answer": "الإجابة الصحيحة مطابقة لأحد الخيارات", "explanation": "شرح سبب صحة الإجابة", "marks": 1.0}]}'
        )

        user_prompt = (
            f"المادة: {lesson['subject_name']}\n"
            f"عنوان الدرس: {lesson['lesson_title']}\n"
            f"الأهداف التعليمية: {lesson['learning_objectives'] or ''}\n"
            f"محتوى وملخص الدرس: {lesson['summary'] or lesson['description'] or lesson['lesson_title']}\n"
            f"عدد الأسئلة المطلوبة: {question_count}"
        )

        ai_quiz = _call_gemini_json(system_prompt, user_prompt)
        questions_data = ai_quiz.get("questions", [])
        if not questions_data:
            raise RuntimeError("Gemini failed to generate quiz questions")

        total_marks = sum(float(q.get("marks", 1.0)) for q in questions_data)

        quiz_row = conn.execute(
            text("""
                INSERT INTO quiz (
                    teaching_assignment_id, lesson_id, created_by_student_id,
                    quiz_title, description, total_marks, is_practice, is_official_approved
                )
                VALUES (
                    :ta_id, :lid, :sid, :title, :desc, :total, TRUE, FALSE
                )
                RETURNING *
            """),
            {
                "ta_id": lesson["teaching_assignment_id"],
                "lid": lesson_id,
                "sid": student_id,
                "title": ai_quiz.get("quiz_title", f"تدريب: {lesson['lesson_title']}"),
                "desc": ai_quiz.get("description", "اختبار تدريبي مولّد بواسطة Gemini AI"),
                "total": total_marks,
            },
        ).mappings().first()

        created_questions = []
        for q in questions_data:
            qtype = q.get("question_type", "Multiple Choice")
            if qtype not in ("Multiple Choice", "True or False", "Short Answer"):
                qtype = "Multiple Choice"

            q_inserted = conn.execute(
                text("""
                    INSERT INTO quizquestion (
                        quiz_id, question_text, question_type, options, correct_answer, explanation, marks
                    )
                    VALUES (
                        :qid, :qtext, :qtype, CAST(:opts AS jsonb), :ans, :exp, :marks
                    )
                    RETURNING question_id, quiz_id, question_text, question_type, options, marks
                """),
                {
                    "qid": quiz_row["quiz_id"],
                    "qtext": q["question_text"],
                    "qtype": qtype,
                    "opts": json.dumps(q.get("options"), ensure_ascii=False) if q.get("options") else None,
                    "ans": q["correct_answer"],
                    "exp": q.get("explanation"),
                    "marks": float(q.get("marks", 1.0)),
                },
            ).mappings().first()
            created_questions.append(dict(q_inserted))

        res = dict(quiz_row)
        res["questions"] = created_questions
        return res


# ==============================================================================
# 4. WORKFLOW 09: مساعد المعلم الذكي للدروس (AI Teacher Assistant)
# ==============================================================================
def generate_lesson_ai_draft(lesson_id: int) -> dict[str, Any]:
    with engine.begin() as conn:
        lesson = conn.execute(
            text("""
                SELECT l.lesson_id, l.lesson_title, l.description, l.summary, l.learning_objectives,
                       sub.subject_name
                FROM lesson l
                JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                JOIN subject sub ON sub.subject_id = ta.subject_id
                WHERE l.lesson_id = :lid
            """),
            {"lid": lesson_id},
        ).mappings().first()

        if not lesson:
            raise ValueError("Lesson not found")

        system_prompt = (
            "أنت مساعد أكاديمي للمعلم. قم بصياغة ملخص احترافي للدرس، وأهداف تعليمية واضحة، "
            "وأسئلة مراجعة متنوعة للطلاب باللغة العربية.\n"
            "أرجع JSON فقط بالهيكل التالي:\n"
            '{"ai_draft_summary": "ملخص الدرس", '
            '"learning_objectives": "الأهداف التعليمية في نقاط", '
            '"ai_review_questions": [{"question": "السؤال", "options": ["أ", "ب", "ج", "د"], "answer": "الإجابة الصحيحة"}]}'
        )

        user_prompt = (
            f"المادة: {lesson['subject_name']}\n"
            f"عنوان الدرس: {lesson['lesson_title']}\n"
            f"وصف الدرس: {lesson['description'] or 'غير متوفر'}\n"
            f"ملاحظات إضافية: {lesson['summary'] or ''}"
        )

        ai_result = _call_gemini_json(system_prompt, user_prompt)

        updated = conn.execute(
            text("""
                UPDATE lesson
                SET ai_draft_summary = :draft,
                    learning_objectives = COALESCE(:obj, learning_objectives),
                    ai_review_questions = CAST(:qs AS jsonb),
                    status = CASE WHEN status = 'Draft' THEN 'AI_Reviewed' ELSE status END
                WHERE lesson_id = :lid
                RETURNING *
            """),
            {
                "lid": lesson_id,
                "draft": ai_result.get("ai_draft_summary"),
                "obj": ai_result.get("learning_objectives"),
                "qs": json.dumps(ai_result.get("ai_review_questions", []), ensure_ascii=False),
            },
        ).mappings().first()

        return dict(updated)


# ==============================================================================
# 5. WORKFLOW 05: تعويض الدروس الفائتة بسبب الغياب (Absence Catch-Up)
# ==============================================================================
def generate_absence_catchup(student_id: int, absence_date: date, attendance_id: Optional[int] = None) -> list[dict[str, Any]]:
    with engine.begin() as conn:
        student = conn.execute(
            text("SELECT student_id, name, class_id FROM student WHERE student_id = :sid"),
            {"sid": student_id},
        ).mappings().first()

        if not student or not student["class_id"]:
            return []

        lessons = conn.execute(
            text("""
                SELECT l.lesson_id, l.lesson_title, l.description, l.summary, l.learning_objectives, sub.subject_name
                FROM lesson l
                JOIN teachingassignment ta ON ta.teaching_assignment_id = l.teaching_assignment_id
                JOIN subject sub ON sub.subject_id = ta.subject_id
                WHERE ta.class_id = :cid
                  AND l.lesson_date = :adate
                  AND l.status = 'Published'
            """),
            {"cid": student["class_id"], "adate": absence_date},
        ).mappings().all()

        created_items = []
        for l in lessons:
            ai_summary = _call_gemini_json(
                'أنت معلم خصوصي ذكي. اكتب رسالة تعويض مبسطة للطالب تشرح له ما فاته في الدرس بأسلوب مشجع. أرجع JSON: {"catchup_summary": "..."}',
                f"الطالب: {student['name']} | المادة: {l['subject_name']} | الدرس: {l['lesson_title']}\nملخص المعلم: {l['summary'] or l['description'] or ''}",
            ).get("catchup_summary", l["summary"] or l["lesson_title"])

            row = conn.execute(
                text("""
                    INSERT INTO lessoncatchup (
                        student_id, lesson_id, attendance_id, absence_date,
                        summary_text, generated_by, status, sent_at
                    )
                    VALUES (
                        :sid, :lid, :aid, :adate,
                        :summary, 'AI', 'Sent', CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (student_id, lesson_id) DO UPDATE SET
                        absence_date = COALESCE(lessoncatchup.absence_date, EXCLUDED.absence_date),
                        summary_text = EXCLUDED.summary_text
                    RETURNING catchup_id, lesson_id, status
                """),
                {
                    "sid": student_id,
                    "lid": l["lesson_id"],
                    "aid": attendance_id,
                    "adate": absence_date,
                    "summary": ai_summary,
                },
            ).mappings().first()
            created_items.append({**dict(row), "subject_name": l["subject_name"], "lesson_title": l["lesson_title"]})

        if created_items:
            _create_notification(
                conn,
                user_id=student_id,
                notif_type="CatchUp",
                title="ملخصات الدروس التي فاتتك جاهزة",
                message=f"تم تجهيز {len(created_items)} درس تعويضي عن يوم {absence_date}.",
                link_url="/catchup/my-missed-lessons",
            )

        return created_items


# ==============================================================================
# 6. WORKFLOW 10: تحليلات الإدارة الذكية (Admin AI Insights)
# ==============================================================================
def generate_admin_ai_insights(metrics: dict[str, Any]) -> str:
    system_prompt = (
        "أنت مستشار تحليل بيانات تعليمية لمدير المدرسة في منصة RAFIQ. "
        "حلل المؤشرات المجمعة التالية وقدم ملخصاً تنفيذياً وتوصيات عملية باللغة العربية.\n"
        'أرجع JSON فقط بالهيكل: {"ai_insights": "نص التحليل والتوصيات في نقاط منظمة"}'
    )
    res = _call_gemini_json(system_prompt, f"مؤشرات المدرسة الحالية: {json.dumps(metrics, default=str)}")
    return res.get("ai_insights", "")


# ==============================================================================
# 7. WORKFLOW 13: التقرير الأسبوعي لولي الأمر (Parent Weekly AI Summary)
# ==============================================================================
def generate_parent_weekly_summary(student_id: int, week_start_date: date, week_end_date: date) -> dict[str, Any]:
    with engine.connect() as conn:
        student = conn.execute(
            text("SELECT name, student_code FROM student WHERE student_id = :sid"),
            {"sid": student_id},
        ).mappings().first()

        attendance = [
            dict(r)
            for r in conn.execute(
                text("""
                    SELECT status, COUNT(*) AS count
                    FROM attendance
                    WHERE student_id = :sid AND attendance_date BETWEEN :wstart AND :wend
                    GROUP BY status
                """),
                {"sid": student_id, "wstart": week_start_date, "wend": week_end_date},
            ).mappings().all()
        ]

        activities = [
            dict(r)
            for r in conn.execute(
                text("""
                    SELECT activity_type, COUNT(*) AS count
                    FROM learningactivitylog
                    WHERE student_id = :sid AND DATE(created_at) BETWEEN :wstart AND :wend
                    GROUP BY activity_type
                """),
                {"sid": student_id, "wstart": week_start_date, "wend": week_end_date},
            ).mappings().all()
        ]

    system_prompt = (
        "أنت مستشار تربوي يكتب تقريراً أسبوعياً موجزاً ومشجعاً لولي الأمر باللغة العربية (بدون ذكر أي ملاحظات نفسية سرية).\n"
        'أرجع JSON بالهيكل: {"overall_status": "ممتاز|جيد|يحتاج متابعة", '
        '"summary_text": "ملخص أداء الطالب خلال الأسبوع", "parent_tip": "نصيحة عملية لولي الأمر"}'
    )
    user_prompt = (
        f"الطالب: {student['name'] if student else student_id}\n"
        f"الفترة: من {week_start_date} إلى {week_end_date}\n"
        f"الحضور: {attendance}\n"
        f"الأنشطة التعليمية المكتملة: {activities}"
    )
    return _call_gemini_json(system_prompt, user_prompt)


# ==============================================================================
# 8. المعالج المركزي للأحداث (Background Automation Event Processor)
# ==============================================================================
def process_automation_event(
    event_id: int,
    event_type: str,
    entity_type: Optional[str],
    entity_id: Optional[int],
    payload: dict[str, Any],
):
    """يعالج الأحداث الصادرة من emit_event في الخلفية بواسطة Gemini AI."""
    try:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE automationevent SET status = 'Processing' WHERE event_id = :id"),
                {"id": event_id},
            )

        if event_type == "student.plan_requested":
            sid = payload.get("student_id") or entity_id
            wstart = date.fromisoformat(str(payload["week_start_date"]))
            wend = date.fromisoformat(str(payload["week_end_date"]))
            generate_ai_study_plan_for_student(sid, wstart, wend)

        elif event_type == "attendance.absence_confirmed":
            sid = payload.get("student_id") or entity_id
            adate = date.fromisoformat(str(payload["absence_date"]))
            generate_absence_catchup(sid, adate, payload.get("attendance_id"))

        elif event_type == "lesson.published":
            class_id = payload.get("class_id")
            lesson_title = payload.get("lesson_title", "درس جديد")
            if class_id:
                with engine.begin() as conn:
                    students = conn.execute(
                        text("SELECT student_id FROM student WHERE class_id = :cid AND account_status = 'Active'"),
                        {"cid": class_id},
                    ).mappings().all()
                    for s in students:
                        _create_notification(
                            conn,
                            user_id=s["student_id"],
                            notif_type="LessonPublished",
                            title="تم نشر درس جديد",
                            message=f"تم نشر درس: {lesson_title}",
                            link_url=f"/lessons/{entity_id}",
                        )

        elif event_type == "student.risk_indicator_detected":
            with engine.begin() as conn:
                admins = conn.execute(text("SELECT admin_id FROM admin")).mappings().all()
                for adm in admins:
                    _create_notification(
                        conn,
                        user_id=adm["admin_id"],
                        notif_type="EarlyWarning",
                        title="تنبيه مبكر يحتاج مراجعة الإدارة",
                        message=f"تم رصد {payload.get('alerts_created', 1)} مؤشر خطر للطالب رقم {payload.get('student_id')}.",
                        link_url="/early-warnings",
                    )

        with engine.begin() as conn:
            conn.execute(
                text("""
                    UPDATE automationevent
                    SET status = 'Done',
                        attempts = attempts + 1,
                        processed_at = CURRENT_TIMESTAMP
                    WHERE event_id = :id
                """),
                {"id": event_id},
            )

    except Exception as exc:
        with engine.begin() as conn:
            conn.execute(
                text("""
                    UPDATE automationevent
                    SET status = 'Failed',
                        attempts = attempts + 1,
                        processed_at = CURRENT_TIMESTAMP,
                        error_message = :err
                    WHERE event_id = :id
                """),
                {"id": event_id, "err": f"{type(exc).__name__}: {str(exc)[:400]}"},
            )
        traceback.print_exc()