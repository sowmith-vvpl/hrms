"""Request schemas for the Employee Directory."""

import re
from datetime import date, timedelta
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.dates import today_local
from app.schemas.recruitment import _blank_to_none, normalize_phone

MAX_ANNUAL_CTC = 100_000_000  # rupees per year (10 crore) - guards against typos / abuse
EARLIEST_JOINING = date(1950, 1, 1)
MAX_FUTURE_JOINING_DAYS = 366  # people are added before their first day
_EMPLOYEE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,49}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EmployeePayload(_Strict):
    """Everything HR records about an employee. Company details first, personal details after."""

    # ---- Company ----
    employee_id: str = Field(..., min_length=1, max_length=50)
    full_name: str = Field(..., min_length=1, max_length=150)
    department: str = Field(..., min_length=1, max_length=100)
    designation: Optional[str] = Field(None, max_length=150)
    date_of_joining: date
    company_phone: Optional[str] = Field(None, max_length=30)
    # Only applied when sent (and only accepted from people allowed to see CTC)
    current_ctc: Optional[int] = Field(None, ge=0, le=MAX_ANNUAL_CTC)
    # The manager, another record in this directory. Only applied when sent (it is optional).
    reports_to_id: Optional[int] = Field(None, ge=1)

    # ---- Personal ----
    contact_number: str = Field(..., min_length=1, max_length=30)
    alt_contact_number: Optional[str] = Field(None, max_length=30)
    gender: Optional[Literal["male", "female", "other"]] = None
    languages: List[str] = Field(default_factory=list, max_length=20)

    @field_validator("designation", "company_phone", "alt_contact_number", "gender", mode="before")
    @classmethod
    def _strip_blank(cls, value):
        return _blank_to_none(value)

    @field_validator("current_ctc", mode="before")
    @classmethod
    def _empty_to_none(cls, value):
        return None if value == "" else value

    @field_validator("employee_id")
    @classmethod
    def _valid_employee_id(cls, value: str) -> str:
        if not _EMPLOYEE_ID.match(value):
            raise ValueError("Employee ID may only use letters, numbers and . _ / - (max 50 characters)")
        return value

    @field_validator("contact_number", "company_phone", "alt_contact_number")
    @classmethod
    def _valid_phone(cls, value: Optional[str]) -> Optional[str]:
        return normalize_phone(value) if value else value

    @field_validator("date_of_joining")
    @classmethod
    def _valid_joining(cls, value: date) -> date:
        if value < EARLIEST_JOINING:
            raise ValueError("Date of joining is too far in the past")
        if value > today_local() + timedelta(days=MAX_FUTURE_JOINING_DAYS):
            raise ValueError("Date of joining is too far in the future")
        return value

    @field_validator("languages")
    @classmethod
    def _clean_languages(cls, value: List[str]) -> List[str]:
        cleaned: List[str] = []
        for item in value:
            name = (item or "").strip()
            if not name or len(name) > 50:
                raise ValueError("Each language must be 1 to 50 characters")
            if name not in cleaned:
                cleaned.append(name)
        return cleaned

    @model_validator(mode="after")
    def _alternative_differs(self):
        if self.alt_contact_number and self.alt_contact_number == self.contact_number:
            raise ValueError("The alternative contact number must be different from the contact number")
        return self
