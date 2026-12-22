import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.user import User
from app.models.team import Team
from app.services.team_service import TeamService
from app.core.rbac import require_super_admin
from pydantic import BaseModel
from typing import Optional, List

logger = logging.getLogger(__name__)


router = APIRouter(prefix='/teams', tags=['Team Management'])


# ===== PYDANTIC MODELS =====

class TeamCreateRequest(BaseModel):
    team_name: str
    team_description: Optional[str] = None
    team_lead_id: Optional[str] = None  # optional: the organization tree can supply the lead
    department: str


class TeamUpdateRequest(BaseModel):
    team_name: str
    team_description: Optional[str] = None
    team_lead_id: Optional[str] = None
    department: str


class TeamMemberAddRequest(BaseModel):
    user_id: str
    role_in_team: Optional[str] = 'Member'


class TeamMemberUpdateRequest(BaseModel):
    role_in_team: str


# ===== TEAM ENDPOINTS =====

@router.post(
    '',
    response_model=dict,
    summary='Create a new team'
)
def create_team(
    request: TeamCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Create a new team. Admin only."""
    try:
        result = TeamService.create_team(
            db,
            team_name=request.team_name,
            team_description=request.team_description,
            team_lead_id=request.team_lead_id,
            department=request.department
        )
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Failed to create team')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.get(
    '',
    response_model=List[dict],
    summary='Get all teams'
)
def get_teams(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Get all active teams. Admin only."""
    try:
        teams = TeamService.get_all_teams(db, include_inactive=False)
        return teams
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.get(
    '/search',
    response_model=List[dict],
    summary='Search teams'
)
def search_teams(
    query: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Search teams by name."""
    try:
        teams = TeamService.search_teams(db, query)
        return teams
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.get(
    '/{team_id}',
    response_model=dict,
    summary='Get team details'
)
def get_team(
    team_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Get team details with members."""
    try:
        result = TeamService.get_team_by_id(db, team_id)
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.get('error')
            )
        
        return result.get('team')
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.put(
    '/{team_id}',
    response_model=dict,
    summary='Update team'
)
def update_team(
    team_id: str,
    request: TeamUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Update team details."""
    try:
        result = TeamService.update_team(
            db,
            team_id=team_id,
            team_name=request.team_name,
            team_description=request.team_description,
            team_lead_id=request.team_lead_id,
            department=request.department
        )
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.post(
    '/{team_id}/deactivate',
    response_model=dict,
    summary='Deactivate team'
)
def deactivate_team(
    team_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Soft deactivate a team."""
    try:
        result = TeamService.deactivate_team(db, team_id)
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.delete(
    '/{team_id}',
    response_model=dict,
    summary='Permanently delete team'
)
def delete_team(
    team_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Permanently delete a team. This will also delete all team members."""
    try:
        result = TeamService.delete_team(db, team_id)
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


# ===== TEAM MEMBER ENDPOINTS =====

@router.post(
    '/{team_id}/members',
    response_model=dict,
    summary='Add member to team'
)
def add_team_member(
    team_id: str,
    request: TeamMemberAddRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Add a member to a team."""
    try:
        result = TeamService.add_member_to_team(
            db,
            team_id=team_id,
            user_id=request.user_id,
            role_in_team=request.role_in_team
        )
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.get(
    '/{team_id}/members',
    response_model=dict,
    summary='Get team members'
)
def get_team_members(
    team_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Get all members of a team."""
    try:
        result = TeamService.get_team_members(db, team_id)
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.get('error')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.put(
    '/{team_id}/members/{user_id}',
    response_model=dict,
    summary='Update member role'
)
def update_member_role(
    team_id: str,
    user_id: str,
    request: TeamMemberUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Update a member's role in the team."""
    try:
        result = TeamService.update_member_role(
            db,
            team_id=team_id,
            user_id=user_id,
            role_in_team=request.role_in_team
        )
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )


@router.delete(
    '/{team_id}/members/{user_id}',
    response_model=dict,
    summary='Remove member from team'
)
def remove_team_member(
    team_id: str,
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Remove a member from a team."""
    try:
        result = TeamService.remove_member_from_team(db, team_id, user_id)
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error')
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Team route error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Team operation failed"
        )
