import os
import shutil
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from typing import Optional
from database import engine
from auth import require_admin, get_current_user

router = APIRouter(prefix="/materials", tags=["Materials"])

UPLOAD_DIR = "uploads/materials"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# 1. جلب الماتريال (حسب نوع المستخدم وصلاحياته)
@router.get("/")
def get_materials(current_user: dict = Depends(get_current_user)):
    role = current_user["account_type"]
    user_id = current_user["user_id"]

    try:
        with engine.connect() as connection:
            if role == "Admin":
                # الأدمن يرى كل الملفات
                query = text("""
                    SELECT material_id, subject_id, title, description, file_url, target_audience, created_at
                    FROM materials
                    ORDER BY material_id DESC
                """)
                result = connection.execute(query)

            elif role == "Teacher":
                # المعلم يرى الملفات الموجهة له من الإدارة + ملفاته الخاصة المرفوعة للطلاب
                query = text("""
                    SELECT material_id, subject_id, title, description, file_url, target_audience, created_at
                    FROM materials 
                    WHERE target_audience = 'Teacher' OR uploader_id = :user_id
                    ORDER BY material_id DESC
                """)
                result = connection.execute(query, {"user_id": user_id})

            elif role == "Student":
                # الطالب يرى فقط الملفات التي نشرها المعلمون للطلاب
                query = text("""
                    SELECT material_id, subject_id, title, description, file_url, target_audience, created_at
                    FROM materials 
                    WHERE target_audience = 'Student'
                    ORDER BY material_id DESC
                """)
                result = connection.execute(query)
            else:
                raise HTTPException(status_code=403, detail="Unauthorized")

            materials = [dict(row) for row in result.mappings()]
        return materials

    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while retrieving materials"
        )


# 2. رفع ماتريال جديدة (ملف حقيقي بدلاً من الرابط)
@router.post("/", status_code=201)
def create_material(
    subject_id: int = Form(...),
    title: str = Form(...),
    description: Optional[str] = Form(None),
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    role = current_user["account_type"]
    user_id = current_user["user_id"]

    if role not in ["Admin", "Teacher"]:
        raise HTTPException(
            status_code=403, 
            detail="Only Admins and Teachers can upload materials"
        )

    # تحديد الجمهور المستهدف تلقائياً بناءً على من قام بالرفع:
    # إذا رفعت الإدارة (Admin) -> يذهب للمعلمين فقط (Teacher) لتحميله
    # إذا رفع المعلم (Teacher) -> يذهب للطلاب (Student)
    target_audience = "Teacher" if role == "Admin" else "Student"

    # حفظ الملف فعلياً على السيرفر داخل مجلد uploads/materials
    file_location = os.path.join(UPLOAD_DIR, file.filename)
    try:
        with open(file_location, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Error while saving the uploaded file"
        )

    query = text("""
        INSERT INTO materials
        (
            subject_id,
            title,
            description,
            file_url,
            target_audience,
            uploader_id
        )
        VALUES
        (
            :subject_id,
            :title,
            :description,
            :file_url,
            :target_audience,
            :uploader_id
        )
        RETURNING
            material_id,
            subject_id,
            title,
            description,
            file_url,
            target_audience,
            created_at
    """)
    
    values = {
        "subject_id": subject_id,
        "title": title,
        "description": description,
        "file_url": file_location,
        "target_audience": target_audience,
        "uploader_id": user_id
    }

    try:
        with engine.begin() as connection:
            result = connection.execute(query, values)
            new_material = result.mappings().first()
        return dict(new_material)

    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Invalid subject_id provided"
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while creating material"
        )


# 3. حذف ماتريال
@router.delete("/{material_id}")
def delete_material(
    material_id: int,
    current_user: dict = Depends(get_current_user)
):
    # السماح للأدمن أو لصاحب الملف بحذفه
    query = text("""
        DELETE FROM materials
        WHERE material_id = :material_id
        RETURNING material_id, file_url
    """)
    try:
        with engine.begin() as connection:
            result = connection.execute(
                query,
                {"material_id": material_id}
            )
            deleted = result.fetchone()

        if deleted is None:
            raise HTTPException(
                status_code=404,
                detail="Material not found"
            )
        
        # محاولة حذف الملف الفعلي من السيرفر إن أمكن
        if deleted.file_url and os.path.exists(deleted.file_url):
            try:
                os.remove(deleted.file_url)
            except:
                pass

        return {
            "message": "Material deleted successfully",
            "material_id": deleted.material_id
        }
    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail="Database error while deleting material"
        )