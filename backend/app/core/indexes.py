"""Create lookup indexes that older databases may be missing.

create_all adds tables, but it does not add a new index to a table that already exists.
Each statement is safe to run again.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

INDEXES = (
    ("candidates", "ix_candidates_updated_at", "updated_at"),
    ("candidate_evaluations", "ix_candidate_evaluations_status", "status"),
    ("candidate_evaluations", "ix_candidate_evaluations_interviewer_user_id", "interviewer_user_id"),
    ("candidate_actions", "ix_candidate_actions_action", "action"),
    ("employee_exits", "ix_employee_exits_status_last_day", "status, last_working_day"),
)


def ensure_performance_indexes(engine: Engine) -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table, name, columns in INDEXES:
            if table not in tables:
                continue
            existing = {idx["name"] for idx in inspector.get_indexes(table)}
            if name in existing:
                continue
            conn.execute(text(f"CREATE INDEX {name} ON {table} ({columns})"))
