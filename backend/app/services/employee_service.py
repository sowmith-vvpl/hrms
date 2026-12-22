"""
Organization Tree business logic.

People live in the `employees` table, but every person on it IS an Employee Directory
record (`profile_id`): name, phone and department come from the directory.
Hierarchy is parent_id based:
  CEO → EXECUTIVE → MANAGER → TEAM_LEAD (with team_name) → MEMBER
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.department import Department
from app.models.employee import PARENT_OF, Employee, EmployeeLevel
from app.models.employee_profile import EmployeeProfile
from app.models.team import Team
from app.models.user import User
from app.schemas.employee import EmployeeCreate, EmployeeUpdate
from app.services import storage_service as storage
from app.services.department_service import DepartmentService
from app.services.team_service import TeamService

logger = logging.getLogger(__name__)

_PHONE = re.compile(r"^[0-9 +\-()]{7,20}$")
_NAME = re.compile(r"^[\w .,&()'’/\-–]+$", re.UNICODE)


def _level(value: str) -> EmployeeLevel:
    try:
        return EmployeeLevel[value]
    except KeyError as exc:
        raise ValueError(f"Unknown level: {value}") from exc


def public(row: Employee) -> Dict[str, Any]:
    """What the screens see. photo_url is short-lived; image key never leaves as a raw download link for S3."""
    key = row.image_url if storage.is_valid_key(row.image_url) else None
    return {
        "id": row.id,
        "profile_id": row.profile_id,
        "linked": row.profile_id is not None,
        "name": row.name,
        "email": row.email,
        "phone": row.phone,
        "title": row.title,
        "level": row.level.value if isinstance(row.level, EmployeeLevel) else str(row.level),
        "parent_id": row.parent_id,
        "department": row.department,
        "business_unit": getattr(row, "business_unit", None) or "operations",
        "team_name": row.team_name,
        "team_id": row.team_id,
        "is_active": bool(row.is_active),
        "has_photo": bool(key),
        "photo_url": storage.display_url(key),
        "created_at": row.created_at.isoformat() + "Z" if row.created_at else None,
        "updated_at": row.updated_at.isoformat() + "Z" if row.updated_at else None,
    }


def public_tree(row: Employee) -> Dict[str, Any]:
    data = public(row)
    kids = [c for c in (row.children or []) if c.is_active]
    data["children"] = [public_tree(c) for c in kids]
    return data


def _clean_text(label: str, value: Optional[str], *, required: bool, limit: int) -> Optional[str]:
    text = " ".join((value or "").split())
    if not text:
        if required:
            raise ValueError(f"{label} is required")
        return None
    if len(text) > limit:
        raise ValueError(f"{label} is too long (at most {limit} characters)")
    if not _NAME.match(text):
        raise ValueError(f"{label} can only use letters, numbers, spaces and . , & ( ) ' / -")
    return text


def _validate_create(db: Session, data: EmployeeCreate) -> tuple[EmployeeLevel, Optional[Employee]]:
    # name / phone / department were already copied from the directory record
    title = _clean_text("Title", data.title, required=True, limit=100)
    team_name = _clean_text("Team name", data.team_name, required=False, limit=100)
    data.title = title  # type: ignore[assignment]
    data.team_name = team_name  # type: ignore[assignment]

    level = _level(data.level)
    # Email and phone are optional at every level
    data.email = str(data.email).strip().lower() if data.email else None  # type: ignore[assignment]

    parent = None

    if level == EmployeeLevel.CEO:
        if data.parent_id:
            raise ValueError("The CEO has no manager above them")
        existing_ceo = db.query(Employee).filter(Employee.level == EmployeeLevel.CEO, Employee.is_active.is_(True)).first()
        if existing_ceo:
            raise ValueError("There is already a CEO in the tree")
    else:
        if not data.parent_id:
            raise ValueError("Choose who this person reports to")
        parent = db.query(Employee).filter(Employee.id == data.parent_id, Employee.is_active.is_(True)).first()
        if not parent:
            raise ValueError("The person they report to was not found")
        expected = PARENT_OF[level]
        # A team lead can report to a manager or straight to a C-level person (CEO / executive)
        allowed = {expected} | ({EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE} if level == EmployeeLevel.TEAM_LEAD else set())
        if parent.level not in allowed:
            raise ValueError(
                f"A {level.value.replace('_', ' ').title()} must report to a "
                f"{expected.value.replace('_', ' ').title()}"
            )

    if level == EmployeeLevel.TEAM_LEAD and not team_name:
        raise ValueError("Every team needs a team name (and its team lead)")
    if level != EmployeeLevel.TEAM_LEAD:
        data.team_name = None  # type: ignore[assignment]

    return level, parent


class EmployeeService:
    @staticmethod
    def _next_sort_order(db: Session, parent_id: Optional[str]) -> int:
        """Next left-to-right slot under this parent (0, 1, 2…)."""
        q = db.query(func.coalesce(func.max(Employee.sort_order), -1)).filter(Employee.is_active.is_(True))
        if parent_id is None:
            q = q.filter(Employee.parent_id.is_(None))
        else:
            q = q.filter(Employee.parent_id == parent_id)
        return int(q.scalar() or -1) + 1

    @staticmethod
    def _directory_fields(profile: EmployeeProfile) -> Dict[str, Any]:
        """What a tree person takes from their Employee Directory record."""
        phone = (profile.company_phone or profile.contact_number or "").strip()
        return {
            "name": " ".join((profile.full_name or "").split())[:100],
            "phone": phone if _PHONE.match(phone) else None,
            "department": (profile.department or "").strip() or None,
        }

    @staticmethod
    def candidates(db: Session, search: Optional[str] = None, limit: int = 500, for_lead: bool = False) -> List[Dict[str, Any]]:
        """Directory people who may still be added to the tree: working here, in an active
        department, and not already on the tree. For a team lead, people already on the tree are
        offered too (a person can lead more than one team)."""
        placed = db.query(Employee.profile_id).filter(Employee.profile_id.isnot(None))
        active_departments = db.query(func.lower(Department.department_name)).filter(Department.is_active.is_(True))
        q = (
            db.query(EmployeeProfile)
            .filter(
                EmployeeProfile.is_active.is_(True),
                EmployeeProfile.department.isnot(None),
                func.lower(EmployeeProfile.department).in_(active_departments),
            )
        )
        if not for_lead:
            q = q.filter(EmployeeProfile.id.notin_(placed))
        placed_ids = {pid for (pid,) in placed.all()}
        if search and search.strip():
            like = f"%{search.strip()}%"
            q = q.filter(or_(EmployeeProfile.full_name.ilike(like), EmployeeProfile.employee_id.ilike(like)))
        rows = q.order_by(EmployeeProfile.full_name, EmployeeProfile.id).limit(limit).all()
        return [
            {
                "profile_id": p.id,
                "employee_id": p.employee_id,
                "full_name": p.full_name,
                "designation": p.designation,
                "department": p.department,
                "business_unit": p.business_unit,
                "already_on_tree": p.id in placed_ids,
            }
            for p in rows
        ]

    @staticmethod
    def create_employee(db: Session, employee_data: EmployeeCreate) -> Employee:
        if not employee_data.profile_id:
            raise ValueError("Choose the person from the Employee Directory. Add them there first if they are missing")
        profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == employee_data.profile_id).first()
        if not profile:
            raise ValueError("That person is not in the Employee Directory")
        if not profile.is_active:
            raise ValueError(f"{profile.full_name} no longer works here, so cannot be added to the tree")
        if db.query(Employee.id).filter(Employee.profile_id == profile.id, Employee.is_active.is_(True)).first() and employee_data.level != "TEAM_LEAD":
            raise ValueError(
                f"{profile.full_name} is already on the organization tree. "
                "A person can be added again only as the team lead of another team"
            )

        taken = EmployeeService._directory_fields(profile)
        if not taken["department"]:
            raise ValueError(f"Give {profile.full_name} a department in the Employee Directory first")
        # Only departments created in Manage Departments count
        taken["department"] = DepartmentService.resolve_department_name(db, taken["department"])

        team = None
        if employee_data.level == "TEAM_LEAD":
            team = EmployeeService._resolve_team(db, employee_data.team_id, taken["department"], profile.full_name)
            employee_data.team_name = team.team_name  # type: ignore[assignment]
        else:
            employee_data.team_id = None  # type: ignore[assignment]

        employee_data.name = taken["name"]  # type: ignore[assignment]
        employee_data.phone = taken["phone"]  # type: ignore[assignment]
        employee_data.department = taken["department"]  # type: ignore[assignment]
        employee_data.email = None  # type: ignore[assignment]
        if not (employee_data.title or "").strip():
            employee_data.title = (profile.designation or "").strip()[:100] or None  # type: ignore[assignment]

        level, _parent = _validate_create(db, employee_data)

        row = Employee(
            profile_id=profile.id,
            name=employee_data.name,
            email=None,
            phone=employee_data.phone,
            title=employee_data.title,
            level=level,
            parent_id=employee_data.parent_id,
            department=employee_data.department,
            business_unit=DepartmentService.unit_of_department(db, employee_data.department) or profile.business_unit or "operations",
            team_name=employee_data.team_name,
            team_id=team.team_id if team else None,
            sort_order=EmployeeService._next_sort_order(db, employee_data.parent_id),
        )
        db.add(row)
        db.flush()
        if team is not None:
            EmployeeService.link_team_lead(db, team, row, profile)
        EmployeeService.sync_reports_to(db, row)
        DepartmentService.align_units_with_org_tree(db)
        db.commit()
        db.refresh(row)
        logger.info(f"Created organization person {row.id} ({row.level.value})")
        return row

    @staticmethod
    def _resolve_team(db: Session, team_id: Optional[str], lead_department: Optional[str], lead_name: str) -> Team:
        """The Team Management team a tree team lead will run."""
        if not team_id:
            raise ValueError("Choose the team from Team Management. Create it there first if it is missing")
        team = db.query(Team).filter(Team.team_id == team_id).first()
        if not team or not team.is_active:
            raise ValueError("That team was not found in Team Management")
        if EmployeeService._lead_row(db, team.team_id) is not None:
            raise ValueError(f'Team "{team.team_name}" already has a team lead on the organization tree')
        if (team.department or "").strip().lower() != (lead_department or "").strip().lower():
            raise ValueError(
                f'Team "{team.team_name}" belongs to {team.department}, but {lead_name} is in '
                f'{lead_department or "no department"}. A team lead must be in the team\'s department '
                "(change it in the Employee Directory, or choose another team)"
            )
        return team

    @staticmethod
    def _lead_row(db: Session, team_id: str) -> Optional[Employee]:
        return (
            db.query(Employee)
            .filter(Employee.team_id == team_id, Employee.level == EmployeeLevel.TEAM_LEAD, Employee.is_active.is_(True))
            .first()
        )

    @staticmethod
    def link_team_lead(db: Session, team: Team, row: Employee, profile: Optional[EmployeeProfile]) -> None:
        """Team Management shows this person as the team's lead (when they also have a portal login)."""
        if profile is None:
            return
        user = db.query(User).filter(User.employee_id == profile.employee_id).first()
        if user is not None:
            team.team_lead_id = user.user_id

    @staticmethod
    def auto_build(db: Session) -> Dict[str, int]:
        """Build the tree from Manage Departments: every department with a lead and a "reports to"
        gets its team (in Team Management), its team lead under that CEO / executive, and everyone
        in the Employee Directory who works in the department under the lead. Only adds; never moves
        or removes anyone. Safe to run any time."""
        result = {"leads": 0, "members": 0, "teams": 0}
        EmployeeService._heal(db)
        departments = (
            db.query(Department)
            .filter(Department.is_active.is_(True), Department.lead_profile_id.isnot(None), Department.reports_to_id.isnot(None))
            .all()
        )
        EmployeeService._auto_assign_leads(db, result)
        for dept in departments:
            try:
                EmployeeService._build_department(db, dept, result)
            except Exception as exc:  # one department must not stop the rest
                db.rollback()
                logger.warning(f"Tree build skipped {dept.department_name}: {exc}")
        return result

    @staticmethod
    def _leads_only(db: Session, profile_id: int) -> bool:
        """True when this person leads at most one department (so their own department is that one)."""
        return db.query(Department.department_id).filter(
            Department.is_active.is_(True), Department.lead_profile_id == profile_id
        ).count() <= 1

    @staticmethod
    def successor_candidates(db: Session, dept: Department, exclude_profile_id: Optional[int]) -> List[EmployeeProfile]:
        """Who can take over a department's team lead, most senior first: by place on the tree
        (manager before team lead before member), then the longest serving."""
        people = (
            db.query(EmployeeProfile)
            .filter(
                EmployeeProfile.is_active.is_(True),
                func.lower(EmployeeProfile.department) == dept.department_name.strip().lower(),
            )
            .all()
        )
        if exclude_profile_id is not None:
            people = [p for p in people if p.id != exclude_profile_id]
        best: Dict[int, int] = {}
        for pid, level in db.query(Employee.profile_id, Employee.level).filter(Employee.is_active.is_(True), Employee.profile_id.isnot(None)):
            best[pid] = min(best.get(pid, 9), EmployeeService._RANK[level.value])
        # executives are never pulled down to lead a team
        people = [p for p in people if best.get(p.id, 9) >= EmployeeService._RANK["MANAGER"]]
        return sorted(people, key=lambda p: (best.get(p.id, 5), p.date_of_joining or __import__("datetime").date.max, p.id))

    @staticmethod
    def replace_lead(db: Session, dept: Department, successor_id: Optional[int]) -> None:
        """The department's team lead changes to the successor (the team and its people stay).
        Without a successor the lead place is closed until the next person joins."""
        if successor_id:
            EmployeeService.apply_department_org(db, dept, successor_id, dept.reports_to_id)
            return
        team = db.query(Team).filter(func.lower(Team.team_name) == dept.department_name.strip().lower()).first()
        row = EmployeeService._lead_row(db, team.team_id) if team else None
        dept.lead_profile_id = None
        if row is not None and not [c for c in (row.children or []) if c.is_active]:
            db.delete(row)  # deleted, not hidden: a hidden place would come back when the person is active
        db.commit()

    @staticmethod
    def leadership(db: Session, profile_id: int) -> List[Dict[str, Any]]:
        """Departments this person leads, with who could take over each."""
        out = []
        for dept in db.query(Department).filter(Department.is_active.is_(True), Department.lead_profile_id == profile_id).all():
            cands = EmployeeService.successor_candidates(db, dept, profile_id)
            out.append({
                "department_id": dept.department_id,
                "department_name": dept.department_name,
                "candidates": [{"profile_id": c.id, "name": c.full_name, "designation": c.designation} for c in cands],
                "suggested": cands[0].id if cands else None,
            })
        return out

    @staticmethod
    def hand_over_leadership(db: Session, profile: EmployeeProfile, successors: Dict[str, int]) -> None:
        """Before someone who leads a team goes: the next team lead must be chosen. Checks everything first."""
        plan = []
        for item in EmployeeService.leadership(db, profile.id):
            allowed = {c["profile_id"] for c in item["candidates"]}
            chosen = (successors or {}).get(item["department_id"])
            if allowed and chosen not in allowed:
                raise ValueError(f"Choose the next team lead of {item['department_name']}")
            plan.append((item["department_id"], chosen if allowed else None))
        for dept_id, chosen in plan:
            dept = db.query(Department).filter(Department.department_id == dept_id).first()
            EmployeeService.replace_lead(db, dept, chosen)

    @staticmethod
    def transfer(db: Session, profile: EmployeeProfile, old_department: Optional[str]) -> None:
        """Someone moved to another department in the directory: no questions. If they led the old
        department's team, the most senior person there takes over; they join the new department
        like anyone else (as a member, or as its team lead if it has none)."""
        old = (old_department or "").strip().lower()
        if not old or old == (profile.department or "").strip().lower():
            return
        dept = db.query(Department).filter(
            Department.is_active.is_(True), func.lower(Department.department_name) == old, Department.lead_profile_id == profile.id
        ).first()
        if dept is not None:
            cands = EmployeeService.successor_candidates(db, dept, profile.id)
            EmployeeService.replace_lead(db, dept, cands[0].id if cands else None)
        for row in db.query(Employee).filter(
            Employee.profile_id == profile.id, Employee.level == EmployeeLevel.MEMBER, Employee.is_active.is_(True)
        ).all():
            db.delete(row)  # their place in the old team; they are placed again in the new one
        db.commit()
        EmployeeService.auto_build(db)

    @staticmethod
    def _heal(db: Session) -> None:
        """Repairs on every build: a lead who left is replaced by the most senior person left in the
        department; an executive who left is replaced by the same title or by the CEO."""
        executives = db.query(Employee).filter(Employee.level.in_([EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE])).all()
        ceo = next((e for e in executives if e.level == EmployeeLevel.CEO and e.is_active), None)
        for dept in db.query(Department).filter(Department.is_active.is_(True), Department.lead_profile_id.isnot(None)).all():
            try:
                if dept.reports_to_id:
                    boss = next((e for e in executives if e.id == dept.reports_to_id), None)
                    if boss is None or not boss.is_active:
                        same = next((e for e in executives if e.is_active and boss and e.title.strip().lower() == boss.title.strip().lower()), None)
                        new_boss = same or ceo
                        if new_boss is not None:
                            dept.reports_to_id = new_boss.id
                            db.commit()
                            lead = db.query(EmployeeProfile).filter(EmployeeProfile.id == dept.lead_profile_id).first()
                            if lead is not None and lead.is_active:
                                EmployeeService.apply_department_org(db, dept, lead.id, new_boss.id)
                lead = db.query(EmployeeProfile).filter(EmployeeProfile.id == dept.lead_profile_id).first()
                if lead is None or not lead.is_active:
                    cands = EmployeeService.successor_candidates(db, dept, dept.lead_profile_id)
                    EmployeeService.replace_lead(db, dept, cands[0].id if cands else None)
            except Exception as exc:
                db.rollback()
                logger.warning(f"Could not repair {dept.department_name}: {exc}")

    @staticmethod
    def _auto_assign_leads(db: Session, result: Dict[str, int]) -> None:
        """A department nobody chose a lead for gets one by itself: its first person on the
        directory who is not on the tree yet (earliest joined) becomes team lead, reporting to the
        COO for Operations departments and to the CTO (else the CEO) for Tech."""
        waiting = db.query(Department).filter(
            Department.is_active.is_(True),
            or_(Department.lead_profile_id.is_(None), Department.reports_to_id.is_(None)),
        ).all()
        if not waiting:
            return
        placed = {pid for (pid,) in db.query(Employee.profile_id).filter(Employee.profile_id.isnot(None), Employee.is_active.is_(True)).all()}
        # C-level people and managers are never made team leads this way, even while hidden
        placed |= {pid for (pid,) in db.query(Employee.profile_id).filter(
            Employee.profile_id.isnot(None),
            Employee.level.in_([EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE, EmployeeLevel.MANAGER]),
        ).all()}
        executives = db.query(Employee).filter(Employee.is_active.is_(True), Employee.level.in_([EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE])).all()
        coo = next((e for e in executives if DepartmentService._is_coo(e)), None)
        cto = next((e for e in executives if (e.title or "").strip().lower() in ("cto", "chief technology officer")), None)
        ceo = next((e for e in executives if e.level == EmployeeLevel.CEO), None)
        for dept in waiting:
            boss = dept.reports_to_id and next((e for e in executives if e.id == dept.reports_to_id), None)
            if not boss:
                boss = coo if (dept.business_unit or "operations") == "operations" else (cto or ceo)
            if not boss:
                continue
            candidate = (
                db.query(EmployeeProfile)
                .filter(
                    EmployeeProfile.is_active.is_(True),
                    func.lower(EmployeeProfile.department) == dept.department_name.strip().lower(),
                    EmployeeProfile.id.notin_(placed or {0}),
                )
                .order_by(EmployeeProfile.date_of_joining, EmployeeProfile.id)
                .first()
            )
            if candidate is None:
                continue
            try:
                EmployeeService.apply_department_org(db, dept, candidate.id, boss.id)
                placed.add(candidate.id)
            except Exception as exc:
                db.rollback()
                logger.warning(f"Could not pick a lead for {dept.department_name}: {exc}")

    @staticmethod
    def _build_department(db: Session, dept: Department, result: Dict[str, int]) -> None:
        lead = db.query(EmployeeProfile).filter(EmployeeProfile.id == dept.lead_profile_id).first()
        boss = (
            db.query(Employee)
            .filter(
                Employee.id == dept.reports_to_id,
                Employee.is_active.is_(True),
                Employee.level.in_([EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE]),
            )
            .first()
        )
        if lead is None or not lead.is_active or boss is None:
            return
        name = dept.department_name
        if (lead.department or "").strip().lower() != name.strip().lower() and EmployeeService._leads_only(db, lead.id):
            lead.department = name
            db.flush()
            EmployeeService.sync_from_profile(db, lead)

        team = db.query(Team).filter(func.lower(Team.team_name) == name.strip().lower()).first()
        if team is None:
            made = TeamService.create_team(db, name, "Created from the department", None, name)
            if not made.get("success"):
                return
            team = db.query(Team).filter(Team.team_id == made["team"]["team_id"]).first()
            result["teams"] += 1

        lead_row = EmployeeService._lead_row(db, team.team_id)
        if lead_row is None:
            lead_row = EmployeeService.create_employee(
                db,
                EmployeeCreate(
                    level="TEAM_LEAD",
                    parent_id=boss.id,
                    profile_id=lead.id,
                    team_id=team.team_id,
                    title=(lead.designation or "").strip()[:100] or "Team Lead",
                ),
            )
            result["leads"] += 1

        placed = {pid for (pid,) in db.query(Employee.profile_id).filter(Employee.profile_id.isnot(None), Employee.is_active.is_(True)).all()}
        people = (
            db.query(EmployeeProfile)
            .filter(
                EmployeeProfile.is_active.is_(True),
                EmployeeProfile.id != lead.id,
                func.lower(EmployeeProfile.department) == name.strip().lower(),
            )
            .order_by(EmployeeProfile.full_name)
            .all()
        )
        for person in people:
            if person.id in placed:
                continue
            EmployeeService.create_employee(
                db,
                EmployeeCreate(
                    level="MEMBER",
                    parent_id=lead_row.id,
                    profile_id=person.id,
                    title=(person.designation or "").strip()[:100] or "Team Member",
                ),
            )
            result["members"] += 1

    @staticmethod
    def validate_department_org(db: Session, lead_profile_id: Optional[int], reports_to_id: Optional[str]):
        if not lead_profile_id:
            raise ValueError("Choose the team lead from the Employee Directory")
        lead = db.query(EmployeeProfile).filter(EmployeeProfile.id == lead_profile_id).first()
        if lead is None:
            raise ValueError("The team lead must be someone in the Employee Directory")
        if not lead.is_active:
            raise ValueError(f"{lead.full_name} no longer works here, so cannot lead a team")
        if not reports_to_id:
            raise ValueError("Choose who the team lead reports to (the CEO or an executive)")
        boss = db.query(Employee).filter(Employee.id == reports_to_id, Employee.is_active.is_(True)).first()
        if boss is None or boss.level not in (EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE):
            raise ValueError("The team lead must report to the CEO or to an executive (COO, CTO, CFO ...)")
        return lead, boss

    @staticmethod
    def org_choices(db: Session) -> Dict[str, Any]:
        """What Manage Departments asks: who can lead, and who they can report to."""
        bosses = (
            db.query(Employee)
            .filter(Employee.is_active.is_(True), Employee.level.in_([EmployeeLevel.CEO, EmployeeLevel.EXECUTIVE]))
            .order_by(Employee.level, Employee.name)
            .all()
        )
        people = db.query(EmployeeProfile).filter(EmployeeProfile.is_active.is_(True)).order_by(EmployeeProfile.full_name).all()
        return {
            "reports_to": [
                {"id": b.id, "name": b.name, "title": b.title, "level": b.level.value,
                 "unit": "operations" if DepartmentService._is_coo(b) else "tech"}
                for b in bosses
            ],
            "leads": [
                {"profile_id": p.id, "name": p.full_name, "employee_id": p.employee_id,
                 "designation": p.designation, "department": p.department}
                for p in people
            ],
        }

    @staticmethod
    def department_org(db: Session, items: List[Dict[str, Any]]) -> None:
        """Adds lead / reports-to names and how many are waiting to the department dicts."""
        profiles = {p.id: p for p in db.query(EmployeeProfile).filter(EmployeeProfile.id.in_([i.get("lead_profile_id") for i in items if i.get("lead_profile_id")] or [0]))}
        bosses = {b.id: b for b in db.query(Employee).filter(Employee.id.in_([i.get("reports_to_id") for i in items if i.get("reports_to_id")] or ["-"]))}
        for item in items:
            lead = profiles.get(item.get("lead_profile_id"))
            boss = bosses.get(item.get("reports_to_id"))
            item["lead"] = {"profile_id": lead.id, "name": lead.full_name, "employee_id": lead.employee_id} if lead else None
            item["reports_to"] = {"id": boss.id, "name": boss.name, "title": boss.title} if boss else None
            item["needs_lead"] = False  # picked automatically when the first person joins

    @staticmethod
    def apply_department_org(db: Session, dept: Department, lead_profile_id: int, reports_to_id: str) -> None:
        """Set (or change) who leads a department and who they report to, then build / adjust the tree.
        The Operations / Tech unit follows from this: under the COO is Operations, everything else Tech."""
        lead, boss = EmployeeService.validate_department_org(db, lead_profile_id, reports_to_id)

        dept.lead_profile_id = lead.id
        dept.reports_to_id = boss.id
        dept.business_unit = "operations" if DepartmentService._is_coo(boss) else "tech"
        db.flush()

        team = db.query(Team).filter(func.lower(Team.team_name) == dept.department_name.strip().lower()).first()
        lead_row = EmployeeService._lead_row(db, team.team_id) if team else None
        if lead_row is not None:
            if lead_row.profile_id != lead.id:
                # a different person now leads this team: the place stays, the person changes
                for mine in db.query(Employee).filter(
                    Employee.profile_id == lead.id, Employee.level == EmployeeLevel.MEMBER, Employee.is_active.is_(True)
                ).all():
                    db.delete(mine)
                db.flush()
                if EmployeeService._leads_only(db, lead.id):
                    lead.department = dept.department_name
                lead_row.profile_id = lead.id
                lead_row.name = lead.full_name
                lead_row.phone = EmployeeService._directory_fields(lead)["phone"]
                lead_row.title = (lead.designation or "").strip()[:100] or lead_row.title
                EmployeeService.link_team_lead(db, team, lead_row, lead)
                db.flush()
                EmployeeService.sync_from_profile(db, lead)
                EmployeeService.sync_reports_to(db, lead_row, moved=True)
            if lead_row.parent_id != boss.id:
                lead_row.parent_id = boss.id
                lead_row.sort_order = EmployeeService._next_sort_order(db, boss.id)
                db.flush()
                EmployeeService.sync_reports_to(db, lead_row, moved=True)
        db.commit()
        EmployeeService.auto_build(db)
        DepartmentService.align_units_with_org_tree(db)
        db.commit()

    @staticmethod
    def teams_available(db: Session) -> List[Dict[str, Any]]:
        """Active Team Management teams that have no team lead on the tree yet."""
        taken = db.query(Employee.team_id).filter(
            Employee.team_id.isnot(None), Employee.level == EmployeeLevel.TEAM_LEAD, Employee.is_active.is_(True)
        )
        rows = (
            db.query(Team)
            .filter(Team.is_active.is_(True), Team.team_id.notin_(taken))
            .order_by(Team.team_name)
            .all()
        )
        return [
            {"team_id": t.team_id, "team_name": t.team_name, "department": t.department, "description": t.team_description}
            for t in rows
        ]

    @staticmethod
    def sync_reports_to(db: Session, row: Employee, *, moved: bool = False) -> None:
        """The tree decides who a person reports to: write it into their directory record.
        When the new manager is an older tree row with no directory record there is nothing to write:
        the old value is kept when someone is only being added, cleared when they were moved
        (it would name the previous manager)."""
        if row.profile_id is None:
            return
        primary = EmployeeService._primary_row(db, row.profile_id)
        if primary is not None and primary.id != row.id:
            return  # a second place (another team they lead) does not decide who they report to
        profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == row.profile_id).first()
        if profile is None:
            return
        if row.parent_id is None:
            profile.reports_to_id = None
            return
        parent = db.query(Employee).filter(Employee.id == row.parent_id).first()
        if parent is not None and parent.profile_id is not None:
            profile.reports_to_id = parent.profile_id
        elif moved:
            profile.reports_to_id = None

    _RANK = {"CEO": 0, "EXECUTIVE": 1, "MANAGER": 2, "TEAM_LEAD": 3, "MEMBER": 4}

    @staticmethod
    def _primary_row(db: Session, profile_id: int) -> Optional[Employee]:
        """A person's main place on the tree: the highest level, the earliest if tied."""
        rows = db.query(Employee).filter(Employee.profile_id == profile_id, Employee.is_active.is_(True)).all()
        if not rows:
            return None
        return min(rows, key=lambda r: (EmployeeService._RANK[r.level.value], r.created_at, r.id))

    @staticmethod
    def tree_positions(db: Session, profile_ids: List[int]) -> Dict[int, Dict[str, Any]]:
        """Where directory people sit on the tree: {profile_id: {level, title, team_name, manager,
        manager_profile_id}}. People not on the tree are absent."""
        if not profile_ids:
            return {}
        rows = (
            db.query(Employee)
            .filter(Employee.profile_id.in_(profile_ids), Employee.is_active.is_(True))
            .all()
        )
        parents = {
            p.id: p
            for p in db.query(Employee).filter(Employee.id.in_([r.parent_id for r in rows if r.parent_id])).all()
        }
        out = {}
        counts: Dict[int, int] = {}
        for r in rows:
            counts[r.profile_id] = counts.get(r.profile_id, 0) + 1
        # one entry per person: their main place (highest level, earliest if tied)
        for r in sorted(rows, key=lambda r: (EmployeeService._RANK[r.level.value], r.created_at, r.id), reverse=True):
            parent = parents.get(r.parent_id)
            out[r.profile_id] = {
                "places": counts[r.profile_id],
                "on_tree": True,
                "level": r.level.value,
                "title": r.title,
                "team_name": r.team_name,
                "manager": parent.name if parent else None,
                # when the manager is also a directory person, "reports to" is set from the tree
                "reports_to_locked": bool(parent is not None and parent.profile_id is not None),
            }
        return out

    @staticmethod
    def reconcile_leavers(db: Session) -> int:
        """Keep the tree in step with the Employee Directory.

        A person who has left (resignation ended, absconded, deactivated) drops off the tree, unless
        people still report to them: they stay, marked as having left, until HR moves those people.
        Someone brought back to work reappears. Safe to run any time. Returns how many rows changed.
        """
        changed = 0
        for _ in range(6):  # one pass per level at most
            linked = (
                db.query(Employee, EmployeeProfile.is_active)
                .join(EmployeeProfile, Employee.profile_id == EmployeeProfile.id)
                .all()
            )
            active_children: Dict[str, int] = {}
            by_id = {e.id: e for e, _ in linked}
            for e, _ in linked:
                if e.is_active and e.parent_id:
                    active_children[e.parent_id] = active_children.get(e.parent_id, 0) + 1
            # unlinked (older) rows also count as people under someone
            for e in db.query(Employee).filter(Employee.profile_id.is_(None), Employee.is_active.is_(True)):
                if e.parent_id:
                    active_children[e.parent_id] = active_children.get(e.parent_id, 0) + 1
            step = 0
            for e, profile_active in linked:
                if e.is_active and not profile_active and not active_children.get(e.id):
                    e.is_active = False
                    step += 1
                elif (not e.is_active) and profile_active:
                    parent = by_id.get(e.parent_id) if e.parent_id else None
                    if e.parent_id is None or (parent is not None and parent.is_active) or (
                        parent is None and db.query(Employee.id).filter(Employee.id == e.parent_id, Employee.is_active.is_(True)).first()
                    ):
                        e.sort_order = EmployeeService._next_sort_order(db, e.parent_id)
                        e.is_active = True
                        step += 1
            if not step:
                break
            db.flush()
            changed += step
        if changed:
            DepartmentService.align_units_with_org_tree(db)
            db.commit()
        return changed

    @staticmethod
    def move_employee(db: Session, row: Employee, new_parent_id: str) -> None:
        """Put a person under a different manager (same level rule as adding). Does not commit."""
        if row.level == EmployeeLevel.CEO:
            raise ValueError("The CEO has no manager above them")
        if new_parent_id == row.parent_id:
            return
        parent = db.query(Employee).filter(Employee.id == new_parent_id, Employee.is_active.is_(True)).first()
        if not parent:
            raise ValueError("The person they report to was not found")
        expected = PARENT_OF[row.level]
        if parent.level != expected:
            raise ValueError(
                f"A {row.level.value.replace('_', ' ').title()} must report to a "
                f"{expected.value.replace('_', ' ').title()}"
            )
        row.parent_id = parent.id
        row.sort_order = EmployeeService._next_sort_order(db, parent.id)
        db.flush()
        EmployeeService.sync_reports_to(db, row, moved=True)

    @staticmethod
    def sync_from_profile(db: Session, profile: EmployeeProfile) -> None:
        """The directory record changed: the tree person follows it. Does not commit."""
        rows = db.query(Employee).filter(Employee.profile_id == profile.id).all()
        if not rows:
            return
        taken = EmployeeService._directory_fields(profile)
        primary = EmployeeService._primary_row(db, profile.id) or rows[0]
        for row in rows:
            row.name = taken["name"] or row.name
            row.phone = taken["phone"]
            if row.id == primary.id:
                row.department = taken["department"]  # a team they also lead keeps that team's department
        db.flush()
        DepartmentService.align_units_with_org_tree(db)

    @staticmethod
    def get_employee_by_id(db: Session, employee_id: str) -> Optional[Employee]:
        return db.query(Employee).filter(Employee.id == employee_id).first()

    @staticmethod
    def get_employee_by_email(db: Session, email: str) -> Optional[Employee]:
        if not email or not str(email).strip():
            return None
        return db.query(Employee).filter(Employee.email == str(email).strip().lower()).first()

    @staticmethod
    def get_all_employees(
        db: Session,
        skip: int = 0,
        limit: int = 100,
        level: Optional[str] = None,
        department: Optional[str] = None,
        is_active: bool = True,
    ) -> tuple[List[Employee], int]:
        query = db.query(Employee)
        if is_active is not None:
            query = query.filter(Employee.is_active == is_active)
        if level:
            try:
                query = query.filter(Employee.level == EmployeeLevel[level])
            except KeyError:
                pass
        if department:
            query = query.filter(Employee.department == department)
        total = query.count()
        return query.order_by(Employee.name).offset(skip).limit(limit).all(), total

    @staticmethod
    def update_employee(db: Session, employee_id: str, employee_data: EmployeeUpdate) -> Optional[Employee]:
        row = db.query(Employee).filter(Employee.id == employee_id).first()
        if not row:
            return None

        raw = employee_data.model_dump(exclude_unset=True)
        new_parent = raw.pop("parent_id", None)
        if new_parent and new_parent != row.parent_id:
            raise ValueError("The tree is built from Manage Departments. Change the team lead or the person they report to there")
        if row.profile_id is not None:
            # Name, phone, department (and the email, which the directory does not hold) are
            # kept in the Employee Directory. Re-sending the same value is harmless.
            profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == row.profile_id).first()
            if profile is not None:
                # Fixing a spelling or a phone number here fixes it in the Employee Directory too
                if "name" in raw:
                    name = _clean_text("Name", raw.pop("name"), required=True, limit=100)
                    profile.full_name = name
                if "phone" in raw:
                    phone = str(raw.pop("phone") or "").strip()
                    if not phone or not _PHONE.match(phone):
                        raise ValueError("Phone number looks invalid")
                    profile.contact_number = phone
                db.flush()
                EmployeeService.sync_from_profile(db, profile)
            for field in ("department", "email"):
                if field in raw:
                    sent = " ".join(str(raw[field] or "").split())
                    have = " ".join(str(getattr(row, field) or "").split())
                    if sent.lower() != have.lower():
                        raise ValueError(
                            f"{field.capitalize()} is managed in the Employee Directory. Change it there"
                        )
                    raw.pop(field)
        if "name" in raw:
            raw["name"] = _clean_text("Name", raw["name"], required=True, limit=100)
        if "title" in raw:
            raw["title"] = _clean_text("Title", raw["title"], required=True, limit=100)
        if "department" in raw:
            raw["department"] = _clean_text("Department", raw.get("department"), required=False, limit=100)
            raw["department"] = DepartmentService.resolve_department_name(
                db, raw["department"], unit=row.business_unit, current=row.department
            )
        if "team_name" in raw:
            if row.level == EmployeeLevel.TEAM_LEAD and row.team_id:
                if " ".join(str(raw["team_name"] or "").split()).lower() != (row.team_name or "").lower():
                    raise ValueError("The team name is managed in Team Management. Rename the team there")
                raw.pop("team_name")
            elif row.level == EmployeeLevel.TEAM_LEAD:
                raw["team_name"] = _clean_text("Team name", raw.get("team_name"), required=True, limit=100)
            else:
                raw.pop("team_name")
        if "phone" in raw and raw["phone"]:
            if not _PHONE.match(str(raw["phone"]).strip()):
                raise ValueError("Phone number looks invalid")
            raw["phone"] = str(raw["phone"]).strip()
        if "email" in raw:
            email = str(raw["email"]).strip().lower() if raw["email"] else None
            if email:
                other = EmployeeService.get_employee_by_email(db, email)
                if other and other.id != row.id:
                    raise ValueError("That email is already used in the organization tree")
            raw["email"] = email

        for field, value in raw.items():
            setattr(row, field, value)
        db.flush()
        DepartmentService.align_units_with_org_tree(db)
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def delete_employee(db: Session, employee_id: str) -> bool:
        row = db.query(Employee).filter(Employee.id == employee_id).first()
        if not row:
            return False
        if row.level not in (EmployeeLevel.EXECUTIVE, EmployeeLevel.CEO):
            raise ValueError("Team leads and members are managed automatically. Deactivate the person in the Employee Directory instead")
        if db.query(Department.department_id).filter(Department.reports_to_id == row.id, Department.is_active.is_(True)).first():
            raise ValueError("A department's team lead reports to this person. Change that department first")
        active_children = [c for c in (row.children or []) if c.is_active]
        if active_children:
            raise ValueError(
                f"Remove or move the {len(active_children)} people under {row.name} before deleting them"
            )
        key = row.image_url
        db.delete(row)
        db.flush()
        DepartmentService.align_units_with_org_tree(db)
        db.commit()
        storage.delete_object(key)
        return True

    @staticmethod
    def get_organization_hierarchy(db: Session) -> Dict[str, Any]:
        # One query for everyone, then build the tree in memory (no lazy N+1).
        # Shared across Ops and Tech — the org chart is company-wide, not universe-scoped.
        # Warm photo bytes first so each face can ride along as a tiny data URL —
        # the browser does not wait on a second S3 round-trip after the tree opens.
        EmployeeService.reconcile_leavers(db)
        EmployeeService.auto_build(db)
        people = (
            db.query(Employee)
            .filter(Employee.is_active.is_(True))
            .order_by(Employee.sort_order, Employee.created_at)
            .all()
        )
        directory = {
            pid: (active, designation)
            for pid, active, designation in db.query(
                EmployeeProfile.id, EmployeeProfile.is_active, EmployeeProfile.designation
            ).filter(EmployeeProfile.id.in_([r.profile_id for r in people if r.profile_id]))
        }
        storage.warm_photo_keys(row.image_url for row in people)

        by_parent: Dict[Optional[str], List[Employee]] = {}
        ceo = None
        for row in people:
            if row.level == EmployeeLevel.CEO and ceo is None:
                ceo = row
            by_parent.setdefault(row.parent_id, []).append(row)

        def node(row: Employee) -> Dict[str, Any]:
            data = public(row)
            listed = directory.get(row.profile_id)
            # left: has left the company but people still report to them (move those people)
            data["left"] = bool(listed is not None and not listed[0])
            data["directory_designation"] = listed[1] if listed else None
            data["children"] = [node(child) for child in by_parent.get(row.id, [])]
            return data

        return {
            "ceo": node(ceo) if ceo else None,
            "total": len(people),
            "storage": storage.storage_mode(),
        }

    @staticmethod
    def get_subordinates(db: Session, employee_id: str, recursive: bool = True) -> List[Employee]:
        direct = (
            db.query(Employee)
            .filter(Employee.parent_id == employee_id, Employee.is_active.is_(True))
            .order_by(Employee.sort_order, Employee.created_at)
            .all()
        )
        if not recursive:
            return direct
        out = list(direct)
        for report in direct:
            out.extend(EmployeeService.get_subordinates(db, report.id, recursive=True))
        return out

    @staticmethod
    def search_employees(
        db: Session,
        query_str: str,
        level: Optional[str] = None,
        department: Optional[str] = None,
    ) -> List[Employee]:
        query = db.query(Employee).filter(
            Employee.is_active.is_(True),
            or_(
                Employee.name.ilike(f"%{query_str}%"),
                Employee.email.ilike(f"%{query_str}%"),
                Employee.title.ilike(f"%{query_str}%"),
                Employee.team_name.ilike(f"%{query_str}%"),
            ),
        )
        if level:
            try:
                query = query.filter(Employee.level == EmployeeLevel[level])
            except KeyError:
                pass
        if department:
            query = query.filter(Employee.department == department)
        return query.order_by(Employee.name).limit(50).all()

    @staticmethod
    def get_departments(db: Session) -> List[str]:
        """Shared department names. The organization tree uses the same list as Manage Departments."""
        DepartmentService.sync_shared_departments(db)
        rows = (
            db.query(Department.department_name)
            .filter(Department.is_active.is_(True))
            .order_by(Department.department_name)
            .all()
        )
        return [name for (name,) in rows if name]

    @staticmethod
    def set_photo(db: Session, employee_id: str, data: bytes, content_type: str) -> Employee:
        row = EmployeeService.get_employee_by_id(db, employee_id)
        if not row or not row.is_active:
            raise ValueError("Person not found")
        body, stored_type, extension = storage.prepare_avatar(data, content_type)
        new_key = storage.make_key(row.id, extension)
        storage.upload_bytes(new_key, body, stored_type)
        old_key = row.image_url
        row.image_url = new_key
        db.commit()
        db.refresh(row)
        if old_key and old_key != new_key:
            storage.delete_object(old_key)
        return row

    @staticmethod
    def clear_photo(db: Session, employee_id: str) -> Employee:
        row = EmployeeService.get_employee_by_id(db, employee_id)
        if not row:
            raise ValueError("Person not found")
        old_key = row.image_url
        row.image_url = None
        db.commit()
        db.refresh(row)
        storage.delete_object(old_key)
        return row

    @staticmethod
    def bulk_create_employees(db: Session, employees_data: List[EmployeeCreate]) -> List[Employee]:
        created = []
        for emp_data in employees_data:
            created.append(EmployeeService.create_employee(db, emp_data))
        return created
