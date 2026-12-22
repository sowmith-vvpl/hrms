"""
Department Service - Business logic for department management
"""

from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.business_unit import (
    BOTH,
    DEFAULT_UNIT,
    DEPARTMENT_UNITS,
    VALID_UNITS,
    department_visible_in_unit,
    normalize_department_unit,
    normalize_unit,
)
from app.models.department import Department
import uuid


def _unit_scope_filter(business_unit: Optional[str]):
    """Match departments tagged for this universe, including shared (both)."""
    unit = normalize_unit(business_unit)
    if not unit:
        return None
    return or_(Department.business_unit == unit, Department.business_unit == BOTH)


class DepartmentService:
    """Service for department management operations"""

    @staticmethod
    def create_department(
        db: Session,
        department_name: str,
        department_code: str = None,
        description: str = None,
        business_unit: str = DEFAULT_UNIT,
        lead_profile_id: Optional[int] = None,
        reports_to_id: Optional[str] = None,
    ) -> dict:
        """Create a new department. It needs a team lead and who they report to: the tree is built from that."""
        from app.services.employee_service import EmployeeService
        try:
            _lead, boss = EmployeeService.validate_department_org(db, lead_profile_id, reports_to_id)
            # Under the COO is Operations, everyone else Tech
            unit = "operations" if DepartmentService._is_coo(boss) else "tech"
            existing = db.query(Department).filter(
                func.lower(Department.department_name) == department_name.strip().lower()
            ).first()
            if existing:
                return {'success': False, 'error': f'Department "{department_name}" already exists'}

            department = Department(
                department_id=str(uuid.uuid4()),
                department_name=department_name,
                department_code=department_code,
                description=description,
                business_unit=unit,
                is_active=True,
            )

            department.department_name = department_name.strip()
            db.add(department)
            db.commit()
            EmployeeService.apply_department_org(db, department, lead_profile_id, reports_to_id)
            db.refresh(department)
            item = department.to_dict()
            DepartmentService.add_org_info(db, [item])
            return {
                'success': True,
                'message': f'Department "{department_name}" created. Its team lead and team are on the organization tree',
                'department': item
            }
        except ValueError as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}

    @staticmethod
    def get_all_departments(
        db: Session,
        include_inactive: bool = False,
        business_unit: Optional[str] = None,
    ) -> list:
        """Get departments, optionally filtered to one Ops/Tech universe."""
        try:
            DepartmentService.sync_shared_departments(db)
            query = db.query(Department)

            if not include_inactive:
                query = query.filter(Department.is_active == True)

            scope = _unit_scope_filter(business_unit)
            if scope is not None:
                query = query.filter(scope)

            departments = query.order_by(Department.department_name).all()
            usage = DepartmentService.usage_by_name(db)
            rows = []
            for department in departments:
                item = department.to_dict()
                item['usage'] = usage.get(department.department_name.lower(), DepartmentService._empty_usage())
                rows.append(item)
            DepartmentService.add_org_info(db, rows)
            return rows
        except Exception:
            db.rollback()
            return []

    @staticmethod
    def search_departments(db: Session, query: str, business_unit: Optional[str] = None) -> list:
        """Search departments by name or code"""
        try:
            search_term = f"%{query}%"
            q = db.query(Department).filter(
                (Department.department_name.ilike(search_term)) |
                (Department.department_code.ilike(search_term)) |
                (Department.description.ilike(search_term))
            ).filter(Department.is_active == True)
            scope = _unit_scope_filter(business_unit)
            if scope is not None:
                q = q.filter(scope)
            return [d.to_dict() for d in q.all()]
        except Exception:
            return []

    @staticmethod
    def get_department_by_id(db: Session, department_id: str) -> dict:
        """Get department by ID"""
        try:
            department = db.query(Department).filter(
                Department.department_id == department_id
            ).first()

            if not department:
                return {'success': False, 'error': 'Department not found'}

            item = department.to_dict()
            DepartmentService.add_org_info(db, [item])
            return {
                'success': True,
                'department': item
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}

    @staticmethod
    def add_org_info(db: Session, items: list) -> None:
        from app.services.employee_service import EmployeeService
        EmployeeService.department_org(db, items)

    @staticmethod
    def update_department(
        db: Session,
        department_id: str,
        department_name: str = None,
        department_code: str = None,
        description: str = None,
        business_unit: str = None,
        lead_profile_id: Optional[int] = None,
        reports_to_id: Optional[str] = None,
    ) -> dict:
        """Update department details"""
        from app.services.employee_service import EmployeeService
        try:
            department = db.query(Department).filter(
                Department.department_id == department_id
            ).first()

            if not department:
                return {'success': False, 'error': 'Department not found'}

            if department_name and department_name != department.department_name:
                existing = db.query(Department).filter(
                    func.lower(Department.department_name) == department_name.strip().lower(),
                    Department.department_id != department_id,
                ).first()
                if existing:
                    return {'success': False, 'error': f'Department "{department_name}" already exists'}
                previous_name = department.department_name
                department.department_name = department_name.strip()
                DepartmentService.rename_references(db, previous_name, department.department_name)

            if department_code is not None:
                department.department_code = department_code or None

            if description is not None:
                department.description = description

            if business_unit is not None:
                unit = normalize_department_unit(business_unit)
                if unit not in DEPARTMENT_UNITS:
                    return {'success': False, 'error': 'Business unit must be operations, tech, or both'}
                department.business_unit = unit
                if unit == BOTH:
                    return {'success': False, 'error': 'A department belongs to Operations or Tech, not both'}
                db.flush()
                DepartmentService.align_units_with_org_tree(db)
                if department.business_unit != unit:
                    db.rollback()
                    return {
                        'success': False,
                        'error': 'This department has people on the organization tree, so its unit follows them: '
                                 'Operations if they are under the COO, otherwise Tech.',
                    }

            db.commit()
            if lead_profile_id is not None or reports_to_id is not None:
                EmployeeService.apply_department_org(
                    db, department,
                    lead_profile_id or department.lead_profile_id,
                    reports_to_id or department.reports_to_id,
                )
            db.refresh(department)
            item = department.to_dict()
            DepartmentService.add_org_info(db, [item])
            return {
                'success': True,
                'message': 'Department updated successfully',
                'department': item
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}

    @staticmethod
    def deactivate_department(db: Session, department_id: str) -> dict:
        """Deactivate a department (soft delete)"""
        try:
            department = db.query(Department).filter(
                Department.department_id == department_id
            ).first()

            if not department:
                return {'success': False, 'error': 'Department not found'}

            people = DepartmentService.active_people_count(db, department.department_name)
            if people['total'] > 0:
                parts = []
                if people['directory']:
                    parts.append(f"{people['directory']} in the Employee Directory")
                if people['org_tree']:
                    parts.append(f"{people['org_tree']} on the organization tree")
                return {
                    'success': False,
                    'error': f"{' and '.join(parts)} still work in this department. "
                             "Move them to another department first, then deactivate it.",
                }

            department.is_active = False
            db.commit()

            return {
                'success': True,
                'message': 'Department deactivated successfully',
                'department': department.to_dict()
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}

    @staticmethod
    def reactivate_department(db: Session, department_id: str) -> dict:
        """Reactivate a deactivated department"""
        try:
            department = db.query(Department).filter(
                Department.department_id == department_id
            ).first()

            if not department:
                return {'success': False, 'error': 'Department not found'}

            department.is_active = True
            db.commit()

            return {
                'success': True,
                'message': 'Department reactivated successfully',
                'department': department.to_dict()
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}

    @staticmethod
    def delete_department(db: Session, department_id: str) -> dict:
        """Permanently delete a department (hard delete)"""
        try:
            department = db.query(Department).filter(
                Department.department_id == department_id
            ).first()

            if not department:
                return {'success': False, 'error': 'Department not found'}

            used = DepartmentService.usage_by_name(db).get(department.department_name.lower(), DepartmentService._empty_usage())
            if used['total'] > 0:
                return {
                    'success': False,
                    'error': 'This department is still used in the organization tree, directory, teams, staff, or candidates. Deactivate it instead.',
                }

            db.delete(department)
            db.commit()

            return {
                'success': True,
                'message': 'Department deleted successfully'
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}

    @staticmethod
    def active_people_count(db: Session, name: str) -> dict:
        """People still working in a department: directory records and organization-tree people."""
        from app.models.employee import Employee
        from app.models.employee_profile import EmployeeProfile

        key = (name or '').strip().lower()
        directory = db.query(func.count(EmployeeProfile.id)).filter(
            func.lower(EmployeeProfile.department) == key, EmployeeProfile.is_active.is_(True)
        ).scalar() or 0
        # Tree people who are in the directory are already counted there
        tree = db.query(func.count(Employee.id)).filter(
            func.lower(Employee.department) == key,
            Employee.is_active.is_(True),
            Employee.profile_id.is_(None),
        ).scalar() or 0
        return {'directory': int(directory), 'org_tree': int(tree), 'total': int(directory) + int(tree)}

    @staticmethod
    def people_in_department(db: Session, name: str, *, with_directory: bool, with_tree: bool) -> dict:
        """Who is in a department, in both modules, and how the two line up."""
        from app.models.employee import Employee
        from app.models.employee_profile import EmployeeProfile

        key = (name or '').strip().lower()
        on_tree = {
            row.profile_id: row
            for row in db.query(Employee).filter(
                func.lower(Employee.department) == key, Employee.is_active.is_(True), Employee.profile_id.isnot(None)
            )
        }
        result = {'directory': None, 'tree': None}
        if with_directory:
            profiles = (
                db.query(EmployeeProfile)
                .filter(func.lower(EmployeeProfile.department) == key)
                .order_by(EmployeeProfile.is_active.desc(), EmployeeProfile.full_name)
                .all()
            )
            tree_elsewhere = {
                r.profile_id: r for r in db.query(Employee).filter(
                    Employee.profile_id.in_([p.id for p in profiles] or [0]), Employee.is_active.is_(True)
                )
            }
            result['directory'] = [
                {
                    'id': p.id,
                    'employee_id': p.employee_id,
                    'full_name': p.full_name,
                    'designation': p.designation,
                    'is_active': bool(p.is_active),
                    'on_tree': p.id in tree_elsewhere,
                    'tree_level': tree_elsewhere[p.id].level.value if p.id in tree_elsewhere else None,
                }
                for p in profiles
            ]
        if with_tree:
            rows = (
                db.query(Employee)
                .filter(func.lower(Employee.department) == key, Employee.is_active.is_(True))
                .order_by(Employee.name)
                .all()
            )
            result['tree'] = [
                {
                    'id': r.id,
                    'name': r.name,
                    'title': r.title,
                    'level': r.level.value,
                    'team_name': r.team_name,
                    'in_directory': r.profile_id is not None,
                }
                for r in rows
            ]
        return result

    @staticmethod
    def _empty_usage() -> dict:
        return {
            'org_tree': 0,
            'directory': 0,
            'teams': 0,
            'staff': 0,
            'candidates': 0,
            'total': 0,
        }

    @staticmethod
    def _reference_models():
        from app.models.annual_appraisal import AnnualAppraisal
        from app.models.asset import AssetHandover
        from app.models.candidate import Candidate
        from app.models.employee import Employee
        from app.models.employee_profile import EmployeeProfile
        from app.models.probation import ProbationRecord
        from app.models.team import Team
        from app.models.user import User

        return (
            Employee,
            EmployeeProfile,
            Team,
            User,
            Candidate,
            AssetHandover,
            AnnualAppraisal,
            ProbationRecord,
        )

    @staticmethod
    def usage_by_name(db: Session) -> dict:
        """How many records in each module currently store each department name."""
        from app.models.candidate import Candidate
        from app.models.employee import Employee
        from app.models.employee_profile import EmployeeProfile
        from app.models.team import Team
        from app.models.user import User

        buckets = {
            'org_tree': Employee,
            'directory': EmployeeProfile,
            'teams': Team,
            'staff': User,
            'candidates': Candidate,
        }
        usage = {}
        for key, model in buckets.items():
            rows = (
                db.query(model.department, func.count(model.department))
                .filter(model.department.isnot(None), model.department != '')
                .group_by(model.department)
                .all()
            )
            for name, count in rows:
                slot = usage.setdefault(str(name).strip().lower(), DepartmentService._empty_usage())
                slot[key] += int(count or 0)
                slot['total'] += int(count or 0)
        return usage

    @staticmethod
    def resolve_department_name(
        db: Session,
        name: Optional[str],
        unit: Optional[str] = None,
        current: Optional[str] = None,
    ) -> Optional[str]:
        """Return the managed department name, or raise if the name is not on the shared list."""
        text = (name or '').strip()
        if not text:
            return None
        if current and text == current:
            return text
        found = db.query(Department).filter(
            func.lower(Department.department_name) == text.lower()
        ).first()
        if not found or not found.is_active:
            raise ValueError('Choose one of the departments from Manage Departments')
        if unit and not department_visible_in_unit(found.business_unit, unit):
            raise ValueError('Choose one of the active departments for this universe')
        return found.department_name

    @staticmethod
    def rename_references(db: Session, previous_name: str, new_name: str) -> None:
        """Keep every module on the same department name after a rename."""
        if not previous_name or previous_name == new_name:
            return
        for model in DepartmentService._reference_models():
            db.query(model).filter(
                func.lower(model.department) == previous_name.strip().lower()
            ).update({model.department: new_name}, synchronize_session=False)

    @staticmethod
    def sync_shared_departments(db: Session) -> int:
        """
        Make the departments table the shared list.

        Names already stored by the organization tree, directory, teams, staff, candidates,
        assets, appraisals, and probation are added when they are missing. Organization-tree
        team names are NOT used: a department exists only because someone added it in Manage
        Departments. People on the tree who have no department inherit the team or manager's.
        """
        from app.models.annual_appraisal import AnnualAppraisal
        from app.models.asset import AssetHandover
        from app.models.candidate import Candidate
        from app.models.employee import Employee
        from app.models.employee_profile import EmployeeProfile
        from app.models.probation import ProbationRecord
        from app.models.team import Team
        from app.models.user import User

        found = {}

        def remember(name, unit=None):
            text = (name or '').strip()
            if not text or len(text) > 100:
                return
            slot = found.setdefault(text.lower(), {'name': text, 'units': set()})
            tagged = normalize_unit(unit)
            if tagged in VALID_UNITS:
                slot['units'].add(tagged)

        unit_sources = (Employee, EmployeeProfile, Candidate, AnnualAppraisal, ProbationRecord)
        for model in unit_sources:
            for name, unit in db.query(model.department, model.business_unit).all():
                remember(name, unit)
        for model in (Team, User, AssetHandover):
            for (name,) in db.query(model.department).all():
                remember(name)

        existing = {
            row.department_name.strip().lower(): row
            for row in db.query(Department).all()
            if row.department_name
        }
        created = 0
        for key, slot in found.items():
            if key in existing:
                continue
            units = slot['units']
            if len(units) == 1:
                unit = next(iter(units))
            else:
                unit = BOTH
            department = Department(
                department_id=str(uuid.uuid4()),
                department_name=slot['name'],
                business_unit=unit,
                is_active=True,
            )
            db.add(department)
            existing[key] = department
            created += 1

        if created:
            db.flush()

        DepartmentService._align_org_departments(db, existing)
        db.commit()
        return created

    # ---- Operations / Tech split, driven by the organization tree ----

    @staticmethod
    def _is_coo(row) -> bool:
        title = (row.title or '').strip().lower()
        level = row.level.value if hasattr(row.level, 'value') else str(row.level or '')
        return level == 'EXECUTIVE' and (title == 'coo' or 'chief operating' in title)

    @staticmethod
    def align_units_with_org_tree(db: Session, *, normalize_all: bool = False) -> dict:
        """
        Operations = everything under the COO on the organization tree. Everything else = Tech.

        A department's unit follows the people placed under it: if anyone under the COO is in it,
        it is Operations, otherwise (people elsewhere on the tree) it is Tech. A department nobody
        has been placed in yet keeps the unit it was given in Manage Departments, unless
        `normalize_all` (the one-time migration) which makes every such department Tech and
        removes the old "both" setting.

        The unit then flows down: directory people and tree people in a department take its unit.
        Returns counts of what changed. Does not commit.
        """
        from app.models.employee import Employee
        from app.models.employee_profile import EmployeeProfile

        people = db.query(Employee).filter(Employee.is_active.is_(True)).all()
        by_parent = {}
        for row in people:
            by_parent.setdefault(row.parent_id, []).append(row)

        under_coo = set()
        stack = [row for row in people if DepartmentService._is_coo(row)]
        while stack:
            row = stack.pop()
            if row.id in under_coo:
                continue
            under_coo.add(row.id)
            stack.extend(by_parent.get(row.id, []))

        def names_of(row):
            out = []
            for value in (row.department, row.team_name if getattr(row.level, 'value', row.level) == 'TEAM_LEAD' else None):
                text = (value or '').strip().lower()
                if text:
                    out.append(text)
            return out

        ops_names, tech_names = set(), set()
        for row in people:
            (ops_names if row.id in under_coo else tech_names).update(names_of(row))
        tech_names -= ops_names

        changed = {'departments': 0, 'tree_people': 0, 'directory_people': 0}
        unit_of = {}
        for dept in db.query(Department).all():
            key = (dept.department_name or '').strip().lower()
            if key in ops_names:
                want = 'operations'
            elif key in tech_names:
                want = 'tech'
            elif normalize_all or (dept.business_unit or '') not in DEPARTMENT_UNITS:
                want = 'tech'
            else:
                want = dept.business_unit
            if dept.business_unit != want:
                dept.business_unit = want
                changed['departments'] += 1
            unit_of[key] = want

        for row in people:
            unit = None
            for key in names_of(row):
                if key in unit_of and unit_of[key] in VALID_UNITS:
                    unit = unit_of[key]
                    break
            if unit is None:
                unit = 'operations' if row.id in under_coo else 'tech'
            if row.business_unit != unit:
                row.business_unit = unit
                changed['tree_people'] += 1

        for profile in db.query(EmployeeProfile).all():
            unit = unit_of.get((profile.department or '').strip().lower())
            if unit in VALID_UNITS and profile.business_unit != unit:
                profile.business_unit = unit
                changed['directory_people'] += 1

        db.flush()
        return changed

    @staticmethod
    def unit_of_department(db: Session, name: Optional[str]) -> Optional[str]:
        """The single unit (operations | tech) of a department, or None when it is shared / unknown."""
        text = (name or '').strip().lower()
        if not text:
            return None
        found = db.query(Department).filter(func.lower(Department.department_name) == text).first()
        return normalize_unit(found.business_unit) if found else None

    @staticmethod
    def _align_org_departments(db: Session, departments_by_key: dict) -> None:
        """Give organization-tree people the department of their team or manager when it is blank."""
        from app.models.employee import Employee

        rows = db.query(Employee).filter(Employee.is_active.is_(True)).all()
        by_id = {row.id: row for row in rows}
        order = ('CEO', 'EXECUTIVE', 'MANAGER', 'TEAM_LEAD', 'MEMBER')

        def level_of(row) -> str:
            value = row.level.value if hasattr(row.level, 'value') else str(row.level or '')
            return value

        def canonical(name: Optional[str]) -> Optional[str]:
            text = (name or '').strip()
            if not text:
                return None
            found = departments_by_key.get(text.lower())
            return found.department_name if found else text

        for level in order:
            for row in rows:
                if level_of(row) != level:
                    continue
                current = canonical(row.department)
                if current:
                    row.department = current
                    continue
                if level == 'TEAM_LEAD':
                    team_department = canonical(row.team_name)
                    if team_department:
                        row.department = team_department
                        continue
                parent = by_id.get(row.parent_id)
                inherited = canonical(parent.department) if parent else None
                if inherited:
                    row.department = inherited
