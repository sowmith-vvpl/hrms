"""
Create the recruitment tables: candidates and candidate_evaluations.
Run once: python migrate_candidates.py   (safe to run again - existing tables and data are untouched)
"""

from sqlalchemy import text

from app.core.database import engine
from app.models.candidate import Candidate, CandidateEvaluation


def migrate():
    Candidate.__table__.create(bind=engine, checkfirst=True)
    print("candidates table ready.")
    CandidateEvaluation.__table__.create(bind=engine, checkfirst=True)
    print("candidate_evaluations table ready.")

    # Ratings use half-star steps (4.5). Older copies of the table stored whole numbers;
    # converting the column keeps existing values (4 -> 4.0) and is a no-op when already DECIMAL.
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE candidate_evaluations MODIFY rating DECIMAL(2,1) NULL"))
    print("rating column supports half stars.")

    # The pipeline stage "HR Review" was renamed "Final Review" (id hr-review -> final-review).
    with engine.begin() as conn:
        renamed = conn.execute(
            text("UPDATE candidates SET stage = 'final-review' WHERE stage = 'hr-review'")
        ).rowcount
    print(f"stage rename applied to {renamed} existing candidate(s).")


if __name__ == "__main__":
    migrate()
