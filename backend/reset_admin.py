from database import engine
from pwdlib import PasswordHash
from sqlalchemy import text

password_hasher = PasswordHash.recommended()
hashed_password = password_hasher.hash("12345678")

with engine.begin() as connection:
  # حذف الحسابات القديمة لتجنب التعارض
  connection.execute(text("DELETE FROM admin"))

  # إدخال الأدمن الجديد
  connection.execute(
      text("""
            INSERT INTO admin (name, email, password_hash, role, account_status)
            VALUES (:name, :email, :password_hash, :role, :status)
        """),
      {
          "name": "Super Admin",
          "email": "admin@school.edu",
          "password_hash": hashed_password,
          "role": "Admin",
          "status": "Active",
      },
  )
print("تم ضبط حساب الإدارة بنجاح!")