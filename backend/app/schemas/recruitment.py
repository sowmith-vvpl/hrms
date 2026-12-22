"""Request schemas for the Recruitment & Walk-Ins module."""

import re
from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_SALARY = 10_000_000  # rupees per month - guards against typos / abuse
MAX_TEXT = 5000
_PHONE_DIGITS = re.compile(r"\d")


def _blank_to_none(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def normalize_phone(raw: str) -> str:
    """Keep digits and a single leading '+'; reject anything that is not a plausible number."""
    text = (raw or "").strip()
    plus = text.startswith("+")
    digits = "".join(_PHONE_DIGITS.findall(text))
    if not 7 <= len(digits) <= 15:
        raise ValueError("Enter a valid phone number (7 to 15 digits)")
    return ("+" if plus else "") + digits


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class WalkInPayload(_Strict):
    """What HR fills when logging a walk-in (round 1 of the evaluation sheet)."""

    full_name: str = Field(..., min_length=1, max_length=150)
    phone: str = Field(..., max_length=30)
    department: Optional[str] = Field(None, max_length=255)
    position: Optional[str] = Field(None, max_length=150)
    referrer: Optional[str] = Field(None, max_length=255)
    languages: List[str] = Field(default_factory=list, max_length=20)
    expected_salary: Optional[int] = Field(None, ge=0, le=MAX_SALARY)
    previous_salary: Optional[int] = Field(None, ge=0, le=MAX_SALARY)
    reason_for_leaving: Optional[str] = Field(None, max_length=MAX_TEXT)

    @field_validator("department", "position", "referrer", "reason_for_leaving", mode="before")
    @classmethod
    def _strip_blank(cls, value):
        return _blank_to_none(value)

    @field_validator("expected_salary", "previous_salary", mode="before")
    @classmethod
    def _empty_to_none(cls, value):
        return None if value == "" else value

    @field_validator("phone")
    @classmethod
    def _valid_phone(cls, value: str) -> str:
        return normalize_phone(value)

    @field_validator("languages")
    @classmethod
    def _clean_languages(cls, value: List[str]) -> List[str]:
        # Spoken languages (Ops) or tech skills (Tech). "Other: …" may be longer.
        cleaned: List[str] = []
        for item in value:
            name = (item or "").strip()
            if not name or len(name) > 120:
                raise ValueError("Each language or skill must be 1 to 120 characters")
            if name not in cleaned:
                cleaned.append(name)
        return cleaned


class WalkInCreatePayload(WalkInPayload):
    """A new walk-in, optionally allocated to the person who takes the next round."""

    assign_to: Optional[str] = Field(None, max_length=50)
    # Reject right at Round 1: the walk-in is logged and closed as rejected in one step
    reject_reason: Optional[str] = Field(None, max_length=MAX_TEXT)

    @field_validator("assign_to", "reject_reason", mode="before")
    @classmethod
    def _blank_assignee(cls, value):
        return _blank_to_none(value)


class AllocatePayload(_Strict):
    """Allocate (or re-allocate) the pending interview round to a person."""

    assign_to: str = Field(..., min_length=1, max_length=50)


class RoundNotesPayload(_Strict):
    """What the allocated interviewer writes for their round."""

    interview_date: Optional[date] = None
    experience: Optional[str] = Field(None, max_length=MAX_TEXT)
    review: Optional[str] = Field(None, max_length=MAX_TEXT)
    overall_feedback: Optional[str] = Field(None, max_length=MAX_TEXT)
    rating: Optional[float] = Field(None, ge=0.5, le=5)  # half-star steps
    remarks: Optional[str] = Field(None, max_length=MAX_TEXT)
    note: Optional[str] = Field(None, max_length=MAX_TEXT)

    @field_validator("experience", "review", "overall_feedback", "remarks", "note", mode="before")
    @classmethod
    def _strip_blank(cls, value):
        return _blank_to_none(value)

    @field_validator("interview_date", "rating", mode="before")
    @classmethod
    def _empty_to_none(cls, value):
        return None if value == "" else value

    @field_validator("rating")
    @classmethod
    def _half_star_steps(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and (value * 2) != int(value * 2):
            raise ValueError("Rating must be in steps of 0.5")
        return value


class RoundDecisionPayload(RoundNotesPayload):
    """Finish the round: send to the final HR discussion, allocate one more round, or reject."""

    decision: Literal["final", "next", "reject"]
    assign_to: Optional[str] = Field(None, max_length=50)
    reason: Optional[str] = Field(None, max_length=MAX_TEXT)

    @field_validator("assign_to", "reason", mode="before")
    @classmethod
    def _blank_extra(cls, value):
        return _blank_to_none(value)


class FinalPayload(_Strict):
    """Final HR discussion. Without a decision it only saves the details."""

    approved_salary: Optional[int] = Field(None, ge=0, le=MAX_SALARY)
    approved_by: Optional[str] = Field(None, max_length=150)
    joining_date: Optional[date] = None
    final_notes: Optional[str] = Field(None, max_length=MAX_TEXT)
    decision: Optional[Literal["select", "reject"]] = None
    reason: Optional[str] = Field(None, max_length=MAX_TEXT)

    @field_validator("approved_by", "final_notes", "reason", mode="before")
    @classmethod
    def _strip_blank(cls, value):
        return _blank_to_none(value)

    @field_validator("approved_salary", "joining_date", "decision", mode="before")
    @classmethod
    def _empty_to_none(cls, value):
        return None if value == "" else value


class RejectPayload(_Strict):
    """HR closes a candidate early (for example the candidate withdrew)."""

    reason: str = Field(..., min_length=3, max_length=MAX_TEXT)


class RejectInRound1Payload(_Strict):
    """HR rejects a candidate directly in Round 1 (walk-in stage) without allocating an interview."""

    reason: str = Field(..., min_length=3, max_length=MAX_TEXT)
