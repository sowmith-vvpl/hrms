"""
Executive Dashboard API.

  GET /dashboard   live figures for the signed-in person (needs dashboard.view)

Each section is present only when the person may see the module it comes from; otherwise it is
null and the screen leaves it out.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.user import User
from app.services import dashboard_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/dashboard", tags=["Executive Dashboard"])


@router.get("", response_model=dict, summary="Live dashboard figures for the signed-in person")
def get_dashboard(
    current_user: User = Depends(require_permission("dashboard", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    try:
        unit = get_active_business_unit(db, current_user, x_business_unit)
        return dashboard_service.build(db, current_user, unit)
    except SQLAlchemyError as exc:
        logger.error(f"Error building the dashboard: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load the dashboard")
