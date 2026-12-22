"""Attendance register for people in the Employee Directory."""

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.dates import today_local
from app.core.rbac import require_permission
from app.models.attendance import ATTENDANCE_STATUSES, AttendanceMark
from app.models.employee_profile import EmployeeProfile
from app.models.user import User
from app.services.report_service import parse_month

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/attendance", tags=["Attendance"])


class AttendanceMarkPayload(BaseModel):
    employee_profile_id: int = Field(..., ge=1)
    work_date: date
    status: str = Field(..., max_length=20)


def _month_bounds(month: Optional[str]) -> tuple[date, date, str]:
    year, month_number = parse_month(month)
    start = date(year, month_number, 1)
    if month_number == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month_number + 1, 1)
    return start, end, f"{year:04d}-{month_number:02d}"


@router.get("", response_model=dict, summary="Attendance register for one month")
def list_attendance(
    month: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("attendance", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        start, end, month_key = _month_bounds(month)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    unit = get_active_business_unit(db, current_user, x_business_unit)
    try:
        people = (
            db.query(EmployeeProfile)
            .filter(EmployeeProfile.business_unit == unit, EmployeeProfile.is_active.is_(True))
            .order_by(EmployeeProfile.full_name)
            .all()
        )
        marks = (
            db.query(AttendanceMark)
            .filter(
                AttendanceMark.business_unit == unit,
                AttendanceMark.work_date >= start,
                AttendanceMark.work_date < end,
            )
            .all()
        )
        return {
            "month": month_key,
            "people": [
                {
                    "id": person.id,
                    "employee_id": person.employee_id,
                    "full_name": person.full_name,
                    "department": person.department,
                }
                for person in people
            ],
            "marks": [
                {
                    "employee_profile_id": mark.employee_profile_id,
                    "work_date": mark.work_date.isoformat(),
                    "status": mark.status,
                }
                for mark in marks
            ],
        }
    except SQLAlchemyError as exc:
        logger.error(f"Error listing attendance: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load attendance")


@router.put("/mark", response_model=dict, summary="Save one attendance mark")
def save_mark(
    payload: AttendanceMarkPayload,
    current_user: User = Depends(require_permission("attendance", "edit")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if payload.status not in ATTENDANCE_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose present, leave, week-off, or holiday")
    if payload.work_date > today_local():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Attendance cannot be marked for a future day")
    unit = get_active_business_unit(db, current_user, x_business_unit)
    person = (
        db.query(EmployeeProfile)
        .filter(
            EmployeeProfile.id == payload.employee_profile_id,
            EmployeeProfile.business_unit == unit,
            EmployeeProfile.is_active.is_(True),
        )
        .first()
    )
    if not person:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    try:
        mark = (
            db.query(AttendanceMark)
            .filter(
                AttendanceMark.employee_profile_id == person.id,
                AttendanceMark.work_date == payload.work_date,
            )
            .first()
        )
        if mark is None:
            mark = AttendanceMark(
                employee_profile_id=person.id,
                business_unit=unit,
                work_date=payload.work_date,
                status=payload.status,
                marked_by=current_user.user_id,
            )
            db.add(mark)
        else:
            mark.status = payload.status
            mark.marked_by = current_user.user_id
        db.commit()
        return {
            "employee_profile_id": person.id,
            "work_date": payload.work_date.isoformat(),
            "status": payload.status,
        }
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Error saving attendance: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to save attendance")
