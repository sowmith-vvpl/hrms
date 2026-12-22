"""
Bootstrap an administrator user safely without hardcoded credentials.

Reads ADMIN_USERNAME, ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_FULL_NAME, ADMIN_ROLE
from environment variables, or prompts interactively if omitted.
"""

import getpass
import os
import sys

from app.core.database import SessionLocal
from app.services.auth_service import AuthService


def _require(env_key: str, prompt_label: str, secret: bool = False) -> str:
    val = os.getenv(env_key, "").strip()
    if val:
        return val
    if not sys.stdin.isatty():
        raise SystemExit(f"Missing required environment variable: {env_key}")
    entered = getpass.getpass(f"{prompt_label}: ") if secret else input(f"{prompt_label}: ")
    if not entered.strip():
        raise SystemExit(f"{prompt_label} cannot be empty")
    return entered.strip()


def create_admin():
    username = _require("ADMIN_USERNAME", "Admin username")
    email = _require("ADMIN_EMAIL", "Admin email")
    password = _require("ADMIN_PASSWORD", "Admin password (min 8 chars)", secret=True)
    if len(password) < 8:
        raise SystemExit("Password must be at least 8 characters long")
    full_name = os.getenv("ADMIN_FULL_NAME", "Administrator").strip() or "Administrator"
    role = os.getenv("ADMIN_ROLE", "Admin").strip() or "Admin"

    db = SessionLocal()
    try:
        new_user = AuthService.create_user(
            db,
            username=username,
            email=email,
            password=password,
            full_name=full_name,
            role=role,
        )
        if new_user:
            print(f"Created user '{new_user.username}' ({new_user.email}) with role '{new_user.role}'.")
        else:
            print("User already exists or could not be created.")
    finally:
        db.close()


if __name__ == "__main__":
    create_admin()
