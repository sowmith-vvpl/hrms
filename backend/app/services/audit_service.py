"""
Audit Service - Builds and stores audit trail entries.

Every write request (POST/PUT/PATCH/DELETE) under /api is described here:
which module it belongs to, what action it performs and which entity it
touches. Every public function swallows its own errors, because auditing must
never break or slow down the request being audited.
"""

import hashlib
import json
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from jose import JWTError, jwt
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.audit_log import AuditLog
from app.models.candidate import Candidate
from app.models.department import Department
from app.models.employee import Employee
from app.models.employee_letter import EmployeeLetter
from app.models.employee_profile import EmployeeProfile
from app.models.exit_interview import ExitInterview
from app.models.role_permission import RolePermission
from app.models.team import Team
from app.models.user import User
from app.models.user_session import UserSession

logger = logging.getLogger(__name__)

# Single worker keeps entries in request order (a login is always stored before its logout)
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="audit")

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_CAPTURE_BYTES = 1024 * 1024
MAX_DETAILS_CHARS = 16000
MAX_STRING_CHARS = 500
REDACTED = "***"
_SENSITIVE_KEY_PARTS = ("password", "token", "secret", "otp", "authorization")


# ==================== Route catalogue ====================

@dataclass(frozen=True)
class RouteRule:
    method: str
    pattern: "re.Pattern[str]"
    module: str
    action: str
    entity_type: Optional[str] = None


def _rule(method: str, path: str, module: str, action: str, entity_type: Optional[str] = None) -> RouteRule:
    regex = "^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path) + "/?$"
    return RouteRule(method, re.compile(regex), module, action, entity_type)


ROUTE_RULES: List[RouteRule] = [
    # Authentication
    _rule("POST", "/api/auth/login", "Authentication", "LOGIN"),
    _rule("POST", "/api/auth/logout", "Authentication", "LOGOUT"),
    _rule("POST", "/api/auth/change-password", "Authentication", "PASSWORD_CHANGE", "self"),
    # Staff
    _rule("POST", "/api/auth/register", "Staff", "CREATE", "user"),
    _rule("POST", "/api/auth/users/{user_id}/role", "Staff", "ROLE_ASSIGN", "user"),
    _rule("POST", "/api/auth/users/{user_id}/deactivate", "Staff", "DEACTIVATE", "user"),
    _rule("POST", "/api/auth/users/{user_id}/activate", "Staff", "ACTIVATE", "user"),
    _rule("POST", "/api/auth/users/{user_id}/reset-password", "Staff", "PASSWORD_RESET", "user"),
    _rule("DELETE", "/api/auth/users/{user_id}/hard-delete", "Staff", "DELETE", "user"),
    _rule("PUT", "/api/auth/users/{user_id}", "Staff", "UPDATE", "user"),
    _rule("DELETE", "/api/auth/users/{user_id}", "Staff", "DEACTIVATE", "user"),
    # Roles & permissions
    _rule("POST", "/api/permissions/roles/create", "Roles", "CREATE", "role"),
    _rule("DELETE", "/api/permissions/roles/{role}", "Roles", "DELETE", "role"),
    _rule("POST", "/api/permissions/roles/{role}/toggle", "Role Permissions", "PERMISSION_CHANGE", "role"),
    _rule("POST", "/api/permissions/roles/{role}/permissions", "Role Permissions", "PERMISSION_CHANGE", "role"),
    _rule("POST", "/api/v2/permissions/roles/{role}/bulk-toggle", "Role Permissions", "PERMISSION_CHANGE", "role"),
    _rule("POST", "/api/v2/permissions/roles/{role}/batch-update", "Role Permissions", "PERMISSION_CHANGE", "role"),
    _rule("POST", "/api/v2/permissions/cache/clear", "System", "CACHE_CLEAR"),
    # Teams
    _rule("POST", "/api/admin/teams", "Teams", "CREATE", "team"),
    _rule("POST", "/api/admin/teams/{team_id}/deactivate", "Teams", "DEACTIVATE", "team"),
    _rule("POST", "/api/admin/teams/{team_id}/members", "Teams", "MEMBER_ADD", "team_member"),
    _rule("PUT", "/api/admin/teams/{team_id}/members/{member_user_id}", "Teams", "MEMBER_UPDATE", "team_member"),
    _rule("DELETE", "/api/admin/teams/{team_id}/members/{member_user_id}", "Teams", "MEMBER_REMOVE", "team_member"),
    _rule("PUT", "/api/admin/teams/{team_id}", "Teams", "UPDATE", "team"),
    _rule("DELETE", "/api/admin/teams/{team_id}", "Teams", "DELETE", "team"),
    # Departments
    _rule("POST", "/api/admin/departments", "Departments", "CREATE", "department"),
    _rule("POST", "/api/admin/departments/{department_id}/deactivate", "Departments", "DEACTIVATE", "department"),
    _rule("POST", "/api/admin/departments/{department_id}/reactivate", "Departments", "ACTIVATE", "department"),
    _rule("PUT", "/api/admin/departments/{department_id}", "Departments", "UPDATE", "department"),
    _rule("DELETE", "/api/admin/departments/{department_id}", "Departments", "DELETE", "department"),
    # Organization hierarchy
    _rule("POST", "/api/org-hierarchy/bulk", "Organization Tree", "BULK_CREATE", "employee"),
    _rule("POST", "/api/org-hierarchy", "Organization Tree", "CREATE", "employee"),
    _rule("POST", "/api/org-hierarchy/employees", "Organization Tree", "CREATE", "employee"),
    _rule("PUT", "/api/org-hierarchy/employees/{employee_id}", "Organization Tree", "UPDATE", "employee"),
    _rule("DELETE", "/api/org-hierarchy/employees/{employee_id}", "Organization Tree", "DELETE", "employee"),
    _rule("PUT", "/api/org-hierarchy/{employee_id}", "Organization Tree", "UPDATE", "employee"),
    _rule("POST", "/api/org-hierarchy/employees/{employee_id}/photo", "Organization Tree", "PHOTO_UPLOAD", "employee"),
    _rule("DELETE", "/api/org-hierarchy/employees/{employee_id}/photo", "Organization Tree", "PHOTO_REMOVE", "employee"),
    _rule("POST", "/api/letters/with-pdf", "Letters", "CREATE", "letter"),
    # Recruitment
    _rule("POST", "/api/recruitment/candidates", "Recruitment", "CREATE", "candidate"),
    _rule("POST", "/api/recruitment/candidates/{candidate_id}/allocate", "Recruitment", "ALLOCATE", "candidate"),
    _rule("PUT", "/api/recruitment/candidates/{candidate_id}/round", "Recruitment", "ROUND_SAVE", "candidate"),
    _rule("POST", "/api/recruitment/candidates/{candidate_id}/round/decision", "Recruitment", "ROUND_DECISION", "candidate"),
    _rule("POST", "/api/recruitment/candidates/{candidate_id}/final", "Recruitment", "FINAL_DECISION", "candidate"),
    _rule("POST", "/api/recruitment/candidates/{candidate_id}/reject", "Recruitment", "REJECT", "candidate"),
    _rule("POST", "/api/recruitment/candidates/{candidate_id}/reject-round1", "Recruitment", "REJECT", "candidate"),
    _rule("POST", "/api/recruitment/candidates/{candidate_id}/resume", "Recruitment", "RESUME_UPLOAD", "candidate"),
    _rule("DELETE", "/api/recruitment/candidates/{candidate_id}/resume", "Recruitment", "RESUME_REMOVE", "candidate"),
    _rule("PUT", "/api/recruitment/candidates/{candidate_id}", "Recruitment", "UPDATE", "candidate"),
    _rule("DELETE", "/api/org-hierarchy/{employee_id}", "Organization Tree", "DELETE", "employee"),
    # Employee Directory
    _rule("POST", "/api/employees", "Employee Directory", "CREATE", "employee_profile"),
    _rule("POST", "/api/employees/{profile_id}/deactivate", "Employee Directory", "ABSCOND", "employee_profile"),
    _rule("POST", "/api/employees/{profile_id}/reactivate", "Employee Directory", "ACTIVATE", "employee_profile"),
    _rule("PUT", "/api/employees/{profile_id}", "Employee Directory", "UPDATE", "employee_profile"),
    # Letters (issuing and every print are recorded; amounts never are)
    _rule("POST", "/api/letters", "Letters", "CREATE", "letter"),
    _rule("POST", "/api/letters/{letter_id}/pdf", "Letters", "LETTER_PDF", "letter"),
    # Resignations and the exit interview (the answers typed into the form are never recorded)
    _rule("POST", "/api/employees/{profile_id}/exit/withdraw", "Employee Directory", "EXIT_WITHDRAW", "employee_profile"),
    _rule("POST", "/api/employees/{profile_id}/exit", "Employee Directory", "EXIT_RECORD", "employee_profile"),
    _rule("PUT", "/api/employees/{profile_id}/exit", "Employee Directory", "EXIT_UPDATE", "employee_profile"),
    _rule("POST", "/api/exit-interviews", "Exit Interviews", "CREATE", "exit_interview"),
    _rule("PUT", "/api/exit-interviews/{interview_id}/answers", "Exit Interviews", "EXIT_INTERVIEW_SAVE", "exit_interview"),
    _rule("POST", "/api/exit-interviews/{interview_id}/submit", "Exit Interviews", "EXIT_INTERVIEW_SUBMIT", "exit_interview"),
    _rule("POST", "/api/exit-interviews/{interview_id}/unlock", "Exit Interviews", "EXIT_INTERVIEW_UNLOCK", "exit_interview"),
    _rule("PUT", "/api/exit-interviews/{interview_id}/hr", "Exit Interviews", "EXIT_INTERVIEW_HR_SAVE", "exit_interview"),
    _rule("POST", "/api/exit-interviews/{interview_id}/finalise", "Exit Interviews", "EXIT_INTERVIEW_FINALISE", "exit_interview"),
    _rule("POST", "/api/exit-interviews/{interview_id}/reopen", "Exit Interviews", "EXIT_INTERVIEW_REOPEN", "exit_interview"),
    _rule("POST", "/api/exit-interviews/{interview_id}/cancel", "Exit Interviews", "EXIT_INTERVIEW_CANCEL", "exit_interview"),
    _rule("POST", "/api/exit-interviews/{interview_id}/pdf", "Exit Interviews", "EXIT_INTERVIEW_PDF", "exit_interview"),
    # Daily HR Reports (downloads are recorded: who exported which report for which month)
    _rule("POST", "/api/reports/export", "Daily HR Reports", "EXPORT"),
    # Assets — Phone/SIM + Other Asset handovers
    _rule("POST", "/api/assets/phone-sim", "Assets", "CREATE", "asset_handover"),
    _rule("POST", "/api/assets/other", "Assets", "CREATE", "asset_handover"),
    _rule("PUT", "/api/assets/handovers/{handover_id}/phone-sim", "Assets", "UPDATE", "asset_handover"),
    _rule("PUT", "/api/assets/handovers/{handover_id}/other", "Assets", "UPDATE", "asset_handover"),
    _rule("POST", "/api/assets/handovers/{handover_id}/return", "Assets", "UPDATE", "asset_handover"),
    _rule("DELETE", "/api/assets/handovers/{handover_id}", "Assets", "DELETE", "asset_handover"),
    _rule("POST", "/api/assets/handovers/{handover_id}/form", "Assets", "EXPORT", "asset_handover"),
]

_FALLBACK_ACTIONS = {"POST": "CREATE", "PUT": "UPDATE", "PATCH": "UPDATE", "DELETE": "DELETE"}

ACTION_VERBS = {
    "CREATE": "Created",
    "BULK_CREATE": "Bulk created",
    "UPDATE": "Updated",
    "DELETE": "Deleted",
    "DEACTIVATE": "Deactivated",
    "ABSCOND": "Marked as absconded",
    "ACTIVATE": "Activated",
    "ROLE_ASSIGN": "Changed role of",
    "PASSWORD_RESET": "Reset password for",
    "PERMISSION_CHANGE": "Changed permissions of",
    "MEMBER_ADD": "Added",
    "MEMBER_UPDATE": "Updated",
    "MEMBER_REMOVE": "Removed",
    "CACHE_CLEAR": "Cleared permission caches",
    "PASSWORD_CHANGE": "Changed own password",
    "LETTER_PDF": "Printed",
    "EXIT_RECORD": "Recorded the resignation of",
    "EXIT_UPDATE": "Changed the resignation dates of",
    "EXIT_WITHDRAW": "Withdrew the resignation of",
    "EXIT_INTERVIEW_SAVE": "Saved the employee's answers in",
    "EXIT_INTERVIEW_SUBMIT": "Employee handed back",
    "EXIT_INTERVIEW_UNLOCK": "Opened HR's part of",
    "EXIT_INTERVIEW_HR_SAVE": "Saved HR's part of",
    "EXIT_INTERVIEW_FINALISE": "Finalised",
    "EXIT_INTERVIEW_REOPEN": "Reopened",
    "EXIT_INTERVIEW_CANCEL": "Cancelled",
    "EXIT_INTERVIEW_PDF": "Printed",
}

# Interview flow steps on a candidate (described from the stage before and the response after)
CANDIDATE_FLOW_ACTIONS = frozenset({"ALLOCATE", "ROUND_SAVE", "ROUND_DECISION", "FINAL_DECISION", "REJECT"})

FAILED_VERBS = {
    "CREATE": "Failed to create",
    "BULK_CREATE": "Failed to bulk create",
    "UPDATE": "Failed to update",
    "DELETE": "Failed to delete",
    "DEACTIVATE": "Failed to deactivate",
    "ABSCOND": "Failed to mark as absconded",
    "ACTIVATE": "Failed to activate",
    "ROLE_ASSIGN": "Failed to change role of",
    "PASSWORD_RESET": "Failed to reset password for",
    "PASSWORD_CHANGE": "Failed to change own password",
    "PERMISSION_CHANGE": "Failed to change permissions of",
    "MEMBER_ADD": "Failed to add",
    "MEMBER_UPDATE": "Failed to update",
    "MEMBER_REMOVE": "Failed to remove",
    "CACHE_CLEAR": "Failed to clear permission caches",
    "LETTER_PDF": "Failed to print",
    "EXIT_RECORD": "Failed to record the resignation of",
    "EXIT_UPDATE": "Failed to change the resignation dates of",
    "EXIT_WITHDRAW": "Failed to withdraw the resignation of",
    "EXIT_INTERVIEW_SAVE": "Failed to save the employee's answers in",
    "EXIT_INTERVIEW_SUBMIT": "Failed to hand back",
    "EXIT_INTERVIEW_UNLOCK": "Failed to open HR's part of",
    "EXIT_INTERVIEW_HR_SAVE": "Failed to save HR's part of",
    "EXIT_INTERVIEW_FINALISE": "Failed to finalise",
    "EXIT_INTERVIEW_REOPEN": "Failed to reopen",
    "EXIT_INTERVIEW_CANCEL": "Failed to cancel",
    "EXIT_INTERVIEW_PDF": "Failed to print",
}

ENTITY_LABELS = {
    "user": "staff member",
    "team": "team",
    "team_member": "team member",
    "department": "department",
    "role": "role",
    "employee": "employee",
    "candidate": "walk-in candidate",
    "employee_profile": "employee record",
    "letter": "letter",
    "exit_interview": "exit interview",
}

# Fields that are never copied into the audit trail (personal / salary / interview content).
# The log still records WHICH of them changed, just not their values.
CANDIDATE_PRIVATE_FIELDS = frozenset({
    "phone", "expected_salary", "previous_salary", "approved_salary", "reason_for_leaving",
    "experience", "review", "overall_feedback", "remarks", "note", "reason", "final_notes",
})
EMPLOYEE_PRIVATE_FIELDS = frozenset({"contact_number", "alt_contact_number", "company_phone", "gender", "current_ctc"})
LETTER_PRIVATE_FIELDS = frozenset({"annual_amount"})
ASSET_PRIVATE_FIELDS = frozenset({"mobile_number", "sim_number"})
# Everything the employee and HR write on the exit interview arrives under these two keys
EXIT_INTERVIEW_PRIVATE_FIELDS = frozenset({"employee", "hr", "password"})
PRIVATE_FIELDS_BY_ENTITY = {
    "candidate": CANDIDATE_PRIVATE_FIELDS,
    "employee_profile": EMPLOYEE_PRIVATE_FIELDS,
    "letter": LETTER_PRIVATE_FIELDS,
    "exit_interview": EXIT_INTERVIEW_PRIVATE_FIELDS,
    "asset_handover": ASSET_PRIVATE_FIELDS,
}
_PHONE_FIELDS = frozenset({"phone", "contact_number", "alt_contact_number", "company_phone"})


def match_route(method: str, path: str) -> Tuple[RouteRule, Dict[str, str]]:
    """Return the rule for a write request plus its path parameters."""
    for rule in ROUTE_RULES:
        if rule.method != method:
            continue
        match = rule.pattern.match(path)
        if match:
            return rule, match.groupdict()

    segments = [s for s in path.split("/") if s and s not in ("api", "admin", "v2")]
    module = segments[0].replace("-", " ").title() if segments else "System"
    fallback = RouteRule(method, re.compile(""), module, _FALLBACK_ACTIONS.get(method, method))
    return fallback, {}


# ==================== Helpers ====================

def _norm_private(value: Any) -> str:
    """Blank / None / whitespace all compare equal; everything else compares as trimmed text."""
    if value is None:
        return ""
    return str(value).strip()


def _digest(value: Any) -> str:
    return hashlib.sha256(_norm_private(value).encode("utf-8")).hexdigest()


def _private_request_value(field: str, value: Any) -> Any:
    """Bring a submitted value to the form it has in the database before fingerprinting."""
    if field in _PHONE_FIELDS and isinstance(value, str):
        try:
            from app.schemas.recruitment import normalize_phone
            return normalize_phone(value)
        except ValueError:
            return value
    return value


def _safe_error_detail(detail: Any) -> str:
    """Error text for the audit trail. Validation errors are reduced to 'field: message' so the
    submitted values (which FastAPI echoes back under 'input') are never stored."""
    if isinstance(detail, list):
        parts = []
        for item in detail:
            if isinstance(item, dict) and "msg" in item:
                loc = ".".join(str(p) for p in (item.get("loc") or []) if p != "body")
                parts.append(f"{loc}: {item['msg']}" if loc else str(item["msg"]))
            else:
                parts.append("invalid value")
        return "; ".join(parts) or "Validation error"
    return json.dumps(detail, default=str)


def _is_sensitive(key: str) -> bool:
    lowered = str(key).lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def redact(value: Any) -> Any:
    """Strip secrets and shorten very long strings (e.g. base64 images)."""
    if isinstance(value, dict):
        return {k: (REDACTED if _is_sensitive(k) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value[:200]]
    if isinstance(value, str) and len(value) > MAX_STRING_CHARS:
        return f"<{len(value)} characters>"
    return value


def _parse_json(raw: Optional[bytes]) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def _json_safe(value: Any) -> Any:
    try:
        text = json.dumps(value, default=str)
    except Exception:
        return {"unserializable": True}
    if len(text) > MAX_DETAILS_CHARS:
        return {"truncated": True, "preview": text[:MAX_DETAILS_CHARS]}
    return json.loads(text)


def _clip(value: Optional[str], length: int) -> Optional[str]:
    if value is None:
        return None
    value = str(value)
    return value if len(value) <= length else value[: length - 1] + "…"


def _decode_token(token: Optional[str]) -> Tuple[Optional[dict], bool]:
    """Decode a JWT. Returns (payload, expired). Signature is always verified."""
    if not token:
        return None, False
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]), False
    except JWTError:
        pass
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"verify_exp": False},
        )
        return payload, True
    except JWTError:
        return None, False


def _session_id(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _exp_to_datetime(exp: Any) -> Optional[datetime]:
    """JWT "exp" (seconds since epoch) -> naive UTC datetime, matching created_at columns."""
    try:
        return datetime.fromtimestamp(float(exp), tz=timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


def _iso_utc(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() + "Z" if value else None


def _expiry_description(login_at: Optional[datetime], expires_at: Optional[datetime]) -> str:
    if login_at and expires_at and expires_at > login_at:
        minutes = round((expires_at - login_at).total_seconds() / 60)
        return f"Session expired after {minutes} minutes without sign-out"
    return "Session expired without sign-out"


def _user_snapshot(user: Optional[User]) -> Optional[dict]:
    if not user:
        return None
    return {
        "user_id": user.user_id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "employee_id": user.employee_id,
        "department": user.department,
        "role": user.role,
        "phone": user.phone,
        "is_active": user.is_active,
    }


def _entity_name(entity_type: Optional[str], data: Optional[dict]) -> Optional[str]:
    if not data or not isinstance(data, dict):
        return None
    if entity_type in ("user", "self"):
        return data.get("full_name") or data.get("username")
    if entity_type == "team":
        return data.get("team_name")
    if entity_type == "department":
        return data.get("department_name")
    if entity_type == "role":
        return data.get("role")
    if entity_type == "employee":
        return data.get("name")
    if entity_type in ("candidate", "employee_profile"):
        return data.get("full_name")
    if entity_type == "letter":
        return data.get("recipient_name")
    if entity_type == "exit_interview":
        return data.get("employee_name")
    if entity_type == "team_member":
        member = data.get("member_name")
        team = data.get("team_name")
        if member and team:
            return f"{member} ({team})"
        return member or team
    return None


# ==================== Snapshots ====================

def snapshot_entity(entity_type: Optional[str], params: Dict[str, str]) -> Optional[dict]:
    """Read the current state of the entity a request is about to change."""
    if not entity_type or not params:
        return None
    db = SessionLocal()
    try:
        return _snapshot(db, entity_type, params)
    except Exception as e:
        logger.warning(f"[Audit] Snapshot failed for {entity_type}: {e}")
        return None
    finally:
        db.close()


def _snapshot(db: Session, entity_type: str, params: Dict[str, Any]) -> Optional[dict]:
    if entity_type == "user" and params.get("user_id"):
        user = db.query(User).filter(User.user_id == params["user_id"]).first()
        return _user_snapshot(user)

    if entity_type == "team" and params.get("team_id"):
        team = db.query(Team).filter(Team.team_id == params["team_id"]).first()
        if not team:
            return None
        return {
            "team_id": team.team_id,
            "team_name": team.team_name,
            "team_description": team.team_description,
            "department": team.department,
            "team_lead_id": team.team_lead_id,
            "is_active": team.is_active,
        }

    if entity_type == "team_member" and params.get("team_id"):
        team = db.query(Team).filter(Team.team_id == params["team_id"]).first()
        member_id = params.get("member_user_id")
        member = db.query(User).filter(User.user_id == member_id).first() if member_id else None
        role_in_team = None
        if team and member_id:
            for tm in team.team_members:
                if tm.user_id == member_id:
                    role_in_team = tm.role_in_team
                    break
        return {
            "team_id": params["team_id"],
            "team_name": team.team_name if team else None,
            "member_user_id": member_id,
            "member_name": (member.full_name or member.username) if member else None,
            "role_in_team": role_in_team,
        }

    if entity_type == "department" and params.get("department_id"):
        dept = db.query(Department).filter(Department.department_id == params["department_id"]).first()
        if not dept:
            return None
        return {
            "department_id": dept.department_id,
            "department_name": dept.department_name,
            "department_code": dept.department_code,
            "description": dept.description,
            "is_active": dept.is_active,
        }

    if entity_type == "role" and params.get("role"):
        role = db.query(RolePermission).filter(RolePermission.role == params["role"]).first()
        if not role:
            return None
        return {
            "role": role.role,
            "description": role.description,
            "permissions": json.loads(json.dumps(role.permissions or {})),
        }

    if entity_type == "employee" and params.get("employee_id"):
        emp = db.query(Employee).filter(Employee.id == params["employee_id"]).first()
        if not emp:
            return None
        return {
            "id": emp.id,
            "name": emp.name,
            "email": emp.email,
            "title": emp.title,
            "department": emp.department,
            "level": str(emp.level.value if hasattr(emp.level, "value") else emp.level),
            "parent_id": emp.parent_id,
            "is_active": emp.is_active,
        }

    if entity_type == "candidate" and params.get("candidate_id"):
        try:
            candidate_pk = int(params["candidate_id"])
        except (TypeError, ValueError):
            return None
        cand = db.query(Candidate).filter(Candidate.id == candidate_pk).first()
        if not cand:
            return None
        round_one = next((e for e in cand.evaluations if e.round_number == 1), None)
        private_values = {
            "phone": cand.phone,
            "expected_salary": cand.expected_salary,
            "previous_salary": cand.previous_salary,
            "approved_salary": cand.approved_salary,
            "reason_for_leaving": cand.reason_for_leaving,
            "experience": round_one.experience if round_one else None,
            "review": round_one.review if round_one else None,
            "overall_feedback": round_one.overall_feedback if round_one else None,
            "remarks": round_one.remarks if round_one else None,
            "note": round_one.note if round_one else None,
        }
        return {
            "id": cand.id,
            "reference_no": cand.reference_no,
            "full_name": cand.full_name,
            "department": cand.department,
            "position": cand.position,
            "referrer": cand.referrer,
            "languages": cand.languages or [],
            "approved_by": cand.approved_by,
            "joining_date": cand.joining_date.isoformat() if cand.joining_date else None,
            "stage": cand.stage,
            "current_round": cand.current_round,
            "assigned_to_name": cand.assigned_to_name,
            "interviewer_name": round_one.interviewer_name if round_one else None,
            "interview_date": round_one.interview_date.isoformat() if round_one and round_one.interview_date else None,
            "rating": float(round_one.rating) if round_one and round_one.rating is not None else None,
            # One-way fingerprints, used only to tell WHICH private fields changed. Removed before
            # anything is written to the audit trail, so no private value is ever stored.
            "_private_digest": {k: _digest(v) for k, v in private_values.items()},
        }

    if entity_type == "letter" and params.get("letter_id"):
        try:
            letter_pk = int(params["letter_id"])
        except (TypeError, ValueError):
            return None
        letter = db.query(EmployeeLetter).filter(EmployeeLetter.id == letter_pk).first()
        if not letter:
            return None
        return {
            "id": letter.id,
            "template_key": letter.template_key,
            "recipient_name": letter.recipient_name,
            "letter_date": letter.letter_date.isoformat() if letter.letter_date else None,
        }

    if entity_type == "exit_interview" and params.get("interview_id"):
        try:
            interview_pk = int(params["interview_id"])
        except (TypeError, ValueError):
            return None
        interview = db.query(ExitInterview).filter(ExitInterview.id == interview_pk).first()
        if not interview:
            return None
        return {
            "id": interview.id,
            "employee_name": (interview.header or {}).get("employee_name"),
            "status": interview.status,
        }

    if entity_type == "employee_profile" and params.get("profile_id"):
        try:
            profile_pk = int(params["profile_id"])
        except (TypeError, ValueError):
            return None
        profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == profile_pk).first()
        if not profile:
            return None
        private_values = {
            "contact_number": profile.contact_number,
            "alt_contact_number": profile.alt_contact_number,
            "company_phone": profile.company_phone,
            "gender": profile.gender,
            "current_ctc": profile.current_ctc,
        }
        return {
            "id": profile.id,
            "employee_id": profile.employee_id,
            "full_name": profile.full_name,
            "department": profile.department,
            "designation": profile.designation,
            "date_of_joining": profile.date_of_joining.isoformat() if profile.date_of_joining else None,
            "languages": profile.languages or [],
            "is_active": bool(profile.is_active),
            "_private_digest": {k: _digest(v) for k, v in private_values.items()},
        }

    return None


# ==================== Entry building ====================

def _permission_changes(before_perms: dict, rule_path: str, req: Any, resp: Any) -> List[dict]:
    """List every permission cell whose value changed."""
    before_perms = before_perms or {}
    new_values: List[Tuple[str, str, Any]] = []

    if isinstance(req, dict) and isinstance(req.get("updates"), list):
        for u in req["updates"]:
            if isinstance(u, dict) and u.get("module") and u.get("action"):
                new_values.append((u["module"], u["action"], bool(u.get("value", False))))
    elif rule_path.endswith("/toggle") and isinstance(req, dict) and req.get("module"):
        new_state = resp.get("new_state") if isinstance(resp, dict) else None
        if new_state is None:
            old = bool(before_perms.get(req["module"], {}).get(req.get("action"), False))
            new_state = not old
        new_values.append((req["module"], req.get("action"), bool(new_state)))
    else:
        perms = req.get("permissions") if isinstance(req, dict) and isinstance(req.get("permissions"), dict) else req
        if isinstance(perms, dict):
            for module, actions in perms.items():
                if isinstance(actions, dict):
                    for action, value in actions.items():
                        new_values.append((module, action, bool(value)))

    changes = []
    for module, action, new in new_values:
        old = bool((before_perms.get(module) or {}).get(action, False))
        if old != new:
            changes.append({"module": module, "action": action, "old": old, "new": new})
    return changes


def _field_changes(before: Optional[dict], req: Any) -> Dict[str, dict]:
    if not isinstance(req, dict):
        return {}
    changes = {}
    for key, new in req.items():
        if _is_sensitive(key):
            continue
        old = before.get(key) if isinstance(before, dict) else None
        if isinstance(before, dict) and key in before and old == new:
            continue
        if isinstance(before, dict) and key in before:
            changes[key] = {"old": redact(old), "new": redact(new)}
        else:
            changes[key] = {"new": redact(new)}
    return changes


def _created_id(entity_type: Optional[str], resp: Any) -> Optional[str]:
    if not isinstance(resp, dict):
        return None
    candidates = [resp, resp.get("user"), resp.get("team"), resp.get("department"), resp.get("role"), resp.get("data")]
    keys = {
        "user": ("user_id",),
        "team": ("team_id",),
        "department": ("department_id",),
        "role": ("role",),
        "employee": ("id",),
    }.get(entity_type or "", ("id",))
    for obj in candidates:
        if isinstance(obj, dict):
            for key in keys:
                if obj.get(key):
                    return str(obj[key])
    return None


def _created_name(entity_type: Optional[str], req: Any, resp: Any) -> Optional[str]:
    for source in (resp, (resp or {}).get("user") if isinstance(resp, dict) else None,
                   (resp or {}).get("role") if isinstance(resp, dict) else None, req):
        name = _entity_name(entity_type, source if isinstance(source, dict) else None)
        if name:
            return name
    return None


def _describe(action: str, entity_type: Optional[str], name: Optional[str], extra: str = "", failed: bool = False) -> str:
    verbs = FAILED_VERBS if failed else ACTION_VERBS
    verb = verbs.get(action, action.replace("_", " ").title())
    label = ENTITY_LABELS.get(entity_type or "", "")
    if action in ("CACHE_CLEAR", "PASSWORD_CHANGE"):
        return verb
    target = f"{label} '{name}'" if name else label or "record"
    if action == "MEMBER_ADD":
        target = f"'{name}' to team" if name else "member to team"
    elif action == "MEMBER_REMOVE":
        target = f"'{name}' from team" if name else "member from team"
    return f"{verb} {target}{extra}".strip()


def _candidate_flow(action: str, name: Optional[str], before: Any, req: Any, resp: Any,
                    success: bool, details: Dict[str, Any]) -> str:
    """Description + details for an interview-flow step. Private values never reach here."""
    target = f"walk-in candidate '{name}'" if name else "walk-in candidate"
    before = before if isinstance(before, dict) else {}
    req = req if isinstance(req, dict) else {}
    after = resp if success and isinstance(resp, dict) else {}
    old_stage, new_stage = before.get("stage"), after.get("stage")
    round_no = before.get("current_round")
    assignee = after.get("assigned_to_name")
    decision = req.get("decision")

    if decision:
        details["decision"] = decision
    if success and old_stage != new_stage:
        details["changes"] = {"stage": {"old": old_stage, "new": new_stage}}
    if success and assignee and action in ("ALLOCATE", "ROUND_DECISION"):
        details["allocated_to"] = assignee

    if not success:
        return {
            "ALLOCATE": f"Failed to allocate {target}",
            "ROUND_SAVE": f"Failed to save round notes for {target}",
            "ROUND_DECISION": f"Failed to record the round decision for {target}",
            "FINAL_DECISION": f"Failed to record the final HR discussion for {target}",
            "REJECT": f"Failed to reject {target}",
        }[action]
    if action == "ALLOCATE":
        return f"Allocated round {after.get('current_round')} of {target} to '{assignee}'"
    if action == "ROUND_SAVE":
        return f"Saved round {round_no} notes for {target}"
    if action == "ROUND_DECISION":
        if decision == "final":
            return f"Round {round_no}: sent {target} to the final HR discussion"
        if decision == "next":
            return f"Round {round_no}: allocated round {after.get('current_round')} of {target} to '{assignee}'"
        return f"Round {round_no}: rejected {target}"
    if action == "FINAL_DECISION":
        if decision == "select":
            return f"Final HR discussion: selected {target}"
        if decision == "reject":
            return f"Final HR discussion: rejected {target}"
        return f"Saved the final HR discussion for {target}"
    return f"Rejected {target}"


def build_entry(ctx: dict) -> dict:
    rule: RouteRule = ctx["rule"]
    params: Dict[str, str] = ctx.get("params") or {}
    status_code: int = ctx.get("status_code") or 500
    success = 200 <= status_code < 400
    failed = not success
    req = _parse_json(ctx.get("request_body"))
    resp = _parse_json(ctx.get("response_body"))
    before = ctx.get("before")
    error_detail = resp.get("detail") if isinstance(resp, dict) and not success else None
    if error_detail is not None and not isinstance(error_detail, str):
        error_detail = _safe_error_detail(error_detail)

    action = rule.action
    entity_type = rule.entity_type
    entity_id: Optional[str] = None
    entity_name: Optional[str] = None
    details: Dict[str, Any] = {}
    description = ""
    session_op: Optional[dict] = None

    # Candidate records: keep personal, salary and interview-note values out of the audit trail.
    # Record only the NAMES of the private fields that were provided / changed.
    private_fields = PRIVATE_FIELDS_BY_ENTITY.get(entity_type or "")
    if entity_type == "letter" and isinstance(req, dict) and isinstance(req.get("fields"), dict):
        # The letter's details arrive nested under "fields"; bring them up so the amount is recognised
        req = {**{k: v for k, v in req.items() if k != "fields"}, **req["fields"]}
    before_digest: Dict[str, str] = {}
    if private_fields is not None and isinstance(before, dict):
        # The fingerprints are used below to find what changed, and never stored
        before = dict(before)
        before_digest = before.pop("_private_digest", None) or {}
    if private_fields is not None and isinstance(req, dict):
        sent = {k: v for k, v in req.items() if k in private_fields}
        if action == "UPDATE" and before_digest:
            touched = sorted(
                k for k, v in sent.items()
                if _digest(_private_request_value(k, v)) != before_digest.get(k)
            )
            if touched:
                details["private_fields_changed"] = touched
        else:
            touched = sorted(k for k, v in sent.items() if _norm_private(v))
            if touched:
                details["private_fields_provided"] = touched
        req = {k: v for k, v in req.items() if k not in private_fields}

    payload, token_expired = _decode_token(ctx.get("token"))
    actor = None
    db = SessionLocal()
    try:
        if payload and payload.get("sub"):
            actor = _user_snapshot(db.query(User).filter(User.user_id == payload["sub"]).first())
            if not actor:
                actor = {"user_id": payload["sub"]}

        # ---------- Authentication ----------
        if action == "LOGIN":
            attempted = req.get("username") if isinstance(req, dict) else None
            if success and isinstance(resp, dict) and isinstance(resp.get("user"), dict):
                u = resp["user"]
                actor = {k: u.get(k) for k in ("user_id", "username", "full_name", "role")}
                description = "Logged in"
                issued = resp.get("access_token")
                issued_payload, _ = _decode_token(issued)
                expires_at = _exp_to_datetime((issued_payload or {}).get("exp"))
                if issued and expires_at:
                    session_op = {"op": "open", "session_id": _session_id(issued), "expires_at": expires_at}
                    details["session_expires_at"] = _iso_utc(expires_at)
            elif status_code == 429:
                action = "LOGIN_BLOCKED"
                found = db.query(User).filter(User.username == attempted).first() if attempted else None
                actor = _user_snapshot(found) or {"username": _clip(attempted, 100)}
                description = f"Blocked brute-force login attempt for '{attempted}'" if attempted else "Blocked brute-force login attempt"
            else:
                action = "LOGIN_FAILED"
                found = db.query(User).filter(User.username == attempted).first() if attempted else None
                actor = _user_snapshot(found) or {"username": _clip(attempted, 100)}
                description = f"Failed login attempt for '{attempted}'" if attempted else "Failed login attempt"
            entity_type = "self"
            entity_id = (actor or {}).get("user_id")
            entity_name = (actor or {}).get("full_name") or (actor or {}).get("username")

        elif action == "LOGOUT":
            if not payload:
                description = "Logout without a valid session"
            elif token_expired:
                action = "SESSION_EXPIRED"
                description = "Session expired without sign-out"
            else:
                description = "Logged out"
            if payload:
                session_op = {
                    "op": "close",
                    "session_id": _session_id(ctx["token"]),
                    "reason": "expired" if token_expired else "logout",
                    "expires_at": _exp_to_datetime(payload.get("exp")),
                }
            entity_type = "self"
            entity_id = (actor or {}).get("user_id")
            entity_name = (actor or {}).get("full_name") or (actor or {}).get("username")

        elif action == "PASSWORD_CHANGE":
            entity_type = "self"
            entity_id = (actor or {}).get("user_id")
            entity_name = (actor or {}).get("full_name") or (actor or {}).get("username")
            description = _describe(action, entity_type, None, failed=failed)

        # ---------- Everything else ----------
        else:
            entity_id = (
                params.get("member_user_id")
                or params.get("user_id")
                or params.get("team_id")
                or params.get("department_id")
                or params.get("role")
                or params.get("employee_id")
                or params.get("candidate_id")
                or params.get("profile_id")
                or params.get("letter_id")
                or params.get("interview_id")
            )
            entity_name = _entity_name(entity_type, before)

            if action in ("CREATE", "BULK_CREATE"):
                entity_id = entity_id or _created_id(entity_type, resp)
                entity_name = entity_name or _created_name(entity_type, req, resp)
                details["data"] = redact(req)
                description = _describe(action, entity_type, entity_name, failed=failed)

            elif action == "MEMBER_ADD":
                member_id = req.get("user_id") if isinstance(req, dict) else None
                member = db.query(User).filter(User.user_id == member_id).first() if member_id else None
                member_name = (member.full_name or member.username) if member else member_id
                team_name = (before or {}).get("team_name")
                entity_id = member_id or entity_id
                entity_name = f"{member_name} ({team_name})" if team_name else member_name
                details["data"] = redact(req)
                description = _describe(action, entity_type, member_name, failed=failed) + (f" '{team_name}'" if team_name else "")

            elif action == "MEMBER_REMOVE":
                member_name = (before or {}).get("member_name") or entity_id
                team_name = (before or {}).get("team_name")
                details["removed" if success else "target"] = redact(before)
                description = _describe(action, entity_type, member_name, failed=failed) + (f" '{team_name}'" if team_name else "")

            elif action == "PERMISSION_CHANGE":
                changes = _permission_changes((before or {}).get("permissions"), ctx.get("path", ""), req, resp)
                entity_name = entity_name or params.get("role")
                details["changes" if success else "requested_changes"] = changes
                if failed:
                    extra = ""
                elif not changes:
                    extra = " (no effective change)"
                elif len(changes) <= 3:
                    extra = ": " + ", ".join(
                        f"{c['module']}.{c['action']} {'granted' if c['new'] else 'revoked'}" for c in changes
                    )
                else:
                    extra = f": {len(changes)} permissions changed"
                description = _describe(action, entity_type, entity_name, extra, failed=failed)

            elif action == "ROLE_ASSIGN":
                new_role = req.get("role") if isinstance(req, dict) else None
                old_role = (before or {}).get("role")
                details["changes" if success else "requested_changes"] = {"role": {"old": old_role, "new": new_role}}
                description = _describe(action, entity_type, entity_name or entity_id, failed=failed) + (
                    f" to '{new_role}'" if failed else f" from '{old_role}' to '{new_role}'"
                )

            elif action == "PASSWORD_RESET":
                description = _describe(action, entity_type, entity_name or entity_id, failed=failed)

            elif action in CANDIDATE_FLOW_ACTIONS:
                description = _candidate_flow(action, entity_name, before, req, resp, success, details)

            elif action == "EXPORT":
                report = req.get("report") if isinstance(req, dict) else None
                month = req.get("month") if isinstance(req, dict) else None
                label = {"recruitment": "recruitment summary", "onboarding": "department-wise onboarding"}.get(report)
                what = f"the {label} report" if label else "an unknown report"
                details["data"] = {"report": _clip(report, 30), "month": _clip(month, 10)}
                entity_type = "report"
                entity_name = f"{label or 'unknown'} {month or ''}".strip()
                description = f"{'Failed to export' if failed else 'Exported'} {what}" + (f" for {month}" if month else "")

            elif action in ("UPDATE", "MEMBER_UPDATE"):
                changes = _field_changes(before, req)
                details["changes" if success else "requested_changes"] = changes
                extra = f" ({', '.join(changes.keys())})" if changes else ""
                description = _describe(action, entity_type, entity_name or entity_id, extra, failed=failed)

            elif action == "DELETE":
                details["deleted" if success else "target"] = redact(before)
                if isinstance(req, dict) and req.get("reason"):
                    details["reason"] = _clip(req["reason"], 500)
                description = _describe(action, entity_type, entity_name or entity_id, failed=failed)

            else:
                if req is not None:
                    details["data"] = redact(req)
                description = _describe(action, entity_type, entity_name or entity_id, failed=failed)
    finally:
        db.close()

    if token_expired and action != "SESSION_EXPIRED":
        details["token_expired"] = True
    if failed:
        details["error"] = error_detail or f"HTTP {status_code}"
        if error_detail:
            description = f"{description} - {error_detail}"

    actor = actor or {}
    return {
        "created_at": ctx.get("started_at") or datetime.utcnow(),
        "user_id": _clip(actor.get("user_id"), 50),
        "username": _clip(actor.get("username"), 100),
        "full_name": _clip(actor.get("full_name"), 255),
        "role": _clip(actor.get("role"), 100),
        "action": action,
        "module": rule.module,
        "entity_type": entity_type,
        "entity_id": _clip(entity_id, 100),
        "entity_name": _clip(entity_name, 255),
        "description": _clip(description, 500),
        "details": _json_safe(details) if details else None,
        "method": ctx.get("method"),
        "path": _clip(ctx.get("path"), 500),
        "status_code": status_code,
        "success": success,
        "duration_ms": ctx.get("duration_ms"),
        "ip_address": _clip(ctx.get("ip_address"), 64),
        "user_agent": _clip(ctx.get("user_agent"), 500),
        "_session": session_op,
    }


def _apply_session_op(db: Session, op: dict, entry: dict) -> bool:
    """Open or close the login session. Returns False when the entry would be a duplicate."""
    if op["op"] == "open":
        db.merge(UserSession(
            session_id=op["session_id"],
            user_id=entry.get("user_id"),
            username=entry.get("username"),
            full_name=entry.get("full_name"),
            role=entry.get("role"),
            login_at=entry["created_at"],
            expires_at=op["expires_at"],
            ip_address=entry.get("ip_address"),
            user_agent=entry.get("user_agent"),
        ))
        return True

    session = db.query(UserSession).filter(UserSession.session_id == op["session_id"]).first()
    if session is None:
        # Logged in before session tracking existed - still record the logout
        return True
    if session.ended_at is not None:
        # Already closed (e.g. the expiry sweeper got there first)
        return False

    expired = op["reason"] == "expired"
    ended_at = session.expires_at if expired else entry["created_at"]
    closed = (
        db.query(UserSession)
        .filter(UserSession.session_id == session.session_id, UserSession.ended_at.is_(None))
        .update({"ended_at": ended_at, "end_reason": op["reason"]}, synchronize_session=False)
    )
    if closed != 1:
        return False

    details = entry.get("details") or {}
    details.update({"login_at": _iso_utc(session.login_at), "session_ended_at": _iso_utc(ended_at)})
    entry["details"] = details
    if expired:
        entry["created_at"] = session.expires_at
        entry["description"] = _expiry_description(session.login_at, session.expires_at)
    return True


def _store(ctx: dict) -> None:
    try:
        entry = build_entry(ctx)
    except Exception as e:
        logger.error(f"[Audit] Could not build entry for {ctx.get('method')} {ctx.get('path')}: {e}")
        return
    session_op = entry.pop("_session", None)
    db = SessionLocal()
    try:
        if session_op and not _apply_session_op(db, session_op, entry):
            db.commit()
            return
        db.add(AuditLog(**entry))
        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"[Audit] Could not save entry for {ctx.get('method')} {ctx.get('path')}: {e}")
    finally:
        db.close()


def record_async(ctx: dict) -> None:
    """Queue an entry for writing on the audit thread pool (fire and forget)."""
    try:
        _executor.submit(_store, ctx)
    except Exception as e:
        logger.error(f"[Audit] Could not queue entry: {e}")


# ==================== Session expiry sweeper ====================

SWEEP_INTERVAL_SECONDS = 60
_sweeper_stop = threading.Event()
_sweeper_thread: Optional[threading.Thread] = None


def sweep_expired_sessions(now: Optional[datetime] = None) -> int:
    """Close every session whose token expired without a logout. Returns how many were closed."""
    now = now or datetime.utcnow()
    closed_count = 0
    db = SessionLocal()
    try:
        due = (
            db.query(UserSession)
            .filter(UserSession.ended_at.is_(None), UserSession.expires_at <= now)
            .order_by(UserSession.expires_at)
            .limit(500)
            .all()
        )
        for session in due:
            closed = (
                db.query(UserSession)
                .filter(UserSession.session_id == session.session_id, UserSession.ended_at.is_(None))
                .update({"ended_at": session.expires_at, "end_reason": "expired"}, synchronize_session=False)
            )
            if closed != 1:
                db.commit()
                continue
            db.add(AuditLog(
                created_at=session.expires_at,
                user_id=session.user_id,
                username=session.username,
                full_name=session.full_name,
                role=session.role,
                action="SESSION_EXPIRED",
                module="Authentication",
                entity_type="self",
                entity_id=session.user_id,
                entity_name=session.full_name or session.username,
                description=_expiry_description(session.login_at, session.expires_at),
                details={
                    "login_at": _iso_utc(session.login_at),
                    "session_ended_at": _iso_utc(session.expires_at),
                    "closed_by": "automatic expiry check",
                },
                success=True,
                ip_address=session.ip_address,
                user_agent=session.user_agent,
            ))
            db.commit()
            closed_count += 1
    except Exception as e:
        db.rollback()
        logger.error(f"[Audit] Session sweep failed: {e}")
    finally:
        db.close()
    return closed_count


def _sweeper_loop() -> None:
    while True:
        sweep_expired_sessions()
        if _sweeper_stop.wait(SWEEP_INTERVAL_SECONDS):
            return


def start_session_sweeper() -> None:
    global _sweeper_thread
    if _sweeper_thread and _sweeper_thread.is_alive():
        return
    _sweeper_stop.clear()
    _sweeper_thread = threading.Thread(target=_sweeper_loop, name="audit-session-sweeper", daemon=True)
    _sweeper_thread.start()


def stop_session_sweeper() -> None:
    _sweeper_stop.set()


# ==================== Queries ====================

def query_logs(
    db: Session,
    search: Optional[str] = None,
    action: Optional[str] = None,
    module: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    q = db.query(AuditLog)

    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(or_(
            AuditLog.username.ilike(term),
            AuditLog.full_name.ilike(term),
            AuditLog.entity_name.ilike(term),
            AuditLog.description.ilike(term),
        ))
    if action and action.strip():
        q = q.filter(AuditLog.action == action.strip())
    if module and module.strip():
        q = q.filter(AuditLog.module == module.strip())
    if status == "success":
        q = q.filter(AuditLog.success.is_(True))
    elif status == "failed":
        q = q.filter(AuditLog.success.is_(False))
    if date_from:
        q = q.filter(AuditLog.created_at >= _parse_date(date_from))
    if date_to:
        q = q.filter(AuditLog.created_at < _parse_date(date_to, end_of_day=True))

    total = q.count()
    items = (
        q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(max(offset, 0))
        .limit(min(max(limit, 1), 500))
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [item.to_dict() for item in items],
    }


def _parse_date(value: str, end_of_day: bool = False) -> datetime:
    """Accept ISO datetimes ("...Z" included) or plain YYYY-MM-DD dates."""
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is not None:
        parsed = (parsed - parsed.utcoffset()).replace(tzinfo=None)
    if end_of_day and len(value.strip()) == 10:
        parsed = parsed + timedelta(days=1)
    return parsed


def filter_options(db: Session) -> Dict[str, List[str]]:
    actions = [row[0] for row in db.query(AuditLog.action).distinct().all() if row[0]]
    modules = [row[0] for row in db.query(AuditLog.module).distinct().all() if row[0]]
    return {"actions": sorted(actions), "modules": sorted(modules)}
