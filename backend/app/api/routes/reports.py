"""
Daily HR Reports API.

Replaces HR's manual daily Excel tracker. All figures are computed live from the recruitment
tables (see app.services.report_service), so there is no separate report data to maintain.

Access: reports.view for reading and exporting. Exports are POST requests so the audit trail
records who downloaded which report for which month. Scoped to the active business unit.
"""

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.user import User
from app.services import report_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["Daily HR Reports"])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

BUILDERS = {
    "recruitment": report_service.recruitment_summary,
    "onboarding": report_service.onboarding_summary,
}


class ExportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report: Literal["recruitment", "onboarding"]
    month: str = Field(..., pattern=report_service.MONTH_PATTERN)


def _month_or_400(value: Optional[str]):
    try:
        return report_service.parse_month(value)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def _build(db: Session, report: str, month: Optional[str], unit: str) -> dict:
    year, mon = _month_or_400(month)
    try:
        return BUILDERS[report](db, year, mon, unit)
    except SQLAlchemyError as exc:
        logger.error(f"Error building the {report} report for {month}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to build the report")


@router.get("/months", response_model=dict, summary="Months that have report data (newest first)")
def list_months(
    current_user: User = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    try:
        months = report_service.available_months(db, unit)
    except SQLAlchemyError as exc:
        logger.error(f"Error listing report months: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to list report months")
    current = months[0]["value"] if months else report_service.month_key(*report_service.parse_month(None))
    return {"months": months, "current": current}


@router.get("/recruitment", response_model=dict, summary="Daily recruitment summary for a month")
def recruitment_report(
    month: Optional[str] = Query(None, max_length=7, description="YYYY-MM (defaults to the current month)"),
    current_user: User = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    return _build(db, "recruitment", month, unit)


@router.get("/onboarding", response_model=dict, summary="Department-wise daily onboarding for a month")
def onboarding_report(
    month: Optional[str] = Query(None, max_length=7, description="YYYY-MM (defaults to the current month)"),
    current_user: User = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    return _build(db, "onboarding", month, unit)


@router.post("/export", summary="Download a report as an Excel workbook (.xlsx)")
def export_report(
    payload: ExportPayload,
    current_user: User = Depends(require_permission("reports", "view")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    data = _build(db, payload.report, payload.month, unit)
    try:
        content = report_service.build_workbook(payload.report, data)
    except Exception as exc:  # openpyxl errors are not SQLAlchemy errors
        logger.error(f"Error writing the {payload.report} workbook for {payload.month}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create the Excel file")
    filename = report_service.export_filename(payload.report, data["month"])
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
