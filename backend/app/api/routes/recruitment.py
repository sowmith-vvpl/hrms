"""
Recruitment & Walk-Ins API.

Flow (one evaluation sheet, filled in turn):
  1. HR logs the walk-in (round 1) and either:
     a) Allocates the next round to a specific person, OR
     b) Rejects the candidate directly in Round 1 if they don't meet basic criteria
  2. If allocated, the allocated person interviews the candidate and then either sends the candidate 
     to the final HR discussion, allocates one more round to someone else, or rejects.
  3. HR's final discussion (salary, timings, culture) marks the candidate Selected or Rejected.

Access (role permission matrix):
  recruitment.view / create / edit       - HR module access, logging walk-ins, editing walk-in details
  evaluation.view                        - "Interview Evaluation" module: an interviewer's own inbox
                                           (recruitment access is NOT needed to take an interview)
  interviewRounds.view_all               - see every candidate (otherwise only those allocated to you)
  interviewRounds.allocate               - choose who takes the next round
  interviewRounds.take_interview         - can be chosen as an interviewer
  interviewRounds.hr_final               - run the final HR discussion
Every write is recorded in the audit trail by the audit middleware, and every step is also kept
in the candidate's own history (candidate_actions).

NEW FEATURE - Round 1 Direct Rejection:
  HR can now reject a candidate directly in Round 1 (walk-in stage) using /candidates/{candidate_id}/reject-round1
  This prevents the need to allocate an interview round if the candidate doesn't meet basic criteria.
  The rejection creates a Round 1 evaluation record and is properly recorded in the candidate's history.
"""

import logging
from datetime import datetime
from typing import Dict, Optional

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.business_unit import (
    BUSINESS_UNIT_HEADER,
    DEFAULT_UNIT,
    get_active_business_unit,
    normalize_unit,
    unit_access,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.interview_rounds import ROUNDS_MODULE
from app.core.rbac import require_any_permission, require_permission
from app.models.candidate import (
    FIRST_INTERVIEW_ROUND,
    OPEN_STAGES,
    PIPELINE_STAGES,
    Candidate,
    CandidateAction,
    CandidateEvaluation,
)
from app.models.role_permission import RolePermission
from app.models.user import User
from app.schemas.recruitment import (
    AllocatePayload,
    FinalPayload,
    RejectPayload,
    RejectInRound1Payload,
    RoundDecisionPayload,
    RoundNotesPayload,
    WalkInCreatePayload,
    WalkInPayload,
)
from app.services.department_service import DepartmentService
from app.services import resume_service
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recruitment", tags=["Recruitment & Walk-Ins"])

WALK_IN_FIELDS = (
    "full_name", "phone", "department", "position", "referrer", "languages",
    "expected_salary", "previous_salary", "reason_for_leaving",
)
ROUND_FIELDS = ("interview_date", "experience", "review", "overall_feedback", "rating", "remarks", "note")
FINAL_FIELDS = ("approved_salary", "approved_by", "joining_date", "final_notes")
MIN_REASON = 3

# The shared evaluation sheet is reached from two modules: HR works from "Recruitment & Walk-Ins",
# interviewers from "Interview Evaluation". Either module's view access is enough to open the sheet;
# what a person may actually see or do is decided by interviewRounds permissions and the allocation.
SHEET_ACCESS = (("recruitment", "view"), ("evaluation", "view"))


# ==================== Helpers ====================

def _display_name(user: User) -> str:
    return user.full_name or user.username


def _access(db: Session, user: User) -> Dict[str, bool]:
    def has(module: str, action: str) -> bool:
        return PermissionService.check_permission(db, user.role, module, action)

    return {
        "edit": has("recruitment", "edit"),
        "create": has("recruitment", "create"),
        "view_all": has(ROUNDS_MODULE, "view_all"),
        "allocate": has(ROUNDS_MODULE, "allocate"),
        "take_interview": has(ROUNDS_MODULE, "take_interview"),
        "hr_final": has(ROUNDS_MODULE, "hr_final"),
    }


def _can_see(candidate: Candidate, user: User, access: Dict[str, bool]) -> bool:
    if access["view_all"]:
        return True
    if candidate.assigned_to and candidate.assigned_to == user.user_id:
        return True
    return candidate.stage == "final-review" and access["hr_final"]


def _unit_of(candidate: Candidate) -> str:
    return normalize_unit(getattr(candidate, "business_unit", None)) or DEFAULT_UNIT


def _load(db: Session, candidate_id: int) -> Optional[Candidate]:
    return (
        db.query(Candidate)
        .options(selectinload(Candidate.evaluations), selectinload(Candidate.actions))
        .filter(Candidate.id == candidate_id)
        .first()
    )


def _visible_or_404(
    db: Session,
    candidate_id: int,
    user: User,
    access: Dict[str, bool],
    unit: str,
) -> Candidate:
    candidate = _load(db, candidate_id)
    # Same answer for "does not exist", "wrong universe", and "not yours"
    if not candidate or _unit_of(candidate) != unit or not _can_see(candidate, user, access):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    return candidate


def _forbid(message: str):
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


def _bad(message: str):
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def _interviewer_role_names(db: Session) -> set:
    names = set()
    for role in db.query(RolePermission).all():
        if ((role.permissions or {}).get(ROUNDS_MODULE) or {}).get("take_interview") is True:
            names.add(role.role)
    return names


def _interviewer_or_400(db: Session, user_id: str) -> User:
    person = db.query(User).filter(User.user_id == user_id, User.is_active.is_(True)).first()
    if not person or person.role not in _interviewer_role_names(db):
        _bad("Choose an active staff member who is allowed to take interviews")
    return person


def _current_round(candidate: Candidate) -> Optional[CandidateEvaluation]:
    for evaluation in candidate.evaluations:
        if evaluation.round_number == candidate.current_round:
            return evaluation
    return None


def _record(candidate: Candidate, user: User, action: str, from_stage: str, *,
            round_number: Optional[int] = None, target: Optional[User] = None, notes: Optional[str] = None):
    candidate.actions.append(CandidateAction(
        action=action,
        round_number=round_number,
        from_stage=from_stage,
        to_stage=candidate.stage,
        actor_user_id=user.user_id,
        actor_name=_display_name(user),
        actor_role=user.role,
        target_user_id=target.user_id if target else None,
        target_name=_display_name(target) if target else None,
        notes=notes,
    ))


def _allocate_round(candidate: Candidate, round_number: int, person: User, by: User) -> None:
    candidate.evaluations.append(CandidateEvaluation(
        round_number=round_number,
        status="draft",
        assigned_by=by.user_id,
        assigned_by_name=_display_name(by),
        assigned_at=datetime.utcnow(),
    ))
    candidate.stage = "interviewing"
    candidate.current_round = round_number
    candidate.assigned_to = person.user_id
    candidate.assigned_to_name = _display_name(person)


def _clear_assignment(candidate: Candidate) -> None:
    candidate.assigned_to = None
    candidate.assigned_to_name = None


def _view(candidate: Candidate, user: User, access: Dict[str, bool], full: bool = True) -> dict:
    data = candidate.to_dict(include_evaluations=full)
    if not full:
        data["evaluations"] = [e.to_summary() for e in candidate.evaluations]
    if full:
        data["history"] = [a.to_dict() for a in candidate.actions]
    is_assignee = bool(candidate.assigned_to) and candidate.assigned_to == user.user_id
    current = _current_round(candidate)
    round_open = candidate.stage == "interviewing" and current is not None and current.status != "completed"
    working = round_open and is_assignee and access["take_interview"]
    data["access"] = {
        "edit_details": access["view_all"] and access["edit"],
        "allocate": access["view_all"] and access["allocate"] and (
            candidate.stage == "walk-in" or round_open
        ),
        "work_round": working,
        "next_round": working and access["allocate"] and (candidate.current_round or 0) < settings.MAX_INTERVIEW_ROUNDS,
        "final": candidate.stage == "final-review" and access["hr_final"],
        "reject": access["view_all"] and access["edit"] and candidate.stage in OPEN_STAGES,
        "resume": access["view_all"] and (access["edit"] or access["create"]),
        "reject_round1": access["view_all"] and access["edit"] and candidate.stage == "walk-in",
    }
    data["max_rounds"] = settings.MAX_INTERVIEW_ROUNDS
    return data


def _commit(db: Session, candidate: Candidate, what: str) -> None:
    try:
        db.commit()
        db.refresh(candidate)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Error while trying to {what} (candidate {candidate.id}): {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to {what}")


# ==================== Round 1: HR logs the walk-in ====================

@router.post(
    "/candidates",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Log a new walk-in candidate and optionally allocate the next round",
)
def create_candidate(
    payload: WalkInCreatePayload,
    current_user: User = Depends(require_permission("recruitment", "create")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    person = None
    if payload.reject_reason:
        # Same rule as rejecting a saved walk-in: HR with view-all and recruitment edit
        if not (access["view_all"] and access["edit"]):
            _forbid("Only HR can reject a candidate in Round 1")
        if len(payload.reject_reason) < MIN_REASON:
            _bad("Please provide a reason for rejection (at least 3 characters)")
        if payload.assign_to:
            _bad("A rejected candidate cannot also be allocated an interview round")
    elif payload.assign_to:
        if not access["allocate"]:
            _forbid("You are not allowed to allocate interview rounds")
        person = _interviewer_or_400(db, payload.assign_to)

    try:
        candidate = Candidate(
            stage="walk-in",
            business_unit=unit,
            created_by=current_user.user_id,
            created_by_name=_display_name(current_user),
            updated_by=current_user.user_id,
        )
        for name in WALK_IN_FIELDS:
            setattr(candidate, name, getattr(payload, name))
        if candidate.department:
            try:
                candidate.department = DepartmentService.resolve_department_name(
                    db, candidate.department, unit=unit
                )
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        db.add(candidate)
        db.flush()  # assigns candidate.id inside the same transaction
        candidate.reference_no = f"WI-{datetime.utcnow().year}-{candidate.id:06d}"
        _record(candidate, current_user, "CREATED", None, round_number=1)
        if payload.reject_reason:
            candidate.stage = "rejected"
            candidate.rejection_reason = payload.reject_reason
            _record(candidate, current_user, "REJECTED", "walk-in", round_number=1, notes=payload.reject_reason)
        if person:
            _allocate_round(candidate, FIRST_INTERVIEW_ROUND, person, current_user)
            _record(candidate, current_user, "ALLOCATED", "walk-in", round_number=FIRST_INTERVIEW_ROUND, target=person)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Error creating candidate: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to save candidate")
    _commit(db, candidate, "save candidate")
    return _view(candidate, current_user, access)


@router.put("/candidates/{candidate_id}", response_model=dict, summary="Update the walk-in details (HR)")
def update_candidate(
    candidate_id: int,
    payload: WalkInPayload,
    current_user: User = Depends(require_permission("recruitment", "edit")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    if not access["view_all"]:
        _forbid("Only HR can change the walk-in details")
    previous_department = candidate.department
    for name in WALK_IN_FIELDS:
        setattr(candidate, name, getattr(payload, name))
    if candidate.department:
        try:
            candidate.department = DepartmentService.resolve_department_name(
                db, candidate.department, unit=unit, current=previous_department
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    candidate.updated_by = current_user.user_id
    _commit(db, candidate, "save candidate")
    return _view(candidate, current_user, access)


# ==================== Resume (PDF or a photo of it) ====================

@router.post("/candidates/{candidate_id}/resume", response_model=dict, summary="Upload or replace the candidate's resume (HR)")
async def upload_resume(
    candidate_id: int,
    file: UploadFile = File(...),
    # HR who log walk-ins (create) attach the resume as they log it; editors may replace it later
    current_user: User = Depends(require_any_permission(("recruitment", "create"), ("recruitment", "edit"))),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    if not (access["view_all"] and (access["edit"] or access["create"])):
        _forbid("Only HR can change the resume")
    data = await file.read(resume_service.MAX_BYTES + 1)
    new_key = resume_service.store(candidate.id, data, file.content_type)
    old_key = candidate.resume_file
    candidate.resume_file = new_key
    candidate.updated_by = current_user.user_id
    try:
        _commit(db, candidate, "save the resume")
    except HTTPException:
        resume_service.delete(new_key)  # do not leave an orphan file behind
        raise
    if old_key and old_key != new_key:
        resume_service.delete(old_key)
    return _view(candidate, current_user, access)


@router.get("/candidates/{candidate_id}/resume", summary="Open the candidate's resume")
def get_resume(
    candidate_id: int,
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """Anyone who may see the candidate (HR, the allocated interviewer, final HR) may read the resume."""
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    if not candidate.resume_file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This candidate has no resume")
    data, content_type = resume_service.read(candidate.resume_file)
    name = resume_service.display_name(candidate.resume_file) or "Resume"
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": f'inline; filename="{name}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/candidates/{candidate_id}/resume", response_model=dict, summary="Remove the candidate's resume (HR)")
def delete_resume(
    candidate_id: int,
    current_user: User = Depends(require_permission("recruitment", "edit")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    if not access["view_all"]:
        _forbid("Only HR can change the resume")
    old_key = candidate.resume_file
    candidate.resume_file = None
    candidate.updated_by = current_user.user_id
    _commit(db, candidate, "remove the resume")
    resume_service.delete(old_key)
    return _view(candidate, current_user, access)


@router.post("/candidates/{candidate_id}/reject-round1", response_model=dict, summary="Reject a candidate directly in Round 1 (HR)")
def reject_candidate_round1(
    candidate_id: int,
    payload: RejectInRound1Payload,
    current_user: User = Depends(require_permission("recruitment", "edit")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """
    Allow HR to reject a candidate directly when they are in the walk-in stage (Round 1).
    This prevents the need to allocate an interview round if the candidate doesn't meet basic criteria.
    
    - Candidate must be in "walk-in" stage (no interview round allocated yet)
    - Does not create an interview round (Round 1 is the walk-in itself)
    - Records the action in the candidate's history
    - Sets the candidate stage to "rejected"
    """
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    
    if not access["view_all"]:
        _forbid("Only HR can reject a candidate in Round 1")
    
    if candidate.stage != "walk-in":
        _bad("Round 1 rejection is only available for walk-in candidates. Use the standard rejection for other stages.")
    
    if not payload.reason or len(payload.reason) < MIN_REASON:
        _bad("Please provide a reason for rejection (at least 3 characters)")
    
    from_stage = candidate.stage
    
    # Round 1 is the walk-in itself: no interview round exists, and none is invented (an invented
    # round would be counted as an interview in the daily report).
    candidate.stage = "rejected"
    candidate.rejection_reason = payload.reason
    candidate.updated_by = current_user.user_id
    _clear_assignment(candidate)
    _record(candidate, current_user, "REJECTED", from_stage, round_number=1, notes=payload.reason)

    _commit(db, candidate, "reject the candidate in Round 1")
    return _view(candidate, current_user, access)


# ==================== Allocation ====================

@router.get("/interviewers", response_model=list, summary="Staff who can be allocated an interview round")
def list_interviewers(
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    if not _access(db, current_user)["allocate"]:
        _forbid("You are not allowed to allocate interview rounds")
    try:
        roles = _interviewer_role_names(db)
        if not roles:
            return []
        users = (
            db.query(User)
            .filter(User.is_active.is_(True), User.role.in_(roles))
            .order_by(User.full_name, User.username)
            .all()
        )
        return [
            {
                "user_id": u.user_id,
                "name": _display_name(u),
                "role": u.role or "",
                "label": f"{_display_name(u)} ({u.role})" if u.role else _display_name(u),
                "is_me": u.user_id == current_user.user_id,
            }
            for u in users
            if unit in unit_access(db, u.role)
        ]
    except SQLAlchemyError as exc:
        logger.error(f"Error listing interviewers: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch interviewers")


@router.post("/candidates/{candidate_id}/allocate", response_model=dict, summary="Allocate or re-allocate the next round (HR)")
def allocate_round(
    candidate_id: int,
    payload: AllocatePayload,
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    if not (access["view_all"] and access["allocate"]):
        _forbid("You are not allowed to allocate interview rounds")
    person = _interviewer_or_400(db, payload.assign_to)
    from_stage = candidate.stage

    if candidate.stage == "walk-in":
        _allocate_round(candidate, FIRST_INTERVIEW_ROUND, person, current_user)
        _record(candidate, current_user, "ALLOCATED", from_stage, round_number=FIRST_INTERVIEW_ROUND, target=person)
    elif candidate.stage == "interviewing":
        current = _current_round(candidate)
        if current is None or current.status == "completed":
            _bad("This round is already finished")
        if candidate.assigned_to == person.user_id:
            _bad(f"Round {candidate.current_round} is already allocated to {_display_name(person)}")
        current.assigned_by = current_user.user_id
        current.assigned_by_name = _display_name(current_user)
        current.assigned_at = datetime.utcnow()
        candidate.assigned_to = person.user_id
        candidate.assigned_to_name = _display_name(person)
        _record(candidate, current_user, "REALLOCATED", from_stage, round_number=candidate.current_round, target=person)
    else:
        _bad("Rounds can only be allocated while the candidate is a walk-in or being interviewed")

    candidate.updated_by = current_user.user_id
    _commit(db, candidate, "allocate the round")
    return _view(candidate, current_user, access)


# ==================== Interview rounds (allocated person only) ====================

def _working_round(db: Session, candidate_id: int, user: User, unit: str):
    access = _access(db, user)
    candidate = _visible_or_404(db, candidate_id, user, access, unit)
    current = _current_round(candidate)
    if candidate.stage != "interviewing" or current is None or current.status == "completed":
        _bad("There is no interview round waiting on this candidate")
    if candidate.assigned_to != user.user_id or not access["take_interview"]:
        _forbid("Only the person allocated to this round can fill it")
    return access, candidate, current


def _save_notes(current: CandidateEvaluation, payload: RoundNotesPayload, user: User) -> None:
    for name in ROUND_FIELDS:
        setattr(current, name, getattr(payload, name))
    current.interviewer_user_id = user.user_id
    current.interviewer_name = _display_name(user)


@router.put("/candidates/{candidate_id}/round", response_model=dict, summary="Save the current round's notes")
def save_round(
    candidate_id: int,
    payload: RoundNotesPayload,
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access, candidate, current = _working_round(db, candidate_id, current_user, unit)
    _save_notes(current, payload, current_user)
    _commit(db, candidate, "save the round")
    return _view(candidate, current_user, access)


@router.post("/candidates/{candidate_id}/round/decision", response_model=dict, summary="Finish the current round")
def decide_round(
    candidate_id: int,
    payload: RoundDecisionPayload,
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access, candidate, current = _working_round(db, candidate_id, current_user, unit)
    round_number = candidate.current_round
    from_stage = candidate.stage

    person = None
    if payload.decision == "next":
        if not access["allocate"]:
            _forbid("You are not allowed to allocate another round")
        if round_number >= settings.MAX_INTERVIEW_ROUNDS:
            _bad(f"Round {round_number} is the last round allowed. Send the candidate to the final HR discussion or reject.")
        if not payload.assign_to:
            _bad("Choose who takes the next round")
        person = _interviewer_or_400(db, payload.assign_to)
        if person.user_id == current_user.user_id:
            _bad("Choose someone else for the next round")
    elif payload.decision == "reject" and (not payload.reason or len(payload.reason) < MIN_REASON):
        _bad("Please give a reason for rejecting the candidate")

    _save_notes(current, payload, current_user)
    current.status = "completed"
    current.decision = payload.decision
    current.completed_at = datetime.utcnow()
    candidate.updated_by = current_user.user_id

    if payload.decision == "final":
        candidate.stage = "final-review"
        _clear_assignment(candidate)
        _record(candidate, current_user, "SENT_TO_FINAL", from_stage, round_number=round_number)
    elif payload.decision == "next":
        _allocate_round(candidate, round_number + 1, person, current_user)
        _record(candidate, current_user, "NEXT_ROUND", from_stage, round_number=round_number + 1, target=person)
    else:
        candidate.stage = "rejected"
        candidate.rejection_reason = payload.reason
        _clear_assignment(candidate)
        _record(candidate, current_user, "REJECTED", from_stage, round_number=round_number, notes=payload.reason)

    _commit(db, candidate, "finish the round")
    return _view(candidate, current_user, access)


# ==================== Final HR discussion ====================

@router.post("/candidates/{candidate_id}/final", response_model=dict, summary="Final HR discussion: save, select or reject")
def final_discussion(
    candidate_id: int,
    payload: FinalPayload,
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    if not access["hr_final"]:
        _forbid("You are not allowed to run the final HR discussion")
    if candidate.stage != "final-review":
        _bad("This candidate is not waiting for the final HR discussion")
    if payload.decision == "select" and (payload.approved_salary is None or payload.joining_date is None):
        _bad("Enter the approved salary and joining date before selecting the candidate")
    if payload.decision == "reject" and (not payload.reason or len(payload.reason) < MIN_REASON):
        _bad("Please give a reason for rejecting the candidate")

    for name in FINAL_FIELDS:
        setattr(candidate, name, getattr(payload, name))
    candidate.updated_by = current_user.user_id
    if payload.decision == "select":
        candidate.stage = "selected"
        _record(candidate, current_user, "SELECTED", "final-review")
    elif payload.decision == "reject":
        candidate.stage = "rejected"
        candidate.rejection_reason = payload.reason
        _record(candidate, current_user, "REJECTED", "final-review", notes=payload.reason)

    _commit(db, candidate, "save the final HR discussion")
    return _view(candidate, current_user, access)


@router.post("/candidates/{candidate_id}/reject", response_model=dict, summary="Reject a candidate early (HR)")
def reject_candidate(
    candidate_id: int,
    payload: RejectPayload,
    current_user: User = Depends(require_permission("recruitment", "edit")),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    candidate = _visible_or_404(db, candidate_id, current_user, access, unit)
    if not access["view_all"]:
        _forbid("Only HR can reject a candidate from here")
    if candidate.stage not in OPEN_STAGES:
        _bad("This candidate is already closed")
    from_stage = candidate.stage
    current = _current_round(candidate)
    if current is not None and current.status != "completed":
        current.status = "completed"
        current.decision = "reject"
        current.completed_at = datetime.utcnow()
    candidate.stage = "rejected"
    candidate.rejection_reason = payload.reason
    candidate.updated_by = current_user.user_id
    _clear_assignment(candidate)
    _record(candidate, current_user, "REJECTED", from_stage, round_number=candidate.current_round, notes=payload.reason)
    _commit(db, candidate, "reject the candidate")
    return _view(candidate, current_user, access)


# ==================== Reading ====================

@router.get(
    "/approvers",
    response_model=list,
    summary="Active staff who can be named as salary approver in the final HR discussion",
)
def list_approvers(
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
):
    if not _access(db, current_user)["hr_final"]:
        _forbid("You are not allowed to run the final HR discussion")
    try:
        users = (
            db.query(User)
            .filter(User.is_active.is_(True))
            .order_by(User.full_name, User.username)
            .all()
        )
        return [
            {
                "user_id": u.user_id,
                "name": _display_name(u),
                "role": u.role or "",
                "label": f"{_display_name(u)} ({u.role})" if u.role else _display_name(u),
            }
            for u in users
        ]
    except SQLAlchemyError as exc:
        logger.error(f"Error listing approvers: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch approvers")


@router.get("/candidates", response_model=dict, summary="List the candidates you may see (newest first)")
def list_candidates(
    search: Optional[str] = Query(None, max_length=100, description="Name, phone or reference"),
    stage: Optional[str] = Query(None, max_length=20),
    department: Optional[str] = Query(None, max_length=255),
    mine: bool = Query(False, description="Only candidates waiting for you (the Interview Evaluation inbox)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    if stage and stage not in PIPELINE_STAGES:
        _bad("Unknown stage")
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    try:
        query = db.query(Candidate).filter(Candidate.business_unit == unit)
        if mine:
            # Waiting for me: an interview round allocated to me, or (for the final HR discussion) a
            # candidate in final review. This is independent of "see all candidates".
            waiting = [
                (Candidate.stage == "interviewing") & (Candidate.assigned_to == current_user.user_id),
            ]
            if access["hr_final"]:
                waiting.append(Candidate.stage == "final-review")
            query = query.filter(or_(*waiting))
        elif not access["view_all"]:
            visible = [Candidate.assigned_to == current_user.user_id]
            if access["hr_final"]:
                visible.append(Candidate.stage == "final-review")
            query = query.filter(or_(*visible))
        if search and search.strip():
            like = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Candidate.full_name.like(like),
                    Candidate.phone.like(like),
                    Candidate.reference_no.like(like),
                )
            )
        if stage:
            query = query.filter(Candidate.stage == stage)
        if department:
            query = query.filter(Candidate.department == department)

        total = query.count()
        rows = (
            query.options(selectinload(Candidate.evaluations))
            .order_by(Candidate.created_at.desc(), Candidate.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return {
            "items": [_view(c, current_user, access, full=False) for c in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    except SQLAlchemyError as exc:
        logger.error(f"Error listing candidates: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch candidates")


@router.get("/candidates/{candidate_id}", response_model=dict, summary="Get one candidate with all rounds and history")
def get_candidate(
    candidate_id: int,
    current_user: User = Depends(require_any_permission(*SHEET_ACCESS)),
    db: Session = Depends(get_db),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    unit = get_active_business_unit(db, current_user, x_business_unit)
    access = _access(db, current_user)
    return _view(_visible_or_404(db, candidate_id, current_user, access, unit), current_user, access)
