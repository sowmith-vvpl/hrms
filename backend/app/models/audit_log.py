"""
AuditLog Model - Immutable trail of every login, logout and data change.
Rows are only ever inserted; there is no update or delete path in the API.
"""

from sqlalchemy import Column, String, DateTime, Integer, BigInteger, Boolean, JSON, Index
from datetime import datetime

from app.core.database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Who
    user_id = Column(String(50), nullable=True, index=True)
    username = Column(String(100), nullable=True, index=True)
    full_name = Column(String(255), nullable=True)
    role = Column(String(100), nullable=True)

    # What
    action = Column(String(50), nullable=False, index=True)
    module = Column(String(50), nullable=False, index=True)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(String(100), nullable=True, index=True)
    entity_name = Column(String(255), nullable=True)
    description = Column(String(500), nullable=True)
    details = Column(JSON, nullable=True)

    # Result
    method = Column(String(10), nullable=True)
    path = Column(String(500), nullable=True)
    status_code = Column(Integer, nullable=True)
    success = Column(Boolean, default=True, nullable=False, index=True)
    duration_ms = Column(Integer, nullable=True)

    # Where from
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(500), nullable=True)

    __table_args__ = (
        Index("idx_audit_created_action", "created_at", "action"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat() + "Z" if self.created_at else None,
            "user_id": self.user_id,
            "username": self.username,
            "full_name": self.full_name,
            "role": self.role,
            "action": self.action,
            "module": self.module,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "entity_name": self.entity_name,
            "description": self.description,
            "details": self.details,
            "method": self.method,
            "path": self.path,
            "status_code": self.status_code,
            "success": self.success,
            "duration_ms": self.duration_ms,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
        }
