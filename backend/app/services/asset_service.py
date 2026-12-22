"""
Asset handovers: Phone/SIM and Other Assets, with mobile-number history search.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import String, cast, or_
from sqlalchemy.orm import Session

from app.assets import forms
from app.assets.forms import OTHER_MAX_ITEMS
from app.models.asset import ASSET_CATEGORIES, AssetHandover
from app.models.employee_profile import EmployeeProfile
from app.schemas.recruitment import normalize_phone


class AssetError(ValueError):
    """User-facing asset validation problem."""


def _digits(value: Optional[str]) -> str:
    return "".join(re.findall(r"\d+", value or ""))


def _today() -> date:
    return date.today()


def _parse_date(value: Any, label: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        raise AssetError(f"{label} is required")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise AssetError(f"{label} must be YYYY-MM-DD") from exc


def _transfer_no(category: str, when: date) -> str:
    prefix = "PS" if category == "phone_sim" else "OA"
    return f"{prefix}-{when.strftime('%Y%m%d')}-{int(datetime.utcnow().timestamp()) % 100000:05d}"


def _clean_items(items: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    for raw in items or []:
        particulars = " ".join(str(raw.get("particulars") or "").split())
        if not particulars:
            continue
        cleaned.append(
            {
                "particulars": particulars[:120],
                "cft_tag_no": " ".join(str(raw.get("cft_tag_no") or "").split())[:80] or "",
                "serial_number": " ".join(str(raw.get("serial_number") or "").split())[:80] or "",
                "qty": str(raw.get("qty") or "1")[:10],
                "remarks": " ".join(str(raw.get("remarks") or "").split())[:120],
            }
        )
    if not cleaned:
        raise AssetError("Add at least one asset line (e.g. Laptop)")
    if len(cleaned) > OTHER_MAX_ITEMS:
        raise AssetError(f"The Other Asset form supports at most {OTHER_MAX_ITEMS} lines")
    return cleaned


def _phone_payload(row: AssetHandover) -> Dict[str, Any]:
    return {
        "employee_name": row.employee_name,
        "employee_code": row.employee_code,
        "department": row.department,
        "transfer_no": row.transfer_no,
        "handover_date": row.handover_date,
        "handed_over_by": row.handed_over_by,
        "mobile_number": row.mobile_number,
        "sim_number": row.sim_number,
        "asset_code": row.asset_code,
        "particulars": row.particulars,
        "remarks": row.remarks,
    }


def _other_payload(row: AssetHandover) -> Dict[str, Any]:
    return {
        "employee_name": row.employee_name,
        "employee_code": row.employee_code,
        "department": row.department,
        "handover_date": row.handover_date,
        "handed_over_by": row.handed_over_by,
        "remarks": row.remarks,
    }


def public(row: AssetHandover) -> Dict[str, Any]:
    return {
        "id": row.id,
        "category": row.category,
        "status": row.status,
        "employee_profile_id": row.employee_profile_id,
        "employee_code": row.employee_code,
        "employee_name": row.employee_name,
        "department": row.department,
        "mobile_number": row.mobile_number,
        "sim_number": row.sim_number,
        "asset_code": row.asset_code,
        "particulars": row.particulars,
        "items": row.items or [],
        "transfer_no": row.transfer_no,
        "handover_date": row.handover_date.isoformat() if row.handover_date else None,
        "returned_date": row.returned_date.isoformat() if row.returned_date else None,
        "handed_over_by": row.handed_over_by,
        "remarks": row.remarks,
        "assigned_from": row.handover_date.isoformat() if row.handover_date else None,
        "assigned_to": row.returned_date.isoformat() if row.returned_date else None,
        "is_current": row.status == "assigned" and row.returned_date is None,
        "created_at": row.created_at.isoformat() + "Z" if row.created_at else None,
        "created_by_name": row.created_by_name,
    }


def get_handover(db: Session, handover_id: int) -> AssetHandover:
    row = db.query(AssetHandover).filter(AssetHandover.id == handover_id).first()
    if not row:
        raise AssetError("Handover not found")
    return row


def list_handovers(
    db: Session,
    *,
    category: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    business_unit: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[AssetHandover], int]:
    q = db.query(AssetHandover)
    if business_unit:
        q = q.join(
            EmployeeProfile,
            EmployeeProfile.id == AssetHandover.employee_profile_id,
        ).filter(EmployeeProfile.business_unit == business_unit)
    if category:
        if category not in ASSET_CATEGORIES:
            raise AssetError("Unknown asset category")
        q = q.filter(AssetHandover.category == category)
    if status in ("assigned", "returned"):
        q = q.filter(AssetHandover.status == status)
    text = (search or "").strip()
    if text:
        digits = _digits(text)
        like = f"%{text}%"
        clauses = [
            AssetHandover.employee_name.ilike(like),
            AssetHandover.employee_code.ilike(like),
            AssetHandover.mobile_number.ilike(like),
            AssetHandover.sim_number.ilike(like),
            AssetHandover.asset_code.ilike(like),
            AssetHandover.transfer_no.ilike(like),
            AssetHandover.particulars.ilike(like),
            AssetHandover.handed_over_by.ilike(like),
            cast(AssetHandover.items, String).ilike(like),
        ]
        if digits:
            clauses.append(AssetHandover.mobile_digits.ilike(f"%{digits}%"))
        q = q.filter(or_(*clauses))

    total = q.count()
    rows = (
        q.order_by(AssetHandover.handover_date.desc(), AssetHandover.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return rows, total


def search_by_mobile(db: Session, mobile: str) -> Dict[str, Any]:
    """Full assignment history for a company mobile number (from → to)."""
    try:
        normalized = normalize_phone(mobile)
    except ValueError as exc:
        raise AssetError(str(exc)) from None
    digits = _digits(normalized)
    if len(digits) < 7:
        raise AssetError("Enter a valid mobile number to search")

    rows = (
        db.query(AssetHandover)
        .filter(
            AssetHandover.category == "phone_sim",
            or_(
                AssetHandover.mobile_digits == digits,
                AssetHandover.mobile_digits.ilike(f"%{digits[-10:]}%"),
            ),
        )
        .order_by(AssetHandover.handover_date.desc(), AssetHandover.id.desc())
        .all()
    )

    current = next((r for r in rows if r.status == "assigned" and not r.returned_date), None)
    profile = None
    if current:
        profile = (
            db.query(EmployeeProfile)
            .filter(EmployeeProfile.id == current.employee_profile_id)
            .first()
        )
    else:
        profile = (
            db.query(EmployeeProfile)
            .filter(
                EmployeeProfile.is_active.is_(True),
                or_(
                    EmployeeProfile.company_phone == normalized,
                    EmployeeProfile.company_phone.ilike(f"%{digits[-10:]}%"),
                ),
            )
            .first()
        )

    return {
        "query": normalized,
        "digits": digits,
        "current": public(current) if current else None,
        "directory_match": (
            {
                "id": profile.id,
                "full_name": profile.full_name,
                "employee_id": profile.employee_id,
                "department": profile.department,
                "company_phone": profile.company_phone,
                "is_active": bool(profile.is_active),
            }
            if profile
            else None
        ),
        "history": [public(r) for r in rows],
        "total": len(rows),
    }


def _load_employee(db: Session, employee_profile_id: int, business_unit: Optional[str] = None) -> EmployeeProfile:
    q = db.query(EmployeeProfile).filter(EmployeeProfile.id == employee_profile_id)
    if business_unit:
        q = q.filter(EmployeeProfile.business_unit == business_unit)
    person = q.first()
    if not person:
        raise AssetError("Employee not found in the directory")
    if not person.is_active:
        raise AssetError("Pick an active employee from the directory")
    return person


def _assert_mobile_free(
    db: Session,
    *,
    digits: str,
    employee_profile_id: int,
    exclude_handover_id: Optional[int] = None,
    sync_directory_phone: bool,
) -> None:
    clash_q = db.query(AssetHandover).filter(
        AssetHandover.category == "phone_sim",
        AssetHandover.status == "assigned",
        AssetHandover.returned_date.is_(None),
        AssetHandover.mobile_digits == digits,
    )
    if exclude_handover_id:
        clash_q = clash_q.filter(AssetHandover.id != exclude_handover_id)
    clash = clash_q.first()
    if clash:
        raise AssetError(
            f"This mobile is already assigned to {clash.employee_name} "
            f"(from {clash.handover_date.isoformat()}). Mark it returned first."
        )

    if sync_directory_phone:
        other = (
            db.query(EmployeeProfile)
            .filter(
                EmployeeProfile.is_active.is_(True),
                EmployeeProfile.id != employee_profile_id,
                or_(
                    EmployeeProfile.company_phone.ilike(f"%{digits[-10:]}%"),
                ),
            )
            .first()
        )
        if other and _digits(other.company_phone) == digits:
            raise AssetError(
                f"This company phone is already on {other.full_name}'s directory record "
                f"({other.employee_id}). Clear or change it there first."
            )


def create_phone_sim(
    db: Session,
    *,
    employee_profile_id: int,
    mobile_number: str,
    sim_number: str,
    asset_code: Optional[str],
    particulars: Optional[str],
    handover_date: Any,
    handed_over_by: Optional[str],
    remarks: Optional[str],
    sync_directory_phone: bool,
    user_id: Optional[str],
    user_name: Optional[str],
    business_unit: Optional[str] = None,
) -> Tuple[AssetHandover, bytes, str]:
    person = _load_employee(db, employee_profile_id, business_unit)
    try:
        mobile = normalize_phone(mobile_number)
    except ValueError as exc:
        raise AssetError(str(exc)) from None
    sim = " ".join((sim_number or "").split())
    if not sim:
        raise AssetError("SIM number is required")
    if len(sim) > 60:
        raise AssetError("SIM number is too long")

    when = _parse_date(handover_date, "Handover date")
    digits = _digits(mobile)
    _assert_mobile_free(
        db,
        digits=digits,
        employee_profile_id=person.id,
        sync_directory_phone=sync_directory_phone,
    )

    transfer = _transfer_no("phone_sim", when)
    row = AssetHandover(
        category="phone_sim",
        status="assigned",
        employee_profile_id=person.id,
        employee_code=person.employee_id,
        employee_name=person.full_name,
        department=person.department,
        mobile_number=mobile,
        mobile_digits=digits,
        sim_number=sim,
        asset_code=(asset_code or "").strip() or None,
        particulars=(particulars or "Mobile Phone + SIM").strip()[:255],
        items=None,
        transfer_no=transfer,
        handover_date=when,
        handed_over_by=(handed_over_by or "").strip() or None,
        remarks=(remarks or "").strip() or None,
        created_by=user_id,
        created_by_name=user_name,
    )
    db.add(row)

    if sync_directory_phone:
        person.company_phone = mobile
        person.updated_by = user_id

    db.commit()
    db.refresh(row)

    try:
        content = forms.fill_phone_sim_xlsx(_phone_payload(row))
    except FileNotFoundError as exc:
        raise AssetError(str(exc)) from None
    filename = forms.phone_sim_filename(row.employee_name, row.handover_date)
    return row, content, filename


def create_other(
    db: Session,
    *,
    employee_profile_id: int,
    items: List[Dict[str, Any]],
    handover_date: Any,
    handed_over_by: Optional[str],
    remarks: Optional[str],
    user_id: Optional[str],
    user_name: Optional[str],
    business_unit: Optional[str] = None,
) -> Tuple[AssetHandover, bytes, str]:
    person = _load_employee(db, employee_profile_id, business_unit)
    when = _parse_date(handover_date, "Handover date")
    cleaned = _clean_items(items)

    transfer = _transfer_no("other", when)
    row = AssetHandover(
        category="other",
        status="assigned",
        employee_profile_id=person.id,
        employee_code=person.employee_id,
        employee_name=person.full_name,
        department=person.department,
        mobile_number=None,
        mobile_digits=None,
        sim_number=None,
        asset_code=(cleaned[0].get("cft_tag_no") or None) or None,
        particulars=", ".join(i["particulars"] for i in cleaned)[:255],
        items=cleaned,
        transfer_no=transfer,
        handover_date=when,
        handed_over_by=(handed_over_by or "").strip() or None,
        remarks=(remarks or "").strip() or None,
        created_by=user_id,
        created_by_name=user_name,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    try:
        content = forms.fill_other_asset_pdf(_other_payload(row), cleaned)
    except FileNotFoundError as exc:
        raise AssetError(str(exc)) from None
    filename = forms.other_asset_filename(row.employee_name, row.handover_date)
    return row, content, filename


def update_phone_sim(
    db: Session,
    handover_id: int,
    *,
    mobile_number: Optional[str] = None,
    sim_number: Optional[str] = None,
    asset_code: Optional[str] = None,
    particulars: Optional[str] = None,
    handover_date: Any = None,
    handed_over_by: Optional[str] = None,
    remarks: Optional[str] = None,
    sync_directory_phone: bool = True,
    user_id: Optional[str] = None,
) -> Tuple[AssetHandover, bytes, str]:
    row = get_handover(db, handover_id)
    if row.category != "phone_sim":
        raise AssetError("This is not a Phone & SIM handover")
    if row.status != "assigned":
        raise AssetError("Only an assigned handover can be edited — mark returned records as a new issue")

    if mobile_number is not None:
        try:
            mobile = normalize_phone(mobile_number)
        except ValueError as exc:
            raise AssetError(str(exc)) from None
        digits = _digits(mobile)
        _assert_mobile_free(
            db,
            digits=digits,
            employee_profile_id=row.employee_profile_id,
            exclude_handover_id=row.id,
            sync_directory_phone=sync_directory_phone,
        )
        row.mobile_number = mobile
        row.mobile_digits = digits

    if sim_number is not None:
        sim = " ".join(sim_number.split())
        if not sim:
            raise AssetError("SIM number is required")
        row.sim_number = sim
    if asset_code is not None:
        row.asset_code = asset_code.strip() or None
    if particulars is not None:
        row.particulars = particulars.strip()[:255] or "Mobile Phone + SIM"
    if handover_date is not None:
        row.handover_date = _parse_date(handover_date, "Handover date")
    if handed_over_by is not None:
        row.handed_over_by = handed_over_by.strip() or None
    if remarks is not None:
        row.remarks = remarks.strip() or None
    row.updated_by = user_id

    if sync_directory_phone and row.mobile_number:
        person = db.query(EmployeeProfile).filter(EmployeeProfile.id == row.employee_profile_id).first()
        if person:
            person.company_phone = row.mobile_number
            person.updated_by = user_id

    db.commit()
    db.refresh(row)
    try:
        content = forms.fill_phone_sim_xlsx(_phone_payload(row))
    except FileNotFoundError as exc:
        raise AssetError(str(exc)) from None
    return row, content, forms.phone_sim_filename(row.employee_name, row.handover_date)


def update_other(
    db: Session,
    handover_id: int,
    *,
    items: Optional[List[Dict[str, Any]]] = None,
    handover_date: Any = None,
    handed_over_by: Optional[str] = None,
    remarks: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Tuple[AssetHandover, bytes, str]:
    row = get_handover(db, handover_id)
    if row.category != "other":
        raise AssetError("This is not an Other Asset handover")
    if row.status != "assigned":
        raise AssetError("Only an assigned handover can be edited")

    if items is not None:
        cleaned = _clean_items(items)
        row.items = cleaned
        row.asset_code = (cleaned[0].get("cft_tag_no") or None) or None
        row.particulars = ", ".join(i["particulars"] for i in cleaned)[:255]
    if handover_date is not None:
        row.handover_date = _parse_date(handover_date, "Handover date")
    if handed_over_by is not None:
        row.handed_over_by = handed_over_by.strip() or None
    if remarks is not None:
        row.remarks = remarks.strip() or None
    row.updated_by = user_id

    db.commit()
    db.refresh(row)
    try:
        content = forms.fill_other_asset_pdf(_other_payload(row), row.items or [])
    except FileNotFoundError as exc:
        raise AssetError(str(exc)) from None
    return row, content, forms.other_asset_filename(row.employee_name, row.handover_date)


def mark_returned(
    db: Session,
    handover_id: int,
    *,
    returned_date: Any = None,
    clear_directory_phone: bool = True,
    note: Optional[str] = None,
    user_id: Optional[str] = None,
) -> AssetHandover:
    row = get_handover(db, handover_id)
    if row.status == "returned":
        raise AssetError("This asset is already marked returned")

    when = _parse_date(returned_date or _today().isoformat(), "Returned date")
    if when < row.handover_date:
        raise AssetError("Returned date cannot be before the handover date")

    row.status = "returned"
    row.returned_date = when
    row.updated_by = user_id
    if note:
        extra = note.strip()
        if extra:
            row.remarks = f"{row.remarks} | Returned: {extra}".strip(" |") if row.remarks else f"Returned: {extra}"

    phone_cleared = False
    if clear_directory_phone and row.category == "phone_sim" and row.mobile_digits:
        person = (
            db.query(EmployeeProfile)
            .filter(EmployeeProfile.id == row.employee_profile_id)
            .first()
        )
        if person and _digits(person.company_phone) == row.mobile_digits:
            person.company_phone = None
            person.updated_by = user_id
            phone_cleared = True

    db.commit()
    db.refresh(row)
    row._phone_cleared = phone_cleared  # type: ignore[attr-defined]
    return row


def delete_handover(
    db: Session,
    handover_id: int,
    *,
    clear_directory_phone: bool = True,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    row = get_handover(db, handover_id)
    meta = public(row)

    if (
        clear_directory_phone
        and row.category == "phone_sim"
        and row.status == "assigned"
        and row.mobile_digits
    ):
        person = (
            db.query(EmployeeProfile)
            .filter(EmployeeProfile.id == row.employee_profile_id)
            .first()
        )
        if person and _digits(person.company_phone) == row.mobile_digits:
            person.company_phone = None
            person.updated_by = user_id

    db.delete(row)
    db.commit()
    return meta


def regenerate_form(db: Session, handover_id: int) -> Tuple[bytes, str, str]:
    row = get_handover(db, handover_id)
    try:
        if row.category == "phone_sim":
            content = forms.fill_phone_sim_xlsx(_phone_payload(row))
            filename = forms.phone_sim_filename(row.employee_name, row.handover_date)
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            return content, filename, media

        content = forms.fill_other_asset_pdf(_other_payload(row), row.items or [])
        filename = forms.other_asset_filename(row.employee_name, row.handover_date)
        return content, filename, "application/pdf"
    except FileNotFoundError as exc:
        raise AssetError(str(exc)) from None
