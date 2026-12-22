"""
Interview flow (allocate next round -> interview -> final HR discussion).
Run once: python migrate_interview_flow.py   (safe to run again)

1. Adds the allocation / decision columns to candidates and candidate_evaluations.
2. Creates the candidate_actions history table.
3. Sets the interview permissions on every role ("interviewRounds" module):
     view_all        - keeps today's behaviour: roles that can open Recruitment keep seeing every
                       candidate (switch it off for interviewer roles in Roles & Permissions)
     allocate        - roles that can log walk-ins (recruitment.create), and admin roles
     take_interview  - admin roles
     hr_final        - admin roles
   Values already set on a role are never changed; the three keys from the first version of this
   module (hr_round, department_round, head_round) are removed.
"""

from sqlalchemy import inspect, text
from sqlalchemy.orm.attributes import flag_modified

from app.core.database import SessionLocal, engine
from app.core.interview_rounds import LEGACY_ROUND_ACTIONS, ROUNDS_MODULE
from app.models.candidate import CandidateAction
from app.models.role_permission import RolePermission

NEW_COLUMNS = {
    "candidates": [
        ("final_notes", "TEXT NULL"),
        ("assigned_to", "VARCHAR(50) NULL"),
        ("assigned_to_name", "VARCHAR(255) NULL"),
        ("current_round", "SMALLINT NULL"),
    ],
    "candidate_evaluations": [
        ("assigned_by", "VARCHAR(50) NULL"),
        ("assigned_by_name", "VARCHAR(255) NULL"),
        ("assigned_at", "DATETIME NULL"),
        ("decision", "VARCHAR(20) NULL"),
        ("completed_at", "DATETIME NULL"),
    ],
}


def _migrate_columns():
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in NEW_COLUMNS.items():
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns:
                if name in existing:
                    print(f"  {table}.{name}: already present")
                    continue
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                print(f"  {table}.{name}: added")
        indexes = {i["name"] for i in inspector.get_indexes("candidates")}
        if "ix_candidates_assigned_to" not in indexes:
            conn.execute(text("CREATE INDEX ix_candidates_assigned_to ON candidates (assigned_to)"))
            print("  candidates.assigned_to: index added")


def _migrate_permissions():
    db = SessionLocal()
    try:
        for role in db.query(RolePermission).all():
            perms = dict(role.permissions or {})
            recruitment = perms.get("recruitment") or {}
            is_admin = "admin" in role.role.lower()
            block = {k: v for k, v in dict(perms.get(ROUNDS_MODULE) or {}).items() if k not in LEGACY_ROUND_ACTIONS}
            defaults = {
                "view_all": bool(recruitment.get("view")) or is_admin,
                "allocate": bool(recruitment.get("create")) or is_admin,
                "take_interview": is_admin,
                "hr_final": is_admin,
            }
            for action, value in defaults.items():
                block.setdefault(action, value)
            perms[ROUNDS_MODULE] = block
            role.permissions = perms
            flag_modified(role, "permissions")
            print(f"  {role.role}: {block}")
        db.commit()
    finally:
        db.close()


def migrate():
    print("Columns:")
    _migrate_columns()
    CandidateAction.__table__.create(bind=engine, checkfirst=True)
    print("candidate_actions table ready.")
    print("Role permissions:")
    _migrate_permissions()


if __name__ == "__main__":
    migrate()
