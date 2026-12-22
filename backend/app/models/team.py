from sqlalchemy import Column, String, Text, DateTime, Boolean, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base
import uuid


class Team(Base):
    """Team model - for grouping employees into teams"""
    
    __tablename__ = 'teams'
    
    team_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    team_name = Column(String(100), nullable=False, unique=True, index=True)
    team_description = Column(Text, nullable=True)
    team_lead_id = Column(String(50), ForeignKey('users.user_id', ondelete='SET NULL'), nullable=True)
    department = Column(String(100), nullable=False, index=True)
    created_date = Column(DateTime, default=func.now(), nullable=False)
    updated_date = Column(DateTime, default=func.now(), onupdate=func.now(), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    
    # Relationships
    team_lead = relationship('User', foreign_keys=[team_lead_id], lazy='joined')
    team_members = relationship('TeamMember', back_populates='team', cascade='all, delete-orphan')
    
    __table_args__ = (
        Index('idx_department', 'department'),
        Index('idx_is_active', 'is_active'),
    )
    
    def to_dict(self, include_members=False):
        """Convert team to dictionary"""
        data = {
            'team_id': self.team_id,
            'team_name': self.team_name,
            'team_description': self.team_description,
            'team_lead': {
                'user_id': self.team_lead.user_id,
                'employee_id': self.team_lead.employee_id,
                'full_name': self.team_lead.full_name,
                'email': self.team_lead.email,
            } if self.team_lead else None,
            'department': self.department,
            'member_count': len([m for m in self.team_members if m.is_active]),
            'created_date': self.created_date.isoformat() if self.created_date else None,
            'updated_date': self.updated_date.isoformat() if self.updated_date else None,
            'is_active': self.is_active,
        }
        
        if include_members:
            data['members'] = [m.to_dict() for m in self.team_members if m.is_active]
        
        return data


class TeamMember(Base):
    """Team Member model - for tracking team membership"""
    
    __tablename__ = 'team_members'
    
    team_member_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    team_id = Column(String(36), ForeignKey('teams.team_id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = Column(String(50), ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False, index=True)
    role_in_team = Column(String(50), nullable=True, default='Member')  # Member, Senior, Lead
    join_date = Column(DateTime, default=func.now(), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    
    # Relationships
    team = relationship('Team', back_populates='team_members', lazy='joined')
    member = relationship('User', lazy='joined')
    
    __table_args__ = (
        UniqueConstraint('team_id', 'user_id', name='unique_team_member'),
        Index('idx_team_id', 'team_id'),
        Index('idx_user_id', 'user_id'),
    )
    
    def to_dict(self):
        """Convert team member to dictionary"""
        return {
            'team_member_id': self.team_member_id,
            'team_id': self.team_id,
            'user': {
                'user_id': self.member.user_id,
                'employee_id': self.member.employee_id,
                'full_name': self.member.full_name,
                'email': self.member.email,
                'username': self.member.username,
            } if self.member else None,
            'role_in_team': self.role_in_team,
            'join_date': self.join_date.isoformat() if self.join_date else None,
            'is_active': self.is_active,
        }
