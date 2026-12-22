"""
RBAC Middleware and Dependency Injection
Provides permission checking for FastAPI routes
"""

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, List, Tuple
import logging

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)


class RBACDependency:
    """RBAC dependency injection for FastAPI routes"""
    
    def __init__(
        self,
        required_permissions: Optional[List[Tuple[str, str]]] = None,
        require_super_admin: bool = False,
        any_of: Optional[List[Tuple[str, str]]] = None,
    ):
        """
        Initialize RBAC dependency
        
        Args:
            required_permissions: List of (module, action) tuples required
            require_super_admin: If True, only Super Admin can access
            any_of: List of (module, action) tuples; having ANY one of them is enough
        """
        self.required_permissions = required_permissions or []
        self.require_super_admin = require_super_admin
        self.any_of = any_of or []
    
    def __call__(
        self,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db)
    ) -> User:
        """
        Check if user has required permissions
        
        Returns:
            Current user if authorized
        
        Raises:
            HTTPException: If user lacks required permissions
        """
        # Super Admin bypass - check for "admin" in role name
        if self.require_super_admin:
            is_admin = "admin" in current_user.role.lower()
            if not is_admin:
                logger.warning(
                    f"Access denied: User {current_user.username} "
                    f"(role: {current_user.role}) attempted admin-only function"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Admin access required"
                )
            return current_user
        
        # Any one of several permissions is enough
        if self.any_of:
            allowed = any(
                PermissionService.check_permission(db, current_user.role, module, action)
                for module, action in self.any_of
            )
            if not allowed:
                logger.warning(
                    f"Access denied: User {current_user.username} "
                    f"(role: {current_user.role}) attempted "
                    f"unauthorized action"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions for this action"
                )

        # Check specific permissions
        if self.required_permissions:
            has_permission = PermissionService.check_multiple_permissions(
                db,
                current_user.role,
                self.required_permissions
            )
            
            if not has_permission:
                logger.warning(
                    f"Access denied: User {current_user.username} "
                    f"(role: {current_user.role}) attempted "
                    f"unauthorized action"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions for this action"
                )
        
        return current_user


def require_permission(
    module: str,
    action: str
):
    """
    Decorator to require specific permission on a route
    
    Args:
        module: Module name
        action: Action name
    
    Returns:
        RBAC dependency
    """
    return RBACDependency(required_permissions=[(module, action)])


def require_permissions(
    *permissions: Tuple[str, str]
):
    """
    Decorator to require multiple permissions on a route
    
    Args:
        permissions: Variable number of (module, action) tuples
    
    Returns:
        RBAC dependency
    """
    return RBACDependency(required_permissions=list(permissions))


def require_any_permission(
    *permissions: Tuple[str, str]
):
    """
    Decorator to require at least ONE of the given permissions on a route
    
    Args:
        permissions: Variable number of (module, action) tuples
    
    Returns:
        RBAC dependency
    """
    return RBACDependency(any_of=list(permissions))


def require_super_admin():
    """
    Decorator to require Super Admin role on a route
    
    Returns:
        RBAC dependency
    """
    return RBACDependency(require_super_admin=True)


async def check_permission_async(
    db: Session,
    role: str,
    module: str,
    action: str
) -> bool:
    """
    Async helper to check permission
    
    Args:
        db: Database session
        role: Role name
        module: Module name
        action: Action name
    
    Returns:
        True if permission granted
    """
    return PermissionService.check_permission(db, role, module, action)


class PermissionChecker:
    """Helper class for detailed permission checking"""
    
    def __init__(self, db: Session, user: User):
        """
        Initialize permission checker
        
        Args:
            db: Database session
            user: Current user
        """
        self.db = db
        self.user = user
        self.role = user.role
    
    def has(self, module: str, action: str) -> bool:
        """Check if user has permission"""
        return PermissionService.check_permission(
            self.db,
            self.role,
            module,
            action
        )
    
    def has_any(self, permissions: List[Tuple[str, str]]) -> bool:
        """Check if user has any of the permissions"""
        for module, action in permissions:
            if self.has(module, action):
                return True
        return False
    
    def has_all(self, permissions: List[Tuple[str, str]]) -> bool:
        """Check if user has all permissions"""
        return all(self.has(module, action) for module, action in permissions)
    
    def get_allowed_modules(self) -> List[str]:
        """Get modules user can view"""
        return PermissionService.get_allowed_modules(self.db, self.role)
    
    def get_allowed_actions(self, module: str) -> List[str]:
        """Get allowed actions for module"""
        return PermissionService.get_allowed_actions_for_module(
            self.db,
            self.role,
            module
        )
    
    def assert_permission(self, module: str, action: str) -> None:
        """
        Assert permission, raise HTTPException if denied
        
        Args:
            module: Module name
            action: Action name
        
        Raises:
            HTTPException: If permission denied
        """
        if not self.has(module, action):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {module}.{action}"
            )
    
    def assert_permissions(self, *permissions: Tuple[str, str]) -> None:
        """Assert all permissions"""
        for module, action in permissions:
            self.assert_permission(module, action)
