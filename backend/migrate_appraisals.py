"""
Create annual appraisal and probation tables, then add their permission blocks.
Run once from backend/: python migrate_appraisals.py
Safe to run again. Existing role choices are never overwritten.
Restart the backend afterwards so the permission cache refreshes.
"""

from datetime import date

from sqlalchemy.orm.attributes import flag_modified

from app.core.database import SessionLocal, engine
from app.core.special_permissions import special_permissions
from app.models.annual_appraisal import AnnualAppraisal, AnnualAppraisalConfig
from app.models.probation import ProbationAppraisal, ProbationRecord
from app.models.role_permission import RolePermission
from app.services.cache_service import CacheService

MODULES = ("annualAppraisal", "probation")


def migrate():
    print("Creating appraisal tables…")
    AnnualAppraisalConfig.__table__.create(bind=engine, checkfirst=True)
    AnnualAppraisal.__table__.create(bind=engine, checkfirst=True)
    ProbationRecord.__table__.create(bind=engine, checkfirst=True)
    ProbationAppraisal.__table__.create(bind=engine, checkfirst=True)
    print("  tables ready")

    db = SessionLocal()
    try:
        roles = db.query(RolePermission).all()
        for role in roles:
            perms = dict(role.permissions or {})
            role_name = (role.role or "").strip()
            admin = "admin" in role_name.lower()
            manager_role = role_name.lower() in {"hr manager"}
            changed = False
            for module in MODULES:
                block = dict(perms.get(module) or {})
                defaults = special_permissions(module, admin)
                if not admin:
                    defaults["view"] = True
                    defaults["fill"] = True
                    if manager_role:
                        defaults["review"] = True
                for action, value in defaults.items():
                    if action not in block:
                        block[action] = value
                        changed = True
                perms[module] = block
            if changed:
                role.permissions = perms
                flag_modified(role, "permissions")
                print(f"  permissions added for {role.role}")
        db.commit()

        seeded_start = date(2026, 5, 11)
        seeded_end = date(2026, 5, 25)
        for cfg in db.query(AnnualAppraisalConfig).all():
            if cfg.start_date == seeded_start and cfg.end_date == seeded_end:
                cfg.start_date = None
                cfg.end_date = None
                print(f"  opened appraisal window for {cfg.business_unit} (seed dates had already closed)")
        db.commit()
    finally:
        db.close()

    CacheService.clear_pattern("role_permissions:")
    CacheService.clear_pattern("allowed_modules:")
    print("Done. Restart the backend if it was already running before this migrate.")


if __name__ == "__main__":
    migrate()
