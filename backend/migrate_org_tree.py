"""
Organization Tree: add team_name on employees (the team each TEAM_LEAD runs).

Safe to run more than once.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import inspect, text

from app.core.database import engine


def main() -> None:
    insp = inspect(engine)
    if "employees" not in insp.get_table_names():
        from app.core.database import Base
        from app.models.employee import Employee  # noqa: F401
        Base.metadata.create_all(bind=engine, tables=[Employee.__table__])
        print("employees table created.")
        return

    cols = {c["name"]: c for c in insp.get_columns("employees")}
    with engine.begin() as conn:
        if "team_name" not in cols:
            conn.execute(text("ALTER TABLE employees ADD COLUMN team_name VARCHAR(100) NULL"))
            print("employees.team_name added.")
        else:
            print("employees.team_name already present.")

        # C-level people may omit email
        email_col = cols.get("email")
        if email_col is not None and not email_col.get("nullable", True):
            conn.execute(text("ALTER TABLE employees MODIFY COLUMN email VARCHAR(100) NULL"))
            print("employees.email is now optional.")
        else:
            print("employees.email already optional or missing.")

        # Left-to-right order under the same parent (first added stays first)
        if "sort_order" not in cols:
            conn.execute(text("ALTER TABLE employees ADD COLUMN sort_order INT NOT NULL DEFAULT 0"))
            print("employees.sort_order column added.")
        else:
            print("employees.sort_order already present.")

    # Backfill sort_order from created_at within each parent (safe on MySQL without window functions)
    from app.core.database import SessionLocal
    from app.models.employee import Employee

    db = SessionLocal()
    try:
        rows = db.query(Employee).order_by(Employee.created_at, Employee.id).all()
        buckets: dict = {}
        changed = 0
        for row in rows:
            key = row.parent_id or ""
            buckets.setdefault(key, [])
            wanted = len(buckets[key])
            buckets[key].append(row.id)
            if getattr(row, "sort_order", 0) != wanted:
                row.sort_order = wanted
                changed += 1
        if changed:
            db.commit()
            print(f"employees.sort_order backfilled for {changed} row(s).")
        else:
            print("employees.sort_order already numbered.")
    finally:
        db.close()
    print("Done.")


if __name__ == "__main__":
    main()
