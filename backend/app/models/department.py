"""
Department Model - Represents organizational departments
"""

from sqlalchemy import Column, String, Text, DateTime, Boolean, Index, Integer
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
import uuid

from app.core.database import Base


class Department(Base):
    """
    Department model for organizational structure
    Stores department information used by Teams, Employees, etc.
    """
    
    __tablename__ = "departments"
    
    # Primary Key
    department_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Department Information
    department_name = Column(String(100), nullable=False, unique=True, index=True)
    department_code = Column(String(50), nullable=True, unique=True)  # e.g., "HR", "FIN"
    description = Column(Text, nullable=True)
    # operations | tech | both — pickers show unit-specific depts plus shared (both)
    business_unit = Column(String(20), nullable=False, default="operations", index=True)
    
    # Who leads this department's team (Employee Directory person) and which CEO / executive
    # on the organization tree they report to. The tree is built from these.
    lead_profile_id = Column(Integer, nullable=True, index=True)
    reports_to_id = Column(String(36), nullable=True)

    # Status
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    
    # Timestamps
    created_date = Column(DateTime, default=func.now(), nullable=False)
    updated_date = Column(DateTime, default=func.now(), onupdate=func.now(), nullable=False)
    
    # Indexes for common queries
    __table_args__ = (
        Index('idx_department_active', 'is_active'),
        Index('idx_department_name', 'department_name'),
    )
    
    def to_dict(self):
        """Convert department to dictionary"""
        return {
            'department_id': self.department_id,
            'department_name': self.department_name,
            'department_code': self.department_code,
            'description': self.description,
            'business_unit': self.business_unit or 'operations',
            'is_active': self.is_active,
            'lead_profile_id': self.lead_profile_id,
            'reports_to_id': self.reports_to_id,
            'created_date': self.created_date.isoformat() if self.created_date else None,
            'updated_date': self.updated_date.isoformat() if self.updated_date else None,
        }
    
    def __repr__(self):
        return f"<Department {self.department_name}>"
