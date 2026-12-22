"""Lifecycle view: selected candidates through directory, probation, assets, and exit."""

import logging

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from typing import Optional

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_any_permission
from app.models.user import User
from app.services import lifecycle_service
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/lifecycle", tags=["Employee lifecycle"])


@router.get("/joiners", response_model=dict, summary="Joiners and the next step in the employee or intern path")
def list_joiners(
    current_user: User = Depends(require_any_permission(("employees", "view"), ("communication", "view"))),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        unit = get_active_business_unit(db, current_user, x_business_unit)
        include_contact = PermissionService.check_permission(db, current_user.role, "employees", "create")
        return {"items": lifecycle_service.joiner_rows(db, unit, include_contact=include_contact)}
    except SQLAlchemyError as exc:
        logger.error(f"Error listing joiners: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load joiners")
