"""
Resignations, notice period and the Exit Interview.
Run once: python migrate_employee_exits.py   (safe to run again; nothing existing is changed or removed)

1. Creates the employee_exits and exit_interviews tables.
2. Adds the optional "reports to" column to employee_profiles (the exit interview form asks for it).
3. Adds two permissions to the "employeeDirectory" block of every role:
     manage_exit     - record a resignation, change the last working day, withdraw it
     exit_interview  - start the exit interview, hand the screen to the employee, finalise it and
                       open or print the filled form
   Both are sensitive, so they are switched ON only for the role named exactly "Admin". Every other
   role starts with them OFF and can be given them from Roles & Permissions. Existing choices are
   never changed.
Then restart the backend so the permission cache is refreshed.
"""

from sqlalchemy import inspect, text
from sqlalchemy.orm.attributes import flag_modified

from app.core.database import SessionLocal, engine
from app.core.special_permissions import EMPLOYEE_DIRECTORY_MODULE, special_permissions
from app.models.employee_exit import EmployeeExit
from app.models.exit_interview import ExitInterview
from app.models.role_permission import RolePermission


def migrate():
    EmployeeExit.__table__.create(bind=engine, checkfirst=True)
    print("employee_exits table ready.")
    ExitInterview.__table__.create(bind=engine, checkfirst=True)
    print("exit_interviews table ready.")

    columns = {c["name"] for c in inspect(engine).get_columns("employee_profiles")}
    if "reports_to_id" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE employee_profiles ADD COLUMN reports_to_id INT NULL"))
            connection.execute(text("CREATE INDEX ix_employee_profiles_reports_to_id ON employee_profiles (reports_to_id)"))
        print("employee_profiles.reports_to_id added.")
    else:
        print("employee_profiles.reports_to_id already there.")

    db = SessionLocal()
    try:
        for role in db.query(RolePermission).all():
            perms = dict(role.permissions or {})
            block = dict(perms.get(EMPLOYEE_DIRECTORY_MODULE) or {})
            is_admin = role.role.strip().lower() == "admin"
            for action in special_permissions(EMPLOYEE_DIRECTORY_MODULE, False):
                block.setdefault(action, is_admin)
            perms[EMPLOYEE_DIRECTORY_MODULE] = block
            role.permissions = perms
            flag_modified(role, "permissions")
            print(f"  {role.role}: {block}")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    migrate()
    print("Done.")
