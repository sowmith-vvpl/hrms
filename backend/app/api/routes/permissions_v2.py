"""
Permission API Routes V2 - Optimized with caching and batch operations
Single comprehensive endpoints instead of multiple single-operation endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session
from typing import Optional, Dict, Any, List
from pydantic import BaseModel
import logging

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.rbac import require_super_admin
from app.core.special_permissions import SPECIAL_PERMISSION_GROUPS, special_permissions
from app.models.user import User
from app.models.role_permission import RolePermission
from app.services.permission_service import PermissionService
from app.services.cache_service import CacheService
from app.services.async_task_service import AsyncTaskService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v2/permissions", tags=["permissions-v2"])


# ==================== Pydantic Models ====================

class BulkPermissionToggleRequest(BaseModel):
    """Request to toggle multiple permissions at once"""
    role: str
    updates: List[Dict[str, Any]]  # [{module, action, value}, ...]


class PermissionUpdateBatch(BaseModel):
    """Batch permission update"""
    role: str
    permissions: Dict[str, Dict[str, bool]]


# ==================== Optimized Endpoints ====================

@router.get(
    "/my-permissions",
    response_model=Dict[str, Any],
    summary="Get current user's permissions (cached)"
)
def get_my_permissions_optimized(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get all permissions for current user with caching
    Single efficient query with cache layer
    
    Returns:
        Dictionary with permissions (uses cache on subsequent calls)
    """
    try:
        # Fetch permissions (uses cache automatically)
        permissions = PermissionService.get_role_permissions(
            db,
            current_user.role,
            use_cache=True
        )
        
        if not permissions:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{current_user.role}' not found"
            )
        
        # Fetch allowed modules (also cached)
        allowed_modules = PermissionService.get_allowed_modules(
            db,
            current_user.role,
            use_cache=True
        )
        
        return {
            "user_id": current_user.user_id,
            "username": current_user.username,
            "email": current_user.email,
            "role": current_user.role,
            "permissions": permissions,
            "allowed_modules": allowed_modules,
            "cached": True  # Indicate if from cache
        }
    except Exception as e:
        logger.error(f"Error fetching user permissions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching permissions"
        )


@router.get(
    "/all-roles",
    response_model=Dict[str, Any],
    summary="Get all roles with permissions (single query)"
)
def get_all_roles_optimized(
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Get all roles with permissions in a single database query
    
    **Requires:** Admin role
    """
    try:
        # Check cache
        cache_key = "all_roles_with_permissions"
        cached = CacheService.get(cache_key)
        if cached is not None:
            return {"roles": cached, "from_cache": True}
        
        # Single query to get all roles
        all_roles = db.query(RolePermission).all()
        
        roles_data = [
            {
                "id": role.id,
                "role": role.role,
                "permissions": role.permissions,
                "description": role.description
            }
            for role in all_roles
        ]
        
        # Cache result
        CacheService.set(cache_key, roles_data, ttl_seconds=600)
        
        return {
            "total": len(roles_data),
            "roles": roles_data,
            "from_cache": False
        }
    except Exception as e:
        logger.error(f"Error fetching all roles: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching roles"
        )


@router.post(
    "/roles/{role}/bulk-toggle",
    response_model=Dict[str, Any],
    summary="Toggle multiple permissions at once"
)
def bulk_toggle_permissions(
    role: str,
    request: BulkPermissionToggleRequest,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Toggle multiple permissions in a single request
    Much faster than individual toggle endpoints
    
    **Requires:** Admin role
    
    Args:
        role: Target role
        request: List of {module, action, value} to update
    
    Returns:
        Updated permissions
    """
    try:
        if not request.updates:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No updates provided"
            )
        
        # Get role
        role_perm = db.query(RolePermission).filter_by(role=role).first()
        if not role_perm:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{role}' not found"
            )
        
        # Update all permissions at once
        changes = {}
        for update in request.updates:
            module = update.get("module")
            action = update.get("action")
            value = update.get("value", False)
            
            if not module or not action:
                continue
            
            if module in SPECIAL_PERMISSION_GROUPS and action not in SPECIAL_PERMISSION_GROUPS[module]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unknown permission '{action}' for {module}"
                )

            if module not in role_perm.permissions:
                role_perm.permissions[module] = (
                    special_permissions(module, False)
                    if module in SPECIAL_PERMISSION_GROUPS
                    else {"view": False, "create": False, "edit": False, "delete": False}
                )

            old_value = role_perm.permissions[module].get(action)
            role_perm.permissions[module][action] = value
            
            changes[f"{module}.{action}"] = {
                "old": old_value,
                "new": value
            }
        
        # ✅ FIX: Flag the JSON column as modified so SQLAlchemy detects the change
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(role_perm, "permissions")
        
        # Save all changes at once
        db.commit()
        
        # Clear cache for this role
        CacheService.delete(f"role_permissions:{role}")
        CacheService.delete(f"allowed_modules:{role}")
        CacheService.delete("all_roles_with_permissions")
        
        logger.info(f"Bulk permission update for {role}: {len(changes)} changes")
        
        return {
            "success": True,
            "role": role,
            "changes_count": len(changes),
            "changes": changes,
            "permissions": role_perm.permissions
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error bulk toggling permissions: {e}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error updating permissions"
        )


@router.post(
    "/roles/{role}/batch-update",
    response_model=Dict[str, Any],
    summary="Batch update all permissions for a role"
)
def batch_update_permissions(
    role: str,
    request: PermissionUpdateBatch,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Batch update all permissions for a role with background processing
    For large permission updates (100+ changes)
    
    **Requires:** Admin role
    """
    try:
        # Validate
        if not request.permissions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No permissions provided"
            )
        
        # Get role
        role_perm = db.query(RolePermission).filter_by(role=role).first()
        if not role_perm:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{role}' not found"
            )
        
        # Count changes
        total_changes = sum(len(ops) for ops in request.permissions.values())
        
        # For small updates, do synchronously
        if total_changes <= 20:
            role_perm.permissions = request.permissions
            
            # ✅ FIX: Flag the JSON column as modified so SQLAlchemy detects the change
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(role_perm, "permissions")
            
            db.commit()
            
            # Clear cache
            CacheService.delete(f"role_permissions:{role}")
            CacheService.delete(f"allowed_modules:{role}")
            CacheService.delete("all_roles_with_permissions")
            
            return {
                "success": True,
                "role": role,
                "changes": total_changes,
                "processed_at": "synchronous"
            }
        
        # For large updates, process in background
        def background_update():
            role_obj = db.query(RolePermission).filter_by(role=role).first()
            if role_obj:
                role_obj.permissions = request.permissions
                
                # ✅ FIX: Flag the JSON column as modified so SQLAlchemy detects the change
                from sqlalchemy.orm.attributes import flag_modified
                flag_modified(role_obj, "permissions")
                
                db.commit()
                
                # Clear cache
                CacheService.delete(f"role_permissions:{role}")
                CacheService.delete(f"allowed_modules:{role}")
                CacheService.delete("all_roles_with_permissions")
                
                logger.info(f"Background batch update completed: {role}")
        
        # Submit background task
        task_id = AsyncTaskService.submit(background_update)
        
        return {
            "success": True,
            "role": role,
            "changes": total_changes,
            "task_id": task_id,
            "processed_at": "background"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error batch updating permissions: {e}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error updating permissions"
        )


@router.get(
    "/cache/stats",
    response_model=Dict[str, Any],
    summary="Get cache statistics"
)
def get_cache_stats(
    current_user: User = Depends(require_super_admin()),
):
    """
    Get cache service statistics
    Useful for monitoring performance
    
    **Requires:** Admin role
    """
    return {
        "cache_stats": CacheService.get_stats(),
        "task_queue_stats": AsyncTaskService.get_queue_stats()
    }


@router.post(
    "/cache/clear",
    response_model=Dict[str, Any],
    summary="Clear permission caches"
)
def clear_caches(
    pattern: Optional[str] = None,
    current_user: User = Depends(require_super_admin()),
):
    """
    Clear permission caches to force refresh
    Use when permissions are updated externally
    
    **Requires:** Admin role
    
    Args:
        pattern: Optional pattern to clear (e.g., "role_permissions:*")
    """
    if pattern:
        CacheService.clear_pattern(pattern)
        return {"cleared": pattern}
    
    # Clear all permission-related caches
    CacheService.clear_pattern("role_permissions:*")
    CacheService.clear_pattern("allowed_modules:*")
    CacheService.delete("all_roles_with_permissions")
    
    return {
        "cleared": "all_permission_caches",
        "cache_stats": CacheService.get_stats()
    }
