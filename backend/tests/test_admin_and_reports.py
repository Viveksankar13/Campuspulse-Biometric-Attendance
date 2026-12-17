import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import login_as_admin


@pytest.mark.asyncio
async def test_admin_bulk_import_dashboard_reports_and_exports(
    client: AsyncClient, db_session: AsyncSession, admin_user
):
    await login_as_admin(client)

    dept = (
        await client.post(
            "/api/v1/admin/departments",
            json={"name": "Information Science", "code": "ISE"},
        )
    ).json()

    csv_content = (
        "usn,full_name,email,phone,department_code,semester,section,academic_year\n"
        "1MS22IS001,Rohan Verma,rohan@college.edu,9876500001,ISE,5,A,2026-2027\n"
        "1MS22IS002,Sneha Rao,sneha@college.edu,9876500002,ISE,5,A,2026-2027\n"
        "1MS22IS001,Duplicate Rohan,dup@college.edu,9876500003,ISE,5,A,2026-2027\n"
        "BAD,Invalid Student,bad-email,123,UNKNOWN,99,A,2026-2027\n"
    ).encode("utf-8")

    imp = await client.post(
        "/api/v1/admin/students/import",
        files={"file": ("students.csv", csv_content, "text/csv")},
    )
    assert imp.status_code == 200, imp.text
    imp_data = imp.json()
    assert imp_data["total_rows"] == 4
    assert imp_data["imported_count"] == 2
    assert imp_data["failed_count"] == 2
    assert "1MS22IS001" in imp_data["duplicate_usns"]

    # Dashboard reflects exact DB student count
    dash = await client.get("/api/v1/admin/dashboard")
    assert dash.status_code == 200
    assert dash.json()["total_students"] == 2
    assert dash.json()["absent_today"] == 2

    # Reports & Exports (CSV, XLSX, PDF)
    rep = await client.get("/api/v1/admin/reports", params={"report_type": "absent"})
    assert rep.status_code == 200
    assert rep.json()["summary"]["absent_count"] == 2

    for fmt, expected_ct in [
        ("csv", "text/csv"),
        ("xlsx", "spreadsheetml"),
        ("pdf", "application/pdf"),
    ]:
        exp = await client.post(
            "/api/v1/admin/reports/export",
            json={"report_type": "absent", "export_format": fmt},
        )
        assert exp.status_code == 200
        assert expected_ct in exp.headers["content-type"]
        assert len(exp.content) > 50

    # Audit logs recorded
    logs = await client.get("/api/v1/admin/audit-logs")
    assert logs.status_code == 200
    assert logs.json()["total"] >= 3


@pytest.mark.asyncio
async def test_admin_delete_department_and_session(
    client: AsyncClient, db_session: AsyncSession, admin_user
):
    await login_as_admin(client)

    dept = (
        await client.post(
            "/api/v1/admin/departments",
            json={"name": "MCA AI-ML", "code": "MCA-AIML"},
        )
    ).json()

    sess = (
        await client.post(
            "/api/v1/admin/sessions",
            json={
                "name": "Temp Schedule",
                "department_id": dept["id"],
                "start_time": "09:00:00",
                "end_time": "17:00:00",
                "check_in_open_time": "08:30:00",
                "late_threshold": "09:15:00",
                "check_in_close_time": "11:30:00",
                "check_out_time": "12:00:00",
                "min_duration_minutes": 30,
                "is_active": True,
            },
        )
    ).json()

    # Cannot delete department while a session references it
    blocked = await client.delete(f"/api/v1/admin/departments/{dept['id']}")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "DEPARTMENT_HAS_SESSIONS"

    # Delete the unused schedule cleanly
    del_sess = await client.delete(f"/api/v1/admin/sessions/{sess['id']}")
    assert del_sess.status_code == 200, del_sess.text

    # Now department can be deleted cleanly
    del_dept = await client.delete(f"/api/v1/admin/departments/{dept['id']}")
    assert del_dept.status_code == 200, del_dept.text
