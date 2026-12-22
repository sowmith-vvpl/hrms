"""
Ops / Tech dual universe.

Every hiring and people record is tagged with a business_unit. Users get access through the
`businessUnit` special-permission toggles (operations / tech) — not by role name. The active
universe for a request comes from the X-Business-Unit header, constrained to what the role allows.
"""

from typing import Optional, Set, Tuple

from fastapi import Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.special_permissions import BUSINESS_UNIT_MODULE
from app.models.user import User
from app.services.permission_service import PermissionService

OPERATIONS = "operations"
TECH = "tech"
BOTH = "both"
VALID_UNITS: Tuple[str, ...] = (OPERATIONS, TECH)
# Departments may be Ops-only, Tech-only, or shared across both universes
DEPARTMENT_UNITS: Tuple[str, ...] = (OPERATIONS, TECH, BOTH)
BUSINESS_UNIT_HEADER = "X-Business-Unit"
DEFAULT_UNIT = OPERATIONS

UNIT_LABELS = {
    OPERATIONS: "Operations",
    TECH: "Tech",
    BOTH: "Both",
}


def normalize_unit(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    key = str(value).strip().lower()
    return key if key in VALID_UNITS else None


def normalize_department_unit(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    key = str(value).strip().lower()
    return key if key in DEPARTMENT_UNITS else None


def department_visible_in_unit(dept_unit: Optional[str], active_unit: Optional[str]) -> bool:
    """True when a department tagged ops/tech/both belongs in the active universe list."""
    active = normalize_unit(active_unit)
    if not active:
        return True
    tagged = normalize_department_unit(dept_unit) or DEFAULT_UNIT
    return tagged == BOTH or tagged == active


def unit_access(db: Session, role: Optional[str]) -> Set[str]:
    """Which universes this role may enter."""
    if not role:
        return set()
    allowed: Set[str] = set()
    if PermissionService.check_permission(db, role, BUSINESS_UNIT_MODULE, OPERATIONS):
        allowed.add(OPERATIONS)
    if PermissionService.check_permission(db, role, BUSINESS_UNIT_MODULE, TECH):
        allowed.add(TECH)
    return allowed


def resolve_unit(db: Session, user: User, requested: Optional[str] = None) -> Optional[str]:
    """
    Active universe for this request.
    Returns None when the role has neither toggle (caller should 403 on scoped routes).
    """
    allowed = unit_access(db, user.role)
    if not allowed:
        return None
    want = normalize_unit(requested)
    if want and want in allowed:
        return want
    if OPERATIONS in allowed and TECH not in allowed:
        return OPERATIONS
    if TECH in allowed and OPERATIONS not in allowed:
        return TECH
    # Both granted — prefer requested if valid, else Ops
    return want if want in allowed else OPERATIONS


def require_business_unit(
    x_business_unit: Optional[str] = Header(None, alias=BUSINESS_UNIT_HEADER),
):
    """FastAPI dependency factory is not used directly — see get_active_business_unit."""
    return x_business_unit


def get_active_business_unit(
    db: Session,
    user: User,
    x_business_unit: Optional[str] = None,
    *,
    required: bool = True,
) -> Optional[str]:
    unit = resolve_unit(db, user, x_business_unit)
    if required and unit is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role has no Operations or Tech access. Ask an admin to enable a Business Unit permission.",
        )
    return unit


def assert_same_unit(record_unit: Optional[str], active: str) -> None:
    """404-style hide when a record belongs to the other universe."""
    tagged = normalize_unit(record_unit) or DEFAULT_UNIT
    if tagged != active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
