"""
The exit interview form filled on the last working day.

  draft          - handed to the employee, who is filling it in
  employee_done  - the employee finished; HR's part (comments, rehire) is next
  final          - HR finalised it; this is the version that gets printed and signed

What the employee wrote and what HR wrote are private: they are only reachable with the "exit
interview" permission, never appear in lists, and never go into the audit trail.
`header` is the employee's details as they were when the form was started (and again when it was
finalised), so a printed form never changes if the directory is edited later.
"""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String

from app.core.database import Base

INTERVIEW_DRAFT = "draft"
INTERVIEW_EMPLOYEE_DONE = "employee_done"
INTERVIEW_FINAL = "final"


class ExitInterview(Base):
    __tablename__ = "exit_interviews"

    id = Column(Integer, primary_key=True, autoincrement=True)

    exit_id = Column(Integer, nullable=False, unique=True, index=True)  # one interview per resignation
    employee_profile_id = Column(Integer, nullable=False, index=True)
    template_version = Column(Integer, nullable=False)
    status = Column(String(16), nullable=False, default=INTERVIEW_DRAFT, index=True)

    header = Column(JSON, nullable=False)
    employee_answers = Column(JSON, nullable=False)
    hr_answers = Column(JSON, nullable=False)

    # HR's part opens only after HR typed their password on the hand-back screen
    hr_unlocked = Column(Boolean, nullable=False, default=False)
    unlock_failures = Column(Integer, nullable=False, default=0)
    unlock_locked_until = Column(DateTime, nullable=True)

    exact_font = Column(Boolean, nullable=False, default=False)  # False = printed with a substitute font

    started_by = Column(String(50), nullable=True)  # users.user_id
    started_by_name = Column(String(255), nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    employee_submitted_at = Column(DateTime, nullable=True)
    finalised_by = Column(String(50), nullable=True)
    finalised_by_name = Column(String(255), nullable=True)
    finalised_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<ExitInterview {self.id} exit={self.exit_id} {self.status}>"
