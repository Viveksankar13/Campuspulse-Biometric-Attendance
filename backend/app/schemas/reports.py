from datetime import date, datetime
from typing import Literal
import uuid

from pydantic import BaseModel, Field


ReportType = Literal[
    "daily",
    "weekly",
    "monthly",
    "student",
    "department",
    "semester",
    "absent",
    "late",
    "percentage",
]

ExportFormat = Literal["csv", "xlsx", "pdf"]


class ReportRow(BaseModel):
    usn: str
    student_name: str
    department_code: str
    semester: int
    section: str
    attendance_date: date | None = None
    session_name: str | None = None
    status: str | None = None
    check_in_at: datetime | None = None
    check_out_at: datetime | None = None
    duration_minutes: int | None = None
    present_count: int | None = None
    late_count: int | None = None
    absent_count: int | None = None
    total_sessions: int | None = None
    attendance_percentage: float | None = None


class ReportSummary(BaseModel):
    report_type: str
    college_name: str
    generated_at: datetime
    date_from: date
    date_to: date
    total_rows: int
    present_count: int
    late_count: int
    absent_count: int
    excused_count: int
    overall_attendance_percentage: float


class ReportResponse(BaseModel):
    summary: ReportSummary
    rows: list[ReportRow]


class ReportExportRequest(BaseModel):
    report_type: ReportType = "daily"
    export_format: ExportFormat = "csv"
    date_from: date | None = None
    date_to: date | None = None
    department_id: uuid.UUID | None = None
    semester: int | None = Field(default=None, ge=1, le=12)
    usn: str | None = None
