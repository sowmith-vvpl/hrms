"""
Letters API: print internship / offer letters as PDFs from a template.

Relieving letters are also prepared here automatically on a resignation's last working day (see
services/relieving_service.py); they are listed, opened and reprinted like any other letter.

Access: the "Generate letters" permission (employeeDirectory.generate_letters). It is separate from
seeing the directory because a letter carries salary.

  GET  /letters/templates      what can be generated and which details each letter needs
  POST /letters                issue a letter (validated, stored, audited); returns its details
  POST /letters/{id}/pdf       the PDF of an issued letter (POST so every print is audited)
  GET  /letters                letters issued for one employee (no amounts)

The amount typed for a letter is stored with the letter so it can be reprinted exactly, but it is
never returned by the list and never written to the audit trail.
"""

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_permission
from app.core.special_permissions import EMPLOYEE_DIRECTORY_MODULE
from app.letters import service
from app.models.employee_letter import EmployeeLetter
from app.models.employee_profile import EmployeeProfile
from app.models.user import User
from app.services import relieving_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/letters", tags=["Letters"])

GENERATE = "generate_letters"


class LetterPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_key: str = Field(..., min_length=1, max_length=40)
    employee_profile_id: Optional[int] = Field(None, ge=1)
    fields: dict


def _display_name(user: User) -> str:
    return user.full_name or user.username


def _meta(letter: EmployeeLetter) -> dict:
    return relieving_service.letter_meta(letter)


def _bad(message: str):
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=message)


@router.get("/templates", response_model=dict, summary="Letters that can be generated")
def list_templates(
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, GENERATE)),
):
    return {
        "templates": [service.describe(t) for t in service.list_templates()],
        "font": service.font_status(),
    }


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED, summary="Issue a letter")
def create_letter(
    payload: LetterPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, GENERATE)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    try:
        template = service.get_template(payload.template_key)
        clean = service.clean_fields(template, payload.fields)
        service.validate_layout(template, clean)  # fit-check only — full PDF is drawn once below / on /pdf
    except service.LetterInputError as exc:
        _bad(str(exc))

    try:
        if payload.employee_profile_id is not None:
            exists = (
                db.query(EmployeeProfile.id)
                .filter(
                    EmployeeProfile.id == payload.employee_profile_id,
                    EmployeeProfile.business_unit == unit,
                )
                .first()
            )
            if not exists:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")

        letter = EmployeeLetter(
            template_key=template["key"],
            template_version=template["version"],
            employee_profile_id=payload.employee_profile_id,
            recipient_name=clean["recipient_name"],
            letter_date=date.fromisoformat(str(clean["letter_date"])),
            fields=clean,
            exact_font=service.template_font_status(template)["exact"],
            created_by=current_user.user_id,
            created_by_name=_display_name(current_user),
        )
        db.add(letter)
        db.commit()
        db.refresh(letter)
        return _meta(letter)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Error issuing a letter: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to save the letter")


@router.post("/with-pdf", summary="Issue a letter and return its PDF in one step")
def create_letter_with_pdf(
    payload: LetterPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, GENERATE)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """One round-trip for Generate letter: save + draw once. Meta is returned in response headers."""
    meta = create_letter(payload, current_user, db, x_business_unit)
    try:
        template = service.get_template(meta["template_key"])
        # fields were just validated; load the saved row for the canonical copy
        letter = db.query(EmployeeLetter).filter(EmployeeLetter.id == meta["id"]).first()
        content = service.cached_pdf(letter.id, template, letter.fields)
        filename = service.file_name(template, letter.fields)
    except service.LetterInputError as exc:
        _bad(str(exc))
    except Exception as exc:
        logger.error(f"Error drawing letter {meta.get('id')}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create the PDF")

    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Letter-Id": str(meta["id"]),
            "X-Letter-Title": meta.get("title") or "",
            "X-Exact-Font": "1" if meta.get("exact_font") else "0",
            "X-Font-Family": meta.get("font_family") or "",
            "Access-Control-Expose-Headers": "Content-Disposition, X-Letter-Id, X-Letter-Title, X-Exact-Font, X-Font-Family",
        },
    )


@router.post("/{letter_id}/pdf", summary="The PDF of an issued letter")
def letter_pdf(
    letter_id: int,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, GENERATE)),
    db: Session = Depends(get_db),
):
    try:
        letter = db.query(EmployeeLetter).filter(EmployeeLetter.id == letter_id).first()
    except SQLAlchemyError as exc:
        logger.error(f"Error loading letter {letter_id}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load the letter")
    if not letter:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Letter not found")

    try:
        template = service.get_template(letter.template_key)
        content = service.cached_pdf(letter.id, template, letter.fields)
        filename = service.file_name(template, letter.fields)
    except service.LetterInputError as exc:
        _bad(str(exc))
    except Exception as exc:  # reportlab / font problems are not user errors
        logger.error(f"Error drawing letter {letter_id}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create the PDF")

    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get("", response_model=dict, summary="Letters issued for an employee")
def list_letters(
    employee_profile_id: int = Query(..., ge=1),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, GENERATE)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    person = (
        db.query(EmployeeProfile.id)
        .filter(EmployeeProfile.id == employee_profile_id, EmployeeProfile.business_unit == unit)
        .first()
    )
    if not person:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    try:
        rows = (
            db.query(EmployeeLetter)
            .filter(EmployeeLetter.employee_profile_id == employee_profile_id)
            .order_by(EmployeeLetter.created_at.desc(), EmployeeLetter.id.desc())
            .limit(limit)
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error(f"Error listing letters: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch letters")
    return {"items": [_meta(r) for r in rows]}
