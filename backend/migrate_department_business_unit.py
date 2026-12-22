"""
Add business_unit to departments and backfill existing rows to operations.
Run once: python migrate_department_business_unit.py
"""

from sqlalchemy import text

from app.core.database import engine


def migrate():
    with engine.begin() as conn:
        present = conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'departments'
                """
            )
        ).scalar()
        if not present:
            print("departments table missing — skip")
            return

        exists = conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = 'departments'
                  AND COLUMN_NAME = 'business_unit'
                """
            )
        ).scalar()
        if exists:
            print("departments.business_unit already present")
        else:
            conn.execute(
                text(
                    """
                    ALTER TABLE `departments`
                    ADD COLUMN `business_unit` VARCHAR(20) NOT NULL DEFAULT 'operations'
                    """
                )
            )
            try:
                conn.execute(text("CREATE INDEX `ix_departments_business_unit` ON `departments` (`business_unit`)"))
            except Exception as exc:
                print("index note:", exc)
            print("added departments.business_unit")

        conn.execute(
            text(
                """
                UPDATE `departments`
                SET business_unit = 'operations'
                WHERE business_unit IS NULL OR business_unit = ''
                """
            )
        )
        print("backfilled departments to operations")


if __name__ == "__main__":
    migrate()
    print("Done.")
