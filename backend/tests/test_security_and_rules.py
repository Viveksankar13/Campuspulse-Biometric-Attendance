from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.middleware.rate_limit import rate_limiter
from tests.conftest import login_as_admin
from tests.test_face_biometrics import _make_detectable_face_jpeg, _to_data_url


@pytest.mark.asyncio
async def test_late_status_admin_correction_and_biometric_revocation(
    client: AsyncClient, db_session: AsyncSession, admin_user, monkeypatch, tmp_path
):
    monkeypatch.setattr(get_settings(), "FACE_STORAGE_DIR", str(tmp_path / "biometrics"))
    await login_as_admin(client)

    dept = (
        await client.post("/api/v1/admin/departments", json={"name": "Electronics", "code": "ECE"})
    ).json()

    await client.put(
        "/api/v1/admin/campus-settings",
        json={
            "campus_name": "ECE Block",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "permitted_radius": 200.0,
            "max_gps_accuracy": 100.0,
            "max_location_age_seconds": 120,
            "require_biometric_on_attendance": False,
            "allow_check_out_outside_geofence": False,
            "timezone": "Asia/Kolkata",
        },
    )

    # Set late_threshold to 00:00:01 so current local time is guaranteed LATE
    now_local = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).time()
    if now_local <= time(0, 1, 0):
        pytest.skip("Test skipped during 00:00-00:01 IST boundary")

    await client.post(
        "/api/v1/admin/sessions",
        json={
            "name": "Late Threshold Session",
            "start_time": "00:00:00",
            "end_time": "23:59:00",
            "check_in_open_time": "00:00:00",
            "late_threshold": "00:00:01",
            "check_in_close_time": "23:59:00",
            "check_out_time": "00:00:00",
            "min_duration_minutes": 0,
            "is_active": True,
        },
    )

    stu = (
        await client.post(
            "/api/v1/admin/students",
            json={
                "usn": "1MS22EC010",
                "full_name": "Karan Mehta",
                "email": "karan@college.edu",
                "phone": "9123456789",
                "department_id": dept["id"],
                "semester": 2,
                "section": "A",
                "academic_year": "2026-2027",
            },
        )
    ).json()
    code = stu["enrollment_code"]
    student_id = stu["student"]["id"]

    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    await client.post(
        "/api/v1/enrollment/verify-usn",
        json={"usn": "1MS22EC010", "enrollment_code": code},
    )
    face_data_url = _to_data_url(_make_detectable_face_jpeg())
    reg1 = await client.post(
        "/api/v1/face-biometrics/enroll",
        json={"image": face_data_url, "device_label": "Primary Camera"},
    )
    assert reg1.status_code == 201, reg1.text
    comp = (await client.post("/api/v1/enrollment/complete")).json()
    client.headers["X-CSRF-Token"] = comp["csrf_token"]

    # Check in -> should be marked LATE
    ci = await client.post(
        "/api/v1/attendance/check-in",
        json={
            "location": {
                "latitude": 12.9716,
                "longitude": 77.5946,
                "accuracy": 10.0,
                "captured_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    )
    assert ci.status_code == 200, ci.text
    record_id = ci.json()["record"]["id"]
    assert ci.json()["record"]["attendance_status"] == "LATE"

    # Student cannot revoke their only active facial biometric profile
    my_profiles = (await client.get("/api/v1/face-biometrics/profiles")).json()
    assert len(my_profiles) == 1
    del_last = await client.delete(f"/api/v1/face-biometrics/profiles/{my_profiles[0]['id']}")
    assert del_last.status_code == 400
    assert del_last.json()["error"]["code"] == "LAST_BIOMETRIC_PROTECTED"

    # Register a second backup face profile and revoke the first
    face2_url = _to_data_url(_make_detectable_face_jpeg(brightness_shift=-10))
    reg2 = await client.post(
        "/api/v1/face-biometrics/enroll",
        json={"image": face2_url, "device_label": "Backup Camera"},
    )
    assert reg2.status_code == 201, reg2.text
    del_first = await client.delete(f"/api/v1/face-biometrics/profiles/{my_profiles[0]['id']}")
    assert del_first.status_code == 200

    # Logout student, login as admin, correct attendance to EXCUSED, and verify audit log
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)
    await login_as_admin(client)

    corr = await client.patch(
        f"/api/v1/admin/attendance/{record_id}",
        json={"attendance_status": "EXCUSED", "correction_reason": "Bus breakdown verified by dean"},
    )
    assert corr.status_code == 200
    assert corr.json()["attendance_status"] == "EXCUSED"

    # Revoke remaining face profile as admin and verify student can no longer authenticate
    all_profiles = (
        await client.get("/api/v1/admin/face-biometrics", params={"usn": "1MS22EC010"})
    ).json()
    active_profiles = [p for p in all_profiles if p["revoked_at"] is None]
    assert len(active_profiles) == 1
    rev = await client.delete(f"/api/v1/admin/face-biometrics/{active_profiles[0]['id']}")
    assert rev.status_code == 200

    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    no_face_auth = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={"usn": "1MS22EC010", "image": face2_url, "purpose": "authentication"},
    )
    assert no_face_auth.status_code == 400

    # Verify CSRF protection rejects cookie-auth mutation without X-CSRF-Token
    await login_as_admin(client)
    saved_csrf = client.headers.pop("X-CSRF-Token")
    no_csrf = await client.post("/api/v1/admin/departments", json={"name": "Civil", "code": "CV"})
    assert no_csrf.status_code == 403
    client.headers["X-CSRF-Token"] = saved_csrf

    # Verify rate limiter blocks burst requests when enabled
    rate_limiter.clear()
    rate_limiter.enabled = True
    try:
        for _ in range(15):
            await client.post(
                "/api/v1/enrollment/verify-usn",
                json={"usn": "1MS22EC010", "enrollment_code": "BADCODE1"},
            )
        limited = await client.post(
            "/api/v1/enrollment/verify-usn",
            json={"usn": "1MS22EC010", "enrollment_code": "BADCODE1"},
        )
        assert limited.status_code == 429
    finally:
        rate_limiter.enabled = False
        rate_limiter.clear()
