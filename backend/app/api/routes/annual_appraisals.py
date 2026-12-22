"""Annual Appraisal API. Uses HRMS login and the role permission matrix."""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.user import User
from app.services import annual_appraisal_service as svc
from app.services.permission_service import PermissionService

router = APIRouter(prefix="/annual-appraisals", tags=["Annual Appraisal"])
MODULE = "annualAppraisal"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FormSave(_Strict):
    form: dict = Field(default_factory=dict)
    submit: bool = False


class WindowPayload(_Strict):
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    label: Optional[str] = None


class ReleasePayload(_Strict):
    released: bool = True


def _unit(db, user, header):
    return get_active_business_unit(db, user, header)


def _can(db, user, action: str) -> bool:
    return PermissionService.check_permission(db, user.role, MODULE, action)


def _raise(err: svc.AppraisalError):
    raise HTTPException(status_code=err.status_code, detail=err.message)


@router.get("/me")
def get_mine(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    return svc.my_appraisal(db, user, _unit(db, user, x_business_unit))


@router.put("/me")
def save_mine(
    payload: FormSave,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "fill")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        return svc.save_employee(db, user, _unit(db, user, x_business_unit), payload.form, payload.submit)
    except svc.AppraisalError as err:
        _raise(err)


@router.get("/team")
def team(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if not (_can(db, user, "review") or _can(db, user, "manage")):
        raise HTTPException(status_code=403, detail="You cannot review annual appraisals")
    unit = _unit(db, user, x_business_unit)
    return {"people": svc.list_team(db, user, unit, _can(db, user, "manage"))}


@router.get("/people/{profile_id}")
def get_person(
    profile_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    manage = _can(db, user, "manage")
    if not (manage or _can(db, user, "review")):
        raise HTTPException(status_code=403, detail="You cannot review annual appraisals")
    try:
        return svc.get_for_review(db, user, _unit(db, user, x_business_unit), profile_id, manage)
    except svc.AppraisalError as err:
        _raise(err)


@router.put("/people/{profile_id}/review")
def review_person(
    profile_id: int,
    payload: FormSave,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if not (_can(db, user, "review") or _can(db, user, "manage")):
        raise HTTPException(status_code=403, detail="You cannot review annual appraisals")
    try:
        return svc.save_manager(
            db, user, _unit(db, user, x_business_unit), profile_id, payload.form, payload.submit, _can(db, user, "manage")
        )
    except svc.AppraisalError as err:
        _raise(err)


@router.post("/people/{profile_id}/finalize")
def finalize_person(
    profile_id: int,
    payload: FormSave,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        return svc.finalize(db, _unit(db, user, x_business_unit), profile_id, payload.form)
    except svc.AppraisalError as err:
        _raise(err)


@router.post("/people/{profile_id}/release")
def release_person(
    profile_id: int,
    payload: ReleasePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    manage = _can(db, user, "manage")
    if not (manage or _can(db, user, "review")):
        raise HTTPException(status_code=403, detail="You cannot release appraisal feedback")
    try:
        return svc.set_release(db, user, _unit(db, user, x_business_unit), profile_id, payload.released, manage)
    except svc.AppraisalError as err:
        _raise(err)


@router.get("/monitor")
def monitor(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    return svc.monitor(db, _unit(db, user, x_business_unit))


@router.put("/window")
def set_window(
    payload: WindowPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        return svc.set_window(
            db,
            _unit(db, user, x_business_unit),
            payload.startDate or None,
            payload.endDate or None,
            payload.label,
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Use dates as YYYY-MM-DD")


@router.post("/release-all")
def release_all(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    count = svc.release_all(db, _unit(db, user, x_business_unit))
    return {"released": count}
