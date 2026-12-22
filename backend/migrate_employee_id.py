"""
Add employee_id column to users table.
Run once: python migrate_employee_id.py
"""

from sqlalchemy import text
from app.core.database import engine


def migrate():
    print("Adding employee_id column to users table...")
    with engine.connect() as conn:
        # Check if column already exists
        result = conn.execute(
            text(
                """
                SELECT COUNT(*) AS cnt
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = 'users'
                  AND COLUMN_NAME = 'employee_id'
                """
            )
        )
        exists = result.scalar() > 0

        if exists:
            print("employee_id column already exists — nothing to do.")
            return

        conn.execute(
            text(
                """
                ALTER TABLE users
                ADD COLUMN employee_id VARCHAR(50) NULL,
                ADD UNIQUE INDEX idx_users_employee_id (employee_id)
                """
            )
        )
        conn.commit()
        print("Added employee_id column + unique index.")


if __name__ == "__main__":
    migrate()
