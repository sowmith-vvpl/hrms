"""Request schemas for resignations and the exit interview."""

from datetime import date, timedelta
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.dates import today_local
from app.services.exit_service import MAX_NOTICE_DAYS

EARLIEST = date(1950, 1, 1)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ExitPayload(_Strict):
    """HR records a resignation: the day the person informed HR, and the last working day HR decided."""

    resignation_date: date
    last_working_day: date

    @model_validator(mode="after")
    def _dates_make_sense(self):
        if self.resignation_date < EARLIEST:
            raise ValueError("The resignation date is too far in the past")
        if self.resignation_date > today_local():
            raise ValueError("The resignation date cannot be in the future")
        if self.last_working_day < self.resignation_date:
            raise ValueError("The last working day cannot be before the resignation date")
        if self.last_working_day > self.resignation_date + timedelta(days=MAX_NOTICE_DAYS):
            raise ValueError(f"The notice cannot be longer than {MAX_NOTICE_DAYS} days")
        return self


class StartInterviewPayload(_Strict):
    employee_profile_id: int = Field(..., ge=1)


class EmployeePart(_Strict):
    """What the employee typed. The detailed rules live in exit_interview.definition."""

    employee: Dict[str, Any]


class HrPart(_Strict):
    hr: Dict[str, Any]


class SubmitPayload(_Strict):
    employee: Optional[Dict[str, Any]] = None  # the last answers, saved together with the hand-back


class FinalisePayload(_Strict):
    hr: Optional[Dict[str, Any]] = None  # HR's last entries, saved together with finalising


class PasswordPayload(_Strict):
    password: str = Field(..., min_length=1, max_length=128)
