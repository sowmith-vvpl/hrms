"""
Employee Directory and Letters.
Run once: python migrate_employee_directory.py   (safe to run again)

1. Creates the employee_profiles and employee_letters tables (the backend also creates them on
   start-up).
2. Adds the "employeeDirectory" permission block to every role:
     view_ctc          - see and change an employee's salary (CTC)
     generate_letters  - print internship / offer letters
   Both are sensitive, so they are switched ON only for the role named exactly "Admin". Every other
   role starts with them OFF and can be given them from Roles & Permissions. Existing choices are
   never changed.
Then restart the backend so the permission cache is refreshed.
"""

from sqlalchemy.orm.attributes import flag_modified

from app.core.database import SessionLocal, engine
from app.core.special_permissions import EMPLOYEE_DIRECTORY_MODULE, special_permissions
from app.models.employee_letter import EmployeeLetter
from app.models.employee_profile import EmployeeProfile
from app.models.role_permission import RolePermission


def migrate():
    EmployeeProfile.__table__.create(bind=engine, checkfirst=True)
    print("employee_profiles table ready.")
    EmployeeLetter.__table__.create(bind=engine, checkfirst=True)
    print("employee_letters table ready.")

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
