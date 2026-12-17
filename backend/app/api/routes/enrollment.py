from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_enrollment_student
from app.core.cookies import ENROLLMENT_COOKIE_NAME, is_https_request, set_auth_cookies, set_enrollment_cookie
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import create_jwt_token, verify_enrollment_code
from app.database.session import get_db
from app.models.face_biometric import FaceBiometricProfile
from app.models.student import Student
from app.schemas.enrollment import CompleteEnrollmentResponse, VerifyUsnRequest, VerifyUsnResponse
from app.services.audit_service import log_audit
from app.services.user_service import build_user_profile

router = APIRouter(prefix="/enrollment", tags=["Enrollment"])
settings = get_settings()


@router.post("/verify-usn", response_model=VerifyUsnResponse)
async def verify_usn_for_enrollment(
    payload: VerifyUsnRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> VerifyUsnResponse:
    result = await db.execute(
        select(Student)
        .where(Student.usn == payload.usn)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    student = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)

    # Anti-USN-enumeration: return identical generic failure for non-existent, inactive, already-enrolled, or wrong-code students.
    invalid = (
        student is None
        or not student.user.is_active
        or student.enrollment_status != "PENDING"
        or student.enrollment_code_expires_at is None
        or student.enrollment_code_expires_at <= now
        or not verify_enrollment_code(payload.enrollment_code, student.enrollment_code_hash)
    )
    if invalid:
        await log_audit(
            db,
            actor_user_id=student.user_id if student else None,
            action="ENROLLMENT_VERIFY_FAILED",
            entity_type="student",
            entity_id=payload.usn,
            details={"reason": "invalid_usn_or_code_or_ineligible"},
            request=request,
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="ENROLLMENT_VERIFICATION_FAILED",
            message="Invalid USN or enrollment code, or this account is not eligible for enrollment.",
        )

    enrollment_token = create_jwt_token(
        subject=str(student.user_id),
        purpose="enrollment",
        extra_claims={"student_id": str(student.id), "usn": student.usn},
    )
    set_enrollment_cookie(response, request, enrollment_token)

    await log_audit(
        db,
        actor_user_id=student.user_id,
        action="ENROLLMENT_VERIFIED",
        entity_type="student",
        entity_id=str(student.id),
        details={"usn": student.usn},
        request=request,
    )
    await db.commit()

    first_name = student.full_name.split()[0]
    return VerifyUsnResponse(
        eligible=True,
        usn=student.usn,
        student_first_name=first_name,
        department_name=student.department.name,
        semester=student.semester,
        section=student.section,
        enrollment_token=enrollment_token,
        message="Enrollment verified. Register your facial biometric photo to complete setup.",
    )


@router.post("/complete", response_model=CompleteEnrollmentResponse)
async def complete_enrollment(
    request: Request,
    response: Response,
    student: Student = Depends(get_enrollment_student),
    db: AsyncSession = Depends(get_db),
) -> CompleteEnrollmentResponse:
    face_res = await db.execute(
        select(FaceBiometricProfile).where(
            FaceBiometricProfile.student_id == student.id,
            FaceBiometricProfile.revoked_at.is_(None),
        )
    )
    faces = face_res.scalars().all()
    if not faces:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="BIOMETRIC_REQUIRED",
            message="Please register your facial biometric image before completing enrollment.",
        )

    student.enrollment_status = "ENROLLED"
    student.enrollment_code_hash = None
    student.enrollment_code_expires_at = None

    access_token = create_jwt_token(
        subject=str(student.user_id),
        purpose="access",
        extra_claims={"role": "STUDENT", "usn": student.usn},
    )
    csrf_token = set_auth_cookies(response, request, access_token)
    response.delete_cookie(
        key=ENROLLMENT_COOKIE_NAME,
        path="/",
        secure=is_https_request(request),
        samesite=settings.COOKIE_SAMESITE,
    )

    await log_audit(
        db,
        actor_user_id=student.user_id,
        action="ENROLLMENT_COMPLETED",
        entity_type="student",
        entity_id=str(student.id),
        details={
            "usn": student.usn,
            "face_profile_count": len(faces),
        },
        request=request,
    )
    await db.commit()
    refreshed = await db.execute(
        select(Student)
        .where(Student.id == student.id)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    saved_student = refreshed.scalar_one()

    return CompleteEnrollmentResponse(
        enrolled=True,
        user=build_user_profile(saved_student.user, saved_student),
        csrf_token=csrf_token,
        message="Enrollment completed! You can now sign in with your biometric.",
    )
