"""
Permission API Routes - RBAC management endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, Dict, Any, List
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.rbac import require_super_admin, PermissionChecker
from app.core.special_permissions import SPECIAL_PERMISSION_GROUPS, special_permissions
from app.models.user import User
from app.models.role_permission import RolePermission
from app.services.permission_service import PermissionService
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/permissions", tags=["permissions"])


# ==================== Pydantic Models ====================

class PermissionToggleRequest(BaseModel):
    """Request to toggle a permission"""
    module: str
    action: str


class CreateRoleRequest(BaseModel):
    """Request to create a new role"""
    role: str
    description: Optional[str] = None
    permissions: Optional[Dict[str, Any]] = None


class DeleteRoleRequest(BaseModel):
    """Request to delete a role"""
    reason: Optional[str] = None


class RolePermissionsResponse(BaseModel):
    """Response with role permissions"""
    id: int
    role: str
    permissions: Dict[str, Any]
    description: Optional[str] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    
    class Config:
        from_attributes = True


# ==================== Endpoints ====================

@router.get(
    "/my-permissions",
    response_model=Dict[str, Any],
    summary="Get current user's permissions"
)
def get_my_permissions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get all permissions for the current user
    
    Returns:
        Dictionary with user role and all allowed permissions
    """
    try:
        permissions = PermissionService.get_role_permissions(
            db,
            current_user.role
        )
        
        if not permissions:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{current_user.role}' not found"
            )
        
        allowed_modules = PermissionService.get_allowed_modules(
            db,
            current_user.role
        )
        
        return {
            "user_id": current_user.user_id,
            "username": current_user.username,
            "role": current_user.role,
            "permissions": permissions,
            "allowed_modules": allowed_modules,
            "is_super_admin": current_user.role == "Super Admin"
        }
    except Exception as e:
        logger.error(f"Error fetching user permissions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching permissions"
        )


@router.get(
    "/roles/{role}/permissions",
    response_model=RolePermissionsResponse,
    summary="Get permissions for a specific role"
)
def get_role_permissions(
    role: str,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Get all permissions for a specific role
    
    **Requires:** Super Admin role
    
    Args:
        role: Role name
    
    Returns:
        Role with all permissions
    """
    try:
        role_perm = db.query(RolePermission).filter_by(role=role).first()
        
        if not role_perm:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{role}' not found"
            )
        
        return role_perm
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching role permissions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching role permissions"
        )


@router.get(
    "/roles",
    response_model=List[RolePermissionsResponse],
    summary="Get all roles with permissions"
)
def get_all_roles(
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Get all roles with their permissions
    
    **Requires:** Super Admin role
    
    Returns:
        List of all roles with permissions
    """
    try:
        roles = PermissionService.get_all_roles_with_permissions(db)
        return roles
    except Exception as e:
        logger.error(f"Error fetching all roles: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching roles"
        )


@router.post(
    "/roles/{role}/toggle",
    response_model=Dict[str, Any],
    summary="Toggle a permission for a role"
)
def toggle_permission(
    role: str,
    request: PermissionToggleRequest,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Toggle a specific permission on/off for a role
    
    **Requires:** Super Admin role
    
    Args:
        role: Role name
        request: Contains module and action to toggle
    
    Returns:
        Updated permissions with new state
    """
    try:
        # Validate inputs
        if not role or not request.module or not request.action:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="role, module, and action are required"
            )
        
        # Toggle the permission
        success = PermissionService.toggle_permission(
            db,
            role,
            request.module,
            request.action,
            updated_by=current_user.username
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Cannot toggle permission for role '{role}', module '{request.module}', action '{request.action}'"
            )
        
        # Fetch updated permissions
        role_perm = db.query(RolePermission).filter_by(role=role).first()
        
        new_state = role_perm.permissions[request.module][request.action]
        
        return {
            "role": role,
            "module": request.module,
            "action": request.action,
            "new_state": new_state,
            "message": f"Permission {request.module}.{request.action} set to {new_state}",
            "permissions": role_perm.permissions
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error toggling permission: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error toggling permission"
        )


@router.post(
    "/roles/{role}/permissions",
    response_model=Dict[str, Any],
    summary="Update all permissions for a role"
)
def update_role_permissions(
    role: str,
    permissions: Dict[str, Any],
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Update all permissions for a role (bulk update)
    
    **Requires:** Super Admin role
    
    Args:
        role: Role name
        permissions: New permissions dictionary
    
    Returns:
        Updated role permissions
    """
    try:
        if not permissions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="permissions object is required"
            )
        
        success = PermissionService.update_role_permissions(
            db,
            role,
            permissions,
            updated_by=current_user.username
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{role}' not found"
            )
        
        # Fetch updated role
        role_perm = db.query(RolePermission).filter_by(role=role).first()
        
        return {
            "role": role,
            "message": "Permissions updated successfully",
            "permissions": role_perm.permissions,
            "updated_by": current_user.username
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating role permissions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error updating permissions"
        )


@router.get(
    "/check",
    response_model=Dict[str, bool],
    summary="Check specific permission"
)
def check_permission(
    module: str,
    action: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Check if current user has specific permission
    
    Args:
        module: Module name
        action: Action name
    
    Returns:
        Dictionary with permission status
    """
    try:
        has_permission = PermissionService.check_permission(
            db,
            current_user.role,
            module,
            action
        )
        
        return {
            "module": module,
            "action": action,
            "has_permission": has_permission
        }
    except Exception as e:
        logger.error(f"Error checking permission: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error checking permission"
        )


@router.get(
    "/modules",
    response_model=Dict[str, Any],
    summary="Get user's accessible modules"
)
def get_accessible_modules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get list of modules current user can access
    
    Returns:
        Dictionary with accessible modules and their allowed actions
    """
    try:
        allowed_modules = PermissionService.get_allowed_modules(
            db,
            current_user.role
        )
        
        # Get allowed actions for each module
        module_actions = {}
        for module in allowed_modules:
            actions = PermissionService.get_allowed_actions_for_module(
                db,
                current_user.role,
                module
            )
            module_actions[module] = actions
        
        return {
            "role": current_user.role,
            "allowed_modules": allowed_modules,
            "module_actions": module_actions
        }
    except Exception as e:
        logger.error(f"Error fetching accessible modules: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching modules"
        )


# ==================== Role Creation & Deletion ====================

@router.post(
    "/roles/create",
    response_model=Dict[str, Any],
    summary="Create a new role"
)
def create_new_role(
    request: CreateRoleRequest,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Create a new role with default permissions
    
    **Requires:** Super Admin role
    
    Args:
        request: Contains role name, description, and optional permissions
    
    Returns:
        Created role with auto-initialized permissions
    """
    try:
        # Validate role name
        if not request.role or not request.role.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Role name is required"
            )
        
        role_name = request.role.strip()
        
        # Check if role already exists
        existing = db.query(RolePermission).filter(
            RolePermission.role == role_name
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Role '{role_name}' already exists"
            )
        
        # Initialize permissions with default structure (all false)
        # This matches the modules defined in the system
        default_permissions = {
            "dashboard": {"view": False, "create": False, "edit": False, "delete": False},
            "recruitment": {"view": False, "create": False, "edit": False, "delete": False},
            "evaluation": {"view": False, "create": False, "edit": False, "delete": False},
            "reports": {"view": False, "create": False, "edit": False, "delete": False},
            "employees": {"view": False, "create": False, "edit": False, "delete": False},
            "attendance": {"view": False, "create": False, "edit": False, "delete": False},
            "assets": {"view": False, "create": False, "edit": False, "delete": False},
            "communication": {"view": False, "create": False, "edit": False, "delete": False},
            "administration": {"view": False, "create": False, "edit": False, "delete": False},
            "organizationTree": {"view": False, "create": False, "edit": False, "delete": False},
            "auditLogs": {"view": False, "create": False, "edit": False, "delete": False},
            **{module: special_permissions(module, False) for module in SPECIAL_PERMISSION_GROUPS},
        }
        
        # Check if role name indicates admin access (contains "admin")
        role_name_lower = role_name.lower()
        is_admin_role = "admin" in role_name_lower
        
        # If admin role, grant all permissions automatically
        if is_admin_role:
            final_permissions = {
                module: {
                    action: True for action in actions
                }
                for module, actions in default_permissions.items()
            }
            logger.info(f"Admin role detected: '{role_name}' - Granting all permissions automatically")
        else:
            # Use provided permissions if supplied, otherwise use defaults
            final_permissions = request.permissions or default_permissions
        
        # Create the new role
        new_role = RolePermission(
            role=role_name,
            permissions=final_permissions,
            description=request.description or f"Role: {role_name}",
            created_by=current_user.username
        )
        
        db.add(new_role)
        db.commit()
        
        logger.info(f"New role created: {role_name} by {current_user.username}")
        
        return {
            "success": True,
            "message": f"Role '{role_name}' created successfully",
            "role": {
                "id": new_role.id,
                "role": new_role.role,
                "description": new_role.description,
                "permissions": new_role.permissions,
                "created_by": new_role.created_by,
                "created_at": new_role.created_at.isoformat() if new_role.created_at else None
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating role: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error creating role"
        )


@router.delete(
    "/roles/{role}",
    response_model=Dict[str, Any],
    summary="Delete a role"
)
def delete_role(
    role: str,
    request: Optional[DeleteRoleRequest] = None,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Delete a role from the system
    
    **Requires:** Super Admin role
    
    Args:
        role: Role name to delete
        request: Contains optional deletion reason for audit logging
    
    Returns:
        Confirmation of deletion
    """
    try:
        # Validate role name
        if not role or not role.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Role name is required"
            )
        
        role_name = role.strip()
        
        # Find the role
        role_perm = db.query(RolePermission).filter(
            RolePermission.role == role_name
        ).first()
        
        if not role_perm:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{role_name}' not found"
            )
        
        # Prevent deletion of system roles
        system_roles = ["Admin", "User"]
        if role_name in system_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Cannot delete system role '{role_name}'. System roles are protected."
            )
        
        # Store role info before deletion for audit logging
        deleted_role_info = {
            "id": role_perm.id,
            "role": role_perm.role,
            "description": role_perm.description,
            "permissions": role_perm.permissions
        }
        
        # Delete the role
        db.delete(role_perm)
        db.commit()
        
        deletion_reason = request.reason if request else None
        logger.info(
            f"Role deleted: {role_name} by {current_user.username}. "
            f"Reason: {deletion_reason or 'No reason provided'}"
        )
        
        return {
            "success": True,
            "message": f"Role '{role_name}' deleted successfully",
            "deleted_role": deleted_role_info,
            "deleted_by": current_user.username,
            "deletion_reason": deletion_reason
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting role: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error deleting role"
        )
