"""
Daily HR Reports: indexes for the date columns the reports filter on.
Run once: python migrate_reports_indexes.py   (safe to run again)

  candidates.joining_date              - joiners per day (Joined / onboarding)
  candidate_evaluations.completed_at   - interviews conducted per day
(candidates.created_at and candidate_actions.created_at are already indexed.)
"""

from sqlalchemy import inspect, text

from app.core.database import engine

INDEXES = (
    ("candidates", "ix_candidates_joining_date", "joining_date"),
    ("candidate_evaluations", "ix_candidate_evaluations_completed_at", "completed_at"),
)


def main():
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, name, column in INDEXES:
            existing = {i["name"] for i in inspector.get_indexes(table)}
            if name in existing:
                print(f"  {table}.{column}: index already present")
                continue
            conn.execute(text(f"CREATE INDEX {name} ON {table} ({column})"))
            print(f"  {table}.{column}: index added")


if __name__ == "__main__":
    main()
    print("Done.")
