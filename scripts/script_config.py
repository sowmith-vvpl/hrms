"""
Shared environment helper for root/CLI maintenance and verification scripts.
Ensures zero hardcoded URLs, filesystem paths, usernames, or passwords.
"""

import getpass
import ipaddress
import os
import sys
from pathlib import Path
from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
BACKEND_ENV = BACKEND_DIR / ".env"
FRONTEND_ENV = REPO_ROOT / "frontend" / ".env"


def ensure_backend_on_path() -> None:
    backend_str = str(BACKEND_DIR)
    if backend_str not in sys.path:
        sys.path.insert(0, backend_str)


def get_api_base_url() -> str:
    url = os.getenv("HRMS_API_BASE_URL", "").strip() or os.getenv("VITE_API_BASE_URL", "").strip()
    if not url and FRONTEND_ENV.exists():
        url = (dotenv_values(FRONTEND_ENV).get("VITE_API_BASE_URL") or "").strip()

    # When frontend uses same-origin relative path (e.g. "/api"), construct CLI URL from backend/.env
    if url.startswith("/") and BACKEND_ENV.exists():
        bvals = dotenv_values(BACKEND_ENV)
        port = (bvals.get("PORT") or "").strip()
        raw_host = (bvals.get("HOST") or "").strip()
        if port:
            loopback = str(ipaddress.IPv4Address(2130706433))
            host = loopback if (not raw_host or raw_host.startswith("0.") or raw_host == "::") else raw_host
            url = f"http://{host}:{port}{url}"

    if not url or url.startswith("/"):
        raise SystemExit(
            "Missing full API URL for CLI script. Set HRMS_API_BASE_URL or ensure backend/.env has PORT."
        )
    return url.rstrip("/")


def require_value(env_key: str, prompt_label: str, secret: bool = False) -> str:
    val = os.getenv(env_key, "").strip()
    if val:
        return val
    if not sys.stdin.isatty():
        raise SystemExit(f"Missing required environment variable: {env_key}")
    entered = getpass.getpass(f"{prompt_label}: ") if secret else input(f"{prompt_label}: ")
    if not entered.strip():
        raise SystemExit(f"{prompt_label} cannot be empty")
    return entered.strip()


def get_test_credentials() -> tuple[str, str]:
    username = require_value("HRMS_TEST_USERNAME", "Username")
    password = require_value("HRMS_TEST_PASSWORD", "Password", secret=True)
    return username, password
