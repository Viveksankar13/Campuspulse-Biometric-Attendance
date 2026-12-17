from datetime import date, datetime, time
import uuid

from pydantic import BaseModel, Field


class GpsLocationInput(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    accuracy: float = Field(gt=0.0)
    captured_at: datetime


class AttendanceCheckInRequest(BaseModel):
    location: GpsLocationInput | None = None
    attendance_session_id: uuid.UUID | None = None
    step_up_token: str | None = None


class AttendanceCheckOutRequest(BaseModel):
    location: GpsLocationInput | None = None
    attendance_session_id: uuid.UUID | None = None
    step_up_token: str | None = None


class AttendanceSessionInfo(BaseModel):
    id: uuid.UUID
    name: str
    start_time: time
    end_time: time
    check_in_open_time: time
    late_threshold: time
    check_in_close_time: time
    check_out_time: time
    min_duration_minutes: int
    is_active: bool


class AttendanceRecordResponse(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    usn: str | None = None
    student_name: str | None = None
    department_code: str | None = None
    attendance_session_id: uuid.UUID
    session_name: str
    attendance_date: date
    check_in_at: datetime | None
    check_out_at: datetime | None
    attendance_status: str
    check_in_latitude: float | None = None
    check_in_longitude: float | None = None
    check_in_accuracy: float | None = None
    check_in_distance_meters: float | None = None
    check_out_latitude: float | None = None
    check_out_longitude: float | None = None
    check_out_accuracy: float | None = None
    check_out_distance_meters: float | None = None
    duration_minutes: int | None
    correction_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class TodayAttendanceStatusResponse(BaseModel):
    today_date: date
    timezone: str
    campus_name: str
    campus_latitude: float
    campus_longitude: float
    permitted_radius_meters: float
    max_gps_accuracy_meters: float
    require_biometric_on_attendance: bool
    require_gps_on_attendance: bool = True
    active_session: AttendanceSessionInfo | None
    available_sessions: list[AttendanceSessionInfo] = Field(default_factory=list)
    record: AttendanceRecordResponse | None
    state: str  # NO_ACTIVE_SESSION | NOT_CHECKED_IN | CHECKED_IN | COMPLETED


class AttendanceActionResponse(BaseModel):
    record: AttendanceRecordResponse
    distance_meters: float | None = None
    message: str


class AttendanceHistoryResponse(BaseModel):
    items: list[AttendanceRecordResponse]
    total: int
    page: int
    page_size: int
