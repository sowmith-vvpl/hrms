"""
Recruitment models.

candidates              - one row per walk-in person (identity, offer details, pipeline stage and
                          the person the candidate is currently allocated to)
candidate_evaluations   - one row per interview round. Round 1 is HR logging the walk-in (stored on
                          the candidate itself); interview rounds are numbered from 2.
candidate_actions       - history of every step (logged, allocated, round decisions, final decision)
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

PIPELINE_STAGES = ("walk-in", "interviewing", "final-review", "selected", "rejected")

# Stages in which a candidate is still in progress (can be allocated, interviewed or rejected)
OPEN_STAGES = ("walk-in", "interviewing", "final-review")

FIRST_INTERVIEW_ROUND = 2  # round 1 is HR logging the walk-in


def _resume_label(key):
    """The file name screens show. The storage key itself never leaves the server."""
    if not key:
        return None
    return "Resume.pdf" if str(key).endswith(".pdf") else "Resume (photo).jpg"


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # Human friendly reference such as WI-2026-000123 (set right after insert from the id)
    reference_no = Column(String(30), unique=True, nullable=True, index=True)

    # Who walked in
    full_name = Column(String(150), nullable=False, index=True)
    phone = Column(String(20), nullable=False, index=True)
    department = Column(String(255), nullable=True, index=True)
    # Ops vs Tech universe (see app.core.business_unit)
    business_unit = Column(String(20), nullable=False, default="operations", index=True)
    position = Column(String(150), nullable=True)
    referrer = Column(String(255), nullable=True)
    languages = Column(JSON, nullable=True)
    resume_file = Column(String(255), nullable=True)

    # Money (whole rupees per month)
    expected_salary = Column(BigInteger, nullable=True)
    previous_salary = Column(BigInteger, nullable=True)
    reason_for_leaving = Column(Text, nullable=True)

    # Offer details (completed by HR / management later in the flow)
    approved_salary = Column(BigInteger, nullable=True)
    approved_by = Column(String(150), nullable=True)
    joining_date = Column(Date, nullable=True, index=True)
    final_notes = Column(Text, nullable=True)  # timings, culture and anything agreed in the final HR discussion

    # Pipeline
    stage = Column(String(20), nullable=False, default="walk-in", index=True)
    rejection_reason = Column(Text, nullable=True)
    # Who must act next (an interviewer while stage is "interviewing"); empty otherwise
    assigned_to = Column(String(50), nullable=True, index=True)  # users.user_id
    assigned_to_name = Column(String(255), nullable=True)
    current_round = Column(SmallInteger, nullable=True)

    # Audit columns
    created_by = Column(String(50), nullable=True)  # users.user_id
    created_by_name = Column(String(255), nullable=True)
    updated_by = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False, index=True)

    evaluations = relationship(
        "CandidateEvaluation",
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="CandidateEvaluation.round_number",
    )
    actions = relationship(
        "CandidateAction",
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="CandidateAction.id",
    )

    def to_dict(self, include_evaluations: bool = True) -> dict:
        data = {
            "id": self.id,
            "reference_no": self.reference_no,
            "full_name": self.full_name,
            "phone": self.phone,
            "department": self.department,
            "business_unit": self.business_unit or "operations",
            "position": self.position,
            "referrer": self.referrer,
            "languages": self.languages or [],
            "resume_file": _resume_label(self.resume_file),
            "has_resume": bool(self.resume_file),
            "expected_salary": self.expected_salary,
            "previous_salary": self.previous_salary,
            "reason_for_leaving": self.reason_for_leaving,
            "approved_salary": self.approved_salary,
            "approved_by": self.approved_by,
            "joining_date": self.joining_date.isoformat() if self.joining_date else None,
            "final_notes": self.final_notes,
            "stage": self.stage,
            "rejection_reason": self.rejection_reason,
            "assigned_to": self.assigned_to,
            "assigned_to_name": self.assigned_to_name,
            "current_round": self.current_round,
            "created_by": self.created_by,
            "created_by_name": self.created_by_name,
            "created_at": self.created_at.isoformat() + "Z" if self.created_at else None,
            "updated_at": self.updated_at.isoformat() + "Z" if self.updated_at else None,
        }
        if include_evaluations:
            data["evaluations"] = [e.to_dict() for e in self.evaluations]
        return data


class CandidateEvaluation(Base):
    __tablename__ = "candidate_evaluations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    candidate_id = Column(
        Integer,
        ForeignKey("candidates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    round_number = Column(SmallInteger, nullable=False, default=1)

    # Who interviewed, and when
    interviewer_name = Column(String(150), nullable=True)
    interviewer_user_id = Column(String(50), nullable=True, index=True)  # users.user_id of the person who saved it
    interview_date = Column(Date, nullable=True)

    # The sheet itself
    experience = Column(Text, nullable=True)
    review = Column(Text, nullable=True)
    overall_feedback = Column(Text, nullable=True)
    rating = Column(Numeric(2, 1), nullable=True)  # 0.5 .. 5.0 in half-star steps
    remarks = Column(Text, nullable=True)
    note = Column(Text, nullable=True)

    status = Column(String(20), nullable=False, default="draft", index=True)  # draft | completed

    # Allocation of this round, and how it ended
    assigned_by = Column(String(50), nullable=True)  # users.user_id
    assigned_by_name = Column(String(255), nullable=True)
    assigned_at = Column(DateTime, nullable=True)
    decision = Column(String(20), nullable=True)  # final | next | reject
    completed_at = Column(DateTime, nullable=True, index=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    candidate = relationship("Candidate", back_populates="evaluations")

    __table_args__ = (
        UniqueConstraint("candidate_id", "round_number", name="uq_candidate_round"),
        Index("idx_eval_candidate_round", "candidate_id", "round_number"),
    )

    def to_summary(self) -> dict:
        """List and board fields. Full interview notes stay on the candidate detail response."""
        return {
            "id": self.id,
            "candidate_id": self.candidate_id,
            "round_number": self.round_number,
            "interviewer_name": self.interviewer_name,
            "interview_date": self.interview_date.isoformat() if self.interview_date else None,
            "experience": self.experience,
            "rating": float(self.rating) if self.rating is not None else None,
            "status": self.status,
            "decision": self.decision,
        }

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "candidate_id": self.candidate_id,
            "round_number": self.round_number,
            "interviewer_name": self.interviewer_name,
            "interview_date": self.interview_date.isoformat() if self.interview_date else None,
            "experience": self.experience,
            "review": self.review,
            "overall_feedback": self.overall_feedback,
            "rating": float(self.rating) if self.rating is not None else None,
            "remarks": self.remarks,
            "note": self.note,
            "status": self.status,
            "assigned_by_name": self.assigned_by_name,
            "assigned_at": self.assigned_at.isoformat() + "Z" if self.assigned_at else None,
            "decision": self.decision,
            "completed_at": self.completed_at.isoformat() + "Z" if self.completed_at else None,
            "created_at": self.created_at.isoformat() + "Z" if self.created_at else None,
            "updated_at": self.updated_at.isoformat() + "Z" if self.updated_at else None,
        }


class CandidateAction(Base):
    """One step in a candidate's hiring history: who did what, when, and what changed."""

    __tablename__ = "candidate_actions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    candidate_id = Column(
        Integer,
        ForeignKey("candidates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # CREATED | ALLOCATED | REALLOCATED | SENT_TO_FINAL | NEXT_ROUND | REJECTED | SELECTED
    action = Column(String(30), nullable=False, index=True)
    round_number = Column(SmallInteger, nullable=True)
    from_stage = Column(String(20), nullable=True)
    to_stage = Column(String(20), nullable=True)
    actor_user_id = Column(String(50), nullable=True)
    actor_name = Column(String(255), nullable=True)
    actor_role = Column(String(100), nullable=True)
    target_user_id = Column(String(50), nullable=True)  # person allocated, when relevant
    target_name = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)  # e.g. the rejection reason
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    candidate = relationship("Candidate", back_populates="actions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "action": self.action,
            "round_number": self.round_number,
            "from_stage": self.from_stage,
            "to_stage": self.to_stage,
            "actor_name": self.actor_name,
            "actor_role": self.actor_role,
            "target_name": self.target_name,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() + "Z" if self.created_at else None,
        }
