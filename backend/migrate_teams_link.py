"""
Join the Organization Tree's teams to Team Management.

Every team lead on the tree runs one Team Management team (employees.team_id = teams.team_id).
Teams that exist only on the tree (older entries) get a matching team in Team Management, named
the same and in the team lead's department; a team of the same name that already exists is linked
instead. Safe to run more than once. Nothing is deleted.
"""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import func

from app.core.database import SessionLocal
from app.models.employee import Employee, EmployeeLevel
from app.models.employee_profile import EmployeeProfile
from app.models.team import Team
from app.services.employee_service import EmployeeService


def main() -> None:
    db = SessionLocal()
    try:
        leads = (
            db.query(Employee)
            .filter(Employee.level == EmployeeLevel.TEAM_LEAD, Employee.is_active.is_(True), Employee.team_id.is_(None))
            .order_by(Employee.created_at)
            .all()
        )
        linked = created = 0
        for row in leads:
            name = (row.team_name or "").strip()
            if not name:
                print(f"  skipped (no team name): {row.name}")
                continue
            team = db.query(Team).filter(func.lower(Team.team_name) == name.lower()).first()
            if team is not None and EmployeeService._lead_row(db, team.team_id) is not None:
                print(f"  skipped: team '{name}' already has another lead on the tree ({row.name})")
                continue
            if team is None:
                if not row.department:
                    print(f"  skipped: '{name}' ({row.name}) has no department, so no team can be created for it")
                    continue
                team = Team(team_id=str(uuid.uuid4()), team_name=name, department=row.department, is_active=True,
                            team_description="Created from the organization tree")
                db.add(team)
                db.flush()
                created += 1
            row.team_id = team.team_id
            profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == row.profile_id).first() if row.profile_id else None
            EmployeeService.link_team_lead(db, team, row, profile)
            linked += 1
        db.commit()
        print(f"{linked} tree team(s) linked to Team Management ({created} new team(s) created there).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
