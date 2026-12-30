from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from typing import Optional

from database import engine
from pwdlib import PasswordHash
from auth import get_current_user

router = APIRouter(prefix="/specialists", tags=["Specialists"])

password_hash = PasswordHash.recommended()

# =========================
# Pydantic Models
# =========================

class SpecialistCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=8)
    phone_number: Optional[str] = Field(default=None, max_length=20)


class SpecialistUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[str] = Field(default=None, min_length=5, max_length=150)
    password: Optional[str] = Field(default=None, min_length=8)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    account_status: Optional[str] = Field(default=None, pattern="^(Active|Inactive)$")


# =========================
# Helper Functions
# =========================

def require_admin(current_user):
    if current_user["account_type"] != "Admin":
        raise HTTPException(
            status_code=403,
            detail="Only Admin can perform this action"
        )


def find_specialist(connection, specialist_id):
    query = text("""
        SELECT specialist_id, name, email, phone_number, account_status, created_at
        FROM specialist
        WHERE specialist_id = :specialist_id
    """)
    result = connection.execute(query, {"specialist_id": specialist_id})
    return result.mappings().first()


# =========================
# GET: All Specialists (Admin Only)
# =========================

@router.get("/")
def get_specialists(current_user=Depends(get_current_user)):
    require_admin(current_user)

    try:
        with engine.connect() as connection:
            result = connection.execute(text("""
                SELECT specialist_id, name, email, phone_number, account_status, created_at
                FROM specialist
                ORDER BY specialist_id
            """))
            return [dict(row) for row in result.mappings().all()]
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


# =========================
# GET: Specialist By ID
# =========================

@router.get("/{specialist_id}")
def get_specialist(specialist_id: int, current_user=Depends(get_current_user)):
    if current_user["account_type"] != "Admin" and current_user["user_id"] != specialist_id:
        raise HTTPException(status_code=403, detail="Access denied")

    try:
        with engine.connect() as connection:
            specialist = find_specialist(connection, specialist_id)
            if not specialist:
                raise HTTPException(status_code=404, detail="Specialist not found")
            return dict(specialist)
    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


# =========================
# POST: Create Specialist (Admin Only)
# =========================

@router.post("/", status_code=201)
def create_specialist(specialist: SpecialistCreate, current_user=Depends(get_current_user)):
    require_admin(current_user)

    hashed_password = password_hash.hash(specialist.password)

    query = text("""
        INSERT INTO specialist (name, email, password_hash, phone_number, account_status)
        VALUES (:name, :email, :password_hash, :phone_number, 'Active')
        RETURNING specialist_id, name, email, phone_number, account_status
    """)

    values = {
        "name": specialist.name,
        "email": specialist.email,
        "password_hash": hashed_password,
        "phone_number": specialist.phone_number
    }

    try:
        with engine.begin() as connection:
            result = connection.execute(query, values)
            new_specialist = result.mappings().first()
        return dict(new_specialist)
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists")
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


# =========================
# PATCH: Update Specialist
# =========================

@router.patch("/{specialist_id}")
def update_specialist(specialist_id: int, specialist: SpecialistUpdate, current_user=Depends(get_current_user)):
    if current_user["account_type"] != "Admin" and current_user["user_id"] != specialist_id:
        raise HTTPException(status_code=403, detail="Access denied")

    update_data = specialist.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No data provided for update")

    if "password" in update_data:
        update_data["password_hash"] = password_hash.hash(update_data.pop("password"))

    set_clause = ", ".join(f"{column} = :{column}" for column in update_data)

    query = text(f"""
        UPDATE specialist
        SET {set_clause}
        WHERE specialist_id = :specialist_id
        RETURNING specialist_id, name, email, phone_number, account_status
    """)
    update_data["specialist_id"] = specialist_id

    try:
        with engine.begin() as connection:
            result = connection.execute(query, update_data)
            updated = result.mappings().first()
            if not updated:
                raise HTTPException(status_code=404, detail="Specialist not found")
        return dict(updated)
    except HTTPException:
        raise
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists")
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")


# =========================
# DELETE: Delete Specialist (Admin Only)
# =========================

@router.delete("/{specialist_id}")
def delete_specialist(specialist_id: int, current_user=Depends(get_current_user)):
    require_admin(current_user)

    try:
        with engine.begin() as connection:
            result = connection.execute(
                text("DELETE FROM specialist WHERE specialist_id = :id RETURNING specialist_id"),
                {"id": specialist_id}
            )
            deleted = result.fetchone()
            if not deleted:
                raise HTTPException(status_code=404, detail="Specialist not found")
        return {"message": "Specialist deleted successfully", "specialist_id": deleted.specialist_id}
    except HTTPException:
        raise
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Cannot delete because related records exist")
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")