"""Bootstrap initial administrator account and default campus/department configuration.

Usage (from repository root):
    backend\\.venv\\Scripts\\python.exe scripts\\bootstrap_admin.py
"""
import asyncio
import sys
from datetime import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import AsyncSessionLocal
from app.models.attendance import AttendanceSession
from app.models.department import Department
from app.models.user import User
from app.services.campus_service import get_or_create_campus_settings


async def main() -> None:
    settings = get_settings()
    if not settings.ADMIN_BOOTSTRAP_PASSWORD or "CHANGE_ME" in settings.ADMIN_BOOTSTRAP_PASSWORD:
        raise RuntimeError(
            "ADMIN_BOOTSTRAP_PASSWORD must be set in .env before running bootstrap_admin.py"
        )

    async with AsyncSessionLocal() as db:
        email = settings.ADMIN_BOOTSTRAP_EMAIL.strip().lower()
        res = await db.execute(select(User).where(User.email == email))
        admin_user = res.scalar_one_or_none()
        if admin_user is None:
            admin_user = User(
                email=email,
                password_hash=hash_password(settings.ADMIN_BOOTSTRAP_PASSWORD),
                role="ADMIN",
                is_active=True,
            )
            db.add(admin_user)
            print(f"Created administrator account: {email}")
        else:
            print(f"Administrator account already exists: {email}")

        campus = await get_or_create_campus_settings(db)
        print(f"Campus configured: {campus.campus_name} (radius {campus.permitted_radius}m)")

        default_depts = [
            ("MSC-CSIT", "MSc CS & IT", "Department of MSc Computer Science & Information Technology"),
            ("MCA-AIML", "MCA AI-ML", "Department of MCA Artificial Intelligence & Machine Learning"),
            ("MCA-CLOUD", "MCA Cloud Computing", "Department of MCA Cloud Computing"),
            ("MCA-GEN", "MCA General", "Department of Master of Computer Applications (General)"),
        ]
        for code, name, desc in default_depts:
            d_res = await db.execute(select(Department).where(Department.code == code))
            if d_res.scalar_one_or_none() is None:
                db.add(Department(code=code, name=name, description=desc, is_active=True))
                print(f"Created department: {code} - {name}")

        sess_res = await db.execute(select(AttendanceSession).limit(1))
        if sess_res.scalar_one_or_none() is None:
            db.add(
                AttendanceSession(
                    name="Morning Campus Session",
                    department_id=None,
                    semester=None,
                    section=None,
                    session_date=None,
                    start_time=time(9, 0),
                    end_time=time(17, 0),
                    check_in_open_time=time(7, 0),
                    late_threshold=time(9, 30),
                    check_in_close_time=time(23, 59),
                    check_out_time=time(7, 0),
                    min_duration_minutes=0,
                    is_active=True,
                )
            )
            print("Created default daily attendance session: Morning Campus Session")

        await db.commit()
    print("Bootstrap completed successfully.")


if __name__ == "__main__":
    asyncio.run(main())
