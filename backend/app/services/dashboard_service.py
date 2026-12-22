"""
Executive Dashboard: live figures from the modules that are in use.

Every section is computed from the same tables as the module it summarises, with the same
definitions as the Daily HR Reports, so the dashboard can never disagree with them. A "day" is the
calendar day in settings.REPORTS_TIMEZONE.

Sections are only built for people allowed to see them (see `build`). Nothing here returns phone
numbers, salaries or letter amounts.
"""

from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dates import local_timezone, today_local
from app.core.interview_rounds import ROUNDS_MODULE
from app.core.special_permissions import EMPLOYEE_DIRECTORY_MODULE
from app.models.candidate import (
    FIRST_INTERVIEW_ROUND,
    OPEN_STAGES,
    Candidate,
    CandidateEvaluation,
)
from app.models.employee_letter import EmployeeLetter
from app.models.employee_profile import EmployeeProfile
from app.models.user import User
from app.services import exit_service
from app.services.permission_service import PermissionService

TREND_DAYS = 14
ACTION_LIMIT = 6
NO_DEPARTMENT = "Department not set"


# ==================== Dates ====================

def _utc(day: date) -> datetime:
    """Local midnight at the start of `day`, as a naive UTC datetime (how timestamps are stored)."""
    return datetime.combine(day, time.min, tzinfo=local_timezone()).astimezone(timezone.utc).replace(tzinfo=None)


def _local_day(stored_utc: datetime) -> date:
    return stored_utc.replace(tzinfo=timezone.utc).astimezone(local_timezone()).date()


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() + "Z" if value else None


# ==================== Hiring ====================

def _daily(days: List[date], stamps) -> List[int]:
    counts = {d: 0 for d in days}
    for (stamp,) in stamps:
        day = _local_day(stamp)
        if day in counts:
            counts[day] += 1
    return [counts[d] for d in days]


def _trend(series: List[int]) -> dict:
    """Today's figure, the same weekday a week earlier, and the last TREND_DAYS days."""
    return {"today": series[-1], "same_day_last_week": series[-8], "series": series}


def _hiring(db: Session, today: date, unit: str) -> dict:
    days = [today - timedelta(days=TREND_DAYS - 1 - i) for i in range(TREND_DAYS)]
    start, end = _utc(days[0]), _utc(today + timedelta(days=1))
    in_unit = Candidate.business_unit == unit

    walkins = _daily(days, db.query(Candidate.created_at).filter(
        in_unit, Candidate.created_at >= start, Candidate.created_at < end,
    ))
    # Same rule as the Daily HR Reports: interview rounds an interviewer finished that day
    interviews = _daily(days, db.query(CandidateEvaluation.completed_at).join(
        Candidate, Candidate.id == CandidateEvaluation.candidate_id,
    ).filter(
        in_unit,
        CandidateEvaluation.round_number >= FIRST_INTERVIEW_ROUND,
        CandidateEvaluation.status == "completed",
        CandidateEvaluation.interviewer_user_id.isnot(None),
        CandidateEvaluation.completed_at >= start,
        CandidateEvaluation.completed_at < end,
    ))

    stage_counts = dict(
        db.query(Candidate.stage, func.count(Candidate.id))
        .filter(in_unit, Candidate.stage.in_(OPEN_STAGES))
        .group_by(Candidate.stage)
        .all()
    )
    waiting = {
        "unallocated": int(stage_counts.get("walk-in", 0)),
        "with_interviewer": int(stage_counts.get("interviewing", 0)),
        "final_review": int(stage_counts.get("final-review", 0)),
    }
    waiting["total"] = sum(waiting.values())

    # Selected people whose joining date is still ahead (today's joiners already count as joined)
    upcoming = db.query(func.count(Candidate.id), func.min(Candidate.joining_date)).filter(
        in_unit, Candidate.stage == "selected", Candidate.joining_date > today,
    ).one()
    no_date = db.query(func.count(Candidate.id)).filter(
        in_unit, Candidate.stage == "selected", Candidate.joining_date.is_(None),
    ).scalar()

    # This month's walk-ins and how far they have got
    month_start = today.replace(day=1)
    in_month = in_unit & (Candidate.created_at >= _utc(month_start)) & (Candidate.created_at < end)
    cohort = select(Candidate.id).where(in_month)
    walked_in = db.query(func.count(Candidate.id)).filter(in_month).scalar() or 0
    interviewed = (
        db.query(func.count(func.distinct(CandidateEvaluation.candidate_id)))
        .filter(
            CandidateEvaluation.candidate_id.in_(cohort),
            CandidateEvaluation.round_number >= FIRST_INTERVIEW_ROUND,
            CandidateEvaluation.status == "completed",
            CandidateEvaluation.interviewer_user_id.isnot(None),
        )
        .scalar()
    )
    selected_rows = (
        db.query(Candidate.joining_date)
        .filter(in_month, Candidate.stage == "selected")
        .all()
    )
    joined = sum(1 for (joining,) in selected_rows if joining and joining <= today)

    return {
        "trend_start": days[0].isoformat(),
        "walkins": _trend(walkins),
        "interviews": _trend(interviews),
        "waiting": waiting,
        "joining": {
            "upcoming": int(upcoming[0] or 0),
            "next_date": upcoming[1].isoformat() if upcoming[1] else None,
            "without_date": int(no_date or 0),
        },
        "funnel": {
            "month": month_start.strftime("%b %Y"),
            "walked_in": int(walked_in),
            "interviewed": int(interviewed or 0),
            "selected": len(selected_rows),
            "joined": joined,
        },
    }


# ==================== Action required ====================

def _waiting_label(candidate: Candidate) -> str:
    if candidate.stage == "walk-in":
        return "Waiting to be allocated an interview"
    if candidate.stage == "interviewing":
        who = candidate.assigned_to_name or "an interviewer"
        return f"Round {candidate.current_round} with {who}" if candidate.current_round else f"With {who}"
    return "Waiting for the final HR discussion"


def _actions(db: Session, user: User, access: Dict[str, bool], unit: str) -> dict:
    """Candidates waiting on this user — same inbox rules as Interview Evaluation (mine=true).

    view_all does NOT expand this list: an interviewer must only see rounds allocated to them,
    even if they can browse the full pipeline elsewhere. Allocators additionally see walk-ins
    that still need a first-round assignment. Always scoped to the active business unit.
    """
    waiting = [(Candidate.stage == "interviewing") & (Candidate.assigned_to == user.user_id)]
    if access["hr_final"]:
        waiting.append(Candidate.stage == "final-review")
    if access.get("allocate"):
        waiting.append(Candidate.stage == "walk-in")

    query = db.query(Candidate).filter(Candidate.business_unit == unit, or_(*waiting))
    total = query.count()
    # Oldest first: whatever has been waiting longest needs attention first
    rows = query.order_by(Candidate.updated_at.asc(), Candidate.id.asc()).limit(ACTION_LIMIT).all()

    def is_mine(c: Candidate) -> bool:
        if c.stage == "interviewing" and c.assigned_to == user.user_id:
            return True
        if c.stage == "final-review" and access["hr_final"]:
            return True
        if c.stage == "walk-in" and access.get("allocate"):
            return True
        return False

    return {
        "total": total,
        "items": [
            {
                "id": c.id,
                "reference_no": c.reference_no,
                "full_name": c.full_name,
                "position": c.position,
                "department": c.department,
                "stage": c.stage,
                "status": _waiting_label(c),
                "waiting_since": _iso(c.updated_at),
                "walked_in_on": _local_day(c.created_at).isoformat() if c.created_at else None,
                "for_me": is_mine(c),
            }
            for c in rows
        ],
    }


# ==================== Headcount & letters ====================

def _headcount(db: Session, unit: str) -> dict:
    rows = (
        db.query(EmployeeProfile.department, func.count(EmployeeProfile.id))
        .filter(EmployeeProfile.is_active.is_(True), EmployeeProfile.business_unit == unit)
        .group_by(EmployeeProfile.department)
        .all()
    )
    merged: Dict[str, int] = {}
    for department, count in rows:
        name = (department or "").strip() or NO_DEPARTMENT
        merged[name] = merged.get(name, 0) + int(count)
    departments = sorted(merged.items(), key=lambda kv: (kv[0] == NO_DEPARTMENT, -kv[1], kv[0].lower()))
    return {
        "total": sum(merged.values()),
        "departments": [{"department": name, "count": count} for name, count in departments],
    }


def _letters(db: Session, today: date, unit: str) -> dict:
    month_start = today.replace(day=1)
    issued = (
        db.query(func.count(EmployeeLetter.id))
        .join(EmployeeProfile, EmployeeProfile.id == EmployeeLetter.employee_profile_id)
        .filter(
            EmployeeProfile.business_unit == unit,
            EmployeeLetter.created_at >= _utc(month_start),
            EmployeeLetter.created_at < _utc(today + timedelta(days=1)),
        )
        .scalar()
    )
    return {"month": month_start.strftime("%b %Y"), "issued": int(issued or 0)}


# ==================== Entry point ====================

def build(db: Session, user: User, unit: str) -> dict:
    def has(module: str, action: str) -> bool:
        return PermissionService.check_permission(db, user.role, module, action)

    access = {
        "view_all": has(ROUNDS_MODULE, "view_all"),
        "hr_final": has(ROUNDS_MODULE, "hr_final"),
        "allocate": has(ROUNDS_MODULE, "allocate"),
    }
    can_open_sheet = has("recruitment", "view") or has("evaluation", "view")
    # Hiring numbers for the active universe only
    sees_hiring = has("reports", "view") or (has("recruitment", "view") and access["view_all"])

    today = today_local()
    exit_service.close_finished(db, today)  # people whose last working day has passed no longer count as headcount
    from app.core.business_unit import UNIT_LABELS
    return {
        "today": today.isoformat(),
        "timezone": settings.REPORTS_TIMEZONE,
        "company_name": settings.COMPANY_NAME,
        "business_unit": unit,
        "business_unit_label": UNIT_LABELS.get(unit, unit),
        "hiring": _hiring(db, today, unit) if sees_hiring else None,
        "actions": _actions(db, user, access, unit) if can_open_sheet else None,
        "headcount": _headcount(db, unit) if has("employees", "view") else None,
        "letters": _letters(db, today, unit) if has(EMPLOYEE_DIRECTORY_MODULE, "generate_letters") else None,
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }
