from datetime import date, datetime, timedelta, timezone
import uuid

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthContext, require_admin
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import generate_enrollment_code, hash_enrollment_code
from app.database.session import get_db
from app.models.attendance import AttendanceRecord, AttendanceSession
from app.models.audit_log import AuditLog
from app.models.department import Department
from app.models.face_biometric import FaceBiometricProfile
from app.models.student import Student
from app.models.user import User
from app.schemas.admin import (
    AdminAttendanceListResponse,
    AdminFaceProfileItemResponse,
    AttendanceCorrectionRequest,
    AttendanceSessionCreateRequest,
    AttendanceSessionResponse,
    AttendanceSessionUpdateRequest,
    AuditLogListResponse,
    AuditLogResponse,
    CampusSettingsResponse,
    CampusSettingsUpdateRequest,
    DashboardOverviewResponse,
    DepartmentCreateRequest,
    DepartmentResponse,
    DepartmentUpdateRequest,
    StudentCreateRequest,
    StudentCreateResponse,
    StudentImportResponse,
    StudentListResponse,
    StudentUpdateRequest,
)
from app.schemas.attendance import AttendanceRecordResponse
from app.schemas.auth import MessageResponse
from app.schemas.reports import ReportExportRequest, ReportResponse, ReportType
from app.schemas.student import StudentDetailResponse
from app.services.admin_service import (
    build_dashboard_overview,
    bulk_import_students,
    create_student_with_invite,
    to_student_detail,
)
from app.services.attendance_service import to_attendance_record_response
from app.services.audit_service import log_audit
from app.services.campus_service import get_or_create_campus_settings
from app.services.reporting_service import (
    export_report_csv,
    export_report_pdf,
    export_report_xlsx,
    generate_report_data,
)
from app.utils.usn import normalize_usn

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/dashboard", response_model=DashboardOverviewResponse)
async def get_dashboard(
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> DashboardOverviewResponse:
    return await build_dashboard_overview(db)


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------
@router.get("/departments", response_model=list[DepartmentResponse])
async def list_departments(
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[DepartmentResponse]:
    res = await db.execute(select(Department).order_by(Department.code.asc()))
    depts = res.scalars().all()

    counts_res = await db.execute(
        select(Student.department_id, func.count(Student.id)).group_by(Student.department_id)
    )
    count_map = {row[0]: row[1] for row in counts_res.all()}

    return [
        DepartmentResponse(
            id=d.id,
            name=d.name,
            code=d.code,
            description=d.description,
            is_active=d.is_active,
            student_count=count_map.get(d.id, 0),
            created_at=d.created_at,
        )
        for d in depts
    ]


@router.post("/departments", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> DepartmentResponse:
    dup = await db.execute(
        select(Department).where(
            or_(Department.code == payload.code, Department.name == payload.name.strip())
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_DEPARTMENT",
            message="Department name or code already exists.",
        )

    dept = Department(
        name=payload.name.strip(),
        code=payload.code,
        description=payload.description.strip() if payload.description else None,
        is_active=True,
    )
    db.add(dept)
    await db.flush()
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="DEPARTMENT_CREATED",
        entity_type="department",
        entity_id=str(dept.id),
        details={"code": dept.code, "name": dept.name},
        request=request,
    )
    await db.commit()
    await db.refresh(dept)
    return DepartmentResponse(
        id=dept.id,
        name=dept.name,
        code=dept.code,
        description=dept.description,
        is_active=dept.is_active,
        student_count=0,
        created_at=dept.created_at,
    )


@router.put("/departments/{department_id}", response_model=DepartmentResponse)
async def update_department(
    department_id: uuid.UUID,
    payload: DepartmentUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> DepartmentResponse:
    res = await db.execute(select(Department).where(Department.id == department_id))
    dept = res.scalar_one_or_none()
    if dept is None:
        raise AppError(status_code=404, code="DEPARTMENT_NOT_FOUND", message="Department not found.")

    if payload.name is not None:
        dept.name = payload.name.strip()
    if payload.code is not None:
        dept.code = payload.code
    if payload.description is not None:
        dept.description = payload.description.strip() or None
    if payload.is_active is not None:
        dept.is_active = payload.is_active

    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="DEPARTMENT_UPDATED",
        entity_type="department",
        entity_id=str(dept.id),
        details={"code": dept.code},
        request=request,
    )
    await db.commit()
    await db.refresh(dept)
    cnt_res = await db.execute(select(func.count(Student.id)).where(Student.department_id == dept.id))
    return DepartmentResponse(
        id=dept.id,
        name=dept.name,
        code=dept.code,
        description=dept.description,
        is_active=dept.is_active,
        student_count=cnt_res.scalar_one(),
        created_at=dept.created_at,
    )


@router.delete("/departments/{department_id}", response_model=MessageResponse)
async def delete_department(
    department_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    res = await db.execute(select(Department).where(Department.id == department_id))
    dept = res.scalar_one_or_none()
    if dept is None:
        raise AppError(status_code=404, code="DEPARTMENT_NOT_FOUND", message="Department not found.")

    stu_count = (
        await db.execute(select(func.count(Student.id)).where(Student.department_id == dept.id))
    ).scalar_one()
    if stu_count > 0:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DEPARTMENT_HAS_STUDENTS",
            message=f"Cannot delete '{dept.name}' because {stu_count} student(s) belong to it. Disable it or reassign students first.",
        )

    sess_count = (
        await db.execute(
            select(func.count(AttendanceSession.id)).where(AttendanceSession.department_id == dept.id)
        )
    ).scalar_one()
    if sess_count > 0:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="DEPARTMENT_HAS_SESSIONS",
            message=f"Cannot delete '{dept.name}' because {sess_count} attendance session(s) reference it.",
        )

    dept_code, dept_name = dept.code, dept.name
    await db.delete(dept)
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="DEPARTMENT_DELETED",
        entity_type="department",
        entity_id=str(department_id),
        details={"code": dept_code, "name": dept_name},
        request=request,
    )
    await db.commit()
    return MessageResponse(message=f"Department '{dept_name}' deleted.")


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
@router.get("/students", response_model=StudentListResponse)
async def list_students(
    search: str | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=12),
    section: str | None = Query(default=None),
    enrollment_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> StudentListResponse:
    filters = []
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Student.usn.ilike(pattern), Student.full_name.ilike(pattern)))
    if department_id is not None:
        filters.append(Student.department_id == department_id)
    if semester is not None:
        filters.append(Student.semester == semester)
    if section:
        filters.append(Student.section == section.strip().upper())
    if enrollment_status:
        filters.append(Student.enrollment_status == enrollment_status.strip().upper())

    total_res = await db.execute(select(func.count(Student.id)).where(*filters))
    total = total_res.scalar_one()

    res = await db.execute(
        select(Student)
        .where(*filters)
        .options(selectinload(Student.user), selectinload(Student.department))
        .order_by(Student.usn.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    students = res.scalars().all()
    student_ids = [s.id for s in students]
    face_counts: dict[uuid.UUID, int] = {}
    if student_ids:
        face_res = await db.execute(
            select(FaceBiometricProfile.student_id, func.count(FaceBiometricProfile.id))
            .where(
                FaceBiometricProfile.student_id.in_(student_ids),
                FaceBiometricProfile.revoked_at.is_(None),
            )
            .group_by(FaceBiometricProfile.student_id)
        )
        face_counts = {row[0]: row[1] for row in face_res.all()}

    return StudentListResponse(
        items=[to_student_detail(s, face_counts.get(s.id, 0)) for s in students],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/students", response_model=StudentCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_student(
    payload: StudentCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> StudentCreateResponse:
    student, raw_code, expires_at = await create_student_with_invite(db, payload)
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="STUDENT_CREATED",
        entity_type="student",
        entity_id=str(student.id),
        details={"usn": student.usn},
        request=request,
    )
    await db.commit()

    refreshed = await db.execute(
        select(Student)
        .where(Student.id == student.id)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    saved = refreshed.scalar_one()
    return StudentCreateResponse(
        student=to_student_detail(saved, 0),
        enrollment_code=raw_code,
        enrollment_code_expires_at=expires_at,
    )


@router.get("/students/{student_id}", response_model=StudentDetailResponse)
async def get_student(
    student_id: uuid.UUID,
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> StudentDetailResponse:
    res = await db.execute(
        select(Student)
        .where(Student.id == student_id)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    student = res.scalar_one_or_none()
    if student is None:
        raise AppError(status_code=404, code="STUDENT_NOT_FOUND", message="Student not found.")
    cnt_res = await db.execute(
        select(func.count(FaceBiometricProfile.id)).where(
            FaceBiometricProfile.student_id == student.id,
            FaceBiometricProfile.revoked_at.is_(None),
        )
    )
    return to_student_detail(student, cnt_res.scalar_one())


@router.put("/students/{student_id}", response_model=StudentDetailResponse)
async def update_student(
    student_id: uuid.UUID,
    payload: StudentUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> StudentDetailResponse:
    res = await db.execute(
        select(Student)
        .where(Student.id == student_id)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    student = res.scalar_one_or_none()
    if student is None:
        raise AppError(status_code=404, code="STUDENT_NOT_FOUND", message="Student not found.")

    if payload.full_name is not None:
        student.full_name = payload.full_name.strip()
    if payload.phone is not None:
        student.phone = payload.phone.strip()
    if payload.department_id is not None:
        dept_res = await db.execute(select(Department).where(Department.id == payload.department_id))
        if dept_res.scalar_one_or_none() is None:
            raise AppError(status_code=404, code="DEPARTMENT_NOT_FOUND", message="Department not found.")
        student.department_id = payload.department_id
    if payload.semester is not None:
        student.semester = payload.semester
    if payload.section is not None:
        student.section = payload.section
    if payload.academic_year is not None:
        student.academic_year = payload.academic_year.strip()
    if payload.email is not None:
        email_norm = payload.email.strip().lower()
        if email_norm != student.user.email:
            dup = await db.execute(select(User.id).where(User.email == email_norm))
            if dup.scalar_one_or_none() is not None:
                raise AppError(status_code=409, code="DUPLICATE_EMAIL", message="Email already in use.")
            student.user.email = email_norm
    if payload.is_active is not None:
        student.user.is_active = payload.is_active
    if payload.enrollment_status is not None:
        student.enrollment_status = payload.enrollment_status

    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="STUDENT_UPDATED",
        entity_type="student",
        entity_id=str(student.id),
        details={"usn": student.usn},
        request=request,
    )
    await db.commit()

    refreshed = await db.execute(
        select(Student)
        .where(Student.id == student.id)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    saved = refreshed.scalar_one()
    cnt_res = await db.execute(
        select(func.count(FaceBiometricProfile.id)).where(
            FaceBiometricProfile.student_id == saved.id,
            FaceBiometricProfile.revoked_at.is_(None),
        )
    )
    return to_student_detail(saved, cnt_res.scalar_one())


@router.delete("/students/{student_id}", response_model=MessageResponse)
async def deactivate_student(
    student_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    res = await db.execute(
        select(Student).where(Student.id == student_id).options(selectinload(Student.user))
    )
    student = res.scalar_one_or_none()
    if student is None:
        raise AppError(status_code=404, code="STUDENT_NOT_FOUND", message="Student not found.")

    student.user.is_active = False
    student.enrollment_status = "SUSPENDED"
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="STUDENT_DEACTIVATED",
        entity_type="student",
        entity_id=str(student.id),
        details={"usn": student.usn},
        request=request,
    )
    await db.commit()
    return MessageResponse(message=f"Student {student.usn} deactivated.")


@router.post("/students/{student_id}/regenerate-invite")
async def regenerate_student_invite(
    student_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    res = await db.execute(
        select(Student).where(Student.id == student_id).options(selectinload(Student.user))
    )
    student = res.scalar_one_or_none()
    if student is None:
        raise AppError(status_code=404, code="STUDENT_NOT_FOUND", message="Student not found.")

    raw_code = generate_enrollment_code(8)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    student.enrollment_status = "PENDING"
    student.user.is_active = True
    student.enrollment_code_hash = hash_enrollment_code(raw_code)
    student.enrollment_code_expires_at = expires_at

    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="ENROLLMENT_INVITE_REGENERATED",
        entity_type="student",
        entity_id=str(student.id),
        details={"usn": student.usn},
        request=request,
    )
    await db.commit()
    return {
        "usn": student.usn,
        "enrollment_code": raw_code,
        "enrollment_code_expires_at": expires_at,
    }


@router.post("/students/import", response_model=StudentImportResponse)
async def import_students(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> StudentImportResponse:
    if not file.filename:
        raise AppError(status_code=400, code="INVALID_FILE", message="Missing filename.")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise AppError(status_code=400, code="FILE_TOO_LARGE", message="Import file must be under 5 MB.")

    result = await bulk_import_students(db, filename=file.filename, content=content)
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="STUDENTS_BULK_IMPORTED",
        entity_type="student",
        details={
            "filename": file.filename,
            "total_rows": result.total_rows,
            "imported": result.imported_count,
            "failed": result.failed_count,
        },
        request=request,
    )
    await db.commit()
    return result


# ---------------------------------------------------------------------------
# Attendance Monitoring & Correction
# ---------------------------------------------------------------------------
@router.get("/attendance", response_model=AdminAttendanceListResponse)
async def list_attendance_records(
    attendance_date: date | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    attendance_status: str | None = Query(default=None),
    usn: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminAttendanceListResponse:
    filters = []
    if attendance_date is not None:
        filters.append(AttendanceRecord.attendance_date == attendance_date)
    if date_from is not None:
        filters.append(AttendanceRecord.attendance_date >= date_from)
    if date_to is not None:
        filters.append(AttendanceRecord.attendance_date <= date_to)
    if attendance_status:
        filters.append(AttendanceRecord.attendance_status == attendance_status.strip().upper())

    base_stmt = select(AttendanceRecord).join(Student, AttendanceRecord.student_id == Student.id)
    if department_id is not None:
        filters.append(Student.department_id == department_id)
    if usn:
        filters.append(Student.usn.ilike(f"%{normalize_usn(usn)}%"))

    count_stmt = select(func.count(AttendanceRecord.id)).select_from(AttendanceRecord).join(
        Student, AttendanceRecord.student_id == Student.id
    ).where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    res = await db.execute(
        base_stmt.where(*filters)
        .options(
            selectinload(AttendanceRecord.attendance_session),
            selectinload(AttendanceRecord.student).selectinload(Student.department),
        )
        .order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    records = res.scalars().all()
    return AdminAttendanceListResponse(
        items=[to_attendance_record_response(r) for r in records],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/attendance/{record_id}", response_model=AttendanceRecordResponse)
async def correct_attendance_record(
    record_id: uuid.UUID,
    payload: AttendanceCorrectionRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AttendanceRecordResponse:
    res = await db.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.id == record_id)
        .options(
            selectinload(AttendanceRecord.attendance_session),
            selectinload(AttendanceRecord.student).selectinload(Student.department),
        )
    )
    record = res.scalar_one_or_none()
    if record is None:
        raise AppError(status_code=404, code="RECORD_NOT_FOUND", message="Attendance record not found.")

    old_status = record.attendance_status
    record.attendance_status = payload.attendance_status
    if payload.check_in_at is not None:
        record.check_in_at = payload.check_in_at
    if payload.check_out_at is not None:
        record.check_out_at = payload.check_out_at
    if record.check_in_at and record.check_out_at:
        record.duration_minutes = max(
            0, int((record.check_out_at - record.check_in_at).total_seconds() // 60)
        )
    record.correction_reason = payload.correction_reason.strip()
    record.corrected_by_user_id = auth.user.id

    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="ATTENDANCE_CORRECTED",
        entity_type="attendance_record",
        entity_id=str(record.id),
        details={
            "usn": record.student.usn,
            "old_status": old_status,
            "new_status": record.attendance_status,
            "reason": record.correction_reason,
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
    return to_attendance_record_response(refreshed.scalar_one())


# ---------------------------------------------------------------------------
# Attendance Sessions (Schedules)
# ---------------------------------------------------------------------------
@router.get("/sessions", response_model=list[AttendanceSessionResponse])
async def list_sessions(
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AttendanceSessionResponse]:
    res = await db.execute(
        select(AttendanceSession)
        .options(selectinload(AttendanceSession.department))
        .order_by(AttendanceSession.created_at.desc())
    )
    sessions = res.scalars().all()
    return [
        AttendanceSessionResponse(
            id=s.id,
            name=s.name,
            department_id=s.department_id,
            department_code=s.department.code if s.department else None,
            semester=s.semester,
            section=s.section,
            session_date=s.session_date,
            start_time=s.start_time,
            end_time=s.end_time,
            check_in_open_time=s.check_in_open_time,
            late_threshold=s.late_threshold,
            check_in_close_time=s.check_in_close_time,
            check_out_time=s.check_out_time,
            min_duration_minutes=s.min_duration_minutes,
            is_active=s.is_active,
            created_at=s.created_at,
        )
        for s in sessions
    ]


@router.post("/sessions", response_model=AttendanceSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: AttendanceSessionCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AttendanceSessionResponse:
    if not (payload.check_in_open_time <= payload.late_threshold <= payload.check_in_close_time):
        raise AppError(
            status_code=400,
            code="INVALID_SESSION_TIMES",
            message="Times must satisfy: check_in_open_time <= late_threshold <= check_in_close_time.",
        )

    session = AttendanceSession(
        name=payload.name.strip(),
        department_id=payload.department_id,
        semester=payload.semester,
        section=payload.section,
        session_date=payload.session_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        check_in_open_time=payload.check_in_open_time,
        late_threshold=payload.late_threshold,
        check_in_close_time=payload.check_in_close_time,
        check_out_time=payload.check_out_time,
        min_duration_minutes=payload.min_duration_minutes,
        is_active=payload.is_active,
    )
    db.add(session)
    await db.flush()
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="ATTENDANCE_SESSION_CREATED",
        entity_type="attendance_session",
        entity_id=str(session.id),
        details={"name": session.name},
        request=request,
    )
    await db.commit()

    refreshed = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.id == session.id)
        .options(selectinload(AttendanceSession.department))
    )
    s = refreshed.scalar_one()
    return AttendanceSessionResponse(
        id=s.id,
        name=s.name,
        department_id=s.department_id,
        department_code=s.department.code if s.department else None,
        semester=s.semester,
        section=s.section,
        session_date=s.session_date,
        start_time=s.start_time,
        end_time=s.end_time,
        check_in_open_time=s.check_in_open_time,
        late_threshold=s.late_threshold,
        check_in_close_time=s.check_in_close_time,
        check_out_time=s.check_out_time,
        min_duration_minutes=s.min_duration_minutes,
        is_active=s.is_active,
        created_at=s.created_at,
    )


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
async def delete_session(
    session_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    res = await db.execute(select(AttendanceSession).where(AttendanceSession.id == session_id))
    s = res.scalar_one_or_none()
    if s is None:
        raise AppError(status_code=404, code="SESSION_NOT_FOUND", message="Attendance session not found.")

    rec_count = (
        await db.execute(
            select(func.count(AttendanceRecord.id)).where(AttendanceRecord.attendance_session_id == s.id)
        )
    ).scalar_one()
    if rec_count > 0:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="SESSION_HAS_RECORDS",
            message=f"Cannot delete '{s.name}' because {rec_count} attendance record(s) reference it. Pause it instead.",
        )

    session_name = s.name
    await db.delete(s)
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="ATTENDANCE_SESSION_DELETED",
        entity_type="attendance_session",
        entity_id=str(session_id),
        details={"name": session_name},
        request=request,
    )
    await db.commit()
    return MessageResponse(message=f"Attendance session '{session_name}' deleted.")


@router.put("/sessions/{session_id}", response_model=AttendanceSessionResponse)
async def update_session(
    session_id: uuid.UUID,
    payload: AttendanceSessionUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AttendanceSessionResponse:
    res = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.id == session_id)
        .options(selectinload(AttendanceSession.department))
    )
    s = res.scalar_one_or_none()
    if s is None:
        raise AppError(status_code=404, code="SESSION_NOT_FOUND", message="Attendance session not found.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(s, field, val)

    if not (s.check_in_open_time <= s.late_threshold <= s.check_in_close_time):
        raise AppError(
            status_code=400,
            code="INVALID_SESSION_TIMES",
            message="Times must satisfy: check_in_open_time <= late_threshold <= check_in_close_time.",
        )

    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="ATTENDANCE_SESSION_UPDATED",
        entity_type="attendance_session",
        entity_id=str(s.id),
        details={"name": s.name, "is_active": s.is_active},
        request=request,
    )
    await db.commit()
    refreshed_s = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.id == s.id)
        .options(selectinload(AttendanceSession.department))
    )
    s = refreshed_s.scalar_one()
    return AttendanceSessionResponse(
        id=s.id,
        name=s.name,
        department_id=s.department_id,
        department_code=s.department.code if s.department else None,
        semester=s.semester,
        section=s.section,
        session_date=s.session_date,
        start_time=s.start_time,
        end_time=s.end_time,
        check_in_open_time=s.check_in_open_time,
        late_threshold=s.late_threshold,
        check_in_close_time=s.check_in_close_time,
        check_out_time=s.check_out_time,
        min_duration_minutes=s.min_duration_minutes,
        is_active=s.is_active,
        created_at=s.created_at,
    )


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
async def delete_session(
    session_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    res = await db.execute(select(AttendanceSession).where(AttendanceSession.id == session_id))
    s = res.scalar_one_or_none()
    if s is None:
        raise AppError(status_code=404, code="SESSION_NOT_FOUND", message="Attendance session not found.")

    rec_count = (
        await db.execute(
            select(func.count(AttendanceRecord.id)).where(AttendanceRecord.attendance_session_id == s.id)
        )
    ).scalar_one()
    if rec_count > 0:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="SESSION_HAS_RECORDS",
            message=f"Cannot delete '{s.name}' because {rec_count} attendance record(s) reference it. Pause it instead.",
        )

    session_name = s.name
    await db.delete(s)
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="ATTENDANCE_SESSION_DELETED",
        entity_type="attendance_session",
        entity_id=str(session_id),
        details={"name": session_name},
        request=request,
    )
    await db.commit()
    return MessageResponse(message=f"Attendance session '{session_name}' deleted.")


# ---------------------------------------------------------------------------
# Campus Settings
# ---------------------------------------------------------------------------
@router.get("/campus-settings", response_model=CampusSettingsResponse)
async def get_campus_settings(
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CampusSettingsResponse:
    campus = await get_or_create_campus_settings(db)
    return CampusSettingsResponse.model_validate(campus, from_attributes=True)


@router.put("/campus-settings", response_model=CampusSettingsResponse)
async def update_campus_settings(
    payload: CampusSettingsUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CampusSettingsResponse:
    campus = await get_or_create_campus_settings(db)
    campus.campus_name = payload.campus_name.strip()
    campus.latitude = payload.latitude
    campus.longitude = payload.longitude
    campus.permitted_radius = payload.permitted_radius
    campus.max_gps_accuracy = payload.max_gps_accuracy
    campus.max_location_age_seconds = payload.max_location_age_seconds
    campus.require_biometric_on_attendance = payload.require_biometric_on_attendance
    campus.require_gps_on_attendance = payload.require_gps_on_attendance
    campus.allow_check_out_outside_geofence = payload.allow_check_out_outside_geofence
    campus.timezone = payload.timezone.strip()

    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="CAMPUS_SETTINGS_UPDATED",
        entity_type="campus_settings",
        entity_id=str(campus.id),
        details={
            "campus_name": campus.campus_name,
            "permitted_radius": campus.permitted_radius,
            "max_gps_accuracy": campus.max_gps_accuracy,
        },
        request=request,
    )
    await db.commit()
    await db.refresh(campus)
    return CampusSettingsResponse.model_validate(campus, from_attributes=True)


# ---------------------------------------------------------------------------
# Facial Biometrics Management
# ---------------------------------------------------------------------------
@router.get("/face-biometrics", response_model=list[AdminFaceProfileItemResponse])
async def list_all_face_biometrics(
    usn: str | None = Query(default=None),
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AdminFaceProfileItemResponse]:
    api_prefix = get_settings().API_V1_PREFIX
    stmt = (
        select(FaceBiometricProfile)
        .join(Student, FaceBiometricProfile.student_id == Student.id)
        .options(selectinload(FaceBiometricProfile.student).selectinload(Student.department))
        .order_by(FaceBiometricProfile.created_at.desc())
    )
    if usn:
        stmt = stmt.where(Student.usn.ilike(f"%{normalize_usn(usn)}%"))
    res = await db.execute(stmt)
    profiles = res.scalars().all()
    return [
        AdminFaceProfileItemResponse(
            id=p.id,
            student_id=p.student_id,
            usn=p.student.usn,
            student_name=p.student.full_name,
            department_code=p.student.department.code,
            device_label=p.device_label,
            model_version=p.model_version,
            quality_score=p.quality_score,
            facial_features=p.facial_features,
            is_primary=p.is_primary,
            image_url=f"{api_prefix}/face-biometrics/profiles/{p.id}/image",
            created_at=p.created_at,
            last_used_at=p.last_used_at,
            revoked_at=p.revoked_at,
            revoked_reason=p.revoked_reason,
        )
        for p in profiles
    ]


@router.delete("/face-biometrics/{profile_id}", response_model=MessageResponse)
async def admin_revoke_face_biometric(
    profile_id: uuid.UUID,
    request: Request,
    reason: str = Query(default="Revoked by administrator"),
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    res = await db.execute(
        select(FaceBiometricProfile)
        .where(FaceBiometricProfile.id == profile_id)
        .options(selectinload(FaceBiometricProfile.student))
    )
    profile = res.scalar_one_or_none()
    if profile is None:
        raise AppError(status_code=404, code="FACE_PROFILE_NOT_FOUND", message="Face biometric profile not found.")

    profile.revoked_at = datetime.now(timezone.utc)
    profile.revoked_reason = reason
    profile.is_primary = False
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="ADMIN_REVOKED_FACE_BIOMETRIC",
        entity_type="face_biometric_profile",
        entity_id=str(profile.id),
        details={"usn": profile.student.usn, "reason": reason},
        request=request,
    )
    await db.commit()
    return MessageResponse(message="Face biometric profile revoked.")


# ---------------------------------------------------------------------------
# Reports & Exports
# ---------------------------------------------------------------------------
@router.get("/reports", response_model=ReportResponse)
async def get_reports(
    report_type: ReportType = Query(default="daily"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=12),
    usn: str | None = Query(default=None),
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    return await generate_report_data(
        db,
        report_type=report_type,
        date_from=date_from,
        date_to=date_to,
        department_id=department_id,
        semester=semester,
        usn=usn,
    )


@router.post("/reports/export")
async def export_reports(
    payload: ReportExportRequest,
    request: Request,
    auth: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    campus = await get_or_create_campus_settings(db)
    report = await generate_report_data(
        db,
        report_type=payload.report_type,
        date_from=payload.date_from,
        date_to=payload.date_to,
        department_id=payload.department_id,
        semester=payload.semester,
        usn=payload.usn,
    )

    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="REPORT_EXPORTED",
        entity_type="report",
        details={
            "report_type": payload.report_type,
            "format": payload.export_format,
            "rows": report.summary.total_rows,
        },
        request=request,
    )
    await db.commit()

    filename_base = f"attendance_{payload.report_type}_{report.summary.date_from}_{report.summary.date_to}"
    if payload.export_format == "csv":
        data = export_report_csv(report, campus.timezone)
        return Response(
            content=data,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.csv"'},
        )
    if payload.export_format == "xlsx":
        data = export_report_xlsx(report, campus.timezone)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.xlsx"'},
        )
    data = export_report_pdf(report, campus.timezone)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename_base}.pdf"'},
    )


# ---------------------------------------------------------------------------
# Audit Logs
# ---------------------------------------------------------------------------
@router.get("/audit-logs", response_model=AuditLogListResponse)
async def list_audit_logs(
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _: AuthContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    filters = []
    if action:
        filters.append(AuditLog.action.ilike(f"%{action.strip()}%"))
    if entity_type:
        filters.append(AuditLog.entity_type == entity_type.strip())

    total = (await db.execute(select(func.count(AuditLog.id)).where(*filters))).scalar_one()

    res = await db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, AuditLog.actor_user_id == User.id)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        AuditLogResponse(
            id=log.id,
            actor_user_id=log.actor_user_id,
            actor_email=actor_email,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            ip_address=log.ip_address,
            details=log.details,
            created_at=log.created_at,
        )
        for log, actor_email in res.all()
    ]
    return AuditLogListResponse(items=items, total=total, page=page, page_size=page_size)
