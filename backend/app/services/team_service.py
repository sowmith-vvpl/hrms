from sqlalchemy.orm import Session
from sqlalchemy import and_, func, or_
from app.models.team import Team, TeamMember
from app.models.user import User
from app.services.department_service import DepartmentService
import uuid
from datetime import datetime


class TeamService:
    """Service for team management operations"""
    
    # ===== LINK TO THE ORGANIZATION TREE =====
    # A team's lead and people are the ones placed under its team lead on the organization tree
    # (Employee.team_id == Team.team_id). Team Management creates the team; the tree fills it.

    @staticmethod
    def tree_rosters(db: Session, team_ids: list) -> dict:
        """{team_id: {lead, members, member_count}} for teams that have a team lead on the tree."""
        from app.models.employee import Employee, EmployeeLevel

        ids = [t for t in team_ids if t]
        if not ids:
            return {}
        leads = db.query(Employee).filter(
            Employee.team_id.in_(ids), Employee.level == EmployeeLevel.TEAM_LEAD, Employee.is_active.is_(True)
        ).all()
        members_by_lead = {}
        if leads:
            for m in db.query(Employee).filter(
                Employee.parent_id.in_([l.id for l in leads]), Employee.is_active.is_(True)
            ).order_by(Employee.name):
                members_by_lead.setdefault(m.parent_id, []).append(m)
        out = {}
        for lead in leads:
            members = members_by_lead.get(lead.id, [])
            out[lead.team_id] = {
                'lead': {'name': lead.name, 'title': lead.title, 'in_directory': lead.profile_id is not None},
                'members': [
                    {'name': m.name, 'title': m.title, 'department': m.department, 'in_directory': m.profile_id is not None}
                    for m in members
                ],
                'member_count': len(members),
            }
        return out

    @staticmethod
    def _with_tree(db: Session, teams: list) -> list:
        rosters = TeamService.tree_rosters(db, [t['team_id'] for t in teams])
        for t in teams:
            t['tree'] = rosters.get(t['team_id'])
        return teams

    @staticmethod
    def _tree_lead_blocking(db: Session, team_id: str):
        """The active tree team lead of this team, if any."""
        from app.models.employee import Employee, EmployeeLevel

        return db.query(Employee).filter(
            Employee.team_id == team_id, Employee.level == EmployeeLevel.TEAM_LEAD, Employee.is_active.is_(True)
        ).first()

    # ===== TEAM OPERATIONS =====
    
    @staticmethod
    def create_team(db: Session, team_name: str, team_description: str, team_lead_id: str = None, department: str = None) -> dict:
        """Create a new team"""
        try:
            # Validate team name is unique
            existing = db.query(Team).filter(Team.team_name == team_name).first()
            if existing:
                return {'success': False, 'error': f'Team "{team_name}" already exists'}
            
            # The lead is optional here: it can also come from the organization tree
            team_lead_id = team_lead_id or None
            if team_lead_id:
                team_lead = db.query(User).filter(User.user_id == team_lead_id).first()
                if not team_lead:
                    return {'success': False, 'error': 'Team lead not found'}

            try:
                department = DepartmentService.resolve_department_name(db, department)
            except ValueError as exc:
                return {'success': False, 'error': str(exc)}
            if not department:
                return {'success': False, 'error': 'Choose a department'}
            
            # Create team
            team = Team(
                team_id=str(uuid.uuid4()),
                team_name=team_name,
                team_description=team_description,
                team_lead_id=team_lead_id,
                department=department,
                is_active=True,
            )
            
            db.add(team)
            db.commit()
            db.refresh(team)
            
            return {
                'success': True,
                'message': f'Team "{team_name}" created successfully',
                'team': team.to_dict()
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_all_teams(db: Session, include_inactive=False) -> list:
        """Get all teams"""
        try:
            query = db.query(Team)
            
            if not include_inactive:
                query = query.filter(Team.is_active == True)
            
            teams = query.all()
            return TeamService._with_tree(db, [team.to_dict() for team in teams])
        except Exception as e:
            return []
    
    @staticmethod
    def get_team_by_id(db: Session, team_id: str) -> dict:
        """Get team by ID"""
        try:
            team = db.query(Team).filter(Team.team_id == team_id).first()
            if not team:
                return {'success': False, 'error': 'Team not found'}
            
            data = team.to_dict(include_members=True)
            data['tree'] = TeamService.tree_rosters(db, [team.team_id]).get(team.team_id)
            return {
                'success': True,
                'team': data
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def search_teams(db: Session, search_query: str) -> list:
        """Search teams by name"""
        try:
            teams = db.query(Team).filter(
                and_(
                    Team.is_active == True,
                    Team.team_name.ilike(f'%{search_query}%')
                )
            ).all()
            return TeamService._with_tree(db, [team.to_dict() for team in teams])
        except Exception as e:
            return []
    
    @staticmethod
    def update_team(db: Session, team_id: str, team_name: str, team_description: str, team_lead_id: str = None, department: str = None) -> dict:
        """Update team details"""
        try:
            team = db.query(Team).filter(Team.team_id == team_id).first()
            if not team:
                return {'success': False, 'error': 'Team not found'}
            
            # Check if new team name is unique (if changed)
            if team_name != team.team_name:
                existing = db.query(Team).filter(Team.team_name == team_name).first()
                if existing:
                    return {'success': False, 'error': f'Team name "{team_name}" already exists'}
            
            # Blank means "leave the lead as it is" (the organization tree may have set it)
            if not team_lead_id:
                team_lead_id = team.team_lead_id
            if team_lead_id and team_lead_id != team.team_lead_id:
                team_lead = db.query(User).filter(User.user_id == team_lead_id).first()
                if not team_lead:
                    return {'success': False, 'error': 'Team lead not found'}

            try:
                department = DepartmentService.resolve_department_name(
                    db, department, current=team.department
                )
            except ValueError as exc:
                return {'success': False, 'error': str(exc)}
            if not department:
                return {'success': False, 'error': 'Choose a department'}
            
            tree_lead = TeamService._tree_lead_blocking(db, team.team_id)
            if tree_lead is not None and (department or '').strip().lower() != (team.department or '').strip().lower():
                return {
                    'success': False,
                    'error': f'{tree_lead.name} leads this team on the organization tree, so its department follows '
                             f'them ({tree_lead.department or "none"}). Change their department in the Employee Directory instead.',
                }
            if tree_lead is not None and team_name != team.team_name:
                from app.models.employee import Employee
                db.query(Employee).filter(Employee.team_id == team.team_id).update(
                    {Employee.team_name: team_name}, synchronize_session=False
                )

            # Update fields
            team.team_name = team_name
            team.team_description = team_description
            team.team_lead_id = team_lead_id
            team.department = department
            
            db.commit()
            db.refresh(team)
            
            return {
                'success': True,
                'message': 'Team updated successfully',
                'team': team.to_dict()
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def deactivate_team(db: Session, team_id: str) -> dict:
        """Soft deactivate a team"""
        try:
            team = db.query(Team).filter(Team.team_id == team_id).first()
            if not team:
                return {'success': False, 'error': 'Team not found'}
            
            tree_lead = TeamService._tree_lead_blocking(db, team.team_id)
            if tree_lead is not None:
                return {
                    'success': False,
                    'error': f'{tree_lead.name} leads this team on the organization tree. '
                             'Remove the team from the tree first, then deactivate it.',
                }

            team.is_active = False
            db.commit()
            
            return {
                'success': True,
                'message': f'Team "{team.team_name}" has been deactivated'
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def delete_team(db: Session, team_id: str) -> dict:
        """Hard delete a team (cascade deletes team members)"""
        try:
            team = db.query(Team).filter(Team.team_id == team_id).first()
            if not team:
                return {'success': False, 'error': 'Team not found'}
            
            tree_lead = TeamService._tree_lead_blocking(db, team.team_id)
            if tree_lead is not None:
                return {
                    'success': False,
                    'error': f'{tree_lead.name} leads this team on the organization tree. '
                             'Remove the team from the tree first, then delete it.',
                }

            team_name = team.team_name
            db.delete(team)
            db.commit()
            
            return {
                'success': True,
                'message': f'Team "{team_name}" has been permanently deleted'
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
    
    # ===== TEAM MEMBER OPERATIONS =====
    
    @staticmethod
    def add_member_to_team(db: Session, team_id: str, user_id: str, role_in_team: str = 'Member') -> dict:
        """Add a member to a team"""
        try:
            # Validate team exists
            team = db.query(Team).filter(Team.team_id == team_id).first()
            if not team:
                return {'success': False, 'error': 'Team not found'}
            
            # Validate user exists
            user = db.query(User).filter(User.user_id == user_id).first()
            if not user:
                return {'success': False, 'error': 'User not found'}
            
            # Check if already a member
            existing = db.query(TeamMember).filter(
                and_(
                    TeamMember.team_id == team_id,
                    TeamMember.user_id == user_id
                )
            ).first()
            
            if existing:
                if existing.is_active:
                    return {'success': False, 'error': 'User is already a team member'}
                else:
                    # Reactivate if was inactive
                    existing.is_active = True
                    db.commit()
                    return {
                        'success': True,
                        'message': f'{user.full_name} has been added back to the team'
                    }
            
            # Create team member
            member = TeamMember(
                team_member_id=str(uuid.uuid4()),
                team_id=team_id,
                user_id=user_id,
                role_in_team=role_in_team,
                is_active=True,
            )
            
            db.add(member)
            db.commit()
            
            return {
                'success': True,
                'message': f'{user.full_name} has been added to the team',
                'member': member.to_dict()
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_team_members(db: Session, team_id: str) -> dict:
        """Get all members of a team"""
        try:
            team = db.query(Team).filter(Team.team_id == team_id).first()
            if not team:
                return {'success': False, 'error': 'Team not found'}
            
            members = db.query(TeamMember).filter(
                and_(
                    TeamMember.team_id == team_id,
                    TeamMember.is_active == True
                )
            ).all()
            
            return {
                'success': True,
                'team_id': team_id,
                'team_name': team.team_name,
                'members': [m.to_dict() for m in members],
                'tree': TeamService.tree_rosters(db, [team_id]).get(team_id),
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def update_member_role(db: Session, team_id: str, user_id: str, role_in_team: str) -> dict:
        """Update a member's role in team"""
        try:
            member = db.query(TeamMember).filter(
                and_(
                    TeamMember.team_id == team_id,
                    TeamMember.user_id == user_id
                )
            ).first()
            
            if not member:
                return {'success': False, 'error': 'Team member not found'}
            
            member.role_in_team = role_in_team
            db.commit()
            
            return {
                'success': True,
                'message': 'Member role updated successfully',
                'member': member.to_dict()
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def remove_member_from_team(db: Session, team_id: str, user_id: str) -> dict:
        """Remove a member from a team (soft delete)"""
        try:
            member = db.query(TeamMember).filter(
                and_(
                    TeamMember.team_id == team_id,
                    TeamMember.user_id == user_id
                )
            ).first()
            
            if not member:
                return {'success': False, 'error': 'Team member not found'}
            
            member.is_active = False
            db.commit()
            
            return {
                'success': True,
                'message': 'Member removed from team'
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_user_teams(db: Session, user_id: str) -> list:
        """Get all teams a user belongs to"""
        try:
            members = db.query(TeamMember).filter(
                and_(
                    TeamMember.user_id == user_id,
                    TeamMember.is_active == True
                )
            ).all()
            
            teams = []
            for member in members:
                team_data = member.team.to_dict()
                team_data['role_in_team'] = member.role_in_team
                teams.append(team_data)
            
            return teams
        except Exception as e:
            return []
