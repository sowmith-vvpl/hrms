"""
Assets — Phone/SIM and Other Asset handovers.

  GET    /assets/handovers
  GET    /assets/handovers/{id}
  GET    /assets/search-mobile
  POST   /assets/phone-sim
  POST   /assets/other
  PUT    /assets/handovers/{id}/phone-sim
  PUT    /assets/handovers/{id}/other
  POST   /assets/handovers/{id}/return
  DELETE /assets/handovers/{id}
  POST   /assets/handovers/{id}/form
"""

from __future__ import annotations

import logging
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.user import User
from app.services import asset_service
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assets", tags=["Assets"])
MODULE = "assets"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PhoneSimPayload(_Strict):
    employee_profile_id: int = Field(..., ge=1)
    mobile_number: str = Field(..., min_length=7, max_length=30)
    sim_number: str = Field(..., min_length=1, max_length=60)
    asset_code: Optional[str] = Field(None, max_length=80)
    particulars: Optional[str] = Field("Mobile Phone + SIM", max_length=255)
    handover_date: date
    handed_over_by: Optional[str] = Field(None, max_length=150)
    remarks: Optional[str] = Field(None, max_length=500)
    sync_directory_phone: bool = True


class PhoneSimUpdatePayload(_Strict):
    mobile_number: Optional[str] = Field(None, min_length=7, max_length=30)
    sim_number: Optional[str] = Field(None, min_length=1, max_length=60)
    asset_code: Optional[str] = Field(None, max_length=80)
    particulars: Optional[str] = Field(None, max_length=255)
    handover_date: Optional[date] = None
    handed_over_by: Optional[str] = Field(None, max_length=150)
    remarks: Optional[str] = Field(None, max_length=500)
    sync_directory_phone: bool = True


class OtherItem(_Strict):
    particulars: str = Field(..., min_length=1, max_length=120)
    cft_tag_no: Optional[str] = Field(None, max_length=80)
    serial_number: Optional[str] = Field(None, max_length=80)
    qty: Optional[str] = Field("1", max_length=10)
    remarks: Optional[str] = Field(None, max_length=120)


class OtherPayload(_Strict):
    employee_profile_id: int = Field(..., ge=1)
    items: List[OtherItem] = Field(..., min_length=1, max_length=8)
    handover_date: date
    handed_over_by: Optional[str] = Field(None, max_length=150)
    remarks: Optional[str] = Field(None, max_length=500)


class OtherUpdatePayload(_Strict):
    items: Optional[List[OtherItem]] = Field(None, min_length=1, max_length=8)
    handover_date: Optional[date] = None
    handed_over_by: Optional[str] = Field(None, max_length=150)
    remarks: Optional[str] = Field(None, max_length=500)


class ReturnPayload(_Strict):
    returned_date: Optional[date] = None
    clear_directory_phone: bool = True
    note: Optional[str] = Field(None, max_length=300)


def _name(user: User) -> str:
    return user.full_name or user.username


def _bad(message: str):
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=message)


def _access(db: Session, user: User) -> dict:
    role = (user.role or "").strip()
    if role.lower() in {"super_admin", "superadmin", "admin"}:
        return {"view": True, "create": True, "edit": True, "delete": True}
    return {
        "view": PermissionService.check_permission(db, role, MODULE, "view"),
        "create": PermissionService.check_permission(db, role, MODULE, "create"),
        "edit": PermissionService.check_permission(db, role, MODULE, "edit"),
        "delete": PermissionService.check_permission(db, role, MODULE, "delete"),
    }


def _file_response(content: bytes, filename: str, media: str, row_id: int, transfer_no: str = ""):
    return Response(
        content=content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Handover-Id": str(row_id),
            "X-Transfer-No": transfer_no or "",
            "Access-Control-Expose-Headers": "Content-Disposition, X-Handover-Id, X-Transfer-No",
        },
    )


@router.get("/handovers", response_model=dict, summary="List asset handovers")
def list_handovers(
    category: Optional[str] = Query(None, pattern="^(phone_sim|other)$"),
    status_filter: Optional[str] = Query(None, alias="status", pattern="^(assigned|returned)$"),
    search: Optional[str] = Query(None, max_length=100),
    limit: int = Query(40, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_permission(MODULE, "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    try:
        rows, total = asset_service.list_handovers(
            db,
            category=category,
            status=status_filter,
            search=search,
            business_unit=unit,
            limit=limit,
            offset=offset,
        )
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except SQLAlchemyError as exc:
        logger.error(f"List handovers failed: {exc}")
        raise HTTPException(status_code=500, detail="Failed to load assets") from None

    return {
        "items": [asset_service.public(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "access": _access(db, current_user),
    }


@router.get("/handovers/{handover_id}", response_model=dict, summary="One handover")
def get_handover(
    handover_id: int,
    current_user: User = Depends(require_permission(MODULE, "view")),
    db: Session = Depends(get_db),
):
    try:
        row = asset_service.get_handover(db, handover_id)
    except asset_service.AssetError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    return {"item": asset_service.public(row), "access": _access(db, current_user)}


@router.get("/search-mobile", response_model=dict, summary="Search assignment history by mobile")
def search_mobile(
    q: str = Query(..., min_length=7, max_length=30),
    current_user: User = Depends(require_permission(MODULE, "view")),
    db: Session = Depends(get_db),
):
    try:
        return asset_service.search_by_mobile(db, q)
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except SQLAlchemyError as exc:
        logger.error(f"Mobile search failed: {exc}")
        raise HTTPException(status_code=500, detail="Failed to search by mobile") from None


@router.post("/phone-sim", summary="Issue Phone & SIM + download Excel form")
def create_phone_sim(
    payload: PhoneSimPayload,
    current_user: User = Depends(require_permission(MODULE, "create")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    try:
        row, content, filename = asset_service.create_phone_sim(
            db,
            employee_profile_id=payload.employee_profile_id,
            mobile_number=payload.mobile_number,
            sim_number=payload.sim_number,
            asset_code=payload.asset_code,
            particulars=payload.particulars,
            handover_date=payload.handover_date,
            handed_over_by=payload.handed_over_by,
            remarks=payload.remarks,
            sync_directory_phone=payload.sync_directory_phone,
            user_id=current_user.user_id,
            user_name=_name(current_user),
            business_unit=unit,
        )
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except Exception as exc:
        logger.error(f"Phone/SIM handover failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create Phone/SIM handover") from None

    return _file_response(content, filename, XLSX, row.id, row.transfer_no or "")


@router.post("/other", summary="Issue Other Asset + download PDF form")
def create_other(
    payload: OtherPayload,
    current_user: User = Depends(require_permission(MODULE, "create")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    try:
        row, content, filename = asset_service.create_other(
            db,
            employee_profile_id=payload.employee_profile_id,
            items=[i.model_dump() for i in payload.items],
            handover_date=payload.handover_date,
            handed_over_by=payload.handed_over_by,
            remarks=payload.remarks,
            user_id=current_user.user_id,
            user_name=_name(current_user),
            business_unit=unit,
        )
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except Exception as exc:
        logger.error(f"Other asset handover failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create Other Asset handover") from None

    return _file_response(content, filename, "application/pdf", row.id, row.transfer_no or "")


@router.put("/handovers/{handover_id}/phone-sim", summary="Edit Phone & SIM handover + re-download form")
def update_phone_sim(
    handover_id: int,
    payload: PhoneSimUpdatePayload,
    current_user: User = Depends(require_permission(MODULE, "edit")),
    db: Session = Depends(get_db),
):
    try:
        row, content, filename = asset_service.update_phone_sim(
            db,
            handover_id,
            mobile_number=payload.mobile_number,
            sim_number=payload.sim_number,
            asset_code=payload.asset_code,
            particulars=payload.particulars,
            handover_date=payload.handover_date,
            handed_over_by=payload.handed_over_by,
            remarks=payload.remarks,
            sync_directory_phone=payload.sync_directory_phone,
            user_id=current_user.user_id,
        )
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except Exception as exc:
        logger.error(f"Phone/SIM update failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update Phone/SIM handover") from None

    return _file_response(content, filename, XLSX, row.id, row.transfer_no or "")


@router.put("/handovers/{handover_id}/other", summary="Edit Other Asset handover + re-download form")
def update_other(
    handover_id: int,
    payload: OtherUpdatePayload,
    current_user: User = Depends(require_permission(MODULE, "edit")),
    db: Session = Depends(get_db),
):
    try:
        row, content, filename = asset_service.update_other(
            db,
            handover_id,
            items=[i.model_dump() for i in payload.items] if payload.items is not None else None,
            handover_date=payload.handover_date,
            handed_over_by=payload.handed_over_by,
            remarks=payload.remarks,
            user_id=current_user.user_id,
        )
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except Exception as exc:
        logger.error(f"Other asset update failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update Other Asset handover") from None

    return _file_response(content, filename, "application/pdf", row.id, row.transfer_no or "")


@router.post("/handovers/{handover_id}/return", response_model=dict, summary="Mark asset returned")
def return_asset(
    handover_id: int,
    payload: ReturnPayload,
    current_user: User = Depends(require_permission(MODULE, "edit")),
    db: Session = Depends(get_db),
):
    try:
        row = asset_service.mark_returned(
            db,
            handover_id,
            returned_date=payload.returned_date,
            clear_directory_phone=payload.clear_directory_phone,
            note=payload.note,
            user_id=current_user.user_id,
        )
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except SQLAlchemyError as exc:
        logger.error(f"Return asset failed: {exc}")
        raise HTTPException(status_code=500, detail="Failed to mark returned") from None

    return {
        "item": asset_service.public(row),
        "directory_phone_cleared": bool(getattr(row, "_phone_cleared", False)),
    }


@router.delete("/handovers/{handover_id}", response_model=dict, summary="Delete a handover record")
def delete_handover(
    handover_id: int,
    clear_directory_phone: bool = Query(True),
    current_user: User = Depends(require_permission(MODULE, "delete")),
    db: Session = Depends(get_db),
):
    try:
        meta = asset_service.delete_handover(
            db,
            handover_id,
            clear_directory_phone=clear_directory_phone,
            user_id=current_user.user_id,
        )
    except asset_service.AssetError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except SQLAlchemyError as exc:
        logger.error(f"Delete handover failed: {exc}")
        raise HTTPException(status_code=500, detail="Failed to delete handover") from None
    return {"deleted": meta}


@router.post("/handovers/{handover_id}/form", summary="Re-download filled handover form")
def download_form(
    handover_id: int,
    current_user: User = Depends(require_permission(MODULE, "view")),
    db: Session = Depends(get_db),
):
    try:
        content, filename, media = asset_service.regenerate_form(db, handover_id)
        row = asset_service.get_handover(db, handover_id)
    except asset_service.AssetError as exc:
        _bad(str(exc))
    except Exception as exc:
        logger.error(f"Regenerate form failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to build the form") from None

    return _file_response(content, filename, media, row.id, row.transfer_no or "")
