from pydantic import BaseModel, Field, field_validator

from app.schemas.auth import UserProfileResponse
from app.utils.usn import is_valid_usn, normalize_usn


class VerifyUsnRequest(BaseModel):
    usn: str = Field(min_length=5, max_length=32)
    enrollment_code: str = Field(min_length=4, max_length=32)

    @field_validator("usn")
    @classmethod
    def check_usn(cls, v: str) -> str:
        norm = normalize_usn(v)
        if not is_valid_usn(norm):
            raise ValueError("USN must contain 5-24 alphanumeric characters")
        return norm


class VerifyUsnResponse(BaseModel):
    eligible: bool
    usn: str
    student_first_name: str
    department_name: str
    semester: int
    section: str
    enrollment_token: str
    message: str


class CompleteEnrollmentResponse(BaseModel):
    enrolled: bool
    user: UserProfileResponse
    csrf_token: str
    message: str
