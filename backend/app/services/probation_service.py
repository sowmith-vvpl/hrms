"""Probation onboarding and self / manager appraisals."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.dates import today_local
from app.models.employee_profile import EmployeeProfile
from app.models.probation import (
    PROBATION_DURATIONS,
    PROBATION_TYPES,
    ProbationAppraisal,
    ProbationRecord,
)
from app.models.user import User
from app.services.annual_appraisal_service import link_reason, profile_for_user

EMPLOYEE_KEYS = (
    "sec_a_key_resp",
    "sec_a_comp_proj",
    "sec_a_meas_impact",
    "sec_a_skills_imp",
    "sec_a_challenges",
    "sec_b_tech_learned",
    "sec_b_feedback_applied",
    "sec_b_top_3_learned",
    "sec_c_collaboration",
    "sec_c_comm_rating",
    "sec_c_initiative",
    "sec_d_imp_areas",
    "sec_d_continue_interest",
    "sec_d_future_roles",
)
MANAGER_KEYS = (
    "mgr_sec_a_key_resp",
    "mgr_sec_a_comp_proj",
    "mgr_sec_a_meas_impact",
    "mgr_sec_a_skills_imp",
    "mgr_sec_a_challenges",
    "mgr_sec_a_supervision",
    "mgr_sec_b_tech_learned",
    "mgr_sec_b_feedback_applied",
    "mgr_sec_b_top_3_learned",
    "mgr_sec_c_collaboration",
    "mgr_sec_c_comm_rating",
    "mgr_sec_c_initiative",
    "mgr_sec_c_professionalism",
    "mgr_sec_c_feedback",
    "mgr_sec_d_imp_areas",
    "mgr_sec_d_continue_interest",
    "mgr_sec_d_future_roles",
    "mgr_sec_d_recommend",
    "mgr_sec_d_conversion",
    "mgr_sec_d_comments",
)


class ProbationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _blank_answers() -> dict:
    data = {k: "" for k in EMPLOYEE_KEYS}
    data["sec_c_comm_rating"] = "5"
    data["sec_d_continue_interest"] = "Yes"
    return data


def _blank_manager() -> dict:
    data = {k: "" for k in MANAGER_KEYS}
    data["mgr_sec_c_comm_rating"] = "5"
    data["mgr_sec_d_continue_interest"] = "Yes"
    data["mgr_sec_a_supervision"] = "Moderate"
    return data


def _merge(base: dict, patch: Optional[dict], allowed) -> dict:
    out = dict(base)
    if isinstance(patch, dict):
        for key in allowed:
            if key in patch:
                out[key] = "" if patch[key] is None else str(patch[key])
    return out


def _iso_date(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value else None


def _days_left(end: Optional[date]) -> Optional[int]:
    if not end:
        return None
    return (end - today_local()).days


def record_public(row: ProbationRecord, appraisal: Optional[ProbationAppraisal] = None) -> dict:
    return {
        "id": row.id,
        "employee_profile_id": row.employee_profile_id,
        "employee_id": row.employee_id,
        "full_name": row.employee_name,
        "department": row.department,
        "designation": row.designation,
        "staff_type": row.staff_type,
        "joining_date": _iso_date(row.joining_date),
        "probation_start_date": _iso_date(row.probation_start_date),
        "probation_duration_days": row.probation_duration_days,
        "probation_end_date": _iso_date(row.probation_end_date),
        "days_remaining": _days_left(row.probation_end_date),
        "is_active": row.is_active,
        "appraisal_status": appraisal.status if appraisal else "not_started",
    }


def appraisal_public(row: ProbationAppraisal) -> dict:
    return {
        "id": row.id,
        "status": row.status,
        "employee_answers": _merge(_blank_answers(), row.employee_answers, EMPLOYEE_KEYS),
        "manager_feedback": _merge(_blank_manager(), row.manager_feedback, MANAGER_KEYS),
        "employee_submitted_at": row.employee_submitted_at.isoformat() if row.employee_submitted_at else None,
        "manager_reviewed_at": row.manager_reviewed_at.isoformat() if row.manager_reviewed_at else None,
    }


def _get_appraisal(db: Session, record: ProbationRecord) -> ProbationAppraisal:
    row = db.query(ProbationAppraisal).filter(ProbationAppraisal.probation_record_id == record.id).first()
    if row:
        return row
    row = ProbationAppraisal(
        probation_record_id=record.id,
        employee_profile_id=record.employee_profile_id,
        business_unit=record.business_unit,
        status="draft",
        employee_answers=_blank_answers(),
        manager_feedback=_blank_manager(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def directory_options(db: Session, unit: str) -> List[dict]:
    taken = {r.employee_profile_id for r in db.query(ProbationRecord.employee_profile_id).all()}
    people = (
        db.query(EmployeeProfile)
        .filter(EmployeeProfile.business_unit == unit, EmployeeProfile.is_active.is_(True))
        .order_by(EmployeeProfile.full_name)
        .all()
    )
    return [
        {
            "id": p.id,
            "employee_id": p.employee_id,
            "full_name": p.full_name,
            "department": p.department,
            "designation": p.designation,
            "date_of_joining": p.date_of_joining.isoformat() if p.date_of_joining else None,
            "already_onboarded": p.id in taken,
        }
        for p in people
    ]


def _end_date(start: Optional[date], days: int) -> Optional[date]:
    if not start:
        return None
    return start + timedelta(days=days)


def onboard(db: Session, unit: str, payload: dict) -> dict:
    profile = (
        db.query(EmployeeProfile)
        .filter(
            EmployeeProfile.id == payload["employee_profile_id"],
            EmployeeProfile.business_unit == unit,
        )
        .first()
    )
    if not profile:
        raise ProbationError("Choose an employee from this universe", 404)
    existing = db.query(ProbationRecord).filter(ProbationRecord.employee_profile_id == profile.id).first()
    if existing:
        raise ProbationError("This employee is already on the probation register")
    staff_type = payload.get("staff_type") or "Employee"
    if staff_type not in PROBATION_TYPES:
        raise ProbationError("Type must be Employee or Intern")
    days = int(payload.get("probation_duration_days") or 30)
    if days not in PROBATION_DURATIONS:
        raise ProbationError("Duration must be 15, 30, 60, 75 or 90 days")
    start = date.fromisoformat(payload["probation_start_date"]) if payload.get("probation_start_date") else profile.date_of_joining
    joining = date.fromisoformat(payload["joining_date"]) if payload.get("joining_date") else profile.date_of_joining
    row = ProbationRecord(
        employee_profile_id=profile.id,
        employee_id=profile.employee_id,
        employee_name=profile.full_name,
        department=profile.department,
        designation=profile.designation,
        business_unit=unit,
        staff_type=staff_type,
        joining_date=joining,
        probation_start_date=start,
        probation_duration_days=days,
        probation_end_date=_end_date(start, days),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    appraisal = _get_appraisal(db, row)
    return record_public(row, appraisal)


def update_record(db: Session, unit: str, record_id: int, payload: dict) -> dict:
    row = (
        db.query(ProbationRecord)
        .filter(ProbationRecord.id == record_id, ProbationRecord.business_unit == unit)
        .first()
    )
    if not row:
        raise ProbationError("Probation record not found", 404)
    if "staff_type" in payload and payload["staff_type"] in PROBATION_TYPES:
        row.staff_type = payload["staff_type"]
    if payload.get("joining_date"):
        row.joining_date = date.fromisoformat(payload["joining_date"])
    if payload.get("probation_start_date"):
        row.probation_start_date = date.fromisoformat(payload["probation_start_date"])
    if payload.get("probation_duration_days"):
        days = int(payload["probation_duration_days"])
        if days not in PROBATION_DURATIONS:
            raise ProbationError("Duration must be 15, 30, 60, 75 or 90 days")
        row.probation_duration_days = days
    row.probation_end_date = _end_date(row.probation_start_date, row.probation_duration_days)
    if "is_active" in payload:
        row.is_active = bool(payload["is_active"])
    db.commit()
    db.refresh(row)
    appraisal = db.query(ProbationAppraisal).filter(ProbationAppraisal.probation_record_id == row.id).first()
    return record_public(row, appraisal)


def list_records(db: Session, unit: str) -> List[dict]:
    rows = (
        db.query(ProbationRecord)
        .filter(ProbationRecord.business_unit == unit)
        .order_by(ProbationRecord.employee_name)
        .all()
    )
    appraisals = {
        a.probation_record_id: a
        for a in db.query(ProbationAppraisal).filter(ProbationAppraisal.business_unit == unit)
    }
    return [record_public(r, appraisals.get(r.id)) for r in rows]


def dashboard(db: Session, unit: str) -> dict:
    people = list_records(db, unit)
    return {
        "people": people,
        "stats": {
            "total": len(people),
            "active": sum(1 for p in people if p["is_active"]),
            "interns": sum(1 for p in people if p["staff_type"] == "Intern"),
            "employees": sum(1 for p in people if p["staff_type"] == "Employee"),
            "ending_soon": sum(1 for p in people if p["days_remaining"] is not None and 0 <= p["days_remaining"] <= 15),
            "submitted": sum(1 for p in people if p["appraisal_status"] == "submitted"),
            "finalized": sum(1 for p in people if p["appraisal_status"] == "finalized"),
        },
    }


def _blank_appraisal_public() -> dict:
    return {
        "id": None,
        "status": "draft",
        "employee_answers": _blank_answers(),
        "manager_feedback": _blank_manager(),
        "employee_submitted_at": None,
        "manager_reviewed_at": None,
    }


def my_probation(db: Session, user: User, unit: str) -> dict:
    reason = link_reason(db, user, unit)
    if reason:
        return {"record": None, "appraisal": None, "reason": reason}
    profile = profile_for_user(db, user)
    row = (
        db.query(ProbationRecord)
        .filter(ProbationRecord.employee_profile_id == profile.id, ProbationRecord.business_unit == unit)
        .first()
    )
    if not row:
        return {"record": None, "appraisal": None, "reason": "not_on_register"}
    appraisal = db.query(ProbationAppraisal).filter(ProbationAppraisal.probation_record_id == row.id).first()
    public = appraisal_public(appraisal) if appraisal else _blank_appraisal_public()
    return {"record": record_public(row, appraisal), "appraisal": public, "reason": None}


def save_self(db: Session, user: User, unit: str, patch: dict, submit: bool) -> dict:
    data = my_probation(db, user, unit)
    if data.get("reason") == "no_employee_id":
        raise ProbationError("Your login has no Employee ID. Ask HR to link it on your staff account.", 403)
    if data.get("reason") == "no_directory_record":
        raise ProbationError("No Employee Directory record matches your Employee ID.", 403)
    if data.get("reason") == "other_universe":
        raise ProbationError("Your employee record belongs to the other business unit.", 403)
    if not data["record"]:
        raise ProbationError("You are not on the probation register", 403)
    if not data["record"]["is_active"]:
        raise ProbationError("This probation record is inactive", 403)
    record = db.query(ProbationRecord).filter(ProbationRecord.id == data["record"]["id"]).first()
    appraisal = _get_appraisal(db, record)
    if appraisal.status != "draft":
        raise ProbationError("Your probation form is already submitted")
    answers = _merge(_blank_answers(), appraisal.employee_answers, EMPLOYEE_KEYS)
    answers = _merge(answers, patch, EMPLOYEE_KEYS)
    if submit:
        missing = [k for k in EMPLOYEE_KEYS if not str(answers.get(k) or "").strip()]
        if missing:
            raise ProbationError("Fill every probation question before submitting")
        appraisal.status = "submitted"
        appraisal.employee_submitted_at = datetime.utcnow()
    appraisal.employee_answers = answers
    flag_modified(appraisal, "employee_answers")
    db.commit()
    db.refresh(appraisal)
    return appraisal_public(appraisal)


def _can_review(db: Session, user: User, record: ProbationRecord, manage: bool) -> None:
    if manage:
        return
    me = profile_for_user(db, user)
    profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == record.employee_profile_id).first()
    if not me or not profile or profile.reports_to_id != me.id:
        raise ProbationError("You can review only your reportees", 403)


def review_list(db: Session, user: User, unit: str, manage: bool) -> List[dict]:
    records = (
        db.query(ProbationRecord)
        .filter(ProbationRecord.business_unit == unit, ProbationRecord.is_active.is_(True))
        .all()
    )
    out = []
    for record in records:
        try:
            _can_review(db, user, record, manage)
        except ProbationError:
            continue
        appraisal = db.query(ProbationAppraisal).filter(ProbationAppraisal.probation_record_id == record.id).first()
        out.append(record_public(record, appraisal))
    return out


def get_review(db: Session, user: User, unit: str, record_id: int, manage: bool) -> dict:
    record = (
        db.query(ProbationRecord)
        .filter(ProbationRecord.id == record_id, ProbationRecord.business_unit == unit)
        .first()
    )
    if not record:
        raise ProbationError("Probation record not found", 404)
    _can_review(db, user, record, manage)
    appraisal = db.query(ProbationAppraisal).filter(ProbationAppraisal.probation_record_id == record.id).first()
    return {
        "record": record_public(record, appraisal),
        "appraisal": appraisal_public(appraisal) if appraisal else _blank_appraisal_public(),
    }


def save_review(db: Session, user: User, unit: str, record_id: int, patch: dict, submit: bool, manage: bool) -> dict:
    data = get_review(db, user, unit, record_id, manage)
    if data["appraisal"]["status"] not in ("submitted", "finalized") and not manage:
        raise ProbationError("The employee has not submitted yet")
    if data["appraisal"]["status"] == "finalized" and not manage:
        raise ProbationError("This review is already finalized")
    record = db.query(ProbationRecord).filter(ProbationRecord.id == record_id).first()
    appraisal = _get_appraisal(db, record)
    feedback = _merge(_blank_manager(), appraisal.manager_feedback, MANAGER_KEYS)
    feedback = _merge(feedback, patch, MANAGER_KEYS)
    if submit:
        appraisal.status = "finalized"
        appraisal.manager_reviewed_at = datetime.utcnow()
    appraisal.manager_feedback = feedback
    flag_modified(appraisal, "manager_feedback")
    db.commit()
    db.refresh(appraisal)
    return appraisal_public(appraisal)
