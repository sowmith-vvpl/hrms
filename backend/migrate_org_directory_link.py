"""
Join the Organization Tree to the Employee Directory and to Manage Departments.

1. employees.profile_id   - the Employee Directory record each tree person is. Existing tree people
                            are linked when exactly one active directory person has the same name.
                            Anyone not matched stays on the tree unlinked (nothing is deleted) and is
                            listed here so HR can add them to the directory and re-add them.
2. Reports to          - each linked person's directory "Reports to" is set from their place on the tree,
                            and people who have left the company drop off the tree.
3. Operations / Tech      - everything under the COO is Operations, everything else is Tech. Every
                            department (and every person in it) is set that way and the old "both"
                            setting is removed.

Safe to run more than once.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import func, inspect, text

from app.core.database import SessionLocal, engine


def main() -> None:
    insp = inspect(engine)
    if "employees" not in insp.get_table_names():
        print("Run migrate_org_tree.py first.")
        return

    cols = {c["name"] for c in insp.get_columns("employees")}
    with engine.begin() as conn:
        if "profile_id" not in cols:
            conn.execute(text("ALTER TABLE employees ADD COLUMN profile_id INT NULL"))
            conn.execute(text("CREATE INDEX ix_employees_profile_id ON employees (profile_id)"))
            print("employees.profile_id added.")
        else:
            print("employees.profile_id already present.")
        # One person can hold several places (e.g. lead more than one team): the index is not unique
        index = [i for i in insp.get_indexes("employees") if i["name"] == "ix_employees_profile_id"]
        if index and index[0].get("unique"):
            conn.execute(text("DROP INDEX ix_employees_profile_id ON employees"))
            conn.execute(text("CREATE INDEX ix_employees_profile_id ON employees (profile_id)"))
            print("employees.profile_id index is no longer unique.")

    from app.models.employee import Employee
    from app.models.employee_profile import EmployeeProfile
    from app.services.department_service import DepartmentService
    from app.services.employee_service import EmployeeService

    db = SessionLocal()
    try:
        linked = 0
        for row in db.query(Employee).filter(Employee.profile_id.is_(None)).order_by(Employee.created_at).all():
            matches = (
                db.query(EmployeeProfile)
                .filter(func.lower(EmployeeProfile.full_name) == row.name.strip().lower(), EmployeeProfile.is_active.is_(True))
                .all()
            )
            if len(matches) != 1:
                continue
            profile = matches[0]
            if db.query(Employee.id).filter(Employee.profile_id == profile.id).first() and row.level.value != "TEAM_LEAD":
                continue  # only a team lead can hold a second place
            row.profile_id = profile.id
            db.flush()
            EmployeeService.sync_from_profile(db, profile)
            linked += 1
        print(f"{linked} tree person(s) linked to the directory.")

        # The tree decides who reports to whom: write it into the directory records
        for row in db.query(Employee).filter(Employee.profile_id.isnot(None), Employee.is_active.is_(True)).all():
            EmployeeService.sync_reports_to(db, row)
        EmployeeService.reconcile_leavers(db)

        changed = DepartmentService.align_units_with_org_tree(db, normalize_all=True)
        db.commit()
        print(f"Operations/Tech aligned: {changed}")

        unlinked = db.query(Employee).filter(Employee.profile_id.is_(None), Employee.is_active.is_(True)).all()
        if unlinked:
            print(f"\n{len(unlinked)} tree person(s) are NOT in the Employee Directory yet:")
            for row in sorted(unlinked, key=lambda r: (r.level.value, r.name)):
                print(f"  {row.level.value:<10} {row.name}  ({row.title})")
    finally:
        db.close()
    print("Done.")


if __name__ == "__main__":
    main()
