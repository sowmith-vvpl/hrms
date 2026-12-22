"""Annual appraisal business rules."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.dates import today_local
from app.models.annual_appraisal import AnnualAppraisal, AnnualAppraisalConfig
from app.models.employee_profile import EmployeeProfile
from app.models.user import User

AREAS = (
    "job_knowledge",
    "quality",
    "productivity",
    "planning",
    "reliability",
    "initiative",
    "self_development",
)
DEFAULT_LABEL = "Annual Appraisal 2026"
# Empty dates keep the window open until HR sets a start and end.
DEFAULT_START = None
DEFAULT_END = None


class AppraisalError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _empty_form() -> dict:
    return {
        "ratings": {
            key: {
                "employee_rating": None,
                "achievements": "",
                "manager_rating": None,
                "manager_remarks": "",
            }
            for key in AREAS
        },
        "employee_overall_rating": None,
        "employee_overall_justification": "",
        "manager_overall_rating": None,
        "manager_overall_remarks": "",
        "management_overall_rating": None,
        "management_overall_remarks": "",
        "accomplishments_employee": ["", "", "", ""],
        "improvements_employee": ["", "", "", ""],
        "actions_employee": ["", "", "", ""],
        "goals_employee": ["", "", "", ""],
        "accomplishments_manager": "",
        "improvements_manager": "",
        "actions_manager": "",
        "goals_manager": "",
    }


def _merge_form(current: Optional[dict], patch: Optional[dict]) -> dict:
    base = deepcopy(_empty_form())
    if isinstance(current, dict):
        base.update({k: v for k, v in current.items() if k != "ratings"})
        ratings = current.get("ratings") if isinstance(current.get("ratings"), dict) else {}
        for key in AREAS:
            if isinstance(ratings.get(key), dict):
                base["ratings"][key].update(ratings[key])
    if not isinstance(patch, dict):
        return base
    for key, value in patch.items():
        if key == "ratings" and isinstance(value, dict):
            for area in AREAS:
                if isinstance(value.get(area), dict):
                    base["ratings"][area].update(value[area])
        elif key in base:
            base[key] = value
    for list_key in (
        "accomplishments_employee",
        "improvements_employee",
        "actions_employee",
        "goals_employee",
    ):
        items = list(base.get(list_key) or [])
        while len(items) < 4:
            items.append("")
        base[list_key] = [str(x or "") for x in items[:4]]
    return base


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def profile_for_user(db: Session, user: Optional[User]) -> Optional[EmployeeProfile]:
    if not user or not user.employee_id:
        return None
    return (
        db.query(EmployeeProfile)
        .filter(EmployeeProfile.employee_id == user.employee_id)
        .first()
    )


def link_reason(db: Session, user: User, unit: str) -> Optional[str]:
    if not user.employee_id:
        return "no_employee_id"
    profile = profile_for_user(db, user)
    if not profile:
        return "no_directory_record"
    if profile.business_unit != unit:
        return "other_universe"
    return None


def get_config(db: Session, unit: str) -> AnnualAppraisalConfig:
    row = db.query(AnnualAppraisalConfig).filter(AnnualAppraisalConfig.business_unit == unit).first()
    if row:
        return row
    row = AnnualAppraisalConfig(
        business_unit=unit,
        start_date=DEFAULT_START,
        end_date=DEFAULT_END,
        label=DEFAULT_LABEL,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def window_payload(cfg: AnnualAppraisalConfig) -> dict:
    today = today_local()
    start = cfg.start_date
    end = cfg.end_date
    open_ = True
    if start and today < start:
        open_ = False
    if end and today > end:
        open_ = False
    return {
        "startDate": start.isoformat() if start else "",
        "endDate": end.isoformat() if end else "",
        "label": cfg.label or DEFAULT_LABEL,
        "open": open_,
    }


def set_window(db: Session, unit: str, start: Optional[str], end: Optional[str], label: Optional[str]) -> dict:
    cfg = get_config(db, unit)
    cfg.start_date = date.fromisoformat(start) if start else None
    cfg.end_date = date.fromisoformat(end) if end else None
    if label and label.strip():
        cfg.label = label.strip()
    db.commit()
    db.refresh(cfg)
    return window_payload(cfg)


def _get_or_create(db: Session, profile: EmployeeProfile, cycle: str) -> AnnualAppraisal:
    row = (
        db.query(AnnualAppraisal)
        .filter(
            AnnualAppraisal.employee_profile_id == profile.id,
            AnnualAppraisal.cycle_label == cycle,
        )
        .first()
    )
    if row:
        return row
    row = AnnualAppraisal(
        employee_profile_id=profile.id,
        employee_id=profile.employee_id,
        employee_name=profile.full_name,
        department=profile.department,
        designation=profile.designation,
        business_unit=profile.business_unit,
        cycle_label=cycle,
        status="draft",
        form=_empty_form(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _blank_appraisal(profile: EmployeeProfile, cycle: str) -> dict:
    return {
        "id": None,
        "employee_profile_id": profile.id,
        "employee_id": profile.employee_id,
        "employee_name": profile.full_name,
        "department": profile.department,
        "designation": profile.designation,
        "status": "not_started",
        "released_to_employee": False,
        "form": _empty_form(),
        "employee_submitted_at": None,
        "manager_reviewed_at": None,
        "finalized_at": None,
        "cycle_label": cycle,
    }


def public_appraisal(row: AnnualAppraisal, *, hide_manager: bool) -> dict:
    form = _merge_form(row.form, None)
    if hide_manager:
        for area in AREAS:
            form["ratings"][area]["manager_rating"] = None
            form["ratings"][area]["manager_remarks"] = ""
        form["manager_overall_rating"] = None
        form["manager_overall_remarks"] = ""
        form["management_overall_rating"] = None
        form["management_overall_remarks"] = ""
        form["accomplishments_manager"] = ""
        form["improvements_manager"] = ""
        form["actions_manager"] = ""
        form["goals_manager"] = ""
    return {
        "id": row.id,
        "employee_profile_id": row.employee_profile_id,
        "employee_id": row.employee_id,
        "employee_name": row.employee_name,
        "department": row.department,
        "designation": row.designation,
        "status": row.status,
        "released_to_employee": row.released_to_employee,
        "form": form,
        "employee_submitted_at": _iso(row.employee_submitted_at),
        "manager_reviewed_at": _iso(row.manager_reviewed_at),
        "finalized_at": _iso(row.finalized_at),
        "cycle_label": row.cycle_label,
    }


def _validate_employee_submit(form: dict) -> None:
    for area in AREAS:
        block = form["ratings"][area]
        if not block.get("employee_rating"):
            raise AppraisalError("Rate every assessment area before submitting")
        if not str(block.get("achievements") or "").strip():
            raise AppraisalError("Add achievements for every assessment area")
    if not form.get("employee_overall_rating"):
        raise AppraisalError("Choose an overall rating")
    if not str(form.get("employee_overall_justification") or "").strip():
        raise AppraisalError("Add an overall justification")
    if not str((form.get("accomplishments_employee") or [""])[0]).strip():
        raise AppraisalError("Fill at least one noteworthy accomplishment")
    if not str((form.get("improvements_employee") or [""])[0]).strip():
        raise AppraisalError("Fill at least one area requiring improvement")
    if not str((form.get("actions_employee") or [""])[0]).strip():
        raise AppraisalError("Fill at least one action taken to improve")
    if not str((form.get("goals_employee") or [""])[0]).strip():
        raise AppraisalError("Fill at least one development goal")


def _validate_manager_submit(form: dict) -> None:
    for area in AREAS:
        block = form["ratings"][area]
        if not block.get("manager_rating"):
            raise AppraisalError("Rate every area as manager before submitting")
        if not str(block.get("manager_remarks") or "").strip():
            raise AppraisalError("Add manager remarks for every area")
    if not form.get("manager_overall_rating"):
        raise AppraisalError("Choose a manager overall rating")
    if not str(form.get("manager_overall_remarks") or "").strip():
        raise AppraisalError("Add manager overall remarks")


def save_employee(db: Session, user: User, unit: str, patch: dict, submit: bool) -> dict:
    reason = link_reason(db, user, unit)
    if reason == "no_employee_id":
        raise AppraisalError("Your login has no Employee ID. Ask HR to link it on your staff account.", 403)
    if reason == "no_directory_record":
        raise AppraisalError("No Employee Directory record matches your Employee ID.", 403)
    if reason == "other_universe":
        raise AppraisalError("Your employee record belongs to the other business unit.", 403)
    profile = profile_for_user(db, user)
    cfg = get_config(db, unit)
    window = window_payload(cfg)
    if not window["open"]:
        raise AppraisalError("The appraisal window is closed", 403)
    row = _get_or_create(db, profile, cfg.label)
    if row.status != "draft":
        raise AppraisalError("Your appraisal is already submitted")
    row.form = _merge_form(row.form, patch)
    flag_modified(row, "form")
    if submit:
        _validate_employee_submit(row.form)
        row.status = "submitted"
        row.employee_submitted_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return public_appraisal(row, hide_manager=not row.released_to_employee)


def my_appraisal(db: Session, user: User, unit: str) -> dict:
    profile = profile_for_user(db, user)
    cfg = get_config(db, unit)
    window = window_payload(cfg)
    reason = link_reason(db, user, unit)
    if reason:
        return {"profile": None, "window": window, "appraisal": None, "reason": reason}
    row = (
        db.query(AnnualAppraisal)
        .filter(
            AnnualAppraisal.employee_profile_id == profile.id,
            AnnualAppraisal.cycle_label == cfg.label,
        )
        .first()
    )
    manager = None
    if profile.reports_to_id:
        mgr = db.query(EmployeeProfile).filter(EmployeeProfile.id == profile.reports_to_id).first()
        if mgr:
            manager = {"id": mgr.id, "full_name": mgr.full_name, "employee_id": mgr.employee_id}
    previous = (
        db.query(AnnualAppraisal)
        .filter(
            AnnualAppraisal.employee_profile_id == profile.id,
            AnnualAppraisal.status == "finalized",
            AnnualAppraisal.cycle_label != cfg.label,
        )
        .order_by(AnnualAppraisal.finalized_at.desc())
        .first()
    )
    return {
        "profile": {
            "id": profile.id,
            "employee_id": profile.employee_id,
            "full_name": profile.full_name,
            "department": profile.department,
            "designation": profile.designation,
            "date_of_joining": profile.date_of_joining.isoformat() if profile.date_of_joining else None,
            "manager": manager,
            "previous_appraisal": previous.finalized_at.date().isoformat() if previous and previous.finalized_at else None,
        },
        "window": window,
        "appraisal": public_appraisal(row, hide_manager=not row.released_to_employee) if row else _blank_appraisal(profile, cfg.label),
        "reason": None,
    }


def _team_query(db: Session, user: User, unit: str, manage: bool):
    q = db.query(EmployeeProfile).filter(EmployeeProfile.business_unit == unit)
    if manage:
        return q
    me = profile_for_user(db, user)
    if not me:
        return q.filter(EmployeeProfile.id == -1)
    return q.filter(EmployeeProfile.reports_to_id == me.id)


def list_team(db: Session, user: Optional[User], unit: str, manage: bool) -> List[dict]:
    cfg = get_config(db, unit)
    people = _team_query(db, user, unit, manage).order_by(EmployeeProfile.full_name).all()
    rows = {
        r.employee_profile_id: r
        for r in db.query(AnnualAppraisal).filter(
            AnnualAppraisal.business_unit == unit,
            AnnualAppraisal.cycle_label == cfg.label,
        )
    }
    out = []
    for p in people:
        appraisal = rows.get(p.id)
        out.append({
            "employee_profile_id": p.id,
            "employee_id": p.employee_id,
            "full_name": p.full_name,
            "department": p.department,
            "designation": p.designation,
            "reports_to_id": p.reports_to_id,
            "is_active": p.is_active,
            "status": appraisal.status if appraisal else "not_started",
            "released_to_employee": bool(appraisal.released_to_employee) if appraisal else False,
        })
    return out


def get_for_review(db: Session, user: User, unit: str, profile_id: int, manage: bool) -> dict:
    profile = (
        db.query(EmployeeProfile)
        .filter(EmployeeProfile.id == profile_id, EmployeeProfile.business_unit == unit)
        .first()
    )
    if not profile:
        raise AppraisalError("Employee not found", 404)
    if not manage:
        me = profile_for_user(db, user)
        if not me or profile.reports_to_id != me.id:
            raise AppraisalError("You can review only your reportees", 403)
    cfg = get_config(db, unit)
    row = (
        db.query(AnnualAppraisal)
        .filter(
            AnnualAppraisal.employee_profile_id == profile.id,
            AnnualAppraisal.cycle_label == cfg.label,
        )
        .first()
    )
    return {
        "profile": {
            "id": profile.id,
            "employee_id": profile.employee_id,
            "full_name": profile.full_name,
            "department": profile.department,
            "designation": profile.designation,
            "date_of_joining": profile.date_of_joining.isoformat() if profile.date_of_joining else None,
        },
        "window": window_payload(cfg),
        "appraisal": public_appraisal(row, hide_manager=False) if row else _blank_appraisal(profile, cfg.label),
    }


def save_manager(db: Session, user: User, unit: str, profile_id: int, patch: dict, submit: bool, manage: bool) -> dict:
    data = get_for_review(db, user, unit, profile_id, manage)
    status = data["appraisal"]["status"]
    if status not in ("submitted", "manager_reviewed") and not manage:
        raise AppraisalError("This appraisal is not ready for manager review")
    if status == "finalized":
        raise AppraisalError("This appraisal is already finalized")
    profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == profile_id).first()
    row = _get_or_create(db, profile, data["appraisal"]["cycle_label"])
    row.form = _merge_form(row.form, patch)
    flag_modified(row, "form")
    if submit:
        _validate_manager_submit(row.form)
        row.status = "manager_reviewed"
        row.manager_reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return public_appraisal(row, hide_manager=False)


def finalize(db: Session, unit: str, profile_id: int, patch: dict) -> dict:
    cfg = get_config(db, unit)
    profile = (
        db.query(EmployeeProfile)
        .filter(EmployeeProfile.id == profile_id, EmployeeProfile.business_unit == unit)
        .first()
    )
    if not profile:
        raise AppraisalError("Employee not found", 404)
    row = (
        db.query(AnnualAppraisal)
        .filter(
            AnnualAppraisal.employee_profile_id == profile.id,
            AnnualAppraisal.cycle_label == cfg.label,
        )
        .first()
    )
    if not row or row.status not in ("submitted", "manager_reviewed"):
        raise AppraisalError("Finalize after the employee or manager has submitted")
    row.form = _merge_form(row.form, patch)
    flag_modified(row, "form")
    form = row.form
    if not form.get("management_overall_rating"):
        raise AppraisalError("Choose a management overall rating")
    if not str(form.get("management_overall_remarks") or "").strip():
        raise AppraisalError("Add management remarks")
    row.status = "finalized"
    row.finalized_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return public_appraisal(row, hide_manager=False)


def set_release(db: Session, user: User, unit: str, profile_id: int, released: bool, manage: bool) -> dict:
    data = get_for_review(db, user, unit, profile_id, manage)
    if not data["appraisal"].get("id"):
        raise AppraisalError("There is no appraisal to release yet")
    row = db.query(AnnualAppraisal).filter(AnnualAppraisal.id == data["appraisal"]["id"]).first()
    if not row:
        raise AppraisalError("There is no appraisal to release yet")
    row.released_to_employee = bool(released)
    db.commit()
    db.refresh(row)
    return public_appraisal(row, hide_manager=False)


def release_all(db: Session, unit: str) -> int:
    cfg = get_config(db, unit)
    rows = (
        db.query(AnnualAppraisal)
        .filter(
            AnnualAppraisal.business_unit == unit,
            AnnualAppraisal.cycle_label == cfg.label,
            AnnualAppraisal.status.in_(("manager_reviewed", "finalized")),
        )
        .all()
    )
    for row in rows:
        row.released_to_employee = True
    db.commit()
    return len(rows)


def monitor(db: Session, unit: str) -> Dict[str, Any]:
    people = list_team(db, None, unit, True)
    statuses = [p["status"] for p in people]
    return {
        "window": window_payload(get_config(db, unit)),
        "people": people,
        "stats": {
            "total": len(people),
            "not_started": statuses.count("not_started"),
            "draft": statuses.count("draft"),
            "submitted": statuses.count("submitted"),
            "manager_reviewed": statuses.count("manager_reviewed"),
            "finalized": statuses.count("finalized"),
        },
    }
