from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthContext, require_student
from app.database.session import get_db
from app.models.attendance import AttendanceRecord
from app.models.face_biometric import FaceBiometricProfile
from app.models.student import Student
from app.schemas.attendance import AttendanceHistoryResponse
from app.schemas.student import DepartmentSummary, StudentAttendanceSummaryResponse, StudentDetailResponse
from app.services.attendance_service import get_student_attendance_summary, to_attendance_record_response

router = APIRouter(prefix="/students", tags=["Students"])


@router.get("/me", response_model=StudentDetailResponse)
async def get_my_profile(
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> StudentDetailResponse:
    student = auth.student
    assert student is not None

    face_count_res = await db.execute(
        select(func.count(FaceBiometricProfile.id)).where(
            FaceBiometricProfile.student_id == student.id,
            FaceBiometricProfile.revoked_at.is_(None),
        )
    )
    face_profile_count = face_count_res.scalar_one()

    return StudentDetailResponse(
        id=student.id,
        user_id=student.user_id,
        usn=student.usn,
        full_name=student.full_name,
        email=auth.user.email,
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
        is_active=auth.user.is_active,
        face_profile_count=face_profile_count,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


@router.get("/me/attendance", response_model=AttendanceHistoryResponse)
async def get_my_attendance(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> AttendanceHistoryResponse:
    student = auth.student
    assert student is not None

    filters = [AttendanceRecord.student_id == student.id]
    if date_from:
        filters.append(AttendanceRecord.attendance_date >= date_from)
    if date_to:
        filters.append(AttendanceRecord.attendance_date <= date_to)

    total_res = await db.execute(select(func.count(AttendanceRecord.id)).where(*filters))
    total = total_res.scalar_one()

    res = await db.execute(
        select(AttendanceRecord)
        .where(*filters)
        .options(
            selectinload(AttendanceRecord.attendance_session),
            selectinload(AttendanceRecord.student).selectinload(Student.department),
        )
        .order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    records = res.scalars().all()
    return AttendanceHistoryResponse(
        items=[to_attendance_record_response(r) for r in records],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/me/attendance/summary", response_model=StudentAttendanceSummaryResponse)
async def get_my_attendance_summary(
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> StudentAttendanceSummaryResponse:
    student = auth.student
    assert student is not None
    return await get_student_attendance_summary(db, student=student)
