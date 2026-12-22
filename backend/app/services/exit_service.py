"""
Resignations and exit interviews: the rules shared by the directory and the exit screens.

A person is in one of these states:
  working          no resignation on record
  serving notice   a resignation is open and the last working day is still ahead
  last day         open resignation whose last working day is today (before auto-close)
  left             notice completed on/after LWD — inactive in the directory
  absconded        walked out without serving notice — inactive in the directory

On the last working day, close_finished marks the person left (completed). Absconding is a
separate HR action for people who leave without proper intimation.
"""

import logging
from datetime import date, datetime
from typing import Dict, Iterable, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.employee_exit import (
    EXIT_ABSCONDED,
    EXIT_COMPLETED,
    EXIT_OPEN,
    EXIT_WITHDRAWN,
    EmployeeExit,
)
from app.models.employee_profile import EmployeeProfile
from app.models.exit_interview import ExitInterview
from app.models.user import User

logger = logging.getLogger(__name__)

MAX_NOTICE_DAYS = 365
SYSTEM = "system"


def deactivate_matching_logins(db: Session, employee_ids: list) -> None:
    """A person who has left must not keep a working portal login. Caller commits."""
    ids = [str(value).strip().lower() for value in employee_ids if value and str(value).strip()]
    if not ids:
        return
    users = db.query(User).filter(User.is_active.is_(True), User.employee_id.isnot(None)).all()
    for user in users:
        if (user.employee_id or "").strip().lower() in ids:
            user.is_active = False


# ---------------------------------------------------------------- reading

def latest_exit(db: Session, profile_id: int) -> Optional[EmployeeExit]:
    """The most recent resignation that was not withdrawn."""
    return (
        db.query(EmployeeExit)
        .filter(EmployeeExit.employee_profile_id == profile_id, EmployeeExit.status != EXIT_WITHDRAWN)
        .order_by(EmployeeExit.id.desc())
        .first()
    )


def open_exit(db: Session, profile_id: int) -> Optional[EmployeeExit]:
    return (
        db.query(EmployeeExit)
        .filter(EmployeeExit.employee_profile_id == profile_id, EmployeeExit.status == EXIT_OPEN)
        .order_by(EmployeeExit.id.desc())
        .first()
    )


def exits_for(db: Session, profile_ids: Iterable[int]) -> Dict[int, EmployeeExit]:
    """Newest non-withdrawn resignation for each of the given people (one query)."""
    ids = list(profile_ids)
    if not ids:
        return {}
    rows = (
        db.query(EmployeeExit)
        .filter(EmployeeExit.employee_profile_id.in_(ids), EmployeeExit.status != EXIT_WITHDRAWN)
        .order_by(EmployeeExit.id.asc())
        .all()
    )
    return {row.employee_profile_id: row for row in rows}  # later rows replace earlier ones


def interview_for(db: Session, exit_id: int) -> Optional[ExitInterview]:
    return db.query(ExitInterview).filter(ExitInterview.exit_id == exit_id).first()


def interviews_for(db: Session, exit_ids: Iterable[int]) -> Dict[int, ExitInterview]:
    ids = list(exit_ids)
    if not ids:
        return {}
    return {r.exit_id: r for r in db.query(ExitInterview).filter(ExitInterview.exit_id.in_(ids)).all()}


# ---------------------------------------------------------------- closing

_CLOSE_EVERY_SECONDS = 45
_last_close_at = 0.0


def close_finished(db: Session, today: date) -> int:
    """Close every resignation whose last working day has arrived and mark those people as left.

    On the last working day itself they move to LEFT (completed). Safe to call on every read.
    Also prepares relieving letters that are due (see relieving_service).
    """
    from app.services import relieving_service  # imported here: it depends on this module's models
    import time

    global _last_close_at
    now_mono = time.monotonic()
    if now_mono - _last_close_at < _CLOSE_EVERY_SECONDS:
        return 0
    _last_close_at = now_mono

    relieving_service.issue_due(db, today)
    try:
        rows = (
            db.query(EmployeeExit)
            .filter(EmployeeExit.status == EXIT_OPEN, EmployeeExit.last_working_day <= today)
            .all()
        )
        if not rows:
            return 0
        now = datetime.utcnow()
        for row in rows:
            row.status = EXIT_COMPLETED
            row.closed_at = now
            row.closed_by = SYSTEM
        leaving_ids = [r.employee_profile_id for r in rows]
        db.query(EmployeeProfile).filter(
            EmployeeProfile.id.in_(leaving_ids),
            EmployeeProfile.is_active.is_(True),
        ).update({EmployeeProfile.is_active: False, EmployeeProfile.updated_by: SYSTEM}, synchronize_session=False)
        left_codes = [
            code for (code,) in db.query(EmployeeProfile.employee_id).filter(EmployeeProfile.id.in_(leaving_ids)).all()
        ]
        deactivate_matching_logins(db, left_codes)
        db.commit()
        return len(rows)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Could not close finished resignations: {exc}")
        return 0


def complete_now(db: Session, profile_id: int, user_id: str) -> None:
    """HR closed an open resignation as completed (not committed). Prefer mark_absconded for walk-outs."""
    row = open_exit(db, profile_id)
    if row:
        row.status = EXIT_COMPLETED
        row.closed_at = datetime.utcnow()
        row.closed_by = user_id


def mark_absconded(
    db: Session,
    profile: EmployeeProfile,
    *,
    user_id: str,
    user_name: Optional[str],
    when: Optional[date] = None,
) -> EmployeeExit:
    """Mark someone as absconded (left without serving notice). Caller commits."""
    day = when or date.today()
    now = datetime.utcnow()
    profile.is_active = False
    profile.updated_by = user_id
    deactivate_matching_logins(db, [profile.employee_id])

    row = open_exit(db, profile.id)
    if row:
        row.status = EXIT_ABSCONDED
        # Actual last day at work is the abscond date (they did not serve through to planned LWD)
        if row.last_working_day > day:
            row.last_working_day = day
        row.closed_at = now
        row.closed_by = user_id
        row.updated_by = user_id
        return row

    row = EmployeeExit(
        employee_profile_id=profile.id,
        resignation_date=day,
        last_working_day=day,
        status=EXIT_ABSCONDED,
        recorded_by=user_id,
        recorded_by_name=user_name,
        closed_at=now,
        closed_by=user_id,
        updated_by=user_id,
    )
    db.add(row)
    return row


# ---------------------------------------------------------------- shapes

def state(row: EmployeeExit, today: date) -> str:
    if row.status == EXIT_WITHDRAWN:
        return "withdrawn"
    if row.status == EXIT_ABSCONDED:
        return "absconded"
    if row.status == EXIT_COMPLETED:
        return "ended"
    if row.last_working_day > today:
        return "serving"
    if row.last_working_day == today:
        return "last_day"
    return "ended"


def interview_meta(interview: ExitInterview) -> dict:
    """What a list or a status line needs. Never the answers."""
    return {
        "id": interview.id,
        "exit_id": interview.exit_id,
        "employee_profile_id": interview.employee_profile_id,
        "status": interview.status,
        "hr_unlocked": bool(interview.hr_unlocked),
        "started_by_name": interview.started_by_name,
        "started_at": interview.started_at.isoformat() + "Z" if interview.started_at else None,
        "employee_submitted_at": interview.employee_submitted_at.isoformat() + "Z" if interview.employee_submitted_at else None,
        "finalised_by_name": interview.finalised_by_name,
        "finalised_at": interview.finalised_at.isoformat() + "Z" if interview.finalised_at else None,
        "exact_font": bool(interview.exact_font),
    }


def public(row: EmployeeExit, today: date, interview: Optional[ExitInterview] = None, *, with_interview: bool = False,
           with_letter: bool = False, letter: Optional[dict] = None) -> dict:
    """A resignation as the screens see it."""
    current = state(row, today)
    return {
        "id": row.id,
        "status": row.status,
        "state": current,
        "resignation_date": row.resignation_date.isoformat(),
        "last_working_day": row.last_working_day.isoformat(),
        "notice_days": (row.last_working_day - row.resignation_date).days,
        "days_left": max((row.last_working_day - today).days, 0) if row.status == EXIT_OPEN else 0,
        "interview_available": current in ("last_day", "ended", "absconded"),
        "interview_available_on": row.last_working_day.isoformat(),
        "recorded_by_name": row.recorded_by_name,
        "recorded_at": row.created_at.isoformat() + "Z" if row.created_at else None,
        "interview": interview_meta(interview) if (with_interview and interview) else None,
        # Only for roles that may open letters: the automatic relieving letter, or None if it is not there (yet)
        **({"relieving_letter": letter} if with_letter else {}),
    }


def short(row: EmployeeExit, today: date) -> dict:
    """The one-line version for directory cards."""
    return {
        "state": state(row, today),
        "status": row.status,
        "last_working_day": row.last_working_day.isoformat(),
        "days_left": max((row.last_working_day - today).days, 0) if row.status == EXIT_OPEN else 0,
    }


def interview_header(db: Session, profile: EmployeeProfile, row: EmployeeExit) -> dict:
    """The employee's details as they should print on the form right now."""
    manager = None
    if profile.reports_to_id:
        manager = db.query(EmployeeProfile.full_name).filter(EmployeeProfile.id == profile.reports_to_id).scalar()
    return {
        "employee_name": profile.full_name,
        "employee_id": profile.employee_id,
        "reports_to": manager or "",
        "job_title": profile.designation or "",
        "department": profile.department or "",
        "resignation_date": row.resignation_date.isoformat(),
        "last_working_day": row.last_working_day.isoformat(),
    }


def tenure_end(profile: EmployeeProfile, row: Optional[EmployeeExit], today: date) -> date:
    """The day experience stops counting: the last working day for someone who has left."""
    if (
        not profile.is_active
        and row is not None
        and row.status in (EXIT_COMPLETED, EXIT_ABSCONDED)
    ):
        return min(row.last_working_day, today)
    return today


def left_on(row: EmployeeExit) -> date:
    """The calendar day this person counts as LEFT in reports."""
    return row.last_working_day
