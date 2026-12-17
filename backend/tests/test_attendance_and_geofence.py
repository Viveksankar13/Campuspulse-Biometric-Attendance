from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from tests.conftest import login_as_admin
from tests.test_face_biometrics import _make_detectable_face_jpeg, _to_data_url


async def _setup_enrolled_student_and_session(client: AsyncClient) -> tuple[str, str]:
    await login_as_admin(client)

    dept = (
        await client.post(
            "/api/v1/admin/departments",
            json={"name": "Computer Science", "code": "CSE"},
        )
    ).json()

    # Configure campus settings at known coordinates
    await client.put(
        "/api/v1/admin/campus-settings",
        json={
            "campus_name": "Test Campus",
            "latitude": 12.971599,
            "longitude": 77.594563,
            "permitted_radius": 150.0,
            "max_gps_accuracy": 80.0,
            "max_location_age_seconds": 120,
            "require_biometric_on_attendance": True,
            "allow_check_out_outside_geofence": False,
            "timezone": "Asia/Kolkata",
        },
    )

    # Create an active session covering the current local time in Asia/Kolkata
    now_local = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata"))
    open_t = (now_local - timedelta(hours=1)).time().replace(microsecond=0)
    if open_t > now_local.time():
        open_t = time(0, 0, 0)
    late_t = (now_local + timedelta(minutes=30)).time().replace(microsecond=0)
    if late_t < now_local.time():
        late_t = time(23, 58, 0)
    close_t = time(23, 59, 0)

    await client.post(
        "/api/v1/admin/sessions",
        json={
            "name": "All-Day Lab Session",
            "start_time": "00:00:00",
            "end_time": "23:59:00",
            "check_in_open_time": open_t.strftime("%H:%M:%S"),
            "late_threshold": late_t.strftime("%H:%M:%S"),
            "check_in_close_time": close_t.strftime("%H:%M:%S"),
            "check_out_time": open_t.strftime("%H:%M:%S"),
            "min_duration_minutes": 0,
            "is_active": True,
        },
    )

    stu_res = (
        await client.post(
            "/api/v1/admin/students",
            json={
                "usn": "1MS22CS042",
                "full_name": "Priya Nair",
                "email": "priya@college.edu",
                "phone": "9988776655",
                "department_id": dept["id"],
                "semester": 4,
                "section": "B",
                "academic_year": "2026-2027",
            },
        )
    ).json()
    code = stu_res["enrollment_code"]

    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    await client.post(
        "/api/v1/enrollment/verify-usn",
        json={"usn": "1MS22CS042", "enrollment_code": code},
    )
    face_data_url = _to_data_url(_make_detectable_face_jpeg())
    reg_face = await client.post(
        "/api/v1/face-biometrics/enroll",
        json={"image": face_data_url, "device_label": "Test Camera"},
    )
    assert reg_face.status_code == 201, reg_face.text
    comp = (await client.post("/api/v1/enrollment/complete")).json()
    client.headers["X-CSRF-Token"] = comp["csrf_token"]
    return "1MS22CS042", face_data_url


async def _get_step_up_token(client: AsyncClient, usn: str, face_data_url: str) -> str:
    ver = (
        await client.post(
            "/api/v1/face-biometrics/auth/verify",
            json={
                "usn": usn,
                "image": face_data_url,
                "purpose": "step_up",
            },
        )
    )
    assert ver.status_code == 200, ver.text
    return ver.json()["step_up_token"]


@pytest.mark.asyncio
async def test_geofence_validation_and_attendance_lifecycle(
    client: AsyncClient, db_session: AsyncSession, admin_user, monkeypatch, tmp_path
):
    monkeypatch.setattr(get_settings(), "FACE_STORAGE_DIR", str(tmp_path / "biometrics"))
    usn, face_data_url = await _setup_enrolled_student_and_session(client)
    now_iso = datetime.now(timezone.utc).isoformat()

    # Check-out before check-in rejected
    step_token = await _get_step_up_token(client, usn, face_data_url)
    early_out = await client.post(
        "/api/v1/attendance/check-out",
        json={
            "location": {"latitude": 12.9716, "longitude": 77.5946, "accuracy": 15.0, "captured_at": now_iso},
            "step_up_token": step_token,
        },
    )
    assert early_out.status_code == 400
    assert early_out.json()["error"]["code"] == "CHECK_IN_REQUIRED"

    # Outside campus (~1.1 km away) rejected
    step_token = await _get_step_up_token(client, usn, face_data_url)
    outside = await client.post(
        "/api/v1/attendance/check-in",
        json={
            "location": {"latitude": 12.981599, "longitude": 77.594563, "accuracy": 12.0, "captured_at": now_iso},
            "step_up_token": step_token,
        },
    )
    assert outside.status_code == 400
    assert outside.json()["error"]["code"] == "OUTSIDE_GEOFENCE"

    # Inaccurate GPS (150m > 80m max) rejected
    step_token = await _get_step_up_token(client, usn, face_data_url)
    inaccurate = await client.post(
        "/api/v1/attendance/check-in",
        json={
            "location": {"latitude": 12.9716, "longitude": 77.5946, "accuracy": 150.0, "captured_at": now_iso},
            "step_up_token": step_token,
        },
    )
    assert inaccurate.status_code == 400
    assert inaccurate.json()["error"]["code"] == "GPS_INACCURATE"

    # Missing step-up biometric token rejected
    no_bio = await client.post(
        "/api/v1/attendance/check-in",
        json={
            "location": {"latitude": 12.9716, "longitude": 77.5946, "accuracy": 15.0, "captured_at": now_iso},
        },
    )
    assert no_bio.status_code == 403
    assert no_bio.json()["error"]["code"] == "BIOMETRIC_STEP_UP_REQUIRED"

    # Valid check-in inside campus geofence
    step_token = await _get_step_up_token(client, usn, face_data_url)
    ok_in = await client.post(
        "/api/v1/attendance/check-in",
        json={
            "location": {"latitude": 12.97165, "longitude": 77.5946, "accuracy": 18.0, "captured_at": now_iso},
            "step_up_token": step_token,
        },
    )
    assert ok_in.status_code == 200, ok_in.text
    assert ok_in.json()["record"]["attendance_status"] == "PRESENT"

    # Duplicate check-in rejected
    step_token = await _get_step_up_token(client, usn, face_data_url)
    dup_in = await client.post(
        "/api/v1/attendance/check-in",
        json={
            "location": {"latitude": 12.97165, "longitude": 77.5946, "accuracy": 18.0, "captured_at": now_iso},
            "step_up_token": step_token,
        },
    )
    assert dup_in.status_code == 409
    assert dup_in.json()["error"]["code"] == "DUPLICATE_CHECK_IN"

    # Valid check-out
    step_token = await _get_step_up_token(client, usn, face_data_url)
    ok_out = await client.post(
        "/api/v1/attendance/check-out",
        json={
            "location": {"latitude": 12.97161, "longitude": 77.59457, "accuracy": 12.0, "captured_at": now_iso},
            "step_up_token": step_token,
        },
    )
    assert ok_out.status_code == 200, ok_out.text
    assert ok_out.json()["record"]["check_out_at"] is not None
    assert ok_out.json()["record"]["duration_minutes"] >= 0

    # Duplicate check-out rejected
    step_token = await _get_step_up_token(client, usn, face_data_url)
    dup_out = await client.post(
        "/api/v1/attendance/check-out",
        json={
            "location": {"latitude": 12.97161, "longitude": 77.59457, "accuracy": 12.0, "captured_at": now_iso},
            "step_up_token": step_token,
        },
    )
    assert dup_out.status_code == 409
    assert dup_out.json()["error"]["code"] == "DUPLICATE_CHECK_OUT"

    # Summary & history reflect the record
    summary = await client.get("/api/v1/students/me/attendance/summary")
    assert summary.status_code == 200
    assert summary.json()["present_days"] == 1
    assert summary.json()["attendance_percentage"] == 100.0
