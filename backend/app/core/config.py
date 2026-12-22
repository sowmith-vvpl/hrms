"""
Application Configuration - Environment Variables & Fail-Fast Validation

All environment-specific values (hosts, origins, ports, database credentials,
and cryptographic keys) are loaded from backend/.env or OS environment
variables. Nothing environment-specific is hardcoded in source code.
"""

import json
import os
from pathlib import Path
from typing import List
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_BACKEND_ENV_FILE)

_WEAK_SECRET_MARKERS = (
    "change-in-production",
    "your-super-secret",
    "replace-me",
    "changeme",
    "example",
    "<generate",
)


def _split_csv_or_json(raw: str, field_name: str, allow_empty: bool = False) -> List[str]:
    text = (raw or "").strip()
    if not text:
        if allow_empty:
            return []
        raise ValueError(f"{field_name} must be set in backend/.env (comma-separated list)")
    if text.startswith("["):
        parsed = json.loads(text)
        items = [str(x).strip() for x in parsed if str(x).strip()]
    else:
        items = [part.strip() for part in text.split(",") if part.strip()]
    if not items:
        raise ValueError(f"{field_name} must contain at least one entry")
    return items


class Settings(BaseSettings):
    """Validated application settings loaded strictly from environment."""

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime environment: development | staging | production
    ENVIRONMENT: str = "production"
    DEBUG: bool = False
    ENABLE_DOCS: bool = False

    # Server bind address & port
    # PORT is auto-set by Vercel, default to 3000
    HOST: str = "0.0.0.0"
    PORT: int = 3000

    # Database - PostgreSQL (Render) or MySQL (optional for backward compatibility)
    # Prefer DATABASE_URL (postgresql://...) if set, otherwise build from components
    database_url: str = ""  # Maps to DATABASE_URL env var
    MYSQL_HOST: str = ""
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = ""
    MYSQL_PASSWORD: str = ""
    MYSQL_DATABASE: str = ""
    MYSQL_AUTH_PLUGIN: str = ""

    # JWT & Authentication Security
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Login brute-force protection
    LOGIN_MAX_ATTEMPTS: int = 8
    LOGIN_LOCKOUT_SECONDS: int = 300

    # Recruitment: highest interview round a candidate can be allocated to
    # (round 1 is HR logging the walk-in; interview rounds start at 2)
    MAX_INTERVIEW_ROUNDS: int = Field(5, ge=2, le=20)

    # Daily HR Reports: timestamps are stored in UTC; this IANA timezone decides which calendar
    # day an event belongs to. COMPANY_NAME is printed on exported report sheets.
    REPORTS_TIMEZONE: str = "Asia/Kolkata"
    COMPANY_NAME: str = Field("Vaibhav Vyapaar", min_length=1, max_length=100)

    # Letters (PDF): the exact font files for the letter text. Leave empty to use
    # backend/app/letters/fonts/ (Aptos.ttf + Aptos-Bold.ttf); without those the letters use the
    # closest installed font and say so on screen.
    LETTER_FONT_REGULAR: str = ""
    LETTER_FONT_BOLD: str = ""

    # Network allow-lists (comma-separated in .env; '*' and '*.domain.com' wildcards supported)
    # Same-origin requests (frontend served by this backend) are always allowed, so
    # CORS_ORIGINS may be left empty unless the frontend lives on a different domain.
    # Note: auth uses Authorization: Bearer headers (zero cookies), so Access-Control-Allow-Credentials is disabled.
    ALLOW_PRIVATE_NETWORK: bool = True
    CORS_ORIGINS_RAW: str = os.getenv("CORS_ORIGINS", "")
    ALLOWED_HOSTS_RAW: str = os.getenv("ALLOWED_HOSTS", "*")
    # Production refuses '*' in CORS_ORIGINS / ALLOWED_HOSTS unless this is explicitly true
    ALLOW_WILDCARD_IN_PRODUCTION: bool = False

    # Optional third-party integrations
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_BUCKET_NAME: str = ""
    AWS_S3_REGION: str = ""
    # Local photo fallback when AWS keys are empty (Organization Tree, later documents)
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "")
    MAILCHIMP_API_KEY: str = ""

    @field_validator("SECRET_KEY")
    @classmethod
    def _validate_secret_key(cls, value: str) -> str:
        cleaned = (value or "").strip()
        lowered = cleaned.lower()
        if len(cleaned) < 32 or any(marker in lowered for marker in _WEAK_SECRET_MARKERS):
            raise ValueError(
                "SECRET_KEY must be at least 32 characters and not use a placeholder value. "
                "Generate one with: python -c \"import secrets; print(secrets.token_hex(64))\""
            )
        return cleaned

    @field_validator("REPORTS_TIMEZONE")
    @classmethod
    def _validate_reports_timezone(cls, value: str) -> str:
        cleaned = (value or "").strip()
        try:
            ZoneInfo(cleaned)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("REPORTS_TIMEZONE must be an IANA timezone name, e.g. Asia/Kolkata")
        return cleaned

    @property
    def IS_PRODUCTION(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def CORS_ORIGINS(self) -> List[str]:
        return _split_csv_or_json(
            os.getenv("CORS_ORIGINS", self.CORS_ORIGINS_RAW),
            "CORS_ORIGINS",
            allow_empty=True,
        )

    @property
    def ALLOWED_HOSTS(self) -> List[str]:
        return _split_csv_or_json(
            os.getenv("ALLOWED_HOSTS", self.ALLOWED_HOSTS_RAW),
            "ALLOWED_HOSTS",
        )

    @property
    def DATABASE_URL(self) -> str:
        """
        Build or return DATABASE_URL.
        Prefers explicit DATABASE_URL env var (for Vercel/Render/Docker with Supabase postgres).
        Falls back to building from MySQL components (for backward compatibility).
        
        Note: 
        - For PostgreSQL: Use postgresql://user:pass@host/db or postgresql+psycopg://...
        - SQLAlchemy automatically uses psycopg driver when available
        - Supabase provides postgresql:// URLs which work directly
        """
        if self.database_url and self.database_url.strip():
            db_url = self.database_url.strip()
            # Ensure PostgreSQL URLs use the correct driver prefix for psycopg
            if db_url.startswith("postgresql://"):
                # Already correct format - psycopg will be auto-detected
                return db_url
            elif db_url.startswith("postgres://"):
                # Legacy format - convert to postgresql://
                return "postgresql://" + db_url[11:]
            return db_url
        
        # Fallback: Build from MySQL components (for local dev)
        if self.MYSQL_HOST and self.MYSQL_DATABASE:
            user = quote_plus(self.MYSQL_USER)
            password = quote_plus(self.MYSQL_PASSWORD)
            return f"mysql+mysqlconnector://{user}:{password}@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"
        
        raise ValueError(
            "DATABASE_URL must be set in backend/.env (e.g., postgresql://...@host/db) "
            "OR MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE must all be set"
        )


def production_safety_issues(cfg: "Settings") -> List[str]:
    """Return every unsafe setting that must not reach a production deployment."""
    if not cfg.IS_PRODUCTION:
        return []
    issues: List[str] = []
    if cfg.DEBUG:
        issues.append("DEBUG must be false")
    if cfg.ENABLE_DOCS:
        issues.append("ENABLE_DOCS must be false")
    if not cfg.ALLOW_WILDCARD_IN_PRODUCTION:
        if "*" in cfg.CORS_ORIGINS:
            issues.append(
                "CORS_ORIGINS must not be '*' (leave it empty when the frontend is served by this "
                "backend, or list the exact frontend origins such as https://hr.example.com)"
            )
        if "*" in cfg.ALLOWED_HOSTS:
            issues.append("ALLOWED_HOSTS must list your real domain(s), not '*' (e.g. hr.example.com)")
    return issues


settings = Settings()
# Force allow-list validation at startup so misconfigurations fail immediately
_ = (settings.CORS_ORIGINS, settings.ALLOWED_HOSTS)
_production_issues = production_safety_issues(settings)
if _production_issues:
    raise RuntimeError(
        "Refusing to start with ENVIRONMENT=production because of unsafe settings in backend/.env:\n  - "
        + "\n  - ".join(_production_issues)
    )
