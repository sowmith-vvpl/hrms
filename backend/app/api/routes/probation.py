"""Probation & Onboarding API. Uses HRMS login and the role permission matrix."""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.user import User
from app.services import probation_service as svc
from app.services.permission_service import PermissionService

router = APIRouter(prefix="/probation", tags=["Probation & Onboarding"])
MODULE = "probation"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OnboardPayload(_Strict):
    employee_profile_id: int = Field(..., ge=1)
    staff_type: str = "Employee"
    joining_date: Optional[str] = None
    probation_start_date: Optional[str] = None
    probation_duration_days: int = 30


class UpdatePayload(_Strict):
    staff_type: Optional[str] = None
    joining_date: Optional[str] = None
    probation_start_date: Optional[str] = None
    probation_duration_days: Optional[int] = None
    is_active: Optional[bool] = None


class AnswersPayload(_Strict):
    answers: dict = Field(default_factory=dict)
    submit: bool = False


def _unit(db, user, header):
    return get_active_business_unit(db, user, header)


def _can(db, user, action: str) -> bool:
    return PermissionService.check_permission(db, user.role, MODULE, action)


def _raise(err: svc.ProbationError):
    raise HTTPException(status_code=err.status_code, detail=err.message)


@router.get("/me")
def mine(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    return svc.my_probation(db, user, _unit(db, user, x_business_unit))


@router.put("/me")
def save_mine(
    payload: AnswersPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "fill")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        return svc.save_self(db, user, _unit(db, user, x_business_unit), payload.answers, payload.submit)
    except svc.ProbationError as err:
        _raise(err)


@router.get("/dashboard")
def dashboard(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    return svc.dashboard(db, _unit(db, user, x_business_unit))


@router.get("/directory")
def directory(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    return {"people": svc.directory_options(db, _unit(db, user, x_business_unit))}


@router.post("/records")
def create_record(
    payload: OnboardPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        return svc.onboard(db, _unit(db, user, x_business_unit), payload.model_dump())
    except svc.ProbationError as err:
        _raise(err)
    except ValueError:
        raise HTTPException(status_code=400, detail="Use dates as YYYY-MM-DD")


@router.put("/records/{record_id}")
def edit_record(
    record_id: int,
    payload: UpdatePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "manage")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        return svc.update_record(db, _unit(db, user, x_business_unit), record_id, payload.model_dump(exclude_unset=True))
    except svc.ProbationError as err:
        _raise(err)
    except ValueError:
        raise HTTPException(status_code=400, detail="Use dates as YYYY-MM-DD")


@router.get("/reviews")
def reviews(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if not (_can(db, user, "review") or _can(db, user, "manage")):
        raise HTTPException(status_code=403, detail="You cannot review probation forms")
    return {"people": svc.review_list(db, user, _unit(db, user, x_business_unit), _can(db, user, "manage"))}


@router.get("/reviews/{record_id}")
def get_review(
    record_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if not (_can(db, user, "review") or _can(db, user, "manage")):
        raise HTTPException(status_code=403, detail="You cannot review probation forms")
    try:
        return svc.get_review(db, user, _unit(db, user, x_business_unit), record_id, _can(db, user, "manage"))
    except svc.ProbationError as err:
        _raise(err)


@router.put("/reviews/{record_id}")
def save_review(
    record_id: int,
    payload: AnswersPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(MODULE, "view")),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if not (_can(db, user, "review") or _can(db, user, "manage")):
        raise HTTPException(status_code=403, detail="You cannot review probation forms")
    try:
        return svc.save_review(
            db, user, _unit(db, user, x_business_unit), record_id, payload.answers, payload.submit, _can(db, user, "manage")
        )
    except svc.ProbationError as err:
        _raise(err)
