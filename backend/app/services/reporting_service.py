import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models.attendance import AttendanceRecord
from app.models.department import Department
from app.models.student import Student
from app.schemas.reports import ReportResponse, ReportRow, ReportSummary
from app.services.campus_service import get_or_create_campus_settings
from app.utils.usn import normalize_usn

settings = get_settings()


async def generate_report_data(
    db: AsyncSession,
    *,
    report_type: str,
    date_from: date | None = None,
    date_to: date | None = None,
    department_id: uuid.UUID | None = None,
    semester: int | None = None,
    usn: str | None = None,
) -> ReportResponse:
    campus = await get_or_create_campus_settings(db)
    tz = ZoneInfo(campus.timezone)
    today = datetime.now(timezone.utc).astimezone(tz).date()

    if date_to is None:
        date_to = today
    if date_from is None:
        if report_type == "daily":
            date_from = date_to
        elif report_type == "weekly":
            date_from = date_to - timedelta(days=6)
        elif report_type == "monthly":
            date_from = date_to.replace(day=1)
        else:
            date_from = date_to - timedelta(days=29)

    student_filters = []
    if department_id is not None:
        student_filters.append(Student.department_id == department_id)
    if semester is not None:
        student_filters.append(Student.semester == semester)
    if usn:
        student_filters.append(Student.usn == normalize_usn(usn))

    stu_res = await db.execute(
        select(Student)
        .where(*student_filters)
        .options(selectinload(Student.department), selectinload(Student.user))
        .order_by(Student.usn.asc())
    )
    students = stu_res.scalars().all()
    student_ids = [s.id for s in students]

    rec_filters = [
        AttendanceRecord.attendance_date >= date_from,
        AttendanceRecord.attendance_date <= date_to,
    ]
    if student_ids:
        rec_filters.append(AttendanceRecord.student_id.in_(student_ids))
    else:
        rec_filters.append(AttendanceRecord.student_id == uuid.UUID(int=0))

    if report_type == "late":
        rec_filters.append(AttendanceRecord.attendance_status == "LATE")
    elif report_type == "absent":
        rec_filters.append(AttendanceRecord.attendance_status == "ABSENT")

    rec_res = await db.execute(
        select(AttendanceRecord)
        .where(*rec_filters)
        .options(
            selectinload(AttendanceRecord.attendance_session),
            selectinload(AttendanceRecord.student).selectinload(Student.department),
        )
        .order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.created_at.desc())
    )
    records = rec_res.scalars().all()

    rows: list[ReportRow] = []

    if report_type == "absent":
        # Include both explicit ABSENT records and active enrolled students with no record on date_to (if daily/absent)
        present_or_late_ids = {
            r.student_id
            for r in records
            if r.attendance_date == date_to and r.attendance_status in ("PRESENT", "LATE", "EXCUSED")
        }
        # Fetch all records on date_to for matched students to know who checked in
        if student_ids:
            day_res = await db.execute(
                select(AttendanceRecord.student_id).where(
                    AttendanceRecord.student_id.in_(student_ids),
                    AttendanceRecord.attendance_date == date_to,
                    AttendanceRecord.attendance_status.in_(["PRESENT", "LATE", "EXCUSED"]),
                )
            )
            present_or_late_ids = {row[0] for row in day_res.all()}

        for r in records:
            rows.append(
                ReportRow(
                    usn=r.student.usn,
                    student_name=r.student.full_name,
                    department_code=r.student.department.code,
                    semester=r.student.semester,
                    section=r.student.section,
                    attendance_date=r.attendance_date,
                    session_name=r.attendance_session.name if r.attendance_session else "-",
                    status="ABSENT",
                )
            )
        recorded_absent_ids = {(r.student_id, r.attendance_date) for r in records}
        for s in students:
            if s.user.is_active and s.id not in present_or_late_ids and (s.id, date_to) not in recorded_absent_ids:
                rows.append(
                    ReportRow(
                        usn=s.usn,
                        student_name=s.full_name,
                        department_code=s.department.code,
                        semester=s.semester,
                        section=s.section,
                        attendance_date=date_to,
                        session_name="Daily Schedule",
                        status="ABSENT",
                    )
                )
        present_c = 0
        late_c = 0
        absent_c = len(rows)
        excused_c = 0
        total_for_pct = max(len(students), len(rows))
        pct = 0.0 if total_for_pct == 0 else round(((total_for_pct - absent_c) / total_for_pct) * 100.0, 2)

    elif report_type in ("percentage", "department", "semester"):
        by_student: dict[uuid.UUID, list[AttendanceRecord]] = {s.id: [] for s in students}
        for r in records:
            by_student.setdefault(r.student_id, []).append(r)

        present_c = 0
        late_c = 0
        absent_c = 0
        excused_c = 0

        for s in students:
            s_recs = by_student.get(s.id, [])
            p = sum(1 for r in s_recs if r.attendance_status == "PRESENT")
            l = sum(1 for r in s_recs if r.attendance_status == "LATE")
            a = sum(1 for r in s_recs if r.attendance_status == "ABSENT")
            e = sum(1 for r in s_recs if r.attendance_status == "EXCUSED")
            tot = len(s_recs)
            pct_s = round(((p + l + e) / tot) * 100.0, 2) if tot > 0 else 0.0
            present_c += p
            late_c += l
            absent_c += a
            excused_c += e
            rows.append(
                ReportRow(
                    usn=s.usn,
                    student_name=s.full_name,
                    department_code=s.department.code,
                    semester=s.semester,
                    section=s.section,
                    present_count=p,
                    late_count=l,
                    absent_count=a,
                    total_sessions=tot,
                    attendance_percentage=pct_s,
                )
            )
        total_all = present_c + late_c + absent_c + excused_c
        pct = round(((present_c + late_c + excused_c) / total_all) * 100.0, 2) if total_all > 0 else 0.0

    else:
        present_c = sum(1 for r in records if r.attendance_status == "PRESENT")
        late_c = sum(1 for r in records if r.attendance_status == "LATE")
        absent_c = sum(1 for r in records if r.attendance_status == "ABSENT")
        excused_c = sum(1 for r in records if r.attendance_status == "EXCUSED")
        total_all = len(records)
        pct = round(((present_c + late_c + excused_c) / total_all) * 100.0, 2) if total_all > 0 else 0.0

        for r in records:
            rows.append(
                ReportRow(
                    usn=r.student.usn,
                    student_name=r.student.full_name,
                    department_code=r.student.department.code,
                    semester=r.student.semester,
                    section=r.student.section,
                    attendance_date=r.attendance_date,
                    session_name=r.attendance_session.name if r.attendance_session else "-",
                    status=r.attendance_status,
                    check_in_at=r.check_in_at,
                    check_out_at=r.check_out_at,
                    duration_minutes=r.duration_minutes,
                )
            )

    summary = ReportSummary(
        report_type=report_type,
        college_name=settings.COLLEGE_NAME,
        generated_at=datetime.now(timezone.utc),
        date_from=date_from,
        date_to=date_to,
        total_rows=len(rows),
        present_count=present_c,
        late_count=late_c,
        absent_count=absent_c,
        excused_count=excused_c,
        overall_attendance_percentage=pct,
    )
    return ReportResponse(summary=summary, rows=rows)


def _format_dt(dt: datetime | None, tz: ZoneInfo) -> str:
    if dt is None:
        return "-"
    return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M")


def export_report_csv(report: ReportResponse, tz_name: str) -> bytes:
    tz = ZoneInfo(tz_name)
    buf = io.StringIO()
    writer = csv.writer(buf)
    s = report.summary
    writer.writerow([s.college_name])
    writer.writerow([f"Attendance Report ({s.report_type.upper()})"])
    writer.writerow(["Period", f"{s.date_from} to {s.date_to}", "Generated At", s.generated_at.astimezone(tz).strftime("%Y-%m-%d %H:%M %Z")])
    writer.writerow(["Total Rows", s.total_rows, "Present", s.present_count, "Late", s.late_count, "Absent", s.absent_count, "Overall %", f"{s.overall_attendance_percentage}%"])
    writer.writerow([])

    is_summary_mode = s.report_type in ("percentage", "department", "semester")
    if is_summary_mode:
        writer.writerow(["USN", "Student Name", "Dept", "Sem", "Section", "Present", "Late", "Absent", "Total Sessions", "Attendance %"])
        for r in report.rows:
            writer.writerow([r.usn, r.student_name, r.department_code, r.semester, r.section, r.present_count, r.late_count, r.absent_count, r.total_sessions, f"{r.attendance_percentage}%"])
    else:
        writer.writerow(["USN", "Student Name", "Dept", "Sem", "Section", "Date", "Session", "Status", "Check-In", "Check-Out", "Duration (min)"])
        for r in report.rows:
            writer.writerow([
                r.usn,
                r.student_name,
                r.department_code,
                r.semester,
                r.section,
                str(r.attendance_date or "-"),
                r.session_name or "-",
                r.status or "-",
                _format_dt(r.check_in_at, tz),
                _format_dt(r.check_out_at, tz),
                r.duration_minutes if r.duration_minutes is not None else "-",
            ])
    return buf.getvalue().encode("utf-8-sig")


def export_report_xlsx(report: ReportResponse, tz_name: str) -> bytes:
    tz = ZoneInfo(tz_name)
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance Report"
    s = report.summary

    ws["A1"] = s.college_name
    ws["A1"].font = Font(size=14, bold=True, color="0F172A")
    ws["A2"] = f"{s.report_type.title()} Attendance Report ({s.date_from} to {s.date_to})"
    ws["A2"].font = Font(size=11, bold=True, color="4F46E5")
    ws["A3"] = f"Generated: {s.generated_at.astimezone(tz).strftime('%Y-%m-%d %H:%M %Z')}"
    ws["A4"] = f"Summary — Rows: {s.total_rows} | Present: {s.present_count} | Late: {s.late_count} | Absent: {s.absent_count} | Overall: {s.overall_attendance_percentage}%"

    is_summary_mode = s.report_type in ("percentage", "department", "semester")
    headers = (
        ["USN", "Student Name", "Department", "Semester", "Section", "Present", "Late", "Absent", "Total", "Attendance %"]
        if is_summary_mode
        else ["USN", "Student Name", "Department", "Semester", "Section", "Date", "Session", "Status", "Check-In", "Check-Out", "Duration (min)"]
    )
    header_row = 6
    fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=h)
        cell.fill = fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for idx, r in enumerate(report.rows, start=header_row + 1):
        if is_summary_mode:
            vals = [r.usn, r.student_name, r.department_code, r.semester, r.section, r.present_count, r.late_count, r.absent_count, r.total_sessions, r.attendance_percentage]
        else:
            vals = [
                r.usn,
                r.student_name,
                r.department_code,
                r.semester,
                r.section,
                str(r.attendance_date or "-"),
                r.session_name or "-",
                r.status or "-",
                _format_dt(r.check_in_at, tz),
                _format_dt(r.check_out_at, tz),
                r.duration_minutes if r.duration_minutes is not None else "-",
            ]
        for col_idx, val in enumerate(vals, start=1):
            ws.cell(row=idx, column=col_idx, value=val)

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 34)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_report_pdf(report: ReportResponse, tz_name: str) -> bytes:
    tz = ZoneInfo(tz_name)
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(letter), leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    s = report.summary

    elements = [
        Paragraph(f"<b>{s.college_name}</b>", styles["Title"]),
        Paragraph(f"{s.report_type.title()} Attendance Report | {s.date_from} to {s.date_to}", styles["Heading3"]),
        Paragraph(
            f"Generated: {s.generated_at.astimezone(tz).strftime('%Y-%m-%d %H:%M %Z')} | "
            f"Records: {s.total_rows} | Present: {s.present_count} | Late: {s.late_count} | "
            f"Absent: {s.absent_count} | Attendance: {s.overall_attendance_percentage}%",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    is_summary_mode = s.report_type in ("percentage", "department", "semester")
    if is_summary_mode:
        table_data = [["USN", "Student Name", "Dept", "Sem", "Sec", "Present", "Late", "Absent", "Total", "%"]]
        for r in report.rows:
            table_data.append([
                r.usn,
                r.student_name[:28],
                r.department_code,
                str(r.semester),
                r.section,
                str(r.present_count or 0),
                str(r.late_count or 0),
                str(r.absent_count or 0),
                str(r.total_sessions or 0),
                f"{r.attendance_percentage or 0}%",
            ])
    else:
        table_data = [["USN", "Student Name", "Dept", "Sem", "Date", "Session", "Status", "Check-In", "Check-Out", "Dur"]]
        for r in report.rows:
            table_data.append([
                r.usn,
                r.student_name[:24],
                r.department_code,
                str(r.semester),
                str(r.attendance_date or "-"),
                (r.session_name or "-")[:18],
                r.status or "-",
                _format_dt(r.check_in_at, tz),
                _format_dt(r.check_out_at, tz),
                f"{r.duration_minutes}m" if r.duration_minutes is not None else "-",
            ])

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ALIGN", (3, 1), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return out.getvalue()
