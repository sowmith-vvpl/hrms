"""
Ops / Tech dual universe.
Run once: python migrate_business_unit.py   (safe to run again)

1. Adds business_unit (operations|tech) to candidates, employee_profiles, employees.
2. Backfills existing rows to operations.
3. Adds the businessUnit permission block to every role:
     operations / tech
   Super Admin and Admin get both ON. Every other role gets operations ON, tech OFF
   (existing live data is Ops-shaped). Existing choices are never overwritten.
Then restart the backend so the permission cache is refreshed.
"""

from sqlalchemy import text
from sqlalchemy.orm.attributes import flag_modified

from app.core.database import SessionLocal, engine
from app.core.special_permissions import BUSINESS_UNIT_MODULE, special_permissions
from app.models.role_permission import RolePermission

TABLES = ("candidates", "employee_profiles", "employees")


def _add_column(conn, table: str) -> None:
    exists = conn.execute(
        text(
            """
            SELECT COUNT(*) FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = :table
              AND COLUMN_NAME = 'business_unit'
            """
        ),
        {"table": table},
    ).scalar()
    if exists:
        print(f"  {table}.business_unit already present")
        return
    conn.execute(
        text(
            f"""
            ALTER TABLE `{table}`
            ADD COLUMN `business_unit` VARCHAR(20) NOT NULL DEFAULT 'operations'
            """
        )
    )
    conn.execute(
        text(
            f"""
            CREATE INDEX `ix_{table}_business_unit` ON `{table}` (`business_unit`)
            """
        )
    )
    print(f"  added {table}.business_unit")


def migrate():
    with engine.begin() as conn:
        print("Ensuring business_unit columns…")
        for table in TABLES:
            # Skip tables that do not exist yet
            present = conn.execute(
                text(
                    """
                    SELECT COUNT(*) FROM information_schema.TABLES
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :table
                    """
                ),
                {"table": table},
            ).scalar()
            if not present:
                print(f"  skip {table} (table missing)")
                continue
            _add_column(conn, table)
            conn.execute(
                text(
                    f"""
                    UPDATE `{table}`
                    SET business_unit = 'operations'
                    WHERE business_unit IS NULL OR business_unit = ''
                    """
                )
            )

    db = SessionLocal()
    try:
        print("Seeding businessUnit permissions…")
        for role in db.query(RolePermission).all():
            perms = dict(role.permissions or {})
            block = dict(perms.get(BUSINESS_UNIT_MODULE) or {})
            name = (role.role or "").strip().lower()
            both = name in ("super admin", "admin")
            defaults = special_permissions(BUSINESS_UNIT_MODULE, False)
            defaults["operations"] = True
            defaults["tech"] = both
            for action, value in defaults.items():
                block.setdefault(action, value)
            # Super Admin / Admin always keep both if missing previously
            if both:
                block["operations"] = True
                block["tech"] = True
            perms[BUSINESS_UNIT_MODULE] = block
            role.permissions = perms
            flag_modified(role, "permissions")
            print(f"  {role.role}: {block}")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    migrate()
    print("Done.")
