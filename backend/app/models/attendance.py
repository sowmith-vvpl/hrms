"""Daily attendance marks for people already in the Employee Directory."""

from datetime import datetime

from sqlalchemy import Column, Date, DateTime, Integer, String, UniqueConstraint

from app.core.database import Base

ATTENDANCE_STATUSES = ("present", "leave", "week_off", "holiday")


class AttendanceMark(Base):
    __tablename__ = "attendance_marks"
    __table_args__ = (
        UniqueConstraint("employee_profile_id", "work_date", name="uq_attendance_employee_day"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_profile_id = Column(Integer, nullable=False, index=True)
    business_unit = Column(String(20), nullable=False, index=True)
    work_date = Column(Date, nullable=False, index=True)
    status = Column(String(20), nullable=False)
    marked_by = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
