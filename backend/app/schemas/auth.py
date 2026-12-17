from datetime import datetime
import uuid

from pydantic import BaseModel, EmailStr, Field


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class UserProfileResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime
    usn: str | None = None
    full_name: str | None = None
    department_name: str | None = None
    department_code: str | None = None
    semester: int | None = None
    section: str | None = None
    enrollment_status: str | None = None


class AuthSessionResponse(BaseModel):
    user: UserProfileResponse
    csrf_token: str
    message: str


class CsrfTokenResponse(BaseModel):
    csrf_token: str


class MessageResponse(BaseModel):
    message: str
