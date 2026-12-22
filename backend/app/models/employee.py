"""
Organization Tree people (separate from the Employee Directory).

Hierarchy:
  CEO → EXECUTIVE → MANAGER → TEAM_LEAD → MEMBER

Every team is a TEAM_LEAD person with a team_name; members report to that lead.
Photos are stored in S3 (or local uploads); MySQL keeps only the object key in image_url.
"""

from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text, Enum, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
import enum as python_enum

from app.core.database import Base


class EmployeeLevel(str, python_enum.Enum):
    CEO = "CEO"
    EXECUTIVE = "EXECUTIVE"
    MANAGER = "MANAGER"
    TEAM_LEAD = "TEAM_LEAD"
    MEMBER = "MEMBER"


# Who may sit directly under whom
PARENT_OF = {
    EmployeeLevel.CEO: None,
    EmployeeLevel.EXECUTIVE: EmployeeLevel.CEO,
    EmployeeLevel.MANAGER: EmployeeLevel.EXECUTIVE,
    EmployeeLevel.TEAM_LEAD: EmployeeLevel.MANAGER,
    EmployeeLevel.MEMBER: EmployeeLevel.TEAM_LEAD,
}


class Employee(Base):
    __tablename__ = "employees"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), nullable=False, index=True)
    # Optional for C-level (CEO / EXECUTIVE); still unique when provided
    email = Column(String(100), unique=True, nullable=True, index=True)
    phone = Column(String(20), nullable=True)
    title = Column(String(100), nullable=False)
    level = Column(Enum(EmployeeLevel), nullable=False, index=True)
    parent_id = Column(String(36), ForeignKey("employees.id"), nullable=True, index=True)
    # The Employee Directory record this person is. Name, phone and department come from it.
    # NULL only for older rows entered before the two modules were joined. One person can hold
    # more than one place (they can lead several teams), so this is not unique.
    profile_id = Column(Integer, nullable=True, index=True)
    # Object key in storage (S3 or local). Never a long-lived public URL.
    image_url = Column(Text, nullable=True)
    department = Column(String(100), nullable=True)
    # Ops vs Tech universe (see app.core.business_unit)
    business_unit = Column(String(20), nullable=False, default="operations", index=True)
    # Name of the team this TEAM_LEAD runs (required for TEAM_LEAD)
    team_name = Column(String(100), nullable=True)
    team_id = Column(String(100), nullable=True)
    # Left-to-right order under the same parent (first added = 0, next = 1, …). Not alphabetical.
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    parent = relationship("Employee", remote_side=[id], back_populates="children")
    children = relationship(
        "Employee",
        back_populates="parent",
        cascade="all, delete-orphan",
        single_parent=True,
        order_by="Employee.sort_order",
    )

    def __repr__(self):
        return f"<Employee {self.name} ({self.level})>"
