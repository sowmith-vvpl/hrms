"""
Startup initialization utilities
Handles database table creation and RBAC role seeding.
Works in both traditional servers and serverless environments.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Global flag to prevent duplicate initialization in serverless
_initialized = False


def initialize_database() -> bool:
    """
    Initialize database: create tables and seed default roles.
    Safe to call multiple times - only runs once due to _initialized flag.
    
    Returns:
        True if initialization happened or already done, False if error
    """
    global _initialized
    
    if _initialized:
        logger.debug("Database already initialized")
        return True
    
    try:
        from app.core.database import Base, engine, SessionLocal
        from app.models.role_permission import RolePermission
        
        logger.info("Initializing database...")
        
        # Create all tables
        Base.metadata.create_all(bind=engine)
        logger.info("✓ Database tables verified/created")
        
        # Try to create performance indexes
        try:
            from app.core.indexes import ensure_performance_indexes
            ensure_performance_indexes(engine)
            logger.debug("✓ Performance indexes verified")
        except Exception as exc:
            logger.warning(f"Index check skipped: {type(exc).__name__}")
        
        # Create default admin users (if don't exist)
        try:
            db = SessionLocal()
            try:
                from app.models.user import User
                from passlib.context import CryptContext
                import uuid
                from datetime import datetime
                
                pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
                
                # First admin user
                admin_user_1 = db.query(User).filter(
                    User.email == "sowmith.d@vaibhav-vyapaar.com"
                ).first()
                
                if not admin_user_1:
                    password_hash_1 = pwd_context.hash("Oct11102004@11")
                    admin_user_1 = User(
                        user_id=str(uuid.uuid4()),
                        username="sowmith.d",
                        email="sowmith.d@vaibhav-vyapaar.com",
                        full_name="Sowmith D",
                        password_hash=password_hash_1,
                        role="Super Admin",
                        is_active=True,
                        created_at=datetime.utcnow(),
                        last_login=None,
                    )
                    db.add(admin_user_1)
                    db.commit()
                    logger.info("✓ Admin user created: sowmith.d@vaibhav-vyapaar.com with Super Admin role")
                else:
                    # Update existing user to ensure role is Super Admin
                    if admin_user_1.role != "Super Admin":
                        admin_user_1.role = "Super Admin"
                        db.commit()
                        logger.info("✓ Updated sowmith.d to Super Admin role")
                    else:
                        logger.info("✓ Admin user already exists: sowmith.d@vaibhav-vyapaar.com")
                
                # Second admin user with same username but different email/password
                admin_user_2 = db.query(User).filter(
                    User.username == "sowmith"
                ).first()
                
                if not admin_user_2:
                    password_hash_2 = pwd_context.hash("sowmith@1234")
                    admin_user_2 = User(
                        user_id=str(uuid.uuid4()),
                        username="sowmith",
                        email="sowmith@vaibhav-vyapaar.com",
                        full_name="Sowmith",
                        password_hash=password_hash_2,
                        role="Super Admin",
                        is_active=True,
                        created_at=datetime.utcnow(),
                        last_login=None,
                    )
                    db.add(admin_user_2)
                    db.commit()
                    logger.info("✓ Admin user created: sowmith (sowmith@vaibhav-vyapaar.com) with Super Admin role")
                else:
                    # Update existing user to ensure role is Super Admin
                    if admin_user_2.role != "Super Admin":
                        admin_user_2.role = "Super Admin"
                        db.commit()
                        logger.info("✓ Updated sowmith to Super Admin role")
                    else:
                        logger.info("✓ Admin user already exists: sowmith")
            finally:
                db.close()
        except Exception as exc:
            logger.warning(f"Default admin user creation error: {type(exc).__name__}: {exc}")
        
        # Seed default RBAC roles
        try:
            db = SessionLocal()
            try:
                default_roles = {
                    "Super Admin": {
                        "dashboard": {"view": True, "create": True, "edit": True, "delete": True},
                        "recruitment": {"view": True, "create": True, "edit": True, "delete": True},
                        "evaluation": {"view": True, "create": True, "edit": True, "delete": True},
                        "reports": {"view": True, "create": True, "edit": True, "delete": True},
                        "employees": {"view": True, "create": True, "edit": True, "delete": True},
                        "attendance": {"view": True, "create": True, "edit": True, "delete": True},
                        "assets": {"view": True, "create": True, "edit": True, "delete": True},
                        "communication": {"view": True, "create": True, "edit": True, "delete": True},
                        "administration": {"view": True, "create": True, "edit": True, "delete": True},
                        "organizationTree": {"view": True, "create": True, "edit": True, "delete": True},
                        "annualAppraisal": {"view": True, "create": True, "edit": True, "delete": True},
                        "probation": {"view": True, "create": True, "edit": True, "delete": True},
                    },
                    "HR Executive": {
                        "dashboard": {"view": True, "create": False, "edit": False, "delete": False},
                        "recruitment": {"view": True, "create": False, "edit": False, "delete": False},
                        "evaluation": {"view": True, "create": False, "edit": False, "delete": False},
                        "reports": {"view": True, "create": False, "edit": False, "delete": False},
                        "employees": {"view": True, "create": False, "edit": False, "delete": False},
                        "attendance": {"view": True, "create": False, "edit": False, "delete": False},
                        "assets": {"view": False, "create": False, "edit": False, "delete": False},
                        "communication": {"view": True, "create": False, "edit": False, "delete": False},
                        "administration": {"view": False, "create": False, "edit": False, "delete": False},
                        "organizationTree": {"view": False, "create": False, "edit": False, "delete": False},
                        "annualAppraisal": {"view": False, "create": False, "edit": False, "delete": False},
                        "probation": {"view": False, "create": False, "edit": False, "delete": False},
                    },
                    "HR Manager": {
                        "dashboard": {"view": True, "create": False, "edit": False, "delete": False},
                        "recruitment": {"view": True, "create": True, "edit": True, "delete": False},
                        "evaluation": {"view": True, "create": True, "edit": True, "delete": False},
                        "reports": {"view": True, "create": True, "edit": True, "delete": False},
                        "employees": {"view": True, "create": True, "edit": True, "delete": False},
                        "attendance": {"view": True, "create": True, "edit": True, "delete": False},
                        "assets": {"view": True, "create": True, "edit": True, "delete": False},
                        "communication": {"view": True, "create": True, "edit": True, "delete": False},
                        "administration": {"view": False, "create": False, "edit": False, "delete": False},
                        "organizationTree": {"view": True, "create": False, "edit": False, "delete": False},
                        "annualAppraisal": {"view": True, "create": True, "edit": True, "delete": False},
                        "probation": {"view": True, "create": True, "edit": True, "delete": False},
                    },
                }
                
                roles_added = 0
                for role_name, permissions in default_roles.items():
                    existing = db.query(RolePermission).filter(RolePermission.role == role_name).first()
                    if not existing:
                        new_role = RolePermission(
                            role=role_name,
                            permissions=permissions,
                            description=f"Default {role_name} role"
                        )
                        db.add(new_role)
                        roles_added += 1
                
                if roles_added > 0:
                    db.commit()
                    logger.info(f"✓ Default RBAC roles seeded ({roles_added} added)")
                else:
                    logger.info("✓ Default RBAC roles already exist")
            finally:
                db.close()
        except Exception as exc:
            logger.warning(f"RBAC role seeding error: {type(exc).__name__}: {exc}")
        
        # Sync departments
        try:
            db = SessionLocal()
            try:
                from app.services.department_service import DepartmentService
                added = DepartmentService.sync_shared_departments(db)
                logger.info(f"✓ Shared departments synced ({added} added)")
            finally:
                db.close()
        except Exception as exc:
            logger.warning(f"Department sync error: {type(exc).__name__}")
        
        _initialized = True
        logger.info("✓ Database initialization complete")
        return True
        
    except Exception as exc:
        logger.error(f"✗ Database initialization failed: {type(exc).__name__}: {exc}", exc_info=True)
        return False


def reset_initialization() -> None:
    """
    Reset initialization flag (for testing or manual reset).
    Use with caution in production.
    """
    global _initialized
    _initialized = False
    logger.warning("Initialization flag reset")
