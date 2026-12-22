"""
A resignation: the person told HR they are leaving and HR fixed the last working day.

One row per resignation, so a withdrawn resignation or a later rehire keeps its history.
  open       - serving notice (last working day still ahead)
  completed  - notice served; last working day reached — they left properly
  absconded  - walked out without serving notice / without proper intimation
  withdrawn  - the person stayed after all

The exit interview that is done on the last working day hangs off this row (see ExitInterview).
"""

from datetime import datetime

from sqlalchemy import Column, Date, DateTime, Integer, String

from app.core.database import Base

EXIT_OPEN = "open"
EXIT_COMPLETED = "completed"
EXIT_ABSCONDED = "absconded"
EXIT_WITHDRAWN = "withdrawn"


class EmployeeExit(Base):
    __tablename__ = "employee_exits"

    id = Column(Integer, primary_key=True, autoincrement=True)

    employee_profile_id = Column(Integer, nullable=False, index=True)
    resignation_date = Column(Date, nullable=False)  # the day the person informed HR
    last_working_day = Column(Date, nullable=False, index=True)  # decided by HR (any number of days)
    status = Column(String(12), nullable=False, default=EXIT_OPEN, index=True)

    recorded_by = Column(String(50), nullable=True)  # users.user_id
    recorded_by_name = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_by = Column(String(50), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    closed_at = Column(DateTime, nullable=True)  # when it became completed / withdrawn
    closed_by = Column(String(50), nullable=True)  # users.user_id, or "system" for the automatic close

    def __repr__(self):
        return f"<EmployeeExit {self.id} profile={self.employee_profile_id} {self.status}>"
