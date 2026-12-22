"""
Daily HR Reports - the two daily trackers HR used to keep by hand in Excel.

  Recruitment summary (per day)  : walk-ins, interviews conducted, selected, rejected, joined
  Department-wise onboarding     : joiners per department per day, day's total, and LEFT exits

LEFT counts people whose last working day falls on that date: notice completed (proper exit) or
absconded. Figures come live from recruitment + employee_exits — nothing is stored twice.

A "day" is the calendar day in settings.REPORTS_TIMEZONE (timestamps are stored in UTC).
"""

import re
from calendar import monthrange
from datetime import date, datetime, timezone
from io import BytesIO
from typing import Dict, Iterable, List, Optional, Set, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.business_unit import BOTH
from app.core.config import settings
from app.core.dates import local_timezone, today_local
from app.models.candidate import FIRST_INTERVIEW_ROUND, Candidate, CandidateAction, CandidateEvaluation
from app.models.department import Department
from app.models.employee_exit import EXIT_ABSCONDED, EXIT_COMPLETED, EmployeeExit
from app.models.employee_profile import EmployeeProfile
from app.services import exit_service

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
_MONTH_RE = re.compile(MONTH_PATTERN)
EARLIEST_YEAR = 2000
NO_DEPARTMENT = "Department not set"

RECRUITMENT_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("walkins", "Walk-ins"),
    ("interviews", "Interviews Conducted"),
    ("selected", "Selected"),
    ("rejected", "Rejected"),
    ("joined", "Joined"),
)

REPORT_TITLES = {
    "recruitment": "Recruitment Summary Report",
    "onboarding": "Department-Wise Onboarding Report",
}


# ==================== Dates ====================

_tz = local_timezone


def month_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def month_label(year: int, month: int) -> str:
    return date(year, month, 1).strftime("%b %Y")


def parse_month(value: Optional[str]) -> Tuple[int, int]:
    """'YYYY-MM' -> (year, month). Empty means the current month. Future months are refused."""
    today = today_local()
    if not value:
        return today.year, today.month
    if not _MONTH_RE.match(value):
        raise ValueError("Month must look like 2026-11")
    year, month = int(value[:4]), int(value[5:7])
    if year < EARLIEST_YEAR:
        raise ValueError("That month is too far in the past")
    if (year, month) > (today.year, today.month):
        raise ValueError("Reports are not available for future months")
    return year, month


def _utc_bounds(year: int, month: int) -> Tuple[datetime, datetime]:
    """Start (inclusive) and end (exclusive) of a local calendar month, as naive UTC datetimes."""
    tz = _tz()
    start = datetime(year, month, 1, tzinfo=tz)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=tz)
    return (
        start.astimezone(timezone.utc).replace(tzinfo=None),
        end.astimezone(timezone.utc).replace(tzinfo=None),
    )


def _local_day(stored_utc: datetime) -> date:
    return stored_utc.replace(tzinfo=timezone.utc).astimezone(_tz()).date()


def _month_days(year: int, month: int) -> List[date]:
    return [date(year, month, d) for d in range(1, monthrange(year, month)[1] + 1)]


def available_months(db: Session, unit: str) -> List[Dict[str, str]]:
    """Every month from the first recruitment activity up to the current month, newest first."""
    today = today_local()
    first_walk_in = db.query(func.min(Candidate.created_at)).filter(Candidate.business_unit == unit).scalar()
    first_joining = (
        db.query(func.min(Candidate.joining_date))
        .filter(Candidate.business_unit == unit)
        .scalar()
    )
    starts = [today]
    if first_walk_in:
        starts.append(_local_day(first_walk_in))
    if first_joining:
        starts.append(first_joining)
    first = max(min(starts), date(EARLIEST_YEAR, 1, 1))

    months = []
    year, month = today.year, today.month
    while (year, month) >= (first.year, first.month):
        months.append({"value": month_key(year, month), "label": month_label(year, month)})
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return months


# ==================== Shared pieces ====================

def _joiners(db: Session, year: int, month: int, unit: str) -> List[Tuple[date, Optional[str]]]:
    """(joining date, department) for selected candidates whose joining date falls in the month."""
    days = _month_days(year, month)
    return (
        db.query(Candidate.joining_date, Candidate.department)
        .filter(
            Candidate.business_unit == unit,
            Candidate.stage == "selected",
            Candidate.joining_date >= days[0],
            Candidate.joining_date <= days[-1],
        )
        .all()
    )


def _leavers(db: Session, year: int, month: int, unit: str) -> List[date]:
    """Last working days of people who left this month (completed notice or absconded)."""
    days = _month_days(year, month)
    return [
        lwd
        for (lwd,) in db.query(EmployeeExit.last_working_day)
        .join(EmployeeProfile, EmployeeProfile.id == EmployeeExit.employee_profile_id)
        .filter(
            EmployeeProfile.business_unit == unit,
            EmployeeExit.status.in_([EXIT_COMPLETED, EXIT_ABSCONDED]),
            EmployeeExit.last_working_day >= days[0],
            EmployeeExit.last_working_day <= days[-1],
        )
    ]


def _header(year: int, month: int) -> dict:
    today = today_local()
    return {
        "month": month_key(year, month),
        "label": month_label(year, month),
        "timezone": settings.REPORTS_TIMEZONE,
        "today": today.isoformat(),
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }


def _bump(bucket: Dict[date, Set[int]], day: date, candidate_id: int) -> None:
    if day in bucket:
        bucket[day].add(candidate_id)


# ==================== Recruitment summary ====================

def recruitment_summary(db: Session, year: int, month: int, unit: str) -> dict:
    start, end = _utc_bounds(year, month)
    days = _month_days(year, month)
    today = today_local()
    unit_ids = select(Candidate.id).where(Candidate.business_unit == unit)
    # One set of candidate ids per figure per day, so nobody is counted twice
    figures: Dict[str, Dict[date, Set[int]]] = {key: {d: set() for d in days} for key, _ in RECRUITMENT_COLUMNS}
    interviews: Dict[date, int] = {d: 0 for d in days}

    # Walk-ins: the day the candidate was logged
    for cid, created_at in db.query(Candidate.id, Candidate.created_at).filter(
        Candidate.business_unit == unit,
        Candidate.created_at >= start,
        Candidate.created_at < end,
    ):
        _bump(figures["walkins"], _local_day(created_at), cid)

    # Interviews conducted: interview rounds (2+) that an interviewer actually worked on and that
    # were finished that day. Several rounds of one candidate on one day are several interviews.
    for (completed_at,) in db.query(CandidateEvaluation.completed_at).filter(
        CandidateEvaluation.candidate_id.in_(unit_ids),
        CandidateEvaluation.round_number >= FIRST_INTERVIEW_ROUND,
        CandidateEvaluation.status == "completed",
        CandidateEvaluation.interviewer_user_id.isnot(None),
        CandidateEvaluation.completed_at >= start,
        CandidateEvaluation.completed_at < end,
    ):
        day = _local_day(completed_at)
        if day in interviews:
            interviews[day] += 1

    # Selected / rejected: the day the decision was recorded in the hiring history
    for cid, action, created_at in db.query(
        CandidateAction.candidate_id, CandidateAction.action, CandidateAction.created_at
    ).filter(
        CandidateAction.candidate_id.in_(unit_ids),
        CandidateAction.action.in_(("SELECTED", "REJECTED")),
        CandidateAction.created_at >= start,
        CandidateAction.created_at < end,
    ):
        _bump(figures["selected" if action == "SELECTED" else "rejected"], _local_day(created_at), cid)
    # Decisions made before the history table existed: fall back to the candidate's last update
    with_history = db.query(CandidateAction.candidate_id).filter(
        CandidateAction.action.in_(("SELECTED", "REJECTED"))
    )
    for cid, stage, updated_at in db.query(Candidate.id, Candidate.stage, Candidate.updated_at).filter(
        Candidate.business_unit == unit,
        Candidate.stage.in_(("selected", "rejected")),
        Candidate.updated_at >= start,
        Candidate.updated_at < end,
        ~Candidate.id.in_(with_history),
    ):
        _bump(figures[stage], _local_day(updated_at), cid)

    # Joined: selected candidates whose joining date has arrived
    upcoming = 0
    joined_counts: Dict[date, int] = {d: 0 for d in days}
    for joining_date, _dept in _joiners(db, year, month, unit):
        if joining_date <= today:
            joined_counts[joining_date] += 1
        else:
            upcoming += 1

    rows = []
    totals = {key: 0 for key, _ in RECRUITMENT_COLUMNS}
    for d in days:
        counts = {
            "walkins": len(figures["walkins"][d]),
            "interviews": interviews[d],
            "selected": len(figures["selected"][d]),
            "rejected": len(figures["rejected"][d]),
            "joined": joined_counts[d],
        }
        for key, value in counts.items():
            totals[key] += value
        rows.append({"date": d.isoformat(), "future": d > today, **counts})

    return {
        **_header(year, month),
        "columns": [{"key": k, "label": label} for k, label in RECRUITMENT_COLUMNS],
        "days": rows,
        "totals": totals,
        "upcoming_joins": upcoming,
    }


# ==================== Department-wise onboarding ====================

def _department_columns(db: Session, seen: Iterable[str], unit: str) -> List[str]:
    """Active departments for this universe plus any other name that has joiners."""
    active = [
        name for (name,) in db.query(Department.department_name)
        .filter(
            Department.is_active.is_(True),
            or_(Department.business_unit == unit, Department.business_unit == BOTH),
        )
        .order_by(Department.department_name)
    ]
    extra = sorted({s for s in seen if s and s not in active and s != NO_DEPARTMENT})
    columns = active + extra
    if NO_DEPARTMENT in seen:
        columns.append(NO_DEPARTMENT)
    return columns


def onboarding_summary(db: Session, year: int, month: int, unit: str) -> dict:
    days = _month_days(year, month)
    today = today_local()
    # Close any resignations whose last working day has arrived so LEFT counts are current
    exit_service.close_finished(db, today)

    per_day: Dict[date, Dict[str, int]] = {d: {} for d in days}
    upcoming = 0
    for joining_date, department in _joiners(db, year, month, unit):
        if joining_date > today:
            upcoming += 1
            continue
        name = (department or "").strip() or NO_DEPARTMENT
        per_day[joining_date][name] = per_day[joining_date].get(name, 0) + 1

    left_per_day: Dict[date, int] = {d: 0 for d in days}
    for lwd in _leavers(db, year, month, unit):
        if lwd in left_per_day:
            left_per_day[lwd] += 1

    seen = {name for counts in per_day.values() for name in counts}
    columns = _department_columns(db, seen, unit)
    totals = {name: 0 for name in columns}
    left_total = 0
    rows = []
    for d in days:
        counts = {name: per_day[d].get(name, 0) for name in columns}
        for name, value in counts.items():
            totals[name] += value
        left = left_per_day[d]
        left_total += left
        rows.append({
            "date": d.isoformat(),
            "future": d > today,
            "counts": counts,
            "total": sum(counts.values()),
            "left": left,
        })

    return {
        **_header(year, month),
        "departments": columns,
        "days": rows,
        "totals": {"counts": totals, "total": sum(totals.values()), "left": left_total},
        "upcoming_joins": upcoming,
        "exits_tracked": True,
    }


# ==================== Excel export ====================

_TITLE_FONT = Font(bold=True, size=13)
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="0F172A")
_TOTAL_FILL = PatternFill("solid", fgColor="FEF3C7")
_BOLD = Font(bold=True)


def _put(ws, row: int, col: int, value, *, font=None, fill=None, number_format=None):
    cell = ws.cell(row=row, column=col, value=value)
    if isinstance(value, str):
        cell.data_type = "s"  # never let a department name or label be read as a formula
    if font:
        cell.font = font
    if fill:
        cell.fill = fill
    if number_format:
        cell.number_format = number_format
    return cell


def build_workbook(report: str, data: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = data["label"]

    if report == "recruitment":
        headers = ["Date"] + [c["label"] for c in data["columns"]]
        keys = [c["key"] for c in data["columns"]]
        body = [[row[k] for k in keys] for row in data["days"]]
        total = [data["totals"][k] for k in keys]
    else:
        headers = ["Date"] + data["departments"] + ["Total", "LEFT"]
        body = [
            [row["counts"][n] for n in data["departments"]] + [row["total"], row.get("left", 0)]
            for row in data["days"]
        ]
        total = (
            [data["totals"]["counts"][n] for n in data["departments"]]
            + [data["totals"]["total"], data["totals"].get("left", 0)]
        )

    _put(ws, 1, 1, f"{settings.COMPANY_NAME} — {REPORT_TITLES[report]}", font=_TITLE_FONT)
    _put(ws, 2, 1, f"{data['label']} · Generated {data['today']} ({data['timezone']})")

    header_row = 4
    for col, text in enumerate(headers, start=1):
        cell = _put(ws, header_row, col, text, font=_HEADER_FONT, fill=_HEADER_FILL)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    row_no = header_row
    for day, values in zip(data["days"], body):
        row_no += 1
        _put(ws, row_no, 1, date.fromisoformat(day["date"]), number_format="DD-MMM-YY")
        for col, value in enumerate(values, start=2):
            _put(ws, row_no, col, None if day["future"] else value)

    row_no += 1
    _put(ws, row_no, 1, "Monthly Total", font=_BOLD, fill=_TOTAL_FILL)
    for col, value in enumerate(total, start=2):
        _put(ws, row_no, col, value, font=_BOLD, fill=_TOTAL_FILL)

    notes = []
    if data.get("upcoming_joins"):
        notes.append(f"{data['upcoming_joins']} more selected candidate(s) are due to join later this month.")
    if report == "onboarding" and data.get("exits_tracked"):
        notes.append(
            "LEFT = people whose last working day falls on that date "
            "(notice completed or absconded)."
        )
    row_no += 1
    for note in notes:
        row_no += 1
        _put(ws, row_no, 1, note)

    ws.column_dimensions["A"].width = 16
    for col in range(2, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col)].width = max(12, min(28, len(headers[col - 1]) + 4))
    ws.freeze_panes = ws.cell(row=header_row + 1, column=2)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def export_filename(report: str, month: str) -> str:
    company = re.sub(r"[^A-Za-z0-9]+", "-", settings.COMPANY_NAME).strip("-") or "HR"
    title = REPORT_TITLES[report].replace(" Report", "").replace(" ", "-")
    return f"{company}-{title}-{month}.xlsx"
