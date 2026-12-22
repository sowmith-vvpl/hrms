"""
Organization Tree API.

Hierarchy: CEO → Executive → Manager → Team Lead (with team name) → Members.
Photos: uploaded here, stored in S3 (or local uploads); MySQL keeps only the object key.

Permissions (module organizationTree):
  view / create / edit / delete
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import require_permission
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.employee import (
    BulkEmployeeCreateRequest,
    EmployeeCreate,
    EmployeeUpdate,
)
from app.services import storage_service as storage
from app.services.employee_service import EmployeeService, public
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)
router = APIRouter()
MODULE = "organizationTree"


def _access(db: Session, user: User) -> dict:
    def has(action: str) -> bool:
        return PermissionService.check_permission(db, user.role, MODULE, action)

    return {
        "view": has("view"),
        "create": has("create"),
        "edit": has("edit"),
        "delete": has("delete"),
    }


def _require_view(db: Session, user: User) -> None:
    if not PermissionService.check_permission(db, user.role, MODULE, "view"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to view the organization tree")


# ── Read ──────────────────────────────────────────────────────────────────────

@router.get("/tree")
@router.get("/hierarchy")
def get_organization_hierarchy(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "view")),
):
    """Full tree from the CEO down — shared for Ops and Tech."""
    try:
        data = EmployeeService.get_organization_hierarchy(db)
        data["access"] = _access(db, current_user)
        return data
    except Exception as e:
        logger.error(f"Error fetching hierarchy: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch organization hierarchy",
        )


@router.get("/employees")
@router.get("/")
def get_all_employees(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "view")),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    level: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    is_active: bool = Query(True),
):
    try:
        employees, total = EmployeeService.get_all_employees(
            db, skip=skip, limit=limit, level=level, department=department, is_active=is_active
        )
        return {
            "total": total,
            "skip": skip,
            "limit": limit,
            "employees": [public(emp) for emp in employees],
        }
    except Exception as e:
        logger.error(f"Error fetching employees: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch organization people",
        )


@router.get("/search")
def search_employees(
    query: str = Query(..., min_length=1),
    level: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "view")),
):
    try:
        results = EmployeeService.search_employees(db, query_str=query, level=level, department=department)
        return {"total_results": len(results), "employees": [public(emp) for emp in results]}
    except Exception as e:
        logger.error(f"Error searching employees: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search the organization tree",
        )


@router.get("/departments")
def get_departments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "view")),
):
    try:
        return {"departments": EmployeeService.get_departments(db)}
    except Exception as e:
        logger.error(f"Error fetching departments: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch departments",
        )


@router.get("/candidates")
def get_candidates(
    search: Optional[str] = Query(None, max_length=100),
    for_lead: bool = Query(False, description="Adding a team lead: people already on the tree are offered too"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "create")),
):
    """Employee Directory people who can still be added to the tree. Nobody else can be."""
    try:
        return {"candidates": EmployeeService.candidates(db, search, for_lead=for_lead)}
    except Exception as e:
        logger.error(f"Error fetching tree candidates: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch people from the Employee Directory",
        )


@router.get("/teams")
def get_available_teams(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "create")),
):
    """Team Management teams that still need a team lead on the tree."""
    try:
        return {"teams": EmployeeService.teams_available(db)}
    except Exception as e:
        logger.error(f"Error fetching teams: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch teams from Team Management",
        )


@router.get("/photos/{employee_id}/{file_name}")
def get_photo(
    employee_id: str,
    file_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream a person's photo (from S3 or local). Tree responses point here so opening
    the tree does not sign every image up front."""
    _require_view(db, current_user)
    key = f"org-photos/{employee_id}/{file_name}"
    data, content_type = storage.read_bytes(key)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=600"},
    )


@router.get("/employees/{employee_id}")
@router.get("/{employee_id}")
def get_employee(
    employee_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "view")),
):
    try:
        employee = EmployeeService.get_employee_by_id(db, employee_id)
        if not employee:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")
        return public(employee)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching employee {employee_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch person",
        )


@router.get("/employees/{employee_id}/subordinates")
@router.get("/{employee_id}/subordinates")
def get_employee_subordinates(
    employee_id: str,
    recursive: bool = Query(True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "view")),
):
    try:
        employee = EmployeeService.get_employee_by_id(db, employee_id)
        if not employee:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")
        subordinates = EmployeeService.get_subordinates(db, employee_id, recursive=recursive)
        return {
            "parent": public(employee),
            "subordinates": [public(emp) for emp in subordinates],
            "count": len(subordinates),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching subordinates: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch people under this person",
        )


# ── Write ─────────────────────────────────────────────────────────────────────

@router.post("/employees", status_code=status.HTTP_201_CREATED)
@router.post("/", status_code=status.HTTP_201_CREATED)
def create_employee(
    employee_data: EmployeeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "create")),
):
    try:
        if employee_data.level not in ("CEO", "EXECUTIVE"):
            raise ValueError(
                "Team leads and members are added automatically from Manage Departments and the Employee Directory"
            )
        employee = EmployeeService.create_employee(db, employee_data)
        return public(employee)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating employee: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add this person",
        )


@router.post("/bulk", status_code=status.HTTP_201_CREATED)
def create_bulk_employees(
    request: BulkEmployeeCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "create")),
):
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="The tree is built automatically from Manage Departments and the Employee Directory",
    )
    try:
        created = EmployeeService.bulk_create_employees(db, request.employees)
        return {"created_count": len(created), "employees": [public(emp) for emp in created]}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error in bulk create: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add these people",
        )


@router.put("/employees/{employee_id}")
@router.put("/{employee_id}")
def update_employee(
    employee_id: str,
    employee_data: EmployeeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "edit")),
):
    try:
        updated = EmployeeService.update_employee(db, employee_id, employee_data)
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")
        return public(updated)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating employee: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update this person",
        )


@router.post("/employees/{employee_id}/photo")
async def upload_photo(
    employee_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "edit")),
):
    """Upload or replace a person's photo. Every level may have one."""
    try:
        data = await file.read(storage.MAX_BYTES + 1)
        updated = EmployeeService.set_photo(db, employee_id, data, file.content_type or "")
        return public(updated)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading photo: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload the photo",
        )


@router.delete("/employees/{employee_id}/photo", status_code=status.HTTP_200_OK)
def delete_photo(
    employee_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "edit")),
):
    try:
        updated = EmployeeService.clear_photo(db, employee_id)
        return public(updated)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Error removing photo: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove the photo",
        )


@router.delete("/employees/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_employee(
    employee_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(MODULE, "delete")),
):
    try:
        ok = EmployeeService.delete_employee(db, employee_id)
        if not ok:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")
        return None
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error deleting employee: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove this person",
        )
