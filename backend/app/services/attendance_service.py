import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import jwt
from fastapi import Request, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.core.security import decode_jwt_token
from app.models.attendance import AttendanceRecord, AttendanceSession
from app.models.campus_settings import CampusSettings
from app.models.student import Student
from app.schemas.attendance import (
    AttendanceActionResponse,
    AttendanceCheckInRequest,
    AttendanceCheckOutRequest,
    AttendanceRecordResponse,
    AttendanceSessionInfo,
    GpsLocationInput,
    TodayAttendanceStatusResponse,
)
from app.schemas.student import StudentAttendanceSummaryResponse
from app.services.audit_service import log_audit
from app.services.campus_service import get_or_create_campus_settings
from app.utils.geo import validate_gps_against_campus


def to_attendance_record_response(record: AttendanceRecord) -> AttendanceRecordResponse:
    return AttendanceRecordResponse(
        id=record.id,
        student_id=record.student_id,
        usn=record.student.usn if record.student else None,
        student_name=record.student.full_name if record.student else None,
        department_code=(
            record.student.department.code
            if record.student and record.student.department
            else None
        ),
        attendance_session_id=record.attendance_session_id,
        session_name=record.attendance_session.name if record.attendance_session else "Session",
        attendance_date=record.attendance_date,
        check_in_at=record.check_in_at,
        check_out_at=record.check_out_at,
        attendance_status=record.attendance_status,
        check_in_latitude=record.check_in_latitude,
        check_in_longitude=record.check_in_longitude,
        check_in_accuracy=record.check_in_accuracy,
        check_in_distance_meters=record.check_in_distance_meters,
        check_out_latitude=record.check_out_latitude,
        check_out_longitude=record.check_out_longitude,
        check_out_accuracy=record.check_out_accuracy,
        check_out_distance_meters=record.check_out_distance_meters,
        duration_minutes=record.duration_minutes,
        correction_reason=record.correction_reason,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _session_matches_student(session: AttendanceSession, student: Student, local_date: date) -> bool:
    if not session.is_active:
        return False
    if session.session_date is not None and session.session_date != local_date:
        return False
    if session.department_id is not None and session.department_id != student.department_id:
        return False
    if session.semester is not None and session.semester != student.semester:
        return False
    if session.section is not None and session.section != student.section:
        return False
    return True


async def list_active_sessions_for_student(
    db: AsyncSession,
    *,
    student: Student,
    local_date: date,
    local_now_time,
) -> list[AttendanceSession]:
    res = await db.execute(
        select(AttendanceSession).where(
            AttendanceSession.is_active.is_(True),
            or_(AttendanceSession.session_date.is_(None), AttendanceSession.session_date == local_date),
            or_(
                AttendanceSession.department_id.is_(None),
                AttendanceSession.department_id == student.department_id,
            ),
            or_(AttendanceSession.semester.is_(None), AttendanceSession.semester == student.semester),
            or_(AttendanceSession.section.is_(None), AttendanceSession.section == student.section),
        )
    )
    candidates = list(res.scalars().all())

    def score(s: AttendanceSession) -> tuple[int, int, int, int, int]:
        in_window = 1 if s.check_in_open_time <= local_now_time <= s.end_time else 0
        exact_date = 1 if s.session_date == local_date else 0
        dept_spec = 1 if s.department_id is not None else 0
        sem_spec = 1 if s.semester is not None else 0
        sec_spec = 1 if s.section is not None else 0
        return (in_window, exact_date, dept_spec, sem_spec, sec_spec)

    candidates.sort(key=lambda s: (score(s), s.created_at), reverse=True)
    return candidates


async def resolve_active_session_for_student(
    db: AsyncSession,
    *,
    student: Student,
    local_date: date,
    local_now_time,
    requested_session_id: uuid.UUID | None = None,
) -> AttendanceSession | None:
    if requested_session_id is not None:
        res = await db.execute(
            select(AttendanceSession).where(AttendanceSession.id == requested_session_id)
        )
        session = res.scalar_one_or_none()
        if not session or not _session_matches_student(session, student, local_date):
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="SESSION_NOT_AVAILABLE",
                message="Requested attendance session is not active or not assigned to your class.",
            )
        return session

    candidates = await list_active_sessions_for_student(
        db,
        student=student,
        local_date=local_date,
        local_now_time=local_now_time,
    )
    return candidates[0] if candidates else None


def _verify_step_up_if_required(
    campus: CampusSettings,
    student: Student,
    step_up_token: str | None,
) -> None:
    if not campus.require_biometric_on_attendance:
        return
    if not step_up_token:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="BIOMETRIC_STEP_UP_REQUIRED",
            message="Face ID / Touch ID verification is required to submit attendance.",
        )
    try:
        payload = decode_jwt_token(step_up_token, expected_purpose="step_up")
        if payload.get("sub") != str(student.user_id):
            raise jwt.InvalidTokenError("Subject mismatch")
    except jwt.InvalidTokenError:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="INVALID_BIOMETRIC_TOKEN",
            message="Biometric verification expired or invalid. Please authenticate again.",
        )


async def get_today_status(
    db: AsyncSession,
    *,
    student: Student,
    requested_session_id: uuid.UUID | None = None,
) -> TodayAttendanceStatusResponse:
    campus = await get_or_create_campus_settings(db)
    tz = ZoneInfo(campus.timezone)
    local_now = datetime.now(timezone.utc).astimezone(tz)
    local_date = local_now.date()

    available_sessions = await list_active_sessions_for_student(
        db,
        student=student,
        local_date=local_date,
        local_now_time=local_now.time(),
    )

    session: AttendanceSession | None = None
    if requested_session_id is not None:
        session = next((s for s in available_sessions if s.id == requested_session_id), None)
        if session is None:
            session = await resolve_active_session_for_student(
                db,
                student=student,
                local_date=local_date,
                local_now_time=local_now.time(),
                requested_session_id=requested_session_id,
            )
    elif available_sessions:
        session = available_sessions[0]

    record: AttendanceRecord | None = None
    if session is not None:
        rec_res = await db.execute(
            select(AttendanceRecord)
            .where(
                AttendanceRecord.student_id == student.id,
                AttendanceRecord.attendance_session_id == session.id,
                AttendanceRecord.attendance_date == local_date,
            )
            .options(
                selectinload(AttendanceRecord.attendance_session),
                selectinload(AttendanceRecord.student).selectinload(Student.department),
            )
        )
        record = rec_res.scalar_one_or_none()

    if session is None:
        state = "NO_ACTIVE_SESSION"
    elif record is None or record.check_in_at is None:
        state = "NOT_CHECKED_IN"
    elif record.check_out_at is None:
        state = "CHECKED_IN"
    else:
        state = "COMPLETED"

    return TodayAttendanceStatusResponse(
        today_date=local_date,
        timezone=campus.timezone,
        campus_name=campus.campus_name,
        campus_latitude=campus.latitude,
        campus_longitude=campus.longitude,
        permitted_radius_meters=campus.permitted_radius,
        max_gps_accuracy_meters=campus.max_gps_accuracy,
        require_biometric_on_attendance=campus.require_biometric_on_attendance,
        require_gps_on_attendance=campus.require_gps_on_attendance,
        active_session=(
            AttendanceSessionInfo.model_validate(session, from_attributes=True)
            if session
            else None
        ),
        available_sessions=[
            AttendanceSessionInfo.model_validate(s, from_attributes=True)
            for s in available_sessions
        ],
        record=to_attendance_record_response(record) if record else None,
        state=state,
    )


async def _validate_gps_if_required(
    db: AsyncSession,
    *,
    campus: CampusSettings,
    student: Student,
    location: GpsLocationInput | None,
    now_utc: datetime,
    audit_action: str,
    allow_outside_geofence: bool,
    request: Request,
) -> float | None:
    if not campus.require_gps_on_attendance and location is None:
        return None
    if location is None:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="GPS_REQUIRED",
            message="GPS coordinates are required for campus attendance.",
        )

    geo_res = validate_gps_against_campus(
        latitude=location.latitude,
        longitude=location.longitude,
        accuracy_meters=location.accuracy,
        captured_at=location.captured_at,
        campus_latitude=campus.latitude,
        campus_longitude=campus.longitude,
        permitted_radius_meters=campus.permitted_radius,
        max_gps_accuracy_meters=campus.max_gps_accuracy,
        max_location_age_seconds=campus.max_location_age_seconds,
        now_utc=now_utc,
    )
    if not geo_res.valid and not (
        not campus.require_gps_on_attendance
        or (allow_outside_geofence and geo_res.code == "OUTSIDE_GEOFENCE")
    ):
        await log_audit(
            db,
            actor_user_id=student.user_id,
            action=audit_action,
            entity_type="student",
            entity_id=str(student.id),
            details={
                "code": geo_res.code,
                "distance_meters": geo_res.distance_meters,
                "accuracy": location.accuracy,
            },
            request=request,
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code=geo_res.code,
            message=geo_res.message,
            details={"distance_meters": geo_res.distance_meters},
        )
    return geo_res.distance_meters if geo_res.valid or allow_outside_geofence else None


async def perform_check_in(
    db: AsyncSession,
    *,
    student: Student,
    payload: AttendanceCheckInRequest,
    request: Request,
) -> AttendanceActionResponse:
    if student.enrollment_status != "ENROLLED" or not student.user.is_active:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="STUDENT_NOT_ELIGIBLE",
            message="Student account is inactive or enrollment is incomplete.",
        )

    campus = await get_or_create_campus_settings(db)
    _verify_step_up_if_required(campus, student, payload.step_up_token)

    now_utc = datetime.now(timezone.utc)
    distance_meters = await _validate_gps_if_required(
        db,
        campus=campus,
        student=student,
        location=payload.location,
        now_utc=now_utc,
        audit_action="CHECK_IN_REJECTED_GPS",
        allow_outside_geofence=False,
        request=request,
    )

    tz = ZoneInfo(campus.timezone)
    local_now = now_utc.astimezone(tz)
    local_date = local_now.date()
    local_time = local_now.time()

    session = await resolve_active_session_for_student(
        db,
        student=student,
        local_date=local_date,
        local_now_time=local_time,
        requested_session_id=payload.attendance_session_id,
    )
    if session is None:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="NO_ACTIVE_SESSION",
            message="There is no active attendance session scheduled for your class today.",
        )

    if local_time < session.check_in_open_time:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="CHECK_IN_NOT_OPEN",
            message=f"Check-in opens at {session.check_in_open_time.strftime('%H:%M')} ({campus.timezone}).",
        )
    if local_time > session.check_in_close_time:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="CHECK_IN_CLOSED",
            message=f"Check-in closed at {session.check_in_close_time.strftime('%H:%M')} ({campus.timezone}).",
        )

    existing_res = await db.execute(
        select(AttendanceRecord).where(
            AttendanceRecord.student_id == student.id,
            AttendanceRecord.attendance_session_id == session.id,
            AttendanceRecord.attendance_date == local_date,
        )
    )
    if existing_res.scalar_one_or_none() is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_CHECK_IN",
            message="You have already checked in for this session today.",
        )

    computed_status = "PRESENT" if local_time <= session.late_threshold else "LATE"

    record = AttendanceRecord(
        student_id=student.id,
        attendance_session_id=session.id,
        attendance_date=local_date,
        check_in_at=now_utc,
        attendance_status=computed_status,
        check_in_latitude=payload.location.latitude if payload.location else None,
        check_in_longitude=payload.location.longitude if payload.location else None,
        check_in_accuracy=payload.location.accuracy if payload.location else None,
        check_in_distance_meters=distance_meters,
    )
    db.add(record)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_CHECK_IN",
            message="Duplicate check-in detected for this session today.",
        )

    await log_audit(
        db,
        actor_user_id=student.user_id,
        action="ATTENDANCE_CHECK_IN",
        entity_type="attendance_record",
        entity_id=str(record.id),
        details={
            "usn": student.usn,
            "session": session.name,
            "status": computed_status,
            "distance_meters": distance_meters,
        },
        request=request,
    )
    await db.commit()

    refreshed = await db.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.id == record.id)
        .options(
            selectinload(AttendanceRecord.attendance_session),
            selectinload(AttendanceRecord.student).selectinload(Student.department),
        )
    )
    saved = refreshed.scalar_one()

    dist_msg = f" ({distance_meters:.1f}m from campus)" if distance_meters is not None else ""
    return AttendanceActionResponse(
        record=to_attendance_record_response(saved),
        distance_meters=distance_meters,
        message=f"Checked in as {computed_status}{dist_msg}.",
    )


async def perform_check_out(
    db: AsyncSession,
    *,
    student: Student,
    payload: AttendanceCheckOutRequest,
    request: Request,
) -> AttendanceActionResponse:
    if student.enrollment_status != "ENROLLED" or not student.user.is_active:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="STUDENT_NOT_ELIGIBLE",
            message="Student account is inactive or enrollment is incomplete.",
        )

    campus = await get_or_create_campus_settings(db)
    _verify_step_up_if_required(campus, student, payload.step_up_token)

    now_utc = datetime.now(timezone.utc)
    distance_meters = await _validate_gps_if_required(
        db,
        campus=campus,
        student=student,
        location=payload.location,
        now_utc=now_utc,
        audit_action="CHECK_OUT_REJECTED_GPS",
        allow_outside_geofence=campus.allow_check_out_outside_geofence,
        request=request,
    )

    tz = ZoneInfo(campus.timezone)
    local_now = now_utc.astimezone(tz)
    local_date = local_now.date()
    local_time = local_now.time()

    filters = [
        AttendanceRecord.student_id == student.id,
        AttendanceRecord.attendance_date == local_date,
    ]
    if payload.attendance_session_id is not None:
        filters.append(AttendanceRecord.attendance_session_id == payload.attendance_session_id)

    rec_res = await db.execute(
        select(AttendanceRecord)
        .where(and_(*filters))
        .options(
            selectinload(AttendanceRecord.attendance_session),
            selectinload(AttendanceRecord.student).selectinload(Student.department),
        )
        .order_by(AttendanceRecord.created_at.desc())
        .with_for_update()
    )
    record = rec_res.scalars().first()
    if record is None or record.check_in_at is None:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="CHECK_IN_REQUIRED",
            message="You must check in before checking out.",
        )

    if record.check_out_at is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_CHECK_OUT",
            message="You have already checked out for this session today.",
        )

    session = record.attendance_session
    if local_time < session.check_out_time:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="CHECK_OUT_NOT_OPEN",
            message=f"Check-out is available from {session.check_out_time.strftime('%H:%M')} ({campus.timezone}).",
        )

    duration_minutes = max(0, int((now_utc - record.check_in_at).total_seconds() // 60))
    if duration_minutes < session.min_duration_minutes:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="MINIMUM_DURATION_NOT_MET",
            message=(
                f"Minimum attendance duration of {session.min_duration_minutes} minutes "
                f"has not been reached yet ({duration_minutes} min elapsed)."
            ),
        )

    record.check_out_at = now_utc
    record.check_out_latitude = payload.location.latitude if payload.location else None
    record.check_out_longitude = payload.location.longitude if payload.location else None
    record.check_out_accuracy = payload.location.accuracy if payload.location else None
    record.check_out_distance_meters = distance_meters
    record.duration_minutes = duration_minutes

    await log_audit(
        db,
        actor_user_id=student.user_id,
        action="ATTENDANCE_CHECK_OUT",
        entity_type="attendance_record",
        entity_id=str(record.id),
        details={
            "usn": student.usn,
            "duration_minutes": duration_minutes,
            "distance_meters": distance_meters,
        },
        request=request,
    )
    await db.commit()
    refreshed = await db.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.id == record.id)
        .options(
            selectinload(AttendanceRecord.attendance_session),
            selectinload(AttendanceRecord.student).selectinload(Student.department),
        )
    )
    saved = refreshed.scalar_one()

    return AttendanceActionResponse(
        record=to_attendance_record_response(saved),
        distance_meters=distance_meters,
        message=f"Checked out successfully. Total duration: {duration_minutes} minutes.",
    )


async def get_student_attendance_summary(
    db: AsyncSession,
    *,
    student: Student,
) -> StudentAttendanceSummaryResponse:
    res = await db.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.student_id == student.id)
        .order_by(AttendanceRecord.attendance_date.desc())
    )
    records = res.scalars().all()

    total_sessions = len(records)
    present_days = sum(1 for r in records if r.attendance_status == "PRESENT")
    late_days = sum(1 for r in records if r.attendance_status == "LATE")
    absent_days = sum(1 for r in records if r.attendance_status == "ABSENT")
    excused_days = sum(1 for r in records if r.attendance_status == "EXCUSED")
    attended = present_days + late_days + excused_days
    percentage = round((attended / total_sessions) * 100.0, 2) if total_sessions > 0 else 0.0
    total_minutes = sum(r.duration_minutes or 0 for r in records)

    monthly_map: dict[str, dict] = {}
    for r in records:
        key = r.attendance_date.strftime("%Y-%m")
        if key not in monthly_map:
            monthly_map[key] = {
                "month": key,
                "present": 0,
                "late": 0,
                "absent": 0,
                "excused": 0,
                "total": 0,
                "percentage": 0.0,
            }
        bucket = monthly_map[key]
        bucket["total"] += 1
        status_lower = r.attendance_status.lower()
        if status_lower in bucket:
            bucket[status_lower] += 1

    monthly_breakdown = []
    for key in sorted(monthly_map.keys(), reverse=True):
        b = monthly_map[key]
        att = b["present"] + b["late"] + b["excused"]
        b["percentage"] = round((att / b["total"]) * 100.0, 2) if b["total"] > 0 else 0.0
        monthly_breakdown.append(b)

    return StudentAttendanceSummaryResponse(
        total_sessions=total_sessions,
        present_days=present_days,
        late_days=late_days,
        absent_days=absent_days,
        excused_days=excused_days,
        attendance_percentage=percentage,
        total_hours=round(total_minutes / 60.0, 2),
        monthly_breakdown=monthly_breakdown,
    )
