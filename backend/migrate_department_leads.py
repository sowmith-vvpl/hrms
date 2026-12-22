"""
One-time (safe to re-run): departments get a team lead and a "reports to" so the
organization tree can be built from them.

For a department that already has a team on the tree (same name), the lead and the
CEO / executive above them are read from the tree as it is today. Nobody is moved.
Departments without one are listed: set their lead in Manage Departments.

Run from the backend folder:  python migrate_department_leads.py
"""
from sqlalchemy import func, inspect, text

from app.core.database import SessionLocal, engine
from app.models.department import Department
from app.models.employee import Employee, EmployeeLevel
from app.models.team import Team
from app.services.employee_service import EmployeeService


def main() -> None:
    insp = inspect(engine)
    have = {c["name"] for c in insp.get_columns("departments")}
    with engine.begin() as conn:
        if "lead_profile_id" not in have:
            conn.execute(text("ALTER TABLE departments ADD COLUMN lead_profile_id INT NULL"))
            conn.execute(text("CREATE INDEX ix_departments_lead_profile_id ON departments (lead_profile_id)"))
        if "reports_to_id" not in have:
            conn.execute(text("ALTER TABLE departments ADD COLUMN reports_to_id VARCHAR(36) NULL"))

    db = SessionLocal()
    try:
        waiting = []
        for dept in db.query(Department).filter(Department.is_active.is_(True)).all():
            if dept.lead_profile_id and dept.reports_to_id:
                continue
            team = db.query(Team).filter(func.lower(Team.team_name) == dept.department_name.lower()).first()
            lead = EmployeeService._lead_row(db, team.team_id) if team else None
            if lead is None or lead.profile_id is None:
                waiting.append(dept.department_name)
                continue
            boss = lead.parent
            while boss is not None and boss.level not in (EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE):
                boss = boss.parent
            if boss is None:
                waiting.append(dept.department_name)
                continue
            dept.lead_profile_id, dept.reports_to_id = lead.profile_id, boss.id
            print(f"{dept.department_name}: lead {lead.name}, reports to {boss.name} ({boss.title})")
        db.commit()
        built = EmployeeService.auto_build(db)
        print("Tree build:", built)
        if waiting:
            print("Set a team lead in Manage Departments for:", ", ".join(waiting))
    finally:
        db.close()


if __name__ == "__main__":
    main()
