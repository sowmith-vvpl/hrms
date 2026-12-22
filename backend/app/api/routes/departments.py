"""
Department API Routes - Endpoints for department management
"""

import logging
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.business_unit import BUSINESS_UNIT_HEADER, DEFAULT_UNIT, get_active_business_unit
from app.core.database import get_db
from app.core.rbac import require_super_admin
from app.core.security import get_current_user
from app.models.user import User
from app.services.department_service import DepartmentService

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/departments', tags=['Department Management'])


class DepartmentCreateRequest(BaseModel):
    department_name: str
    department_code: Optional[str] = None
    description: Optional[str] = None
    business_unit: Literal["operations", "tech", "both"] = Field(default=DEFAULT_UNIT)  # ignored: follows who it reports to
    lead_profile_id: int = Field(..., description="Employee Directory person who leads this department's team")
    reports_to_id: str = Field(..., description="Organization tree CEO / executive the team lead reports to")


class DepartmentUpdateRequest(BaseModel):
    lead_profile_id: Optional[int] = None
    reports_to_id: Optional[str] = None
    department_name: Optional[str] = None
    department_code: Optional[str] = None
    description: Optional[str] = None
    business_unit: Optional[Literal["operations", "tech", "both"]] = None


@router.get('/org-options', response_model=dict, summary='Who can lead a department, and who they can report to')
def get_org_options(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin()),
):
    from app.services.employee_service import EmployeeService
    return EmployeeService.org_choices(db)


@router.get(
    '',
    response_model=List[dict],
    summary='Get departments for the active business unit'
)
def get_departments(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """List departments in the caller's active Ops/Tech universe."""
    try:
        unit = get_active_business_unit(db, current_user, x_business_unit)
        return DepartmentService.get_all_departments(db, include_inactive, business_unit=unit)
    except Exception as e:
        logger.error(f"Error listing departments: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch departments"
        )


@router.get(
    '/{department_id}/people',
    response_model=dict,
    summary='Who works in this department: Employee Directory and organization tree'
)
def get_department_people(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Names are only included for the modules the caller may open (employees / organizationTree)."""
    from app.models.department import Department
    from app.services.permission_service import PermissionService

    dept = db.query(Department).filter(Department.department_id == department_id).first()
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Department not found')
    can_directory = PermissionService.check_permission(db, current_user.role, 'employees', 'view')
    can_tree = PermissionService.check_permission(db, current_user.role, 'organizationTree', 'view')
    if can_tree:
        from app.services.employee_service import EmployeeService
        EmployeeService.reconcile_leavers(db)
    data = DepartmentService.people_in_department(
        db, dept.department_name, with_directory=can_directory, with_tree=can_tree
    )
    data['department_name'] = dept.department_name
    data['allowed'] = {'directory': can_directory, 'tree': can_tree}
    return data


@router.get(
    '/search',
    response_model=List[dict],
    summary='Search departments'
)
def search_departments(
    query: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """Search departments by name or code within the active universe."""
    try:
        unit = get_active_business_unit(db, current_user, x_business_unit)
        return DepartmentService.search_departments(db, query, business_unit=unit)
    except Exception as e:
        logger.error(f"Error searching departments: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search departments"
        )


@router.get(
    '/{department_id}',
    response_model=dict,
    summary='Get department details'
)
def get_department(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get department details (authenticated users only)."""
    try:
        result = DepartmentService.get_department_by_id(db, department_id)

        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.get('error', 'Department not found')
            )

        return result.get('department')
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting department {department_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch department"
        )


@router.post(
    '',
    response_model=dict,
    summary='Create a new department'
)
def create_department(
    request: DepartmentCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin()),
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """Create a new department. Admin only. business_unit defaults to active universe."""
    try:
        unit = request.business_unit or get_active_business_unit(db, current_user, x_business_unit)
        result = DepartmentService.create_department(
            db,
            department_name=request.department_name,
            department_code=request.department_code,
            description=request.description,
            business_unit=unit,
            lead_profile_id=request.lead_profile_id,
            reports_to_id=request.reports_to_id,
        )

        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Failed to create department')
            )

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating department: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create department"
        )


@router.put(
    '/{department_id}',
    response_model=dict,
    summary='Update department'
)
def update_department(
    department_id: str,
    request: DepartmentUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Update department details. Admin only."""
    try:
        result = DepartmentService.update_department(
            db,
            department_id=department_id,
            department_name=request.department_name,
            department_code=request.department_code,
            description=request.description,
            business_unit=request.business_unit,
            lead_profile_id=request.lead_profile_id,
            reports_to_id=request.reports_to_id,
        )

        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Failed to update department')
            )

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating department {department_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update department"
        )


@router.post(
    '/{department_id}/deactivate',
    response_model=dict,
    summary='Deactivate department'
)
def deactivate_department(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Deactivate a department. Admin only."""
    try:
        result = DepartmentService.deactivate_department(db, department_id)

        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Failed to deactivate department')
            )

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deactivating department {department_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to deactivate department"
        )


@router.post(
    '/{department_id}/reactivate',
    response_model=dict,
    summary='Reactivate department'
)
def reactivate_department(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Reactivate a deactivated department. Admin only."""
    try:
        result = DepartmentService.reactivate_department(db, department_id)

        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Failed to reactivate department')
            )

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error reactivating department {department_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reactivate department"
        )


@router.delete(
    '/{department_id}',
    response_model=dict,
    summary='Delete department'
)
def delete_department(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin())
):
    """Permanently delete a department. Admin only."""
    try:
        result = DepartmentService.delete_department(db, department_id)

        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Failed to delete department')
            )

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting department {department_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete department"
        )
