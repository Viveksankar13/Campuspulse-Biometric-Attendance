import cv2
import numpy as np
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from tests.conftest import login_as_admin
from tests.test_face_biometrics import _make_detectable_face_jpeg, _to_data_url


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient, db_session: AsyncSession):
    res = await client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


@pytest.mark.asyncio
async def test_admin_login_and_role_restriction(client: AsyncClient, admin_user):
    bad = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@college.edu", "password": "wrongpassword"},
    )
    assert bad.status_code == 401

    csrf = await login_as_admin(client)
    assert csrf

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "ADMIN"

    # Admin cannot call student-only endpoint
    stu_only = await client.get("/api/v1/students/me")
    assert stu_only.status_code == 403


@pytest.mark.asyncio
async def test_student_enrollment_face_biometrics_and_security(
    client: AsyncClient, db_session: AsyncSession, admin_user, monkeypatch, tmp_path
):
    monkeypatch.setattr(get_settings(), "FACE_STORAGE_DIR", str(tmp_path / "biometrics"))
    await login_as_admin(client)

    dept_res = await client.post(
        "/api/v1/admin/departments",
        json={"name": "Computer Science", "code": "CSE", "description": "CS Dept"},
    )
    assert dept_res.status_code == 201
    dept_id = dept_res.json()["id"]

    stu_res = await client.post(
        "/api/v1/admin/students",
        json={
            "usn": "1ms22cs001",
            "full_name": "Aarav Sharma",
            "email": "aarav@college.edu",
            "phone": "9876543210",
            "department_id": dept_id,
            "semester": 6,
            "section": "a",
            "academic_year": "2026-2027",
        },
    )
    assert stu_res.status_code == 201
    stu_data = stu_res.json()
    assert stu_data["student"]["usn"] == "1MS22CS001"
    enrollment_code = stu_data["enrollment_code"]

    # Duplicate USN rejected
    dup_res = await client.post(
        "/api/v1/admin/students",
        json={
            "usn": "1MS22CS001",
            "full_name": "Duplicate Student",
            "email": "other@college.edu",
            "phone": "9876543211",
            "department_id": dept_id,
            "semester": 6,
            "section": "A",
            "academic_year": "2026-2027",
        },
    )
    assert dup_res.status_code == 409

    # Logout admin before student enrollment
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    # Anti-USN-enumeration: wrong code and unknown USN return same 400 error
    bad_code = await client.post(
        "/api/v1/enrollment/verify-usn",
        json={"usn": "1MS22CS001", "enrollment_code": "WRONGCODE"},
    )
    unknown_usn = await client.post(
        "/api/v1/enrollment/verify-usn",
        json={"usn": "9ZZ99ZZ999", "enrollment_code": "WRONGCODE"},
    )
    assert bad_code.status_code == 400
    assert unknown_usn.status_code == 400
    assert bad_code.json()["error"]["message"] == unknown_usn.json()["error"]["message"]

    # Valid verification
    ver = await client.post(
        "/api/v1/enrollment/verify-usn",
        json={"usn": "1ms22cs001", "enrollment_code": enrollment_code},
    )
    assert ver.status_code == 200
    assert ver.json()["eligible"] is True

    # Cannot complete enrollment before registering facial biometric
    premature_comp = await client.post("/api/v1/enrollment/complete")
    assert premature_comp.status_code == 400
    assert premature_comp.json()["error"]["code"] == "BIOMETRIC_REQUIRED"

    # Register facial biometric profile
    face_data_url = _to_data_url(_make_detectable_face_jpeg())
    reg_face = await client.post(
        "/api/v1/face-biometrics/enroll",
        json={"image": face_data_url, "device_label": "Test Front Camera"},
    )
    assert reg_face.status_code == 201, reg_face.text

    # Complete enrollment
    comp = await client.post("/api/v1/enrollment/complete")
    assert comp.status_code == 200
    csrf_student = comp.json()["csrf_token"]
    client.headers["X-CSRF-Token"] = csrf_student

    # Student profile accessible, admin dashboard forbidden
    me = await client.get("/api/v1/students/me")
    assert me.status_code == 200
    assert me.json()["usn"] == "1MS22CS001"
    assert me.json()["face_profile_count"] == 1

    admin_dash = await client.get("/api/v1/admin/dashboard")
    assert admin_dash.status_code == 403

    # Sign out and test server-side facial authentication
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    # Blank image without face rejected
    blank = np.full((320, 320, 3), 180, dtype=np.uint8)
    ok, blank_buf = cv2.imencode(".jpg", blank)
    assert ok
    no_face_login = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={
            "usn": "1MS22CS001",
            "image": _to_data_url(blank_buf.tobytes()),
            "purpose": "authentication",
        },
    )
    assert no_face_login.status_code == 400
    assert no_face_login.json()["error"]["code"] == "NO_FACE_DETECTED"

    # Unknown USN rejected
    unknown_login = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={
            "usn": "9ZZ99ZZ999",
            "image": face_data_url,
            "purpose": "authentication",
        },
    )
    assert unknown_login.status_code == 401

    # Valid facial biometric authentication
    ok_verify = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={
            "usn": "1MS22CS001",
            "image": face_data_url,
            "purpose": "authentication",
        },
    )
    assert ok_verify.status_code == 200, ok_verify.text
    assert ok_verify.json()["verified"] is True
    assert ok_verify.json()["user"]["usn"] == "1MS22CS001"
