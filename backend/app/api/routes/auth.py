from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.cookies import CSRF_COOKIE_NAME, clear_auth_cookies, is_https_request, set_auth_cookies
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import create_jwt_token, generate_csrf_token, verify_password
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AdminLoginRequest,
    AuthSessionResponse,
    CsrfTokenResponse,
    MessageResponse,
    UserProfileResponse,
)
from app.services.audit_service import log_audit
from app.services.user_service import build_user_profile

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


@router.get("/csrf", response_model=CsrfTokenResponse)
async def get_csrf_token(request: Request, response: Response) -> CsrfTokenResponse:
    token = request.cookies.get(CSRF_COOKIE_NAME) or generate_csrf_token()
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=False,
        secure=is_https_request(request),
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )
    return CsrfTokenResponse(csrf_token=token)


@router.post("/admin/login", response_model=AuthSessionResponse)
async def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    email_norm = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == email_norm))
    user = result.scalar_one_or_none()

    if not user or user.role != "ADMIN" or not verify_password(payload.password, user.password_hash):
        await log_audit(
            db,
            actor_user_id=user.id if user else None,
            action="ADMIN_LOGIN_FAILED",
            entity_type="user",
            entity_id=email_norm,
            details={"reason": "invalid_credentials"},
            request=request,
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
        )

    if not user.is_active:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ACCOUNT_DISABLED",
            message="Administrator account is disabled.",
        )

    access_token = create_jwt_token(
        subject=str(user.id),
        purpose="access",
        extra_claims={"role": user.role},
    )
    csrf_token = set_auth_cookies(response, request, access_token)

    await log_audit(
        db,
        actor_user_id=user.id,
        action="ADMIN_LOGIN_SUCCESS",
        entity_type="user",
        entity_id=str(user.id),
        request=request,
    )
    await db.commit()

    return AuthSessionResponse(
        user=build_user_profile(user, student=None),
        csrf_token=csrf_token,
        message="Administrator signed in successfully.",
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await log_audit(
        db,
        actor_user_id=auth.user.id,
        action="USER_LOGOUT",
        entity_type="user",
        entity_id=str(auth.user.id),
        request=request,
    )
    await db.commit()
    clear_auth_cookies(response, request)
    return MessageResponse(message="Signed out successfully.")


@router.get("/me", response_model=UserProfileResponse)
async def get_me(auth: AuthContext = Depends(get_current_auth)) -> UserProfileResponse:
    return build_user_profile(auth.user, auth.student)
