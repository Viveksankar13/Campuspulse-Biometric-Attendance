from datetime import datetime
import uuid

from pydantic import BaseModel, EmailStr


class DepartmentSummary(BaseModel):
    id: uuid.UUID
    name: str
    code: str


class StudentDetailResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    usn: str
    full_name: str
    email: EmailStr
    phone: str
    department: DepartmentSummary
    semester: int
    section: str
    academic_year: str
    enrollment_status: str
    is_active: bool
    face_profile_count: int = 0
    created_at: datetime
    updated_at: datetime


class StudentAttendanceSummaryResponse(BaseModel):
    total_sessions: int
    present_days: int
    late_days: int
    absent_days: int
    excused_days: int
    attendance_percentage: float
    total_hours: float
    monthly_breakdown: list[dict]
