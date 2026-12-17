from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_student
from app.api.routes.students import get_my_attendance
from app.database.session import get_db
from app.schemas.attendance import (
    AttendanceActionResponse,
    AttendanceCheckInRequest,
    AttendanceCheckOutRequest,
    AttendanceHistoryResponse,
    TodayAttendanceStatusResponse,
)
from app.services.attendance_service import get_today_status, perform_check_in, perform_check_out

router = APIRouter(prefix="/attendance", tags=["Attendance"])


@router.post("/check-in", response_model=AttendanceActionResponse)
async def check_in(
    payload: AttendanceCheckInRequest,
    request: Request,
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> AttendanceActionResponse:
    assert auth.student is not None
    return await perform_check_in(db, student=auth.student, payload=payload, request=request)


@router.post("/check-out", response_model=AttendanceActionResponse)
async def check_out(
    payload: AttendanceCheckOutRequest,
    request: Request,
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> AttendanceActionResponse:
    assert auth.student is not None
    return await perform_check_out(db, student=auth.student, payload=payload, request=request)


@router.get("/today", response_model=TodayAttendanceStatusResponse)
async def get_today_attendance(
    session_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> TodayAttendanceStatusResponse:
    assert auth.student is not None
    return await get_today_status(db, student=auth.student, requested_session_id=session_id)


@router.get("/history", response_model=AttendanceHistoryResponse)
async def get_attendance_history(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> AttendanceHistoryResponse:
    return await get_my_attendance(
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
        auth=auth,
        db=db,
    )
