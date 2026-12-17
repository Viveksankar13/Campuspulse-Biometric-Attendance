import hmac
import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.cookies import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, ENROLLMENT_COOKIE_NAME
from app.core.exceptions import AppError
from app.core.security import decode_jwt_token
from app.database.session import get_db
from app.models.student import Student
from app.models.user import User


@dataclass
class AuthContext:
    user: User
    student: Student | None = None


def _verify_csrf_if_cookie_auth(request: Request) -> None:
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
        header_csrf = request.headers.get("x-csrf-token")
        if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="CSRF_VALIDATION_FAILED",
                message="Invalid or missing CSRF token.",
            )


async def get_current_auth(
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    token: str | None = None
    using_cookie = False

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    else:
        token = request.cookies.get(ACCESS_COOKIE_NAME)
        using_cookie = token is not None

    if not token:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="NOT_AUTHENTICATED",
            message="Authentication required.",
        )

    if using_cookie:
        _verify_csrf_if_cookie_auth(request)

    try:
        payload = decode_jwt_token(token, expected_purpose="access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_SESSION",
            message="Your session is invalid or has expired. Please sign in again.",
        )

    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.student).selectinload(Student.department))
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="ACCOUNT_INACTIVE",
            message="User account is not active.",
        )

    return AuthContext(user=user, student=user.student)


async def require_admin(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
    if auth.user.role != "ADMIN":
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ADMIN_REQUIRED",
            message="Administrator privileges are required.",
        )
    return auth


async def require_student(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
    if auth.user.role != "STUDENT" or auth.student is None:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="STUDENT_REQUIRED",
            message="Student account required.",
        )
    if auth.student.enrollment_status != "ENROLLED":
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ENROLLMENT_NOT_COMPLETE",
            message="Student enrollment is not active.",
        )
    return auth


async def get_enrollment_student(
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Student:
    token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    else:
        token = request.cookies.get(ENROLLMENT_COOKIE_NAME)

    if not token:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="ENROLLMENT_SESSION_REQUIRED",
            message="Enrollment verification is required before registering facial biometrics.",
        )

    try:
        payload = decode_jwt_token(token, expected_purpose="enrollment")
        student_id = uuid.UUID(payload["student_id"])
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_ENROLLMENT_SESSION",
            message="Enrollment session expired. Please verify your USN and enrollment code again.",
        )

    result = await db.execute(
        select(Student)
        .where(Student.id == student_id)
        .options(selectinload(Student.user), selectinload(Student.department))
    )
    student = result.scalar_one_or_none()
    if not student or not student.user.is_active or student.enrollment_status != "PENDING":
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ENROLLMENT_NOT_ELIGIBLE",
            message="Student is not eligible for enrollment.",
        )
    return student
