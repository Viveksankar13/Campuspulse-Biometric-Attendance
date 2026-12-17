import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

settings = get_settings()

_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

TokenPurpose = Literal["access", "enrollment", "step_up"]


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def generate_enrollment_code(length: int = 8) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def hash_enrollment_code(code: str) -> str:
    normalized = code.strip().upper()
    return hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_enrollment_code(code: str, expected_hash: str | None) -> bool:
    if not expected_hash or not code:
        return False
    candidate = hash_enrollment_code(code)
    return hmac.compare_digest(candidate, expected_hash)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def create_jwt_token(
    subject: str,
    purpose: TokenPurpose,
    extra_claims: dict[str, Any] | None = None,
    expires_minutes: int | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    if expires_minutes is None:
        if purpose == "access":
            expires_minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES
        elif purpose == "enrollment":
            expires_minutes = settings.ENROLLMENT_TOKEN_EXPIRE_MINUTES
        else:
            expires_minutes = settings.STEP_UP_TOKEN_EXPIRE_MINUTES

    payload: dict[str, Any] = {
        "sub": subject,
        "purpose": purpose,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
        "jti": secrets.token_urlsafe(16),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_jwt_token(token: str, expected_purpose: TokenPurpose) -> dict[str, Any]:
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "exp", "iat", "purpose"]},
    )
    if payload.get("purpose") != expected_purpose:
        raise jwt.InvalidTokenError("Invalid token purpose")
    return payload
