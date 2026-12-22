"""
Employee Directory API.

One record per person who works at the company: company details (employee ID, department,
designation, date of joining, company phone, current CTC) and personal details (contact numbers,
gender, languages). Years of service are worked out from the date of joining, never stored.

Access (role permission matrix):
  employees.view / create / edit / delete  - see the directory, add, edit, abscond/reactivate
  employeeDirectory.view_ctc               - see and change a person's CTC. Without it the salary is
                                             never sent to the browser and cannot be written.
  employeeDirectory.generate_letters         - generate and reprint letters
  employeeDirectory.manage_exit              - record resignations / notice periods (see exits.py)
  employeeDirectory.exit_interview           - run exit interviews. Without either of the last two the
                                             resignation is not even included in what the browser receives.
Every write is recorded in the audit trail (personal numbers, gender and CTC are never copied into
it; only the names of the fields that changed are).
"""

import logging
from typing import Dict, Optional

from pydantic import BaseModel

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_unit import BOTH, BUSINESS_UNIT_HEADER, get_active_business_unit, normalize_unit
from app.core.database import get_db
from app.core.dates import today_local
from app.core.rbac import require_permission
from app.core.special_permissions import EMPLOYEE_DIRECTORY_MODULE
from app.models.department import Department
from app.models.employee_exit import EXIT_OPEN, EmployeeExit
from app.models.employee_profile import EmployeeProfile
from app.models.user import User
from app.schemas.employees import EmployeePayload
from app.services.employee_service import EmployeeService
from app.services import directory_service, exit_service, lifecycle_service, relieving_service
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employees", tags=["Employee Directory"])

STATUS_FILTERS = ("active", "inactive", "all", "serving")  # "serving" = working, but has resigned
# Editable columns other than CTC (CTC has its own permission)
PROFILE_FIELDS = (
    "employee_id", "full_name", "department", "designation", "date_of_joining", "company_phone",
    "contact_number", "alt_contact_number", "gender", "languages",
)


# ==================== Helpers ====================

def _display_name(user: User) -> str:
    return user.full_name or user.username


def _access(db: Session, user: User) -> Dict[str, bool]:
    def has(module: str, action: str) -> bool:
        return PermissionService.check_permission(db, user.role, module, action)

    return {
        "create": has("employees", "create"),
        "edit": has("employees", "edit"),
        "deactivate": has("employees", "delete"),
        "view_ctc": has(EMPLOYEE_DIRECTORY_MODULE, "view_ctc"),
        "generate_letters": has(EMPLOYEE_DIRECTORY_MODULE, "generate_letters"),
        "manage_exit": has(EMPLOYEE_DIRECTORY_MODULE, "manage_exit"),
        "exit_interview": has(EMPLOYEE_DIRECTORY_MODULE, "exit_interview"),
    }


def _can_see_exit(access: Dict[str, bool]) -> bool:
    """Resignations are confidential: only people who manage exits or run the exit interview see them."""
    return bool(access["manage_exit"] or access["exit_interview"])


def _find_or_404(db: Session, profile_id: int, unit: str) -> EmployeeProfile:
    profile = (
        db.query(EmployeeProfile)
        .filter(EmployeeProfile.id == profile_id, EmployeeProfile.business_unit == unit)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    return profile


def _forbid(message: str):
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


def _bad(message: str):
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def _check_department(
    db: Session,
    name: str,
    current: Optional[str] = None,
    unit: Optional[str] = None,
) -> None:
    """A department must exist, be active, and belong to the active universe (or both)."""
    if current is not None and name == current:
        return
    q = db.query(Department).filter(Department.department_name == name)
    active = normalize_unit(unit)
    if active:
        q = q.filter(or_(Department.business_unit == active, Department.business_unit == BOTH))
    found = q.first()
    if not found or not found.is_active:
        _bad("Choose one of the active departments for this universe")


def _check_ctc_allowed(payload: EmployeePayload, access: Dict[str, bool]) -> None:
    if "current_ctc" in payload.model_fields_set and payload.current_ctc is not None and not access["view_ctc"]:
        _forbid("You are not allowed to set the CTC")


def _commit(db: Session, what: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That Employee ID is already in use")
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Error while trying to {what}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to {what}")


def _duplicate_id_check(db: Session, employee_id: str, own_pk: Optional[int] = None) -> None:
    query = db.query(EmployeeProfile.id).filter(func.lower(EmployeeProfile.employee_id) == employee_id.lower())
    if own_pk is not None:
        query = query.filter(EmployeeProfile.id != own_pk)
    if query.first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That Employee ID is already in use")


def _check_manager(db: Session, manager_id: int, own_pk: Optional[int] = None) -> None:
    """The person someone reports to must be another record in the directory."""
    if own_pk is not None and manager_id == own_pk:
        _bad("A person cannot report to themselves")
    if not db.query(EmployeeProfile.id).filter(EmployeeProfile.id == manager_id).first():
        _bad("Choose someone from the directory to report to")


def _detail(db: Session, user: User, profile: EmployeeProfile) -> dict:
    access = _access(db, user)
    today = today_local()
    exit_service.close_finished(db, today)  # a resignation whose last day has passed closes itself
    db.refresh(profile)

    show_exit = _can_see_exit(access)
    exit_row = exit_service.latest_exit(db, profile.id)
    exit_info = None
    # Someone brought back after they left is working again: the old resignation is history
    # (still in the database and listed under earlier exit interviews), not their current state.
    came_back = exit_row is not None and profile.is_active and exit_row.status != EXIT_OPEN
    if show_exit and exit_row is not None and not came_back:
        with_interview = bool(access["exit_interview"])
        interview = exit_service.interview_for(db, exit_row.id) if with_interview else None
        with_letter = bool(access["generate_letters"])
        letter = relieving_service.letter_for_exit(db, exit_row.id) if with_letter else None
        exit_info = exit_service.public(
            exit_row, today, interview, with_interview=with_interview,
            with_letter=with_letter, letter=relieving_service.letter_meta(letter) if letter else None,
        )

    reports_to = None
    if profile.reports_to_id:
        manager = db.query(EmployeeProfile.id, EmployeeProfile.full_name).filter(EmployeeProfile.id == profile.reports_to_id).first()
        if manager:
            reports_to = {"id": manager.id, "full_name": manager.full_name}

    data = directory_service.detail(
        profile, today, can_view_ctc=access["view_ctc"], access=access,
        exit_row=exit_row, exit_info=exit_info, show_exit=show_exit, reports_to=reports_to,
    )
    data["lifecycle"] = lifecycle_service.person_lifecycle(db, profile)
    data["tree"] = EmployeeService.tree_positions(db, [profile.id]).get(profile.id) or {"on_tree": False}
    return data


# ==================== Reading ====================

@router.get("", response_model=dict, summary="Employees by name (company details only)")
def list_employees(
    search: Optional[str] = Query(None, max_length=100, description="Name, employee ID or a phone number"),
    department: Optional[str] = Query(None, max_length=255),
    status_filter: str = Query("active", alias="status", description="active | inactive | all | serving"),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if status_filter not in STATUS_FILTERS:
        _bad("Unknown status")
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    show_exit = _can_see_exit(access)
    if status_filter == "serving" and not show_exit:
        _forbid("You are not allowed to see who is serving notice")
    try:
        today = today_local()
        exit_service.close_finished(db, today)  # a resignation whose last day has passed closes itself
        serving_ids = select(EmployeeExit.employee_profile_id).where(EmployeeExit.status == EXIT_OPEN)

        query = db.query(EmployeeProfile).filter(EmployeeProfile.business_unit == unit)
        if status_filter == "serving":
            query = query.filter(EmployeeProfile.is_active.is_(True), EmployeeProfile.id.in_(serving_ids))
        elif status_filter != "all":
            query = query.filter(EmployeeProfile.is_active.is_(status_filter == "active"))
        if department:
            query = query.filter(EmployeeProfile.department == department)
        if search and search.strip():
            like = f"%{search.strip()}%"
            query = query.filter(or_(
                EmployeeProfile.full_name.like(like),
                EmployeeProfile.employee_id.like(like),
                EmployeeProfile.contact_number.like(like),
                EmployeeProfile.alt_contact_number.like(like),
                EmployeeProfile.company_phone.like(like),
            ))
        total = query.count()
        rows = (
            query.order_by(EmployeeProfile.full_name, EmployeeProfile.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        counts = dict(
            db.query(EmployeeProfile.is_active, func.count())
            .filter(EmployeeProfile.business_unit == unit)
            .group_by(EmployeeProfile.is_active)
            .all()
        )
        exit_rows = exit_service.exits_for(db, [p.id for p in rows])
        result_counts = {"active": int(counts.get(True, 0)), "inactive": int(counts.get(False, 0))}
        if show_exit:
            result_counts["serving"] = int(
                db.query(func.count(EmployeeProfile.id))
                .filter(
                    EmployeeProfile.business_unit == unit,
                    EmployeeProfile.is_active.is_(True),
                    EmployeeProfile.id.in_(serving_ids),
                )
                .scalar() or 0
            )
        EmployeeService.reconcile_leavers(db)
        _auto_tree(db)
        placed = EmployeeService.tree_positions(db, [p.id for p in rows])
        items = [directory_service.summary(p, today, exit_rows.get(p.id), show_exit=show_exit) for p in rows]
        for item in items:
            item["on_tree"] = item["id"] in placed
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "counts": result_counts,
            "access": access,
        }
    except SQLAlchemyError as exc:
        logger.error(f"Error listing employees: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch employees")


@router.get("/{profile_id}", response_model=dict, summary="One employee: company details first, then personal details")
def get_employee(
    profile_id: int,
    current_user: User = Depends(require_permission("employees", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        unit = get_active_business_unit(db, current_user, x_business_unit)
        return _detail(db, current_user, _find_or_404(db, profile_id, unit))
    except SQLAlchemyError as exc:
        logger.error(f"Error fetching employee {profile_id}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch the employee")


# ==================== Writing ====================

def _auto_tree(db: Session) -> None:
    """New or changed directory people appear in the organization tree by themselves."""
    try:
        EmployeeService.auto_build(db)
    except Exception as exc:  # the directory save already worked; the tree catches up next time
        db.rollback()
        logger.warning(f"Tree build after directory change failed: {exc}")


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED, summary="Add an employee")
def create_employee(
    payload: EmployeePayload,
    current_user: User = Depends(require_permission("employees", "create")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    _check_ctc_allowed(payload, access)
    _duplicate_id_check(db, payload.employee_id)
    _check_department(db, payload.department, unit=unit)
    if payload.reports_to_id is not None:
        _check_manager(db, payload.reports_to_id)

    profile = EmployeeProfile(
        **{name: getattr(payload, name) for name in PROFILE_FIELDS},
        business_unit=unit,
        current_ctc=payload.current_ctc if access["view_ctc"] else None,
        reports_to_id=payload.reports_to_id,
        is_active=True,
        created_by=current_user.user_id,
        created_by_name=_display_name(current_user),
        updated_by=current_user.user_id,
    )
    db.add(profile)
    _commit(db, "add the employee")
    db.refresh(profile)
    _auto_tree(db)
    return _detail(db, current_user, profile)


@router.put("/{profile_id}", response_model=dict, summary="Update an employee")
def update_employee(
    profile_id: int,
    payload: EmployeePayload,
    current_user: User = Depends(require_permission("employees", "edit")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    _check_ctc_allowed(payload, access)
    profile = _find_or_404(db, profile_id, unit)
    _duplicate_id_check(db, payload.employee_id, own_pk=profile.id)
    _check_department(db, payload.department, current=profile.department, unit=unit)

    old_department = profile.department
    for name in PROFILE_FIELDS:
        setattr(profile, name, getattr(payload, name))
    # CTC is only touched when it was sent AND the person may change it
    if access["view_ctc"] and "current_ctc" in payload.model_fields_set:
        profile.current_ctc = payload.current_ctc
    # "Reports to" is only touched when it was sent
    if "reports_to_id" in payload.model_fields_set:
        position = EmployeeService.tree_positions(db, [profile.id]).get(profile.id)
        if position and position["reports_to_locked"]:
            # On the organization tree, who they report to is decided there
            if payload.reports_to_id != profile.reports_to_id:
                _bad(f"{profile.full_name} reports to {position['manager']} on the organization tree. "
                     "Change it there (Edit the person, then Reports to).")
        else:
            if payload.reports_to_id is not None:
                _check_manager(db, payload.reports_to_id, own_pk=profile.id)
            profile.reports_to_id = payload.reports_to_id
    profile.updated_by = current_user.user_id
    db.flush()
    EmployeeService.sync_from_profile(db, profile)  # their place on the organization tree follows
    _commit(db, "update the employee")
    db.refresh(profile)
    try:
        # A move to another department needs no questions: the tree follows by itself
        EmployeeService.transfer(db, profile, old_department)
    except Exception as exc:
        db.rollback()
        logger.warning(f"Tree transfer after directory change failed: {exc}")
    _auto_tree(db)
    db.refresh(profile)
    return _detail(db, current_user, profile)


def _set_active(db: Session, user: User, profile_id: int, active: bool, unit: str) -> dict:
    profile = _find_or_404(db, profile_id, unit)
    if bool(profile.is_active) == active:
        _bad("This employee is already active" if active else "This employee is already inactive")
    profile.is_active = active
    profile.updated_by = user.user_id
    _commit(db, "reactivate the employee" if active else "deactivate the employee")
    EmployeeService.reconcile_leavers(db)
    _auto_tree(db)
    db.refresh(profile)
    return _detail(db, user, profile)


class DeactivatePayload(BaseModel):
    # department_id -> Employee Directory id of the person who takes over as team lead
    successors: Dict[str, int] = {}


@router.get("/{profile_id}/leadership", response_model=dict, summary="Teams this person leads and who could take over")
def get_leadership(
    profile_id: int,
    current_user: User = Depends(require_permission("employees", "delete")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    profile = _find_or_404(db, profile_id, unit)
    return {"departments": EmployeeService.leadership(db, profile.id)}


@router.post("/{profile_id}/deactivate", response_model=dict, summary="Mark an employee as absconded")
def deactivate_employee(
    profile_id: int,
    payload: Optional[DeactivatePayload] = None,
    current_user: User = Depends(require_permission("employees", "delete")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """Walk-out without proper notice — counts as LEFT in reports (status absconded)."""
    unit = get_active_business_unit(db, current_user, x_business_unit)
    profile = _find_or_404(db, profile_id, unit)
    if not profile.is_active:
        _bad("This employee is already inactive")
    try:
        # A team lead cannot just go: the next team lead is chosen here, then the team carries on
        EmployeeService.hand_over_leadership(db, profile, (payload.successors if payload else {}) or {})
    except ValueError as exc:
        _bad(str(exc))
    exit_service.mark_absconded(
        db,
        profile,
        user_id=current_user.user_id,
        user_name=current_user.full_name or current_user.username,
    )
    _commit(db, "mark the employee as absconded")
    EmployeeService.reconcile_leavers(db)
    _auto_tree(db)
    db.refresh(profile)
    return _detail(db, current_user, profile)


@router.post("/{profile_id}/reactivate", response_model=dict, summary="Bring a deactivated employee back")
def reactivate_employee(
    profile_id: int,
    current_user: User = Depends(require_permission("employees", "delete")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    return _set_active(db, current_user, profile_id, True, unit)
