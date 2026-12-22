"""One path from a selected candidate to the directory, probation, assets, and exit."""

from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.core.dates import today_local
from app.models.annual_appraisal import AnnualAppraisal
from app.models.asset import AssetHandover
from app.models.candidate import Candidate
from app.models.employee_profile import EmployeeProfile
from app.models.probation import ProbationRecord

RECENT_JOINER_DAYS = 60


def _digits(value: Optional[str]) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _profile_index(profiles: list[EmployeeProfile]) -> dict:
    index = {}
    for profile in profiles:
        key = _digits(profile.contact_number)
        if not key:
            continue
        current = index.get(key)
        if current is None or (profile.is_active and not current.is_active):
            index[key] = profile
    return index


def _step(candidate_joining: Optional[date], profile: Optional[EmployeeProfile], probation: Optional[ProbationRecord], today: date) -> str:
    if profile is not None and not profile.is_active:
        return "left"
    if probation is not None:
        return "probation"
    if profile is not None:
        return "directory"
    if candidate_joining and candidate_joining > today:
        return "waiting"
    return "add_to_directory"


def joiner_rows(db: Session, unit: str, include_contact: bool = False) -> list[dict]:
    """Selected candidates and recent directory joiners in this universe, with the next lifecycle step."""
    today = today_local()
    profiles = db.query(EmployeeProfile).filter(EmployeeProfile.business_unit == unit).all()
    by_phone = _profile_index(profiles)
    probation_by_profile = {
        row.employee_profile_id: row
        for row in db.query(ProbationRecord).filter(ProbationRecord.business_unit == unit).all()
    }
    asset_counts = {}
    for profile_id, in db.query(AssetHandover.employee_profile_id).filter(AssetHandover.status == "assigned").all():
        asset_counts[profile_id] = asset_counts.get(profile_id, 0) + 1

    rows = []
    matched_profile_ids = set()
    candidates = (
        db.query(Candidate)
        .filter(Candidate.business_unit == unit, Candidate.stage == "selected")
        .order_by(Candidate.joining_date.is_(None), Candidate.joining_date, Candidate.full_name)
        .all()
    )
    for candidate in candidates:
        profile = by_phone.get(_digits(candidate.phone))
        probation = probation_by_profile.get(profile.id) if profile else None
        if profile:
            matched_profile_ids.add(profile.id)
        rows.append({
            "key": f"candidate-{candidate.id}",
            "source": "recruitment",
            "candidate_id": candidate.id,
            "reference_no": candidate.reference_no,
            "full_name": candidate.full_name,
            "contact_number": candidate.phone if include_contact else None,
            "department": candidate.department,
            "designation": candidate.position,
            "joining_date": candidate.joining_date.isoformat() if candidate.joining_date else None,
            "languages": candidate.languages or [],
            "employee_profile_id": profile.id if profile else None,
            "employee_id": profile.employee_id if profile else None,
            "staff_type": probation.staff_type if probation else None,
            "probation_end_date": probation.probation_end_date.isoformat() if probation and probation.probation_end_date else None,
            "assets_assigned": asset_counts.get(profile.id, 0) if profile else 0,
            "step": _step(candidate.joining_date, profile, probation, today),
        })

    recent_from = today - timedelta(days=RECENT_JOINER_DAYS)
    for profile in profiles:
        if profile.id in matched_profile_ids or not profile.is_active:
            continue
        if not profile.date_of_joining or profile.date_of_joining < recent_from:
            continue
        probation = probation_by_profile.get(profile.id)
        rows.append({
            "key": f"directory-{profile.id}",
            "source": "directory",
            "candidate_id": None,
            "reference_no": None,
            "full_name": profile.full_name,
            "contact_number": None,
            "department": profile.department,
            "designation": profile.designation,
            "joining_date": profile.date_of_joining.isoformat(),
            "languages": [],
            "employee_profile_id": profile.id,
            "employee_id": profile.employee_id,
            "staff_type": probation.staff_type if probation else None,
            "probation_end_date": probation.probation_end_date.isoformat() if probation and probation.probation_end_date else None,
            "assets_assigned": asset_counts.get(profile.id, 0),
            "step": _step(profile.date_of_joining, profile, probation, today),
        })

    rows.sort(key=lambda row: (row["joining_date"] or "9999-99-99", row["full_name"]))
    return rows


def person_lifecycle(db: Session, profile: EmployeeProfile) -> dict:
    """Status labels for one directory person. Appraisal answers are not included."""
    probation = (
        db.query(ProbationRecord)
        .filter(ProbationRecord.employee_profile_id == profile.id)
        .first()
    )
    appraisal = (
        db.query(AnnualAppraisal)
        .filter(AnnualAppraisal.employee_profile_id == profile.id)
        .order_by(AnnualAppraisal.id.desc())
        .first()
    )
    assets_assigned = (
        db.query(AssetHandover)
        .filter(AssetHandover.employee_profile_id == profile.id, AssetHandover.status == "assigned")
        .count()
    )
    return {
        "in_directory": True,
        "probation": None if probation is None else {
            "staff_type": probation.staff_type,
            "probation_end_date": probation.probation_end_date.isoformat() if probation.probation_end_date else None,
            "is_active": probation.is_active,
        },
        "assets_assigned": assets_assigned,
        "appraisal": None if appraisal is None else {
            "cycle_label": appraisal.cycle_label,
            "status": appraisal.status,
        },
    }
