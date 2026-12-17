import os
import sys
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Ensure backend package is importable
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import get_db
from app.main import app
from app.middleware.rate_limit import rate_limiter
from app.models.user import User

settings = get_settings()
TEST_DB_URL = settings.TEST_DATABASE_URL or settings.DATABASE_URL.replace(
    "/attendance_db", "/attendance_test_db"
)


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, pool_pre_ping=True)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    session_maker = async_sessionmaker(
        bind=db_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    async with session_maker() as session:
        # Clean all application tables before each test
        await session.execute(
            text(
                "TRUNCATE TABLE audit_logs, attendance_records, "
                "face_biometric_profiles, attendance_sessions, students, departments, "
                "campus_settings, users RESTART IDENTITY CASCADE"
            )
        )
        await session.commit()
        yield session


@pytest_asyncio.fixture(scope="function")
async def client(db_engine) -> AsyncGenerator[AsyncClient, None]:
    rate_limiter.enabled = False
    rate_limiter.clear()

    session_maker = async_sessionmaker(
        bind=db_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://localhost:5173",
        headers={"Origin": "http://localhost:5173"},
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="function")
async def admin_user(db_session: AsyncSession) -> User:
    admin = User(
        email="admin@college.edu",
        password_hash=hash_password("AdminTestPass123!"),
        role="ADMIN",
        is_active=True,
    )
    db_session.add(admin)
    await db_session.commit()
    await db_session.refresh(admin)
    return admin


async def login_as_admin(client: AsyncClient, email: str = "admin@college.edu", password: str = "AdminTestPass123!") -> str:
    res = await client.post("/api/v1/auth/admin/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    csrf_token = res.json()["csrf_token"]
    client.headers["X-CSRF-Token"] = csrf_token
    return csrf_token
