"""
Employee Directory record: one row per person who works at the company.

Not every employee has a login, so this is separate from `users` (portal accounts). The business
Employee ID ties the two together when a person has both. The org-chart `employees` table is a
different thing (reporting lines) and is untouched.

Company details (shown first): employee_id, department, designation, date_of_joining,
company_phone, current_ctc. Personal details: contact_number, alt_contact_number, gender, languages.
"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Column, Date, DateTime, Integer, JSON, String

from app.core.database import Base

GENDERS = ("male", "female", "other")


class EmployeeProfile(Base):
    __tablename__ = "employee_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # ---- Company ----
    employee_id = Column(String(50), unique=True, nullable=False, index=True)  # business Emp ID
    full_name = Column(String(150), nullable=False, index=True)
    department = Column(String(255), nullable=True, index=True)
    # Ops vs Tech universe (see app.core.business_unit)
    business_unit = Column(String(20), nullable=False, default="operations", index=True)
    designation = Column(String(150), nullable=True)
    date_of_joining = Column(Date, nullable=False, index=True)
    company_phone = Column(String(20), nullable=True)  # number the company assigned
    current_ctc = Column(BigInteger, nullable=True)  # rupees per YEAR; only shown with "view_ctc"
    reports_to_id = Column(Integer, nullable=True, index=True)  # another employee_profiles.id (the manager)

    # ---- Personal ----
    contact_number = Column(String(20), nullable=False)
    alt_contact_number = Column(String(20), nullable=True)
    gender = Column(String(10), nullable=True)
    languages = Column(JSON, nullable=True)

    is_active = Column(Boolean, nullable=False, default=True, index=True)

    created_by = Column(String(50), nullable=True)  # users.user_id
    created_by_name = Column(String(255), nullable=True)
    updated_by = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<EmployeeProfile {self.employee_id} {self.full_name}>"
