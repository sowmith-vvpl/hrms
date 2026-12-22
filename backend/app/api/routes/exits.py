"""
Resignations and the Exit Interview.

How it works in the office:
  1. A person tells HR they are leaving. HR records the resignation date and decides the last
     working day (15 days, 30 days, any number) - permission employeeDirectory.manage_exit.
  2. On the last working day HR starts the exit interview and hands the screen to the person, who
     fills in the company's Exit Interview form. Permission employeeDirectory.exit_interview.
  3. The person hands back; HR types their password to get their own part (comments, rehire) and
     finalises it. The filled form is printed from here as a PDF, signed on paper, and stays on the
     employee's profile (saved in the database, reprintable exactly).

  POST /employees/{id}/exit                    record a resignation
  PUT  /employees/{id}/exit                    change its dates (before the interview starts)
  POST /employees/{id}/exit/withdraw           revoke it: the person stays (any time before the last day has
                                               passed; an exit interview already started is kept, but frozen).
                                               Someone who already left is brought back with reactivate.
  GET  /exit-interviews/form                   the form (questions, reasons, limits)
  POST /exit-interviews                        start the interview (opens on the last working day)
  GET  /exit-interviews?employee_profile_id=   the interviews of one employee (no answers)
  GET  /exit-interviews/{id}                   one interview (answers are withheld while the form is locked)
  PUT  /exit-interviews/{id}/answers           save the employee's answers (draft)
  POST /exit-interviews/{id}/submit            the employee hands the form back
  POST /exit-interviews/{id}/unlock            HR's password: opens HR's part (or just leaves the hand-over screen)
  PUT  /exit-interviews/{id}/hr                save HR's part
  POST /exit-interviews/{id}/finalise          lock the form for printing
  POST /exit-interviews/{id}/reopen            (manage_exit) reopen a finalised form
  POST /exit-interviews/{id}/cancel            throw away a draft started by mistake (HR's password)
  POST /exit-interviews/{id}/pdf               the filled form as a PDF (POST so every print is audited)

What the person wrote never goes into lists or the audit trail, and while the form is locked
(handed to the employee, or handed back but HR's password not typed yet) the server will not send it.
"""

import logging
import math
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routes.employees import _bad, _detail, _find_or_404
from app.core.business_unit import BUSINESS_UNIT_HEADER, get_active_business_unit
from app.core.database import get_db
from app.core.dates import today_local
from app.core.rbac import require_permission
from app.core.special_permissions import EMPLOYEE_DIRECTORY_MODULE
from app.exit_interview import definition as form
from app.exit_interview import fonts as form_fonts
from app.exit_interview import pdf as exit_pdf
from app.models.employee_exit import EXIT_OPEN, EXIT_WITHDRAWN, EmployeeExit
from app.models.employee_profile import EmployeeProfile
from app.models.exit_interview import (
    INTERVIEW_DRAFT, INTERVIEW_EMPLOYEE_DONE, INTERVIEW_FINAL, ExitInterview,
)
from app.models.user import User
from app.schemas.exits import (
    EmployeePart, ExitPayload, FinalisePayload, HrPart, PasswordPayload, StartInterviewPayload, SubmitPayload,
)
from app.services import exit_service
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Exit Interviews"])

MANAGE = "manage_exit"
INTERVIEW = "exit_interview"
MAX_PASSWORD_ATTEMPTS = 5
LOCK_MINUTES = 10


# ==================== Helpers ====================

def _display_name(user: User) -> str:
    return user.full_name or user.username


def _conflict(message: str):
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def _unprocessable(message: str):
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=message)


def _commit(db: Session, what: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _conflict("An exit interview was already started for this resignation")
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Error while trying to {what}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to {what}")


def _check_dates(profile: EmployeeProfile, payload: ExitPayload) -> None:
    if payload.resignation_date < profile.date_of_joining:
        _bad("The resignation date is before the date of joining")


# ==================== Resignation ====================

@router.post("/employees/{profile_id}/exit", response_model=dict, status_code=status.HTTP_201_CREATED,
             summary="Record that an employee has resigned")
def record_resignation(
    profile_id: int,
    payload: ExitPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, MANAGE)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    profile = _find_or_404(db, profile_id, unit)
    if not profile.is_active:
        _bad("This person no longer works here")
    if exit_service.open_exit(db, profile.id):
        _conflict("A resignation is already recorded for this person. Change its dates instead")
    _check_dates(profile, payload)

    db.add(EmployeeExit(
        employee_profile_id=profile.id,
        resignation_date=payload.resignation_date,
        last_working_day=payload.last_working_day,
        status=EXIT_OPEN,
        recorded_by=current_user.user_id,
        recorded_by_name=_display_name(current_user),
        updated_by=current_user.user_id,
    ))
    _commit(db, "record the resignation")
    return _detail(db, current_user, profile)


@router.put("/employees/{profile_id}/exit", response_model=dict, summary="Change the dates of a resignation")
def update_resignation(
    profile_id: int,
    payload: ExitPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, MANAGE)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    profile = _find_or_404(db, profile_id, unit)
    row = exit_service.open_exit(db, profile.id)
    if not row:
        _conflict("There is no open resignation to change")
    if exit_service.interview_for(db, row.id):
        _conflict("The exit interview was already started, so the dates can no longer be changed")
    _check_dates(profile, payload)

    row.resignation_date = payload.resignation_date
    row.last_working_day = payload.last_working_day
    row.updated_by = current_user.user_id
    _commit(db, "change the resignation")
    return _detail(db, current_user, profile)


@router.post("/employees/{profile_id}/exit/withdraw", response_model=dict, summary="The employee is staying after all")
def withdraw_resignation(
    profile_id: int,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, MANAGE)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    profile = _find_or_404(db, profile_id, unit)
    row = exit_service.open_exit(db, profile.id)
    if not row:
        _conflict("There is no open resignation to revoke")
    # An exit interview that was already started is kept in the database as it is (nothing is
    # deleted), but it can no longer be changed: see _interview_or_404(writable=True).

    row.status = EXIT_WITHDRAWN
    row.closed_at = datetime.utcnow()
    row.closed_by = current_user.user_id
    row.updated_by = current_user.user_id
    _commit(db, "withdraw the resignation")
    return _detail(db, current_user, profile)


# ==================== Exit interview ====================

def _interview_or_404(db: Session, interview_id: int, *, writable: bool = False) -> ExitInterview:
    """The interview. With writable=True it must still belong to a live resignation (not a revoked one)."""
    try:
        row = db.query(ExitInterview).filter(ExitInterview.id == interview_id).first()
        revoked = bool(row) and writable and bool(
            db.query(EmployeeExit.id)
            .filter(EmployeeExit.id == row.exit_id, EmployeeExit.status == EXIT_WITHDRAWN)
            .first()
        )
    except SQLAlchemyError as exc:
        logger.error(f"Error loading exit interview {interview_id}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load the exit interview")
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exit interview not found")
    if revoked:
        _conflict("This resignation was revoked, so the exit interview can no longer be changed")
    return row


def _full(interview: ExitInterview) -> dict:
    """The interview with its answers, except while the form is locked (the server will not send them)."""
    locked = interview.status == INTERVIEW_EMPLOYEE_DONE and not interview.hr_unlocked
    employee = interview.employee_answers or form.empty_employee()
    hr = interview.hr_answers or form.empty_hr()
    header = interview.header or {}
    data = {
        **exit_service.interview_meta(interview),
        "employee_name": header.get("employee_name", ""),
        "header": header,
        "locked": locked,
        "employee": None if locked else employee,
        "hr": None if locked else hr,
        "reason_label": None if locked else form.reason_label(form.effective_reason(employee, hr)),
    }
    return data


def _check_password(db: Session, user: User, interview: ExitInterview, password: str) -> None:
    """HR's own password, with a limit on wrong tries (the screen is in someone else's hands)."""
    now = datetime.utcnow()
    if interview.unlock_locked_until and interview.unlock_locked_until > now:
        minutes = max(1, math.ceil((interview.unlock_locked_until - now).total_seconds() / 60))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many wrong passwords. Try again in {minutes} minute{'' if minutes == 1 else 's'}",
        )
    if not AuthService.verify_password(password, user.password_hash):
        interview.unlock_failures = (interview.unlock_failures or 0) + 1
        if interview.unlock_failures >= MAX_PASSWORD_ATTEMPTS:
            interview.unlock_failures = 0
            interview.unlock_locked_until = now + timedelta(minutes=LOCK_MINUTES)
            message = f"Wrong password. Locked for {LOCK_MINUTES} minutes"
        else:
            left = MAX_PASSWORD_ATTEMPTS - interview.unlock_failures
            message = f"Wrong password ({left} {'try' if left == 1 else 'tries'} left)"
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)
    interview.unlock_failures = 0
    interview.unlock_locked_until = None


def _refresh_header(db: Session, interview: ExitInterview) -> None:
    profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == interview.employee_profile_id).first()
    row = db.query(EmployeeExit).filter(EmployeeExit.id == interview.exit_id).first()
    if profile and row:
        interview.header = exit_service.interview_header(db, profile, row)


@router.get("/exit-interviews/form", response_model=dict, summary="The exit interview form")
def get_form(current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW))):
    return form.describe()


@router.post("/exit-interviews", response_model=dict, status_code=status.HTTP_201_CREATED,
             summary="Start the exit interview (opens on the last working day)")
def start_interview(
    payload: StartInterviewPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    profile = _find_or_404(db, payload.employee_profile_id, unit)
    today = today_local()
    exit_service.close_finished(db, today)
    row = exit_service.latest_exit(db, profile.id)
    if not row:
        _conflict("Record the resignation first")
    if exit_service.state(row, today) == "serving":
        _conflict(f"The exit interview opens on the last working day ({exit_pdf.format_day(row.last_working_day.isoformat())})")
    if exit_service.interview_for(db, row.id):
        _conflict("An exit interview was already started for this resignation")

    interview = ExitInterview(
        exit_id=row.id,
        employee_profile_id=profile.id,
        template_version=form.FORM_VERSION,
        status=INTERVIEW_DRAFT,
        header=exit_service.interview_header(db, profile, row),
        employee_answers=form.empty_employee(),
        hr_answers=form.empty_hr(),
        hr_unlocked=False,
        exact_font=form_fonts.font_status()["exact"],
        started_by=current_user.user_id,
        started_by_name=_display_name(current_user),
    )
    db.add(interview)
    _commit(db, "start the exit interview")
    db.refresh(interview)
    return _full(interview)


@router.get("/exit-interviews", response_model=dict, summary="Exit interviews of one employee")
def list_interviews(
    employee_profile_id: int = Query(..., ge=1),
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    try:
        rows = (
            db.query(ExitInterview)
            .filter(ExitInterview.employee_profile_id == employee_profile_id)
            .order_by(ExitInterview.id.desc())
            .limit(20)
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error(f"Error listing exit interviews: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch the exit interviews")
    return {"items": [exit_service.interview_meta(r) for r in rows]}


@router.get("/exit-interviews/{interview_id}", response_model=dict, summary="One exit interview")
def get_interview(
    interview_id: int,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    return _full(_interview_or_404(db, interview_id))


@router.put("/exit-interviews/{interview_id}/answers", response_model=dict, summary="Save the employee's answers")
def save_answers(
    interview_id: int,
    payload: EmployeePart,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id, writable=True)
    if interview.status != INTERVIEW_DRAFT:
        _conflict("The form has already been handed back")
    try:
        interview.employee_answers = form.merge_employee(interview.employee_answers or form.empty_employee(), payload.employee)
    except form.ExitFormError as exc:
        _unprocessable(str(exc))
    _commit(db, "save the answers")
    return _full(interview)


@router.post("/exit-interviews/{interview_id}/submit", response_model=dict, summary="The employee hands the form back")
def submit_answers(
    interview_id: int,
    payload: SubmitPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id, writable=True)
    if interview.status != INTERVIEW_DRAFT:
        _conflict("The form has already been handed back")
    try:
        interview.employee_answers = form.merge_employee(
            interview.employee_answers or form.empty_employee(), payload.employee or {}, submit=True
        )
    except form.ExitFormError as exc:
        _unprocessable(str(exc))
    interview.status = INTERVIEW_EMPLOYEE_DONE
    interview.hr_unlocked = False
    interview.employee_submitted_at = datetime.utcnow()
    _commit(db, "hand the form back")
    return _full(interview)


@router.post("/exit-interviews/{interview_id}/unlock", response_model=dict, summary="HR's password: open HR's part")
def unlock_interview(
    interview_id: int,
    payload: PasswordPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id)
    if interview.status == INTERVIEW_FINAL:
        _conflict("This exit interview is already finalised")
    _check_password(db, current_user, interview, payload.password)
    if interview.status == INTERVIEW_EMPLOYEE_DONE:
        interview.hr_unlocked = True
        _refresh_header(db, interview)
    _commit(db, "unlock the exit interview")
    return _full(interview)


def _require_hr_stage(interview: ExitInterview) -> None:
    if interview.status != INTERVIEW_EMPLOYEE_DONE:
        _conflict("HR's part opens after the employee hands the form back")
    if not interview.hr_unlocked:
        _conflict("Type HR's password on the hand-back screen first")


@router.put("/exit-interviews/{interview_id}/hr", response_model=dict, summary="Save HR's part")
def save_hr(
    interview_id: int,
    payload: HrPart,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id, writable=True)
    _require_hr_stage(interview)
    try:
        interview.hr_answers = form.merge_hr(interview.hr_answers or form.empty_hr(), payload.hr)
    except form.ExitFormError as exc:
        _unprocessable(str(exc))
    _commit(db, "save HR's part")
    return _full(interview)


@router.post("/exit-interviews/{interview_id}/finalise", response_model=dict, summary="Lock the form for printing")
def finalise_interview(
    interview_id: int,
    payload: FinalisePayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id, writable=True)
    _require_hr_stage(interview)
    try:
        interview.hr_answers = form.merge_hr(
            interview.hr_answers or form.empty_hr(), payload.hr or {}, finalise=True,
            employee=interview.employee_answers or form.empty_employee(),
        )
    except form.ExitFormError as exc:
        _unprocessable(str(exc))
    _refresh_header(db, interview)
    interview.status = INTERVIEW_FINAL
    interview.hr_unlocked = False
    interview.finalised_by = current_user.user_id
    interview.finalised_by_name = _display_name(current_user)
    interview.finalised_at = datetime.utcnow()
    _commit(db, "finalise the exit interview")
    return _full(interview)


@router.post("/exit-interviews/{interview_id}/reopen", response_model=dict, summary="Reopen a finalised exit interview")
def reopen_interview(
    interview_id: int,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, MANAGE)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id, writable=True)
    if interview.status != INTERVIEW_FINAL:
        _conflict("Only a finalised exit interview can be reopened")
    interview.status = INTERVIEW_EMPLOYEE_DONE
    interview.hr_unlocked = False  # HR types their password again before changing anything
    interview.finalised_by = None
    interview.finalised_by_name = None
    interview.finalised_at = None
    _commit(db, "reopen the exit interview")
    return _full(interview)


@router.post("/exit-interviews/{interview_id}/cancel", response_model=dict, summary="Throw away a draft started by mistake")
def cancel_interview(
    interview_id: int,
    payload: PasswordPayload,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id)
    if interview.status != INTERVIEW_DRAFT:
        _conflict("Only a form that is still with the employee can be thrown away")
    _check_password(db, current_user, interview, payload.password)
    name = (interview.header or {}).get("employee_name", "")
    db.delete(interview)
    _commit(db, "cancel the exit interview")
    return {"cancelled": True, "employee_name": name}


@router.post("/exit-interviews/{interview_id}/pdf", summary="The filled form as a PDF")
def interview_pdf(
    interview_id: int,
    current_user: User = Depends(require_permission(EMPLOYEE_DIRECTORY_MODULE, INTERVIEW)),
    db: Session = Depends(get_db),
):
    interview = _interview_or_404(db, interview_id)
    ready = interview.status == INTERVIEW_FINAL or (interview.status == INTERVIEW_EMPLOYEE_DONE and interview.hr_unlocked)
    if not ready:
        _conflict("The PDF is available once HR has opened HR's part")

    header = interview.header or {}
    try:
        content = exit_pdf.render(header, form.combined(interview.employee_answers or {}, interview.hr_answers or {}))
        filename = exit_pdf.file_name(header)
    except Exception as exc:  # reportlab / font problems are not user errors
        logger.error(f"Error drawing exit interview {interview_id}: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create the PDF")

    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"', "Cache-Control": "no-store"},
    )
