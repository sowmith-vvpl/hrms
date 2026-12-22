"""
Recognition certificates from the Employee Directory.

  GET  /certificates/types     Best Employee / Best Performer
  POST /certificates/generate  pick employee + month → exact PDF from the Word template

Uses the same Generate letters permission as other employee documents.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.certificates import service
from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_permission
from app.core.special_permissions import EMPLOYEE_DIRECTORY_MODULE
from app.models.employee_profile import EmployeeProfile
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/certificates", tags=["Certificates"])
GENERATE = "generate_letters"


class CertificatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    certificate_key: str = Field(..., min_length=1, max_length=40)
    employee_profile_id: int = Field(..., ge=1)
    award_month: str = Field(..., min_length=7, max_length=7, pattern=r"^\d{4}-\d{2}$")


@router.get("/types", response_model=dict, summary="Certificate types that can be generated")
def list_types(
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, GENERATE)),
):
    return {"types": service.list_types()}


@router.post("/generate", summary="Generate a filled certificate PDF")
def generate_certificate(
    payload: CertificatePayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, GENERATE)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    person = (
        db.query(EmployeeProfile)
        .filter(
            EmployeeProfile.id == payload.employee_profile_id,
            EmployeeProfile.business_unit == unit,
        )
        .first()
    )
    if not person:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    if not person.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Pick someone who is still in the directory (active)",
        )

    try:
        content, filename, title = service.generate_pdf(
            certificate_key=payload.certificate_key,
            full_name=person.full_name,
            employee_id=person.employee_id,
            department=person.department,
            award_month=payload.award_month,
        )
    except service.CertificateError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    except Exception as exc:
        logger.error(f"Certificate generate failed: {type(exc).__name__}: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create the certificate PDF",
        ) from None

    who = current_user.full_name or current_user.username
    logger.info(
        "Certificate %s for %s (%s) month=%s by %s",
        payload.certificate_key,
        person.full_name,
        person.employee_id,
        payload.award_month,
        who,
    )

    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Certificate-Title": title,
            "Access-Control-Expose-Headers": "Content-Disposition, X-Certificate-Title",
        },
    )
