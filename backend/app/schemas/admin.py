from datetime import date, datetime, time
from typing import Any, Literal
import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.attendance import AttendanceRecordResponse
from app.schemas.student import StudentDetailResponse
from app.utils.usn import is_valid_usn, normalize_usn


class DepartmentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=20)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        return v.strip().upper()


class DepartmentUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    code: str | None = Field(default=None, min_length=2, max_length=20)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str | None) -> str | None:
        return v.strip().upper() if v is not None else None


class DepartmentResponse(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    description: str | None
    is_active: bool
    student_count: int = 0
    created_at: datetime


class StudentCreateRequest(BaseModel):
    usn: str = Field(min_length=5, max_length=32)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=24)
    department_id: uuid.UUID
    semester: int = Field(ge=1, le=12)
    section: str = Field(min_length=1, max_length=16)
    academic_year: str = Field(min_length=4, max_length=16)

    @field_validator("usn")
    @classmethod
    def check_usn(cls, v: str) -> str:
        norm = normalize_usn(v)
        if not is_valid_usn(norm):
            raise ValueError("USN must contain 5-24 alphanumeric characters")
        return norm

    @field_validator("section")
    @classmethod
    def normalize_section(cls, v: str) -> str:
        return v.strip().upper()


class StudentUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=24)
    department_id: uuid.UUID | None = None
    semester: int | None = Field(default=None, ge=1, le=12)
    section: str | None = Field(default=None, min_length=1, max_length=16)
    academic_year: str | None = Field(default=None, min_length=4, max_length=16)
    is_active: bool | None = None
    enrollment_status: Literal["PENDING", "ENROLLED", "SUSPENDED"] | None = None

    @field_validator("section")
    @classmethod
    def normalize_section(cls, v: str | None) -> str | None:
        return v.strip().upper() if v is not None else None


class StudentCreateResponse(BaseModel):
    student: StudentDetailResponse
    enrollment_code: str
    enrollment_code_expires_at: datetime


class StudentListResponse(BaseModel):
    items: list[StudentDetailResponse]
    total: int
    page: int
    page_size: int


class ImportRowError(BaseModel):
    row_number: int
    usn: str | None
    reason: str


class StudentImportResponse(BaseModel):
    total_rows: int
    imported_count: int
    failed_count: int
    duplicate_usns: list[str]
    errors: list[ImportRowError]
    generated_invites: list[dict[str, str]]


class AttendanceSessionCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    department_id: uuid.UUID | None = None
    semester: int | None = Field(default=None, ge=1, le=12)
    section: str | None = Field(default=None, max_length=16)
    session_date: date | None = None
    start_time: time
    end_time: time
    check_in_open_time: time
    late_threshold: time
    check_in_close_time: time
    check_out_time: time
    min_duration_minutes: int = Field(default=30, ge=0, le=720)
    is_active: bool = True

    @field_validator("section")
    @classmethod
    def norm_sec(cls, v: str | None) -> str | None:
        return v.strip().upper() if v and v.strip() else None


class AttendanceSessionUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    department_id: uuid.UUID | None = None
    semester: int | None = Field(default=None, ge=1, le=12)
    section: str | None = Field(default=None, max_length=16)
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    check_in_open_time: time | None = None
    late_threshold: time | None = None
    check_in_close_time: time | None = None
    check_out_time: time | None = None
    min_duration_minutes: int | None = Field(default=None, ge=0, le=720)
    is_active: bool | None = None


class AttendanceSessionResponse(BaseModel):
    id: uuid.UUID
    name: str
    department_id: uuid.UUID | None
    department_code: str | None = None
    semester: int | None
    section: str | None
    session_date: date | None
    start_time: time
    end_time: time
    check_in_open_time: time
    late_threshold: time
    check_in_close_time: time
    check_out_time: time
    min_duration_minutes: int
    is_active: bool
    created_at: datetime


class CampusSettingsResponse(BaseModel):
    id: uuid.UUID
    campus_name: str
    latitude: float
    longitude: float
    permitted_radius: float
    max_gps_accuracy: float
    max_location_age_seconds: int
    require_biometric_on_attendance: bool
    require_gps_on_attendance: bool = True
    allow_check_out_outside_geofence: bool
    timezone: str
    updated_at: datetime


class CampusSettingsUpdateRequest(BaseModel):
    campus_name: str = Field(min_length=2, max_length=150)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    permitted_radius: float = Field(ge=10.0, le=5000.0)
    max_gps_accuracy: float = Field(ge=5.0, le=1000.0)
    max_location_age_seconds: int = Field(default=120, ge=15, le=600)
    require_biometric_on_attendance: bool = True
    require_gps_on_attendance: bool = True
    allow_check_out_outside_geofence: bool = False
    timezone: str = Field(default="Asia/Kolkata", min_length=2, max_length=64)


class AttendanceCorrectionRequest(BaseModel):
    attendance_status: Literal["PRESENT", "LATE", "ABSENT", "EXCUSED"]
    check_in_at: datetime | None = None
    check_out_at: datetime | None = None
    correction_reason: str = Field(min_length=5, max_length=500)


class AdminAttendanceListResponse(BaseModel):
    items: list[AttendanceRecordResponse]
    total: int
    page: int
    page_size: int


class AdminFaceProfileItemResponse(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    usn: str
    student_name: str
    department_code: str
    device_label: str | None
    model_version: str
    quality_score: float
    facial_features: dict[str, Any]
    is_primary: bool
    image_url: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    revoked_reason: str | None


class AuditLogResponse(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_email: str | None = None
    action: str
    entity_type: str
    entity_id: str | None
    ip_address: str | None
    details: dict[str, Any] | None
    created_at: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogResponse]
    total: int
    page: int
    page_size: int


class DashboardOverviewResponse(BaseModel):
    today_date: date
    timezone: str
    total_students: int
    enrolled_students: int
    present_today: int
    late_today: int
    absent_today: int
    attendance_percentage: float
    active_departments: int
    active_sessions: int
    daily_trend: list[dict[str, Any]]
    weekly_trend: list[dict[str, Any]]
    monthly_trend: list[dict[str, Any]]
    department_breakdown: list[dict[str, Any]]
    semester_breakdown: list[dict[str, Any]]
    status_distribution: list[dict[str, Any]]
