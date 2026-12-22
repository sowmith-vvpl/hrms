"""Probation / intern onboarding records, stored in MySQL."""

from datetime import datetime

from sqlalchemy import Boolean, Column, Date, DateTime, Integer, JSON, String, UniqueConstraint

from app.core.database import Base

PROBATION_TYPES = ("Employee", "Intern")
PROBATION_STATUSES = ("draft", "submitted", "finalized")
PROBATION_DURATIONS = (15, 30, 60, 75, 90)


class ProbationRecord(Base):
    __tablename__ = "probation_records"
    __table_args__ = (
        UniqueConstraint("employee_profile_id", name="uq_probation_employee"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_profile_id = Column(Integer, nullable=False, index=True)
    employee_id = Column(String(50), nullable=False, index=True)
    employee_name = Column(String(150), nullable=False)
    department = Column(String(255), nullable=True)
    designation = Column(String(150), nullable=True)
    business_unit = Column(String(20), nullable=False, index=True)
    staff_type = Column(String(20), nullable=False, default="Employee")
    joining_date = Column(Date, nullable=True)
    probation_start_date = Column(Date, nullable=True)
    probation_duration_days = Column(Integer, nullable=False, default=30)
    probation_end_date = Column(Date, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class ProbationAppraisal(Base):
    __tablename__ = "probation_appraisals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    probation_record_id = Column(Integer, nullable=False, unique=True, index=True)
    employee_profile_id = Column(Integer, nullable=False, index=True)
    business_unit = Column(String(20), nullable=False, index=True)
    status = Column(String(30), nullable=False, default="draft", index=True)
    employee_answers = Column(JSON, nullable=False, default=dict)
    manager_feedback = Column(JSON, nullable=False, default=dict)
    employee_submitted_at = Column(DateTime, nullable=True)
    manager_reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
