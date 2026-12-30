import os
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from pwdlib import PasswordHash
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database import engine

load_dotenv()

router = APIRouter(prefix="/auth", tags=["Authentication"])

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
N8N_WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "")

if not JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is missing from .env")

password_hash = PasswordHash.recommended()
security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)

ACCOUNT_TABLES = {
    "Admin": ("admin", "admin_id"),
    "Teacher": ("teacher", "teacher_id"),
    "Student": ("student", "student_id"),
    "Specialist": ("specialist", "specialist_id"),
    "Parent": ("parent", "parent_id"),
}

ACCOUNTS_WITH_STATUS = {"Admin", "Teacher", "Student", "Specialist", "Parent"}


def get_user_role(account_type: str, db_row=None):
    if account_type == "Admin" and db_row is not None:
        return db_row["role"]
    return account_type


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)  # Password for Admin/Parent/Specialist, or code/password for Student/Teacher
    account_type: Literal["Admin", "Teacher", "Student", "Specialist", "Parent"]


def create_access_token(data: dict):
    payload = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload.update({"exp": expire})
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        user_id = int(payload.get("sub"))
        account_type = payload.get("account_type")
        if account_type not in ACCOUNT_TABLES:
            raise HTTPException(status_code=401, detail="Invalid authentication token")
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    table_name, id_column = ACCOUNT_TABLES[account_type]
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text(f"""
                    SELECT {id_column}, account_status
                    {", role" if account_type == "Admin" else ""}
                    FROM {table_name}
                    WHERE {id_column} = :user_id
                """),
                {"user_id": user_id},
            )
            user = result.mappings().first()
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")

    if user is None:
        raise HTTPException(status_code=401, detail="User account no longer exists")
    if user["account_status"] != "Active":
        raise HTTPException(status_code=403, detail="Account is inactive")

    return {
        "user_id": user_id,
        "account_type": account_type,
        "role": get_user_role(account_type, user),
    }


def get_current_user_or_n8n(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
    x_webhook_secret: Optional[str] = Header(default=None),
):
    if N8N_WEBHOOK_SECRET and x_webhook_secret == N8N_WEBHOOK_SECRET:
        return {"user_id": 0, "account_type": "System", "role": "n8n"}
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return get_current_user(credentials)


@router.post("/login")
def login(request: LoginRequest):
    table_name, id_column = ACCOUNT_TABLES[request.account_type]
    email = request.email.strip().lower()
    secret = request.password.strip()

    try:
        with engine.connect() as connection:
            user = (
                connection.execute(
                    text(f"SELECT * FROM {table_name} WHERE LOWER(email) = :email"),
                    {"email": email},
                )
                .mappings()
                .first()
            )
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")

    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or credentials")

    if user["account_status"] != "Active":
        raise HTTPException(status_code=403, detail="Account is inactive")

    password_is_valid = False
    # Support student_code / teacher_code login OR password_hash verification
    if request.account_type == "Student" and user.get("student_code") and secret.upper() == user["student_code"].upper():
        password_is_valid = True
    elif request.account_type == "Teacher" and user.get("teacher_code") and secret.upper() == user["teacher_code"].upper():
        password_is_valid = True
    else:
        try:
            password_is_valid = password_hash.verify(secret, user["password_hash"])
        except Exception:
            password_is_valid = False

    if not password_is_valid:
        raise HTTPException(status_code=401, detail="Invalid email or credentials")

    user_role = get_user_role(request.account_type, user)
    access_token = create_access_token({
        "sub": str(user[id_column]),
        "account_type": request.account_type,
    })

    return {
        "message": "Login successful",
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user[id_column],
            "name": user["name"],
            "email": user["email"],
            "account_type": request.account_type,
            "role": user_role,
        },
    }


@router.get("/me")
def get_me(current_user: dict = Depends(get_current_user)):
    table_name, id_column = ACCOUNT_TABLES[current_user["account_type"]]
    try:
        with engine.connect() as connection:
            user = (
                connection.execute(
                    text(f"SELECT {id_column}, name, email FROM {table_name} WHERE {id_column} = :user_id"),
                    {"user_id": current_user["user_id"]},
                )
                .mappings()
                .first()
            )
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")

    if user is None:
        raise HTTPException(status_code=401, detail="User account no longer exists")

    return {
        "id": user[id_column],
        "name": user["name"],
        "email": user["email"],
        "account_type": current_user["account_type"],
        "role": current_user["role"],
    }


def require_admin(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can perform this action")
    return current_user


def require_teacher(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Teacher":
        raise HTTPException(status_code=403, detail="Only Teacher can perform this action")
    return current_user


def require_student(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Student":
        raise HTTPException(status_code=403, detail="Only Student can perform this action")
    return current_user


def require_specialist(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Specialist":
        raise HTTPException(status_code=403, detail="Only Specialist can perform this action")
    return current_user


def require_parent(current_user: dict = Depends(get_current_user)):
    if current_user["account_type"] != "Parent":
        raise HTTPException(status_code=403, detail="Only Parent can perform this action")
    return current_user


def require_roles(*allowed_roles):
    def role_checker(current_user: dict = Depends(get_current_user)):
        if current_user["account_type"] not in allowed_roles:
            raise HTTPException(status_code=403, detail="You do not have permission to perform this action")
        return current_user
    return role_checker


require_admin_or_specialist = require_roles("Admin", "Specialist")
require_staff = require_roles("Admin", "Teacher", "Specialist")
