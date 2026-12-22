#!/usr/bin/env python3
"""
Pre-Deployment Security & Zero-Hardcoding Guard

Scans all executable source files (.py, .js, .jsx, .ts, .tsx, .ps1) to prove:
1. No hardcoded localhost / loopback IPs / dev ports / machine-specific paths
2. No hardcoded passwords, secret keys, or legacy auth plugins in code
3. .gitignore blocks .env, key files, and local database files
4. backend/.env and frontend/.env exist and pass cryptographic & config checks

Usage:
    python scripts/check_deployment_ready.py
    python scripts/check_deployment_ready.py --production
"""

import argparse
import re
import sys
from pathlib import Path
from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"node_modules", "dist", "build", "__pycache__", ".git", ".pytest_cache", ".venv", "venv"}
SOURCE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".ps1"}
SELF_PATH = Path(__file__).resolve()

FORBIDDEN_PATTERNS = [
    ("Hardcoded localhost/loopback", re.compile(r"\b(?:localhost|127\.0\.0\.1|0\.0\.0\.0)\b", re.I)),
    ("Hardcoded dev port", re.compile(r"https?://[^\s'\"`]+:(?:8000|5173|5174|3000)\b", re.I)),
    ("Machine-specific Windows path", re.compile(r"[cC]:\\+Users\\+", re.I)),
    ("Hardcoded DB auth plugin", re.compile(r"['\"]mysql_native_password['\"]")),
    (
        "Hardcoded password literal",
        re.compile(
            r"""(?:password|passwd|new_password)\s*[:=]\s*['"](?!<|\*{3}|•)[A-Za-z0-9!@#$%^&*._-]{4,}['"]""",
            re.I,
        ),
    ),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]

REQUIRED_BACKEND_KEYS = (
    "ENVIRONMENT",
    "HOST",
    "PORT",
    "MYSQL_HOST",
    "MYSQL_PORT",
    "MYSQL_USER",
    "MYSQL_DATABASE",
    "SECRET_KEY",
    "ALLOWED_HOSTS",
)


def iter_source_files():
    for path in REPO_ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in SOURCE_EXTS and path.resolve() != SELF_PATH:
            yield path


def scan_sources() -> list[str]:
    findings: list[str] = []
    for file_path in iter_source_files():
        rel = file_path.relative_to(REPO_ROOT)
        lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("//") or stripped.startswith("*"):
                continue
            for label, pattern in FORBIDDEN_PATTERNS:
                if pattern.search(line):
                    findings.append(f"{rel}:{idx} -> {label}")
    return findings


def check_gitignore() -> list[str]:
    issues: list[str] = []
    gitignore = REPO_ROOT / ".gitignore"
    if not gitignore.exists():
        return ["Root .gitignore is missing"]
    content = gitignore.read_text(encoding="utf-8")
    for token in (".env", ".env.*", "*.pem", "*.key", "*.db"):
        if token not in content:
            issues.append(f"Root .gitignore is missing pattern: {token}")
    return issues


def check_env_files(production_mode: bool) -> list[str]:
    issues: list[str] = []
    backend_env = REPO_ROOT / "backend" / ".env"
    frontend_env = REPO_ROOT / "frontend" / ".env"

    if not backend_env.exists():
        issues.append("Missing backend/.env (copy from backend/.env.example)")
    else:
        vals = dotenv_values(backend_env)
        for key in REQUIRED_BACKEND_KEYS:
            if not (vals.get(key) or "").strip():
                issues.append(f"backend/.env missing required non-empty key: {key}")
        sk = (vals.get("SECRET_KEY") or "").strip()
        if len(sk) < 32 or "change-in-production" in sk.lower() or "your-super-secret" in sk.lower():
            issues.append("backend/.env SECRET_KEY is weak or uses a placeholder (<32 chars)")
        if production_mode:
            if (vals.get("ENVIRONMENT") or "").strip().lower() != "production":
                issues.append("Production check: ENVIRONMENT must be 'production'")
            if (vals.get("DEBUG") or "").strip().lower() == "true":
                issues.append("Production check: DEBUG must be 'false'")
            if (vals.get("ENABLE_DOCS") or "").strip().lower() == "true":
                issues.append("Production check: ENABLE_DOCS should be 'false' in production")
            cors = (vals.get("CORS_ORIGINS") or "").strip()
            hosts = (vals.get("ALLOWED_HOSTS") or "").strip()
            wildcard_override = (vals.get("ALLOW_WILDCARD_IN_PRODUCTION") or "").strip().lower() == "true"
            if wildcard_override:
                issues.append("Production check: ALLOW_WILDCARD_IN_PRODUCTION must be 'false'")
            if "*" in [c.strip() for c in cors.split(",")]:
                issues.append("Production check: CORS_ORIGINS must be empty (same-origin) or exact HTTPS origins, not '*'")
            elif cors and ("localhost" in cors or "127.0.0.1" in cors or "http://" in cors):
                issues.append("Production check: CORS_ORIGINS must contain HTTPS production origins only")
            if "*" in [h.strip() for h in hosts.split(",")]:
                issues.append("Production check: ALLOWED_HOSTS must list your real domain(s), not '*'")

    if not frontend_env.exists():
        issues.append("Missing frontend/.env (copy from frontend/.env.example)")
    else:
        fvals = dotenv_values(frontend_env)
        api_url = (fvals.get("VITE_API_BASE_URL") or "").strip()
        if not api_url:
            issues.append("frontend/.env missing VITE_API_BASE_URL")
        elif production_mode and not api_url.startswith("/") and (
            "localhost" in api_url or "127.0.0.1" in api_url or api_url.startswith("http://")
        ):
            issues.append("Production check: VITE_API_BASE_URL must be '/api' (same-origin) or an HTTPS domain")

    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify zero hardcoding and deployment security.")
    parser.add_argument("--production", action="store_true", help="Enforce strict production HTTPS/DEBUG rules")
    args = parser.parse_args()

    findings = scan_sources()
    git_issues = check_gitignore()
    env_issues = check_env_files(args.production)

    total_files = sum(1 for _ in iter_source_files())
    print(f"Scanned {total_files} source files across frontend, backend, and scripts.")

    all_issues = findings + git_issues + env_issues
    if all_issues:
        print(f"\nFAILED ({len(all_issues)} issue(s) found):")
        for item in all_issues:
            print(f"  - {item}")
        return 1

    mode_label = "PRODUCTION" if args.production else "STANDARD"
    print(f"PASSED ({mode_label}): Zero hardcoded hosts/URLs/secrets, .gitignore hardened, environment valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
