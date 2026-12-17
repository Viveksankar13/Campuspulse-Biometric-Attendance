from fastapi import Request, Response

from app.core.config import get_settings
from app.core.security import generate_csrf_token

settings = get_settings()

ACCESS_COOKIE_NAME = "access_token"
CSRF_COOKIE_NAME = "csrf_token"
ENROLLMENT_COOKIE_NAME = "enrollment_token"


def is_https_request(request: Request) -> bool:
    if settings.COOKIE_SECURE:
        return True
    proto = request.headers.get("x-forwarded-proto", "")
    if proto.lower() == "https":
        return True
    return request.url.scheme == "https"


def set_auth_cookies(response: Response, request: Request, access_token: str) -> str:
    secure = is_https_request(request)
    csrf_token = generate_csrf_token()
    max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=secure,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )
    return csrf_token


def set_enrollment_cookie(response: Response, request: Request, enrollment_token: str) -> None:
    secure = is_https_request(request)
    response.set_cookie(
        key=ENROLLMENT_COOKIE_NAME,
        value=enrollment_token,
        max_age=settings.ENROLLMENT_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=secure,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )


def clear_auth_cookies(response: Response, request: Request) -> None:
    secure = is_https_request(request)
    for name in (ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, ENROLLMENT_COOKIE_NAME):
        response.delete_cookie(
            key=name,
            path="/",
            secure=secure,
            samesite=settings.COOKIE_SAMESITE,
        )
