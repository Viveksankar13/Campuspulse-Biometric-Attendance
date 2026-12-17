from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field, field_validator

from app.schemas.auth import UserProfileResponse
from app.utils.usn import is_valid_usn, normalize_usn


class FaceEnrollRequest(BaseModel):
    image: str = Field(min_length=32)
    device_label: str | None = Field(default=None, max_length=120)
    replace_existing: bool = False


class FaceProfileResponse(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    device_label: str | None
    model_version: str
    quality_score: float
    facial_features: dict[str, Any]
    is_primary: bool
    image_url: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None = None
    revoked_reason: str | None = None


class FaceAuthVerifyRequest(BaseModel):
    usn: str = Field(min_length=5, max_length=32)
    image: str = Field(min_length=32)
    frames: list[str] = Field(default_factory=list, max_length=3)
    purpose: Literal["authentication", "step_up"] = "authentication"

    @field_validator("usn")
    @classmethod
    def check_usn(cls, v: str) -> str:
        norm = normalize_usn(v)
        if not is_valid_usn(norm):
            raise ValueError("USN must contain 5-24 alphanumeric characters")
        return norm


class FaceAuthVerifyResponse(BaseModel):
    verified: bool
    purpose: Literal["authentication", "step_up"]
    similarity_score: float
    threshold: float
    liveness_passed: bool
    quality_score: float
    facial_features: dict[str, Any]
    user: UserProfileResponse | None = None
    csrf_token: str | None = None
    step_up_token: str | None = None
    message: str
