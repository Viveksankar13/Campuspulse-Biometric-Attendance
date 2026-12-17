import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import status
from openpyxl import load_workbook
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.core.security import generate_enrollment_code, hash_enrollment_code
from app.models.attendance import AttendanceRecord, AttendanceSession
from app.models.department import Department
from app.models.student import Student
from app.models.user import User
from app.schemas.admin import (
    DashboardOverviewResponse,
    ImportRowError,
    StudentCreateRequest,
    StudentImportResponse,
)
from app.schemas.student import DepartmentSummary, StudentDetailResponse
from app.services.campus_service import get_or_create_campus_settings
from app.utils.usn import is_valid_usn, normalize_usn

email_adapter = TypeAdapter(EmailStr)


def to_student_detail(student: Student, face_profile_count: int = 0) -> StudentDetailResponse:
    return StudentDetailResponse(
        id=student.id,
        user_id=student.user_id,
        usn=student.usn,
        full_name=student.full_name,
        email=student.user.email,
        phone=student.phone,
        department=DepartmentSummary(
            id=student.department.id,
            name=student.department.name,
            code=student.department.code,
        ),
        semester=student.semester,
        section=student.section,
        academic_year=student.academic_year,
        enrollment_status=student.enrollment_status,
        is_active=student.user.is_active,
        face_profile_count=face_profile_count,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


async def create_student_with_invite(
    db: AsyncSession,
    payload: StudentCreateRequest,
) -> tuple[Student, str, datetime]:
    dept_res = await db.execute(select(Department).where(Department.id == payload.department_id))
    dept = dept_res.scalar_one_or_none()
    if dept is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="DEPARTMENT_NOT_FOUND",
            message="Selected department does not exist.",
        )

    usn_norm = normalize_usn(payload.usn)
    email_norm = payload.email.strip().lower()

    dup_usn = await db.execute(select(Student.id).where(Student.usn == usn_norm))
    if dup_usn.scalar_one_or_none() is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_USN",
            message=f"A student with USN '{usn_norm}' already exists.",
        )

    dup_email = await db.execute(select(User.id).where(User.email == email_norm))
    if dup_email.scalar_one_or_none() is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_EMAIL",
            message=f"A user with email '{email_norm}' already exists.",
        )

    raw_code = generate_enrollment_code(8)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)

    user = User(email=email_norm, password_hash=None, role="STUDENT", is_active=True)
    db.add(user)
    await db.flush()

    student = Student(
        user_id=user.id,
        usn=usn_norm,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        department_id=dept.id,
        semester=payload.semester,
        section=payload.section.strip().upper(),
        academic_year=payload.academic_year.strip(),
        enrollment_status="PENDING",
        enrollment_code_hash=hash_enrollment_code(raw_code),
        enrollment_code_expires_at=expires_at,
    )
    db.add(student)
    await db.flush()
    return student, raw_code, expires_at


async def bulk_import_students(
    db: AsyncSession,
    *,
    filename: str,
    content: bytes,
) -> StudentImportResponse:
    rows: list[tuple[int, dict[str, str]]] = []
    lower_name = filename.lower()

    if lower_name.endswith(".csv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_CSV",
                message="CSV file has no header row.",
            )
        for idx, raw_row in enumerate(reader, start=2):
            norm_row = {
                str(k).strip().lower(): (str(v).strip() if v is not None else "")
                for k, v in raw_row.items()
                if k is not None
            }
            rows.append((idx, norm_row))
    elif lower_name.endswith(".xlsx"):
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            ws = wb.active
        except Exception as exc:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_EXCEL",
                message=f"Unable to read Excel workbook: {exc}",
            )
        iter_rows = ws.iter_rows(values_only=True)
        headers_raw = next(iter_rows, None)
        if not headers_raw:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_EXCEL",
                message="Excel worksheet is empty.",
            )
        headers = [str(h).strip().lower() if h is not None else "" for h in headers_raw]
        for idx, values in enumerate(iter_rows, start=2):
            if values is None or all(v is None or str(v).strip() == "" for v in values):
                continue
            row_dict = {}
            for col_i, h in enumerate(headers):
                if h:
                    val = values[col_i] if col_i < len(values) else ""
                    row_dict[h] = str(val).strip() if val is not None else ""
            rows.append((idx, row_dict))
    else:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="UNSUPPORTED_FILE_TYPE",
            message="Only .csv and .xlsx files are supported.",
        )

    depts_res = await db.execute(select(Department))
    dept_by_code = {d.code.upper(): d for d in depts_res.scalars().all()}

    existing_usns_res = await db.execute(select(Student.usn))
    existing_usns = {r[0] for r in existing_usns_res.all()}

    existing_emails_res = await db.execute(select(User.email))
    existing_emails = {r[0] for r in existing_emails_res.all()}

    imported_count = 0
    duplicate_usns: list[str] = []
    errors: list[ImportRowError] = []
    generated_invites: list[dict[str, str]] = []

    for row_num, r in rows:
        raw_usn = r.get("usn", "")
        usn_norm = normalize_usn(raw_usn)
        if not usn_norm or not is_valid_usn(usn_norm):
            errors.append(ImportRowError(row_number=row_num, usn=raw_usn or None, reason="Invalid or missing USN"))
            continue

        if usn_norm in existing_usns:
            duplicate_usns.append(usn_norm)
            errors.append(ImportRowError(row_number=row_num, usn=usn_norm, reason="Duplicate USN"))
            continue

        full_name = r.get("full_name", "") or r.get("name", "")
        if len(full_name) < 2:
            errors.append(ImportRowError(row_number=row_num, usn=usn_norm, reason="Missing full_name"))
            continue

        email_raw = (r.get("email", "")).lower()
        try:
            email_adapter.validate_python(email_raw)
        except ValidationError:
            errors.append(ImportRowError(row_number=row_num, usn=usn_norm, reason="Invalid email address"))
            continue

        if email_raw in existing_emails:
            errors.append(ImportRowError(row_number=row_num, usn=usn_norm, reason="Duplicate email address"))
            continue

        phone = r.get("phone", "")
        if len(phone) < 7:
            errors.append(ImportRowError(row_number=row_num, usn=usn_norm, reason="Invalid or missing phone"))
            continue

        dept_code = (r.get("department_code", "") or r.get("department", "")).upper()
        dept = dept_by_code.get(dept_code)
        if dept is None:
            errors.append(
                ImportRowError(
                    row_number=row_num,
                    usn=usn_norm,
                    reason=f"Unknown department_code '{dept_code}'",
                )
            )
            continue

        try:
            semester = int(float(r.get("semester", "0")))
            if not (1 <= semester <= 12):
                raise ValueError()
        except ValueError:
            errors.append(ImportRowError(row_number=row_num, usn=usn_norm, reason="Semester must be between 1 and 12"))
            continue

        section = (r.get("section", "") or "A").upper()
        academic_year = r.get("academic_year", "") or "2026-2027"

        raw_code = generate_enrollment_code(8)
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)

        user = User(email=email_raw, password_hash=None, role="STUDENT", is_active=True)
        db.add(user)
        await db.flush()

        student = Student(
            user_id=user.id,
            usn=usn_norm,
            full_name=full_name,
            phone=phone,
            department_id=dept.id,
            semester=semester,
            section=section,
            academic_year=academic_year,
            enrollment_status="PENDING",
            enrollment_code_hash=hash_enrollment_code(raw_code),
            enrollment_code_expires_at=expires_at,
        )
        db.add(student)
        existing_usns.add(usn_norm)
        existing_emails.add(email_raw)
        imported_count += 1
        generated_invites.append({"usn": usn_norm, "enrollment_code": raw_code})

    await db.flush()
    return StudentImportResponse(
        total_rows=len(rows),
        imported_count=imported_count,
        failed_count=len(errors),
        duplicate_usns=duplicate_usns,
        errors=errors,
        generated_invites=generated_invites,
    )


async def build_dashboard_overview(db: AsyncSession) -> DashboardOverviewResponse:
    campus = await get_or_create_campus_settings(db)
    tz = ZoneInfo(campus.timezone)
    today = datetime.now(timezone.utc).astimezone(tz).date()

    students_res = await db.execute(
        select(Student)
        .join(User, Student.user_id == User.id)
        .where(User.is_active.is_(True))
        .options(selectinload(Student.department))
    )
    active_students = students_res.scalars().all()
    total_students = len(active_students)
    enrolled_students = sum(1 for s in active_students if s.enrollment_status == "ENROLLED")

    depts_res = await db.execute(select(func.count(Department.id)).where(Department.is_active.is_(True)))
    active_departments = depts_res.scalar_one()

    sess_res = await db.execute(
        select(func.count(AttendanceSession.id)).where(
            AttendanceSession.is_active.is_(True),
            or_(AttendanceSession.session_date.is_(None), AttendanceSession.session_date == today),
        )
    )
    active_sessions = sess_res.scalar_one()

    start_30 = today - timedelta(days=29)
    recs_res = await db.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.attendance_date >= start_30)
        .options(selectinload(AttendanceRecord.student).selectinload(Student.department))
    )
    recent_records = recs_res.scalars().all()

    today_recs = [r for r in recent_records if r.attendance_date == today]
    present_ids = {r.student_id for r in today_recs if r.attendance_status == "PRESENT"}
    late_ids = {r.student_id for r in today_recs if r.attendance_status == "LATE" and r.student_id not in present_ids}
    excused_ids = {
        r.student_id
        for r in today_recs
        if r.attendance_status == "EXCUSED"
        and r.student_id not in present_ids
        and r.student_id not in late_ids
    }
    present_today = len(present_ids)
    late_today = len(late_ids)
    attended_today = present_today + late_today + len(excused_ids)
    absent_today = max(0, total_students - attended_today)
    attendance_percentage = (
        round((attended_today / total_students) * 100.0, 2) if total_students > 0 else 0.0
    )

    # Daily trend (last 14 days)
    daily_trend = []
    for offset in range(13, -1, -1):
        d = today - timedelta(days=offset)
        day_recs = [r for r in recent_records if r.attendance_date == d]
        p = sum(1 for r in day_recs if r.attendance_status == "PRESENT")
        l = sum(1 for r in day_recs if r.attendance_status == "LATE")
        a = max(0, total_students - (p + l)) if day_recs else 0
        daily_trend.append({"date": d.strftime("%b %d"), "present": p, "late": l, "absent": a})

    # Weekly trend (last 4 weeks)
    weekly_trend = []
    for w in range(3, -1, -1):
        w_end = today - timedelta(days=w * 7)
        w_start = w_end - timedelta(days=6)
        w_recs = [r for r in recent_records if w_start <= r.attendance_date <= w_end]
        p = sum(1 for r in w_recs if r.attendance_status == "PRESENT")
        l = sum(1 for r in w_recs if r.attendance_status == "LATE")
        a = sum(1 for r in w_recs if r.attendance_status == "ABSENT")
        weekly_trend.append({"week": f"{w_start.strftime('%d %b')}-{w_end.strftime('%d %b')}", "present": p, "late": l, "absent": a})

    # Monthly trend (last 6 months from DB)
    six_months_ago = (today.replace(day=1) - timedelta(days=150)).replace(day=1)
    m_recs_res = await db.execute(
        select(AttendanceRecord.attendance_date, AttendanceRecord.attendance_status).where(
            AttendanceRecord.attendance_date >= six_months_ago
        )
    )
    monthly_map: dict[str, dict[str, int]] = {}
    for rec_date, rec_status in m_recs_res.all():
        key = rec_date.strftime("%Y-%m")
        if key not in monthly_map:
            monthly_map[key] = {"present": 0, "late": 0, "absent": 0}
        if rec_status == "PRESENT":
            monthly_map[key]["present"] += 1
        elif rec_status == "LATE":
            monthly_map[key]["late"] += 1
        elif rec_status == "ABSENT":
            monthly_map[key]["absent"] += 1
    monthly_trend = [
        {"month": k, **monthly_map[k]} for k in sorted(monthly_map.keys())
    ]

    # Department breakdown (today)
    dept_map: dict[str, dict] = {}
    for s in active_students:
        code = s.department.code
        if code not in dept_map:
            dept_map[code] = {"department": code, "total": 0, "present": 0, "late": 0, "absent": 0}
        dept_map[code]["total"] += 1
        if s.id in present_ids:
            dept_map[code]["present"] += 1
        elif s.id in late_ids:
            dept_map[code]["late"] += 1
        elif s.id not in excused_ids:
            dept_map[code]["absent"] += 1

    # Semester breakdown (today)
    sem_map: dict[int, dict] = {}
    for s in active_students:
        if s.semester not in sem_map:
            sem_map[s.semester] = {"semester": f"Sem {s.semester}", "total": 0, "present": 0, "late": 0, "absent": 0}
        sem_map[s.semester]["total"] += 1
        if s.id in present_ids:
            sem_map[s.semester]["present"] += 1
        elif s.id in late_ids:
            sem_map[s.semester]["late"] += 1
        elif s.id not in excused_ids:
            sem_map[s.semester]["absent"] += 1

    status_distribution = (
        [
            {"name": "Present", "value": present_today, "color": "#10B981"},
            {"name": "Late", "value": late_today, "color": "#F59E0B"},
            {"name": "Absent", "value": absent_today, "color": "#EF4444"},
        ]
        if total_students > 0
        else []
    )

    return DashboardOverviewResponse(
        today_date=today,
        timezone=campus.timezone,
        total_students=total_students,
        enrolled_students=enrolled_students,
        present_today=present_today,
        late_today=late_today,
        absent_today=absent_today,
        attendance_percentage=attendance_percentage,
        active_departments=active_departments,
        active_sessions=active_sessions,
        daily_trend=daily_trend,
        weekly_trend=weekly_trend,
        monthly_trend=monthly_trend,
        department_breakdown=list(dept_map.values()),
        semester_breakdown=[sem_map[k] for k in sorted(sem_map.keys())],
        status_distribution=status_distribution,
    )
