"""
Create the audit_logs and user_sessions tables and add the "auditLogs" module to every role.
Run once: python migrate_audit_logs.py   (safe to run again)

Roles whose name contains "admin" get auditLogs.view = true, matching the
existing admin rule in rbac.py; every other role starts with no access and
can be granted it from Role Permissions.
"""

from sqlalchemy.orm.attributes import flag_modified

from app.core.database import engine, SessionLocal
from app.models.audit_log import AuditLog
from app.models.user_session import UserSession
from app.models.role_permission import RolePermission


def migrate():
    AuditLog.__table__.create(bind=engine, checkfirst=True)
    print("audit_logs table ready.")
    UserSession.__table__.create(bind=engine, checkfirst=True)
    print("user_sessions table ready.")

    db = SessionLocal()
    try:
        for role in db.query(RolePermission).all():
            perms = dict(role.permissions or {})
            if "auditLogs" in perms:
                print(f"  {role.role}: auditLogs already present - unchanged")
                continue
            is_admin = "admin" in role.role.lower()
            perms["auditLogs"] = {"view": is_admin, "create": False, "edit": False, "delete": False}
            role.permissions = perms
            flag_modified(role, "permissions")
            print(f"  {role.role}: added auditLogs (view={is_admin})")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    migrate()
