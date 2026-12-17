import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthContext, get_current_auth, get_enrollment_student, require_student
from app.core.config import get_settings
from app.core.cookies import ACCESS_COOKIE_NAME, ENROLLMENT_COOKIE_NAME, set_auth_cookies
from app.core.exceptions import AppError
from app.core.security import create_jwt_token
from app.database.session import get_db
from app.models.face_biometric import FaceBiometricProfile
from app.models.student import Student
from app.schemas.auth import MessageResponse
from app.schemas.face_biometric import (
    FaceAuthVerifyRequest,
    FaceAuthVerifyResponse,
    FaceEnrollRequest,
    FaceProfileResponse,
)
from app.services.audit_service import log_audit
from app.services.face_biometric_service import (
    decode_base64_image,
    enroll_student_face,
    load_biometric_image_bytes,
    verify_student_face,
)
from app.services.user_service import build_user_profile

router = APIRouter(prefix="/face-biometrics", tags=["Face Biometrics"])
settings = get_settings()


def to_face_profile_response(profile: FaceBiometricProfile) -> FaceProfileResponse:
    return FaceProfileResponse(
        id=profile.id,
        student_id=profile.student_id,
        device_label=profile.device_label,
        model_version=profile.model_version,
        quality_score=profile.quality_score,
        facial_features=profile.facial_features,
        is_primary=profile.is_primary,
        image_url=f"{settings.API_V1_PREFIX}/face-biometrics/profiles/{profile.id}/image",
        created_at=profile.created_at,
        last_used_at=profile.last_used_at,
        revoked_at=profile.revoked_at,
        revoked_reason=profile.revoked_reason,
    )


async def _resolve_face_enrollment_student(
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Student:
    if request.cookies.get(ENROLLMENT_COOKIE_NAME) or (
        authorization and "enrollment" in request.headers.get("x-auth-mode", "")
    ):
        return await get_enrollment_student(request=request, authorization=authorization, db=db)

    if request.cookies.get(ACCESS_COOKIE_NAME) or authorization:
        try:
            auth = await get_current_auth(request=request, authorization=authorization, db=db)
            if auth.user.role == "STUDENT" and auth.student and auth.student.enrollment_status == "ENROLLED":
                return auth.student
        except AppError:
            pass

    return await get_enrollment_student(request=request, authorization=authorization, db=db)


@router.post("/enroll", response_model=FaceProfileResponse, status_code=status.HTTP_201_CREATED)
async def enroll_face_biometric(
    payload: FaceEnrollRequest,
    request: Request,
    student: Student = Depends(_resolve_face_enrollment_student),
    db: AsyncSession = Depends(get_db),
) -> FaceProfileResponse:
    image_bytes = decode_base64_image(payload.image)
    profile = await enroll_student_face(
        db,
        student=student,
        image_bytes=image_bytes,
        device_label=payload.device_label,
        replace_existing=payload.replace_existing,
    )
    await log_audit(
        db,
        actor_user_id=student.user_id,
        action="FACE_BIOMETRIC_REGISTERED",
        entity_type="face_biometric_profile",
        entity_id=str(profile.id),
        details={
            "usn": student.usn,
            "quality_score": profile.quality_score,
            "model_version": profile.model_version,
        },
        request=request,
    )
    await db.commit()
    return to_face_profile_response(profile)


@router.post("/auth/verify", response_model=FaceAuthVerifyResponse)
async def verify_face_biometric(
    payload: FaceAuthVerifyRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> FaceAuthVerifyResponse:
    res = await db.execute(
        select(Student)
        .where(Student.usn == payload.usn)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    student = res.scalar_one_or_none()
    if not student or not student.user.is_active or student.enrollment_status != "ENROLLED":
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="FACE_AUTH_UNAVAILABLE",
            message="Student account is inactive or enrollment is incomplete.",
        )

    if payload.purpose == "step_up" and (
        request.cookies.get(ACCESS_COOKIE_NAME) or request.headers.get("authorization")
    ):
        auth = await get_current_auth(
            request=request,
            authorization=request.headers.get("authorization"),
            db=db,
        )
        if auth.student is None or auth.student.id != student.id:
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="STUDENT_MISMATCH",
                message="Step-up verification USN does not match the signed-in student.",
            )

    raw_frames = [decode_base64_image(payload.image)]
    for extra in payload.frames[:2]:
        raw_frames.append(decode_base64_image(extra))

    match = await verify_student_face(db, student=student, frame_bytes_list=raw_frames)

    if not match.matched:
        await log_audit(
            db,
            actor_user_id=student.user_id,
            action="FACE_AUTH_FAILED",
            entity_type="student",
            entity_id=str(student.id),
            details={
                "usn": student.usn,
                "purpose": payload.purpose,
                "similarity_score": match.similarity_score,
                "threshold": match.threshold,
            },
            request=request,
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="FACE_VERIFICATION_FAILED",
            message=(
                f"Face not recognised — captured facial features do not match the enrolled student profile "
                f"(match {match.similarity_score * 100:.0f}%, required {match.threshold * 100:.0f}%). "
                "Ensure clear lighting and look directly at the camera."
            ),
            details={
                "similarity_score": match.similarity_score,
                "threshold": match.threshold,
                "quality_score": match.live_analysis.quality_score,
                "facial_features": match.live_analysis.facial_features,
            },
        )

    if payload.purpose == "step_up":
        step_up_token = create_jwt_token(
            subject=str(student.user_id),
            purpose="step_up",
            extra_claims={
                "student_id": str(student.id),
                "face_profile_id": str(match.matched_profile_id),
                "method": "face_biometric",
            },
        )
        await log_audit(
            db,
            actor_user_id=student.user_id,
            action="FACE_STEP_UP_VERIFIED",
            entity_type="face_biometric_profile",
            entity_id=str(match.matched_profile_id),
            details={
                "usn": student.usn,
                "similarity_score": match.similarity_score,
                "liveness_score": match.liveness_score,
            },
            request=request,
        )
        await db.commit()
        return FaceAuthVerifyResponse(
            verified=True,
            purpose="step_up",
            similarity_score=match.similarity_score,
            threshold=match.threshold,
            liveness_passed=match.liveness_passed,
            quality_score=match.live_analysis.quality_score,
            facial_features=match.live_analysis.facial_features,
            step_up_token=step_up_token,
            message="Facial biometric verified for attendance action.",
        )

    access_token = create_jwt_token(
        subject=str(student.user_id),
        purpose="access",
        extra_claims={"role": "STUDENT", "usn": student.usn},
    )
    csrf_token = set_auth_cookies(response, request, access_token)

    await log_audit(
        db,
        actor_user_id=student.user_id,
        action="STUDENT_FACE_LOGIN_SUCCESS",
        entity_type="user",
        entity_id=str(student.user_id),
        details={
            "usn": student.usn,
            "face_profile_id": str(match.matched_profile_id),
            "similarity_score": match.similarity_score,
            "liveness_score": match.liveness_score,
        },
        request=request,
    )
    await db.commit()

    return FaceAuthVerifyResponse(
        verified=True,
        purpose="authentication",
        similarity_score=match.similarity_score,
        threshold=match.threshold,
        liveness_passed=match.liveness_passed,
        quality_score=match.live_analysis.quality_score,
        facial_features=match.live_analysis.facial_features,
        user=build_user_profile(student.user, student),
        csrf_token=csrf_token,
        message=f"Signed in via facial feature analysis (match {match.similarity_score * 100:.0f}%).",
    )


@router.get("/profiles", response_model=list[FaceProfileResponse])
async def list_my_face_profiles(
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> list[FaceProfileResponse]:
    assert auth.student is not None
    res = await db.execute(
        select(FaceBiometricProfile)
        .where(FaceBiometricProfile.student_id == auth.student.id)
        .order_by(FaceBiometricProfile.created_at.desc())
    )
    return [to_face_profile_response(p) for p in res.scalars().all()]


@router.get("/profiles/{profile_id}/image")
async def get_face_profile_image(
    profile_id: uuid.UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> Response:
    res = await db.execute(
        select(FaceBiometricProfile).where(FaceBiometricProfile.id == profile_id)
    )
    profile = res.scalar_one_or_none()
    if profile is None:
        raise AppError(status_code=404, code="FACE_PROFILE_NOT_FOUND", message="Face biometric profile not found.")

    if auth.user.role != "ADMIN":
        if auth.student is None or auth.student.id != profile.student_id:
            raise AppError(status_code=403, code="FORBIDDEN", message="Not authorized to view this biometric image.")

    img_bytes = await load_biometric_image_bytes(profile.image_path)
    return Response(
        content=img_bytes,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.delete("/profiles/{profile_id}", response_model=MessageResponse)
async def revoke_my_face_profile(
    profile_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    student = auth.student
    assert student is not None

    active_faces = (
        await db.execute(
            select(FaceBiometricProfile).where(
                FaceBiometricProfile.student_id == student.id,
                FaceBiometricProfile.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    target = next((p for p in active_faces if p.id == profile_id), None)
    if target is None:
        raise AppError(status_code=404, code="FACE_PROFILE_NOT_FOUND", message="Active face biometric not found.")

    if len(active_faces) <= 1:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="LAST_BIOMETRIC_PROTECTED",
            message="Cannot revoke your only active facial biometric profile. Register another face photo first.",
        )

    target.revoked_at = datetime.now(timezone.utc)
    target.revoked_reason = "Revoked by student"
    target.is_primary = False
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="STUDENT_REVOKED_FACE_BIOMETRIC",
        entity_type="face_biometric_profile",
        entity_id=str(target.id),
        details={"usn": student.usn},
        request=request,
    )
    await db.commit()
    return MessageResponse(message="Face biometric profile revoked.")
