"""Employee Directory: tenure calculation and the shapes sent to the screen."""

from datetime import date
from typing import Dict, Optional

from app.models.employee_exit import EmployeeExit
from app.models.employee_profile import EmployeeProfile
from app.services import exit_service


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def tenure(joined: date, today: date) -> Dict[str, object]:
    """How long the person has worked here, in whole months: {started, years, months, label}."""
    if joined > today:
        return {"started": False, "years": 0, "months": 0, "label": "Not joined yet"}
    months_total = (today.year - joined.year) * 12 + (today.month - joined.month)
    if today.day < joined.day:
        months_total -= 1
    years, months = divmod(max(months_total, 0), 12)
    if years and months:
        label = f"{_plural(years, 'year')} {_plural(months, 'month')}"
    elif years:
        label = _plural(years, "year")
    elif months:
        label = _plural(months, "month")
    else:
        label = "Less than a month"
    return {"started": True, "years": years, "months": months, "label": label}


def summary(profile: EmployeeProfile, today: date, exit_row: Optional[EmployeeExit] = None, *, show_exit: bool = False) -> dict:
    """What the directory list needs. No personal details and no salary.

    Experience stops counting on the last working day for someone who has left. The resignation
    itself is only included for people allowed to see it (`show_exit`).
    """
    data = {
        "id": profile.id,
        "employee_id": profile.employee_id,
        "full_name": profile.full_name,
        "designation": profile.designation,
        "department": profile.department,
        "business_unit": getattr(profile, "business_unit", None) or "operations",
        "date_of_joining": profile.date_of_joining.isoformat(),
        "company_phone": profile.company_phone,
        "is_active": bool(profile.is_active),
        "tenure": tenure(profile.date_of_joining, exit_service.tenure_end(profile, exit_row, today)),
    }
    if show_exit:
        data["exit"] = exit_service.short(exit_row, today) if exit_row is not None else None
    return data


def detail(
    profile: EmployeeProfile,
    today: date,
    *,
    can_view_ctc: bool,
    access: Dict[str, bool],
    exit_row: Optional[EmployeeExit] = None,
    exit_info: Optional[dict] = None,
    show_exit: bool = False,
    reports_to: Optional[dict] = None,
) -> dict:
    """The full record. CTC and the resignation are only included for people allowed to see them."""
    data = summary(profile, today, exit_row, show_exit=False)
    data.update({
        "contact_number": profile.contact_number,
        "alt_contact_number": profile.alt_contact_number,
        "gender": profile.gender,
        "languages": profile.languages or [],
        "languages_count": len(profile.languages or []),
        "reports_to_id": profile.reports_to_id,
        "reports_to": reports_to,
        "created_by_name": profile.created_by_name,
        "created_at": profile.created_at.isoformat() + "Z" if profile.created_at else None,
        "updated_at": profile.updated_at.isoformat() + "Z" if profile.updated_at else None,
        "ctc_visible": can_view_ctc,
        "current_ctc": profile.current_ctc if can_view_ctc else None,
        "access": access,
    })
    if show_exit:
        data["exit"] = exit_info
    return data
