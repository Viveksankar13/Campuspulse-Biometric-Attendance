import base64
from datetime import datetime, time, timezone

import cv2
import numpy as np
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.services.face_biometric_service import (
    FaceAnalysisResult,
    analyze_face_image,
    cosine_similarity,
    decode_base64_image,
)
from tests.conftest import login_as_admin


def _make_detectable_face_jpeg(brightness_shift: int = 0) -> bytes:
    """Create a synthetic face image reliably detected by YuNet + 2d106det + ArcFace."""
    img = np.full((360, 360, 3), 200, dtype=np.uint8)
    cv2.rectangle(img, (0, 0), (360, 180), (185, 195, 205), -1)
    skin_bgr = (175, 200, 232)
    cv2.ellipse(img, (180, 180), (75, 96), 0, 0, 360, skin_bgr, -1)
    cv2.ellipse(img, (180, 215), (54, 45), 0, 0, 180, (154, 176, 204), -1)
    brow = (105, 130, 162)
    cv2.line(img, (132, 134), (164, 132), brow, 4)
    cv2.line(img, (196, 132), (228, 134), brow, 4)
    cv2.ellipse(img, (148, 152), (13, 8), 0, 0, 360, (240, 240, 240), -1)
    cv2.ellipse(img, (212, 152), (13, 8), 0, 0, 360, (240, 240, 240), -1)
    cv2.circle(img, (148, 152), 6, (35, 30, 25), -1)
    cv2.circle(img, (212, 152), 6, (35, 30, 25), -1)
    cv2.ellipse(img, (180, 185), (10, 18), 0, 0, 360, (150, 175, 207), -1)
    cv2.ellipse(img, (180, 224), (24, 8), 0, 0, 360, (140, 155, 222), -1)
    if brightness_shift != 0:
        img = np.clip(img.astype(np.int16) + brightness_shift, 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok
    return buf.tobytes()


def _to_data_url(raw: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def test_face_analysis_pipeline_real_onnx():
    raw_ref = _make_detectable_face_jpeg(brightness_shift=0)
    raw_dim = _make_detectable_face_jpeg(brightness_shift=-25)

    res_ref = analyze_face_image(raw_ref)
    res_dim = analyze_face_image(raw_dim)

    assert len(res_ref.embedding) == 512
    assert res_ref.quality_score > 40.0
    assert res_ref.facial_features["landmark_points_count"] == 106
    assert "facial_contour_symmetry" in res_ref.facial_features
    assert cosine_similarity(res_ref.embedding, res_dim.embedding) >= 0.85


def test_face_analysis_rejects_blank_and_invalid_images():
    blank = np.full((320, 320, 3), 180, dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", blank)
    assert ok

    with pytest.raises(Exception) as exc_blank:
        analyze_face_image(buf.tobytes())
    assert getattr(exc_blank.value, "code", "") == "NO_FACE_DETECTED"

    with pytest.raises(Exception) as exc_fmt:
        analyze_face_image(b"not-an-image")
    assert getattr(exc_fmt.value, "code", "") == "INVALID_IMAGE_FORMAT"

    decoded = decode_base64_image(_to_data_url(buf.tobytes()))
    assert decoded == buf.tobytes()


@pytest.mark.asyncio
async def test_face_enrollment_login_stepup_and_admin_flow(
    client: AsyncClient, admin_user, monkeypatch, tmp_path
):
    # Isolate stored biometric images into pytest tmp_path
    settings = get_settings()
    monkeypatch.setattr(settings, "FACE_STORAGE_DIR", str(tmp_path / "biometrics"))

    await login_as_admin(client)

    dept = await client.post(
        "/api/v1/admin/departments",
        json={"name": "Computer Science", "code": "CSE"},
    )
    assert dept.status_code == 201, dept.text
    dept_id = dept.json()["id"]

    campus_res = await client.put(
        "/api/v1/admin/campus-settings",
        json={
            "campus_name": "Main Campus",
            "latitude": 12.971599,
            "longitude": 77.594563,
            "permitted_radius": 200.0,
            "max_gps_accuracy": 100.0,
            "max_location_age_seconds": 120,
            "require_biometric_on_attendance": True,
            "allow_check_out_outside_geofence": False,
            "timezone": "Asia/Kolkata",
        },
    )
    assert campus_res.status_code == 200, campus_res.text

    sess_res = await client.post(
        "/api/v1/admin/sessions",
        json={
            "name": "All Day Test Session",
            "start_time": "00:00:00",
            "end_time": "23:59:00",
            "check_in_open_time": "00:00:00",
            "late_threshold": "23:59:00",
            "check_in_close_time": "23:59:00",
            "check_out_time": "00:00:00",
            "min_duration_minutes": 0,
            "is_active": True,
        },
    )
    assert sess_res.status_code == 201, sess_res.text

    student_res = await client.post(
        "/api/v1/admin/students",
        json={
            "usn": "1MS22CS099",
            "full_name": "Kavya Rao",
            "email": "kavya.rao@college.edu",
            "phone": "+919876543299",
            "department_id": dept_id,
            "semester": 5,
            "section": "A",
            "academic_year": "2025-26",
        },
    )
    assert student_res.status_code == 201, student_res.text
    enroll_code = student_res.json()["enrollment_code"]

    # Log out admin before student enrollment
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    verify_res = await client.post(
        "/api/v1/enrollment/verify-usn",
        json={"usn": "1MS22CS099", "enrollment_code": enroll_code},
    )
    assert verify_res.status_code == 200, verify_res.text

    # Use real ONNX pipeline for enrollment + slightly dimmer frame for login/step-up
    ref_bytes = _make_detectable_face_jpeg(brightness_shift=0)
    live_bytes = _make_detectable_face_jpeg(brightness_shift=-20)

    enroll_face_res = await client.post(
        "/api/v1/face-biometrics/enroll",
        json={"image": _to_data_url(ref_bytes), "device_label": "Test Webcam"},
    )
    assert enroll_face_res.status_code == 201, enroll_face_res.text
    profile_data = enroll_face_res.json()
    profile_id = profile_data["id"]
    assert profile_data["facial_features"]["landmark_points_count"] == 106
    assert profile_data["quality_score"] > 40.0

    complete_res = await client.post("/api/v1/enrollment/complete")
    assert complete_res.status_code == 200, complete_res.text
    assert complete_res.json()["enrolled"] is True

    # Sign out then test face login
    client.headers["X-CSRF-Token"] = complete_res.json()["csrf_token"]
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    # Reject identical static frame replay
    replay_res = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={
            "usn": "1MS22CS099",
            "image": _to_data_url(live_bytes),
            "frames": [_to_data_url(live_bytes)],
            "purpose": "authentication",
        },
    )
    assert replay_res.status_code == 400
    assert replay_res.json()["error"]["code"] == "STATIC_FRAME_REPLAY"

    # Genuine multi-frame login succeeds
    login_res = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={
            "usn": "1MS22CS099",
            "image": _to_data_url(ref_bytes),
            "frames": [_to_data_url(live_bytes)],
            "purpose": "authentication",
        },
    )
    assert login_res.status_code == 200, login_res.text
    login_body = login_res.json()
    assert login_body["verified"] is True
    assert login_body["similarity_score"] >= 0.85
    client.headers["X-CSRF-Token"] = login_body["csrf_token"]

    # Step-up verification + GPS check-in
    step_up_res = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={
            "usn": "1MS22CS099",
            "image": _to_data_url(live_bytes),
            "purpose": "step_up",
        },
    )
    assert step_up_res.status_code == 200, step_up_res.text
    step_up_token = step_up_res.json()["step_up_token"]
    assert step_up_token

    checkin_res = await client.post(
        "/api/v1/attendance/check-in",
        json={
            "location": {
                "latitude": 12.971599,
                "longitude": 77.594563,
                "accuracy": 12.0,
                "captured_at": datetime.now(timezone.utc).isoformat(),
            },
            "step_up_token": step_up_token,
        },
    )
    assert checkin_res.status_code == 200, checkin_res.text

    # Impostor embedding fails with 401 FACE_VERIFICATION_FAILED
    impostor_vec = [0.0] * 512
    impostor_vec[0] = 1.0
    monkeypatch.setattr(
        "app.services.face_biometric_service.analyze_face_image",
        lambda _raw: FaceAnalysisResult(
            embedding=impostor_vec,
            facial_features={"landmark_points_count": 106},
            quality_score=88.0,
            normalized_jpeg_bytes=live_bytes,
            image_sha256="impostor-sha",
        ),
    )
    impostor_res = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={
            "usn": "1MS22CS099",
            "image": _to_data_url(live_bytes),
            "purpose": "authentication",
        },
    )
    assert impostor_res.status_code == 401
    assert impostor_res.json()["error"]["code"] == "FACE_VERIFICATION_FAILED"

    # Admin inspects stored face biometrics & image, then revokes
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)
    await login_as_admin(client)

    admin_list = await client.get("/api/v1/admin/face-biometrics?usn=1MS22CS099")
    assert admin_list.status_code == 200, admin_list.text
    items = admin_list.json()
    assert len(items) == 1
    assert items[0]["id"] == profile_id

    img_res = await client.get(items[0]["image_url"])
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/jpeg"
    assert len(img_res.content) > 500

    revoke_res = await client.delete(f"/api/v1/admin/face-biometrics/{profile_id}")
    assert revoke_res.status_code == 200


@pytest.mark.asyncio
async def test_check_in_without_gps_when_gps_requirement_disabled(
    client: AsyncClient, admin_user, monkeypatch, tmp_path
):
    settings = get_settings()
    monkeypatch.setattr(settings, "FACE_STORAGE_DIR", str(tmp_path / "biometrics"))

    await login_as_admin(client)
    dept = await client.post("/api/v1/admin/departments", json={"name": "CSE", "code": "CSE"})
    dept_id = dept.json()["id"]

    await client.put(
        "/api/v1/admin/campus-settings",
        json={
            "campus_name": "JAIN University",
            "latitude": 12.924828,
            "longitude": 77.567660,
            "permitted_radius": 150.0,
            "max_gps_accuracy": 250.0,
            "max_location_age_seconds": 120,
            "require_biometric_on_attendance": False,
            "require_gps_on_attendance": False,
            "allow_check_out_outside_geofence": False,
            "timezone": "Asia/Kolkata",
        },
    )
    await client.post(
        "/api/v1/admin/sessions",
        json={
            "name": "All Day",
            "start_time": "00:00:00",
            "end_time": "23:59:00",
            "check_in_open_time": "00:00:00",
            "late_threshold": "23:59:00",
            "check_in_close_time": "23:59:00",
            "check_out_time": "00:00:00",
            "min_duration_minutes": 0,
            "is_active": True,
        },
    )
    student_res = await client.post(
        "/api/v1/admin/students",
        json={
            "usn": "1MS22CS088",
            "full_name": "Rohan Kumar",
            "email": "rohan.k@college.edu",
            "phone": "+919876543288",
            "department_id": dept_id,
            "semester": 5,
            "section": "A",
            "academic_year": "2025-26",
        },
    )
    code = student_res.json()["enrollment_code"]
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    await client.post("/api/v1/enrollment/verify-usn", json={"usn": "1MS22CS088", "enrollment_code": code})
    face_bytes = _make_detectable_face_jpeg()
    await client.post("/api/v1/face-biometrics/enroll", json={"image": _to_data_url(face_bytes)})
    comp = await client.post("/api/v1/enrollment/complete")
    client.headers["X-CSRF-Token"] = comp.json()["csrf_token"]

    checkin = await client.post("/api/v1/attendance/check-in", json={})
    assert checkin.status_code == 200, checkin.text
    assert checkin.json()["distance_meters"] is None

    # Create a second active session as admin, then verify student can list & select either session
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)
    await login_as_admin(client)
    sess2 = (
        await client.post(
            "/api/v1/admin/sessions",
            json={
                "name": "Lab Session",
                "start_time": "00:00:00",
                "end_time": "23:59:00",
                "check_in_open_time": "00:00:00",
                "late_threshold": "23:59:00",
                "check_in_close_time": "23:59:00",
                "check_out_time": "00:00:00",
                "min_duration_minutes": 0,
                "is_active": True,
            },
        )
    ).json()
    await client.post("/api/v1/auth/logout")
    client.headers.pop("X-CSRF-Token", None)

    login = await client.post(
        "/api/v1/face-biometrics/auth/verify",
        json={"usn": "1MS22CS088", "image": _to_data_url(face_bytes), "purpose": "authentication"},
    )
    assert login.status_code == 200
    client.headers["X-CSRF-Token"] = login.json()["csrf_token"]

    today_default = await client.get("/api/v1/attendance/today")
    assert today_default.status_code == 200
    assert len(today_default.json()["available_sessions"]) == 2

    today_lab = await client.get(f"/api/v1/attendance/today?session_id={sess2['id']}")
    assert today_lab.status_code == 200
    assert today_lab.json()["active_session"]["id"] == sess2["id"]
    assert today_lab.json()["state"] == "NOT_CHECKED_IN"


def test_supabase_database_url_normalization_and_connect_args(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setattr(
        Settings,
        "normalize_database_url",
        Settings.normalize_database_url,
    )
    settings = Settings(
        DATABASE_URL="postgres://postgres.demo:secret@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?pgbouncer=true&sslmode=require",
        JWT_SECRET_KEY="super_secret_test_jwt_key_with_sufficient_length",
    )
    assert settings.DATABASE_URL.startswith("postgresql+asyncpg://")
    assert "pgbouncer" not in settings.async_database_url
    assert "sslmode" not in settings.async_database_url
    assert settings.async_connect_args == {"ssl": "require", "statement_cache_size": 0}
    assert settings.sync_database_url.startswith("postgresql+psycopg://")
    assert "pgbouncer" not in settings.sync_database_url
    assert "sslmode=require" in settings.sync_database_url


@pytest.mark.asyncio
async def test_supabase_storage_upload_autobucket_and_download(monkeypatch):
    import uuid
    import httpx
    from app.services import face_biometric_service

    settings = get_settings()
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    monkeypatch.setattr(settings, "SUPABASE_STORAGE_BUCKET", "face-biometrics")

    stored_objects: dict[str, bytes] = {}
    bucket_created = False
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal bucket_created
        calls.append((request.method, request.url.path))
        assert request.headers.get("apikey") == "test-service-role-key"
        assert request.headers.get("authorization") == "Bearer test-service-role-key"

        if request.method == "POST" and request.url.path == "/storage/v1/bucket":
            bucket_created = True
            return httpx.Response(200, json={"name": "face-biometrics"})

        if request.method == "POST" and request.url.path.startswith("/storage/v1/object/"):
            if not bucket_created:
                return httpx.Response(404, json={"error": "Bucket not found"})
            stored_objects[request.url.path] = request.content
            return httpx.Response(200, json={"Key": request.url.path})

        if request.method == "GET" and request.url.path.startswith("/storage/v1/object/"):
            data = stored_objects.get(request.url.path)
            if data is None:
                return httpx.Response(404, json={"error": "Object not found"})
            return httpx.Response(200, content=data)

        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        face_biometric_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    student_id = uuid.uuid4()
    profile_id = uuid.uuid4()
    sample_bytes = _make_detectable_face_jpeg()

    stored_ref = await face_biometric_service._save_biometric_image_async(
        student_id, profile_id, sample_bytes
    )
    assert stored_ref == f"supabase://face-biometrics/{student_id}/{profile_id}.jpg"
    assert bucket_created is True

    downloaded = await face_biometric_service.load_biometric_image_bytes(stored_ref)
    assert downloaded == sample_bytes
    assert ("POST", "/storage/v1/bucket") in calls

    # Also verify new Supabase sb_secret_ format omits Bearer Authorization header
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test_key")
    _, secret_headers = face_biometric_service._supabase_base_and_headers()
    assert secret_headers == {"apikey": "sb_secret_test_key"}
