"""
Permission Service - RBAC permission checking and management
Handles all permission validation logic with caching
"""

from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from app.models.role_permission import RolePermission
from app.models.user import User
from app.services.cache_service import CacheService
import logging

logger = logging.getLogger(__name__)


class PermissionService:
    """Service for managing and checking permissions"""
    
    # Cache keys
    ROLE_PERMISSIONS_KEY = "role_permissions:{role}"
    ALLOWED_MODULES_KEY = "allowed_modules:{role}"
    ALL_ROLES_KEY = "all_roles"
    
    @staticmethod
    def get_role_permissions(db: Session, role: str, use_cache: bool = True) -> Optional[Dict[str, Any]]:
        """
        Get all permissions for a role (with caching)
        
        Args:
            db: Database session
            role: Role name
            use_cache: Whether to use cache (default: True)
        
        Returns:
            Dictionary with permissions or None if role not found
        """
        try:
            # Check cache first
            if use_cache:
                cache_key = PermissionService.ROLE_PERMISSIONS_KEY.format(role=role)
                cached = CacheService.get(cache_key)
                if cached is not None:
                    return cached
            
            # Query database
            role_perm = db.query(RolePermission).filter(
                RolePermission.role == role
            ).first()
            
            if not role_perm:
                logger.warning(f"Role not found: {role}")
                return None
            
            permissions = role_perm.permissions
            
            # Cache result
            if use_cache:
                cache_key = PermissionService.ROLE_PERMISSIONS_KEY.format(role=role)
                CacheService.set(cache_key, permissions, ttl_seconds=600)  # 10 min TTL
            
            return permissions
        except Exception as e:
            logger.error(f"Error fetching role permissions: {e}")
            return None
    
    @staticmethod
    def check_permission(
        db: Session,
        role: str,
        module: str,
        action: str
    ) -> bool:
        """
        Check if a role has permission (with single cache lookup)
        
        Args:
            db: Database session
            role: Role name
            module: Module name
            action: Action name
        
        Returns:
            True if permission granted, False otherwise
        """
        try:
            # Single cache lookup for all permissions
            permissions = PermissionService.get_role_permissions(db, role, use_cache=True)
            
            if not permissions:
                return False
            
            if module not in permissions:
                logger.debug(f"Module not found: {module}")
                return False
            
            is_allowed = permissions[module].get(action, False)
            
            if not is_allowed:
                logger.debug(f"Permission denied: {role} | {module}.{action}")
            
            return is_allowed
        except Exception as e:
            logger.error(f"Error checking permission: {e}")
            return False
    
    @staticmethod
    def check_multiple_permissions(
        db: Session,
        role: str,
        required_permissions: List[tuple]
    ) -> bool:
        """
        Check if role has all required permissions
        
        Args:
            db: Database session
            role: Role name
            required_permissions: List of (module, action) tuples
        
        Returns:
            True if all permissions are granted
        """
        for module, action in required_permissions:
            if not PermissionService.check_permission(db, role, module, action):
                return False
        
        return True
    
    @staticmethod
    def get_allowed_modules(db: Session, role: str, use_cache: bool = True) -> List[str]:
        """
        Get list of modules user can view (with caching)
        Single database query instead of repeated queries
        
        Args:
            db: Database session
            role: Role name
            use_cache: Whether to use cache
        
        Returns:
            List of module names
        """
        try:
            # Check cache first
            if use_cache:
                cache_key = PermissionService.ALLOWED_MODULES_KEY.format(role=role)
                cached = CacheService.get(cache_key)
                if cached is not None:
                    return cached
            
            # Get permissions (will use cache if available)
            permissions = PermissionService.get_role_permissions(db, role, use_cache=True)
            if not permissions:
                return []
            
            # Filter modules where view is True
            allowed = [
                module for module, perms in permissions.items()
                if perms.get('view', False)
            ]
            
            # Cache result
            if use_cache:
                cache_key = PermissionService.ALLOWED_MODULES_KEY.format(role=role)
                CacheService.set(cache_key, allowed, ttl_seconds=600)
            
            return allowed
        except Exception as e:
            logger.error(f"Error getting allowed modules: {e}")
            return []
    
    @staticmethod
    def get_allowed_actions_for_module(
        db: Session,
        role: str,
        module: str
    ) -> List[str]:
        """
        Get all allowed actions for a module
        
        Args:
            db: Database session
            role: Role name
            module: Module name
        
        Returns:
            List of allowed action names
        """
        try:
            role_perm = db.query(RolePermission).filter(
                RolePermission.role == role
            ).first()
            
            if not role_perm or module not in role_perm.permissions:
                return []
            
            module_perms = role_perm.permissions[module]
            return [
                action for action, allowed in module_perms.items()
                if allowed
            ]
        except Exception as e:
            logger.error(f"Error getting allowed actions: {e}")
            return []
    
    @staticmethod
    def update_role_permissions(
        db: Session,
        role: str,
        permissions: Dict[str, Any],
        updated_by: str
    ) -> bool:
        """
        Update permissions for a role
        
        Args:
            db: Database session
            role: Role name
            permissions: New permissions dictionary
            updated_by: User who updated the permissions
        
        Returns:
            True if update successful
        """
        try:
            role_perm = db.query(RolePermission).filter(
                RolePermission.role == role
            ).first()
            
            if not role_perm:
                logger.warning(f"Role not found: {role}")
                return False
            
            role_perm.permissions = permissions
            role_perm.updated_by = updated_by
            
            # ✅ FIX: Flag the JSON column as modified so SQLAlchemy detects the change
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(role_perm, "permissions")
            
            db.commit()
            logger.info(f"Updated permissions for role: {role}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating role permissions: {e}")
            return False
    
    @staticmethod
    def toggle_permission(
        db: Session,
        role: str,
        module: str,
        action: str,
        updated_by: str
    ) -> bool:
        """
        Toggle (flip) a specific permission for a role
        
        Args:
            db: Database session
            role: Role name
            module: Module name
            action: Action name
            updated_by: User who toggled the permission
        
        Returns:
            True if toggle successful
        """
        try:
            role_perm = db.query(RolePermission).filter(
                RolePermission.role == role
            ).first()
            
            if not role_perm:
                logger.warning(f"Role not found: {role}")
                return False
            
            # Check if module and action exist
            if module not in role_perm.permissions:
                logger.warning(f"Module not found: {module}")
                return False
            
            if action not in role_perm.permissions[module]:
                logger.warning(f"Action not found: {action}")
                return False
            
            # Toggle the permission
            current_value = role_perm.permissions[module][action]
            role_perm.permissions[module][action] = not current_value
            role_perm.updated_by = updated_by
            
            # ✅ FIX: Flag the JSON column as modified so SQLAlchemy detects the change
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(role_perm, "permissions")
            
            db.commit()
            logger.info(
                f"Toggled {module}.{action} for {role}: {current_value} -> {not current_value}"
            )
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error toggling permission: {e}")
            return False
    
    @staticmethod
    def get_all_roles_with_permissions(db: Session) -> List[Dict[str, Any]]:
        """
        Get all roles with their permissions
        
        Args:
            db: Database session
        
        Returns:
            List of role dictionaries with permissions
        """
        try:
            roles = db.query(RolePermission).all()
            return [role.to_dict() for role in roles]
        except Exception as e:
            logger.error(f"Error fetching all roles: {e}")
            return []
    
    @staticmethod
    def create_role(
        db: Session,
        role: str,
        permissions: Dict[str, Any],
        description: str = "",
        created_by: str = "admin"
    ) -> bool:
        """
        Create a new role
        
        Args:
            db: Database session
            role: Role name
            permissions: Permissions dictionary
            description: Role description
            created_by: User creating the role
        
        Returns:
            True if creation successful
        """
        try:
            # Check if role already exists
            existing = db.query(RolePermission).filter(
                RolePermission.role == role
            ).first()
            
            if existing:
                logger.warning(f"Role already exists: {role}")
                return False
            
            new_role = RolePermission(
                role=role,
                permissions=permissions,
                description=description,
                created_by=created_by
            )
            
            db.add(new_role)
            db.commit()
            logger.info(f"Created new role: {role}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating role: {e}")
            return False
    
    @staticmethod
    def delete_role(db: Session, role: str) -> bool:
        """
        Delete a role (use with caution)
        
        Args:
            db: Database session
            role: Role name
        
        Returns:
            True if deletion successful
        """
        try:
            role_perm = db.query(RolePermission).filter(
                RolePermission.role == role
            ).first()
            
            if not role_perm:
                logger.warning(f"Role not found: {role}")
                return False
            
            db.delete(role_perm)
            db.commit()
            logger.info(f"Deleted role: {role}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting role: {e}")
            return False
