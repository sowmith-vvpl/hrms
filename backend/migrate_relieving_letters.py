"""
Relieving letters, prepared automatically on a resignation's last working day.
Run once: python migrate_relieving_letters.py   (safe to run again; nothing existing is changed or removed)

Adds the optional employee_letters.exit_id column (with a unique index, so a resignation gets at most
one automatic letter). Letters that already exist keep it empty. No permission changes: the letter is
opened with the existing "Generate letters" permission.
Then restart the backend.
"""

from sqlalchemy import inspect, text

from app.core.database import engine


def migrate():
    columns = {c["name"] for c in inspect(engine).get_columns("employee_letters")}
    if "exit_id" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE employee_letters ADD COLUMN exit_id INT NULL"))
            connection.execute(text("CREATE UNIQUE INDEX ix_employee_letters_exit_id ON employee_letters (exit_id)"))
        print("employee_letters.exit_id added.")
    else:
        print("employee_letters.exit_id already there.")


if __name__ == "__main__":
    migrate()
    print("Done.")
