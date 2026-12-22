"""
UserSession Model - one row per successful login (one issued access token).

Lets the audit trail close every session: either by an explicit logout or,
when the token's expiry passes without one, by the session sweeper.
"""

from sqlalchemy import Column, String, DateTime, Index

from app.core.database import Base


class UserSession(Base):
    __tablename__ = "user_sessions"

    # SHA-256 of the access token; the token itself is never stored
    session_id = Column(String(64), primary_key=True)

    user_id = Column(String(50), nullable=True, index=True)
    username = Column(String(100), nullable=True)
    full_name = Column(String(255), nullable=True)
    role = Column(String(100), nullable=True)

    login_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    ended_at = Column(DateTime, nullable=True, index=True)
    end_reason = Column(String(20), nullable=True)  # "logout" | "expired"

    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(500), nullable=True)

    __table_args__ = (
        Index("idx_sessions_open_expiry", "ended_at", "expires_at"),
    )
