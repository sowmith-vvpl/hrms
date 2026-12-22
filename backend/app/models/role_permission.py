"""
RolePermission Model - RBAC role and permissions management
Stores role definitions with JSON-based permission structure
"""

from sqlalchemy import Column, String, DateTime, Integer, Text, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from app.core.database import Base


class RolePermission(Base):
    """
    Role and Permissions model
    Stores RBAC configuration with JSON permissions
    
    Permissions structure:
    {
        "dashboard": {"view": true, "create": true, "edit": false, "delete": false},
        "organizationTree": {"view": true, "create": true, "edit": true, "delete": false},
        ...
    }
    """
    
    __tablename__ = "role_permissions"
    
    # Primary Key
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # Role Information
    role = Column(String(100), unique=True, nullable=False, index=True)
    
    # Permissions (JSON format)
    # Flexible structure allowing for different permission schemas per role
    permissions = Column(JSON, nullable=False, default={})
    
    # Metadata
    description = Column(Text, nullable=True)
    created_by = Column(String(100), nullable=True)
    updated_by = Column(String(100), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return f"<RolePermission {self.role}>"
    
    def to_dict(self):
        """Convert role permission to dictionary"""
        return {
            "id": self.id,
            "role": self.role,
            "permissions": self.permissions,
            "description": self.description,
            "created_by": self.created_by,
            "updated_by": self.updated_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
    
    def has_permission(self, module: str, action: str) -> bool:
        """
        Check if role has specific permission
        
        Args:
            module: Module name (e.g., 'employees', 'payroll')
            action: Action name (e.g., 'view', 'create', 'edit', 'delete')
        
        Returns:
            bool: True if role has permission, False otherwise
        """
        if not self.permissions or module not in self.permissions:
            return False
        
        module_perms = self.permissions[module]
        return module_perms.get(action, False)
    
    def get_allowed_actions(self, module: str):
        """
        Get all allowed actions for a module
        
        Args:
            module: Module name
        
        Returns:
            list: List of allowed actions
        """
        if not self.permissions or module not in self.permissions:
            return []
        
        module_perms = self.permissions[module]
        return [action for action, allowed in module_perms.items() if allowed]
    
    def get_all_permissions(self):
        """Get all permissions formatted for frontend"""
        return {
            "role": self.role,
            "permissions": self.permissions,
            "description": self.description
        }
