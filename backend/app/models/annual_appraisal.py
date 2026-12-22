"""Annual performance appraisal records, stored in MySQL (no Google Sheets)."""

from datetime import datetime

from sqlalchemy import Boolean, Column, Date, DateTime, Integer, JSON, String, UniqueConstraint

from app.core.database import Base

ANNUAL_STATUSES = ("draft", "submitted", "manager_reviewed", "finalized")


class AnnualAppraisalConfig(Base):
    __tablename__ = "annual_appraisal_config"

    id = Column(Integer, primary_key=True, autoincrement=True)
    business_unit = Column(String(20), nullable=False, unique=True, index=True)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    label = Column(String(120), nullable=False, default="Annual Appraisal 2026")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class AnnualAppraisal(Base):
    __tablename__ = "annual_appraisals"
    __table_args__ = (
        UniqueConstraint("employee_profile_id", "cycle_label", name="uq_annual_appraisal_employee_cycle"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_profile_id = Column(Integer, nullable=False, index=True)
    employee_id = Column(String(50), nullable=False, index=True)
    employee_name = Column(String(150), nullable=False)
    department = Column(String(255), nullable=True)
    designation = Column(String(150), nullable=True)
    business_unit = Column(String(20), nullable=False, index=True)
    cycle_label = Column(String(120), nullable=False, index=True)
    status = Column(String(30), nullable=False, default="draft", index=True)
    released_to_employee = Column(Boolean, nullable=False, default=False)
    form = Column(JSON, nullable=False, default=dict)
    employee_submitted_at = Column(DateTime, nullable=True)
    manager_reviewed_at = Column(DateTime, nullable=True)
    finalized_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
