"""
Pydantic schemas for the Organization Tree.
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


def _blank_to_none(value):
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


class EmployeeCreate(BaseModel):
    # The Employee Directory person being placed on the tree. Required: nobody is typed in by hand.
    # Name, phone and department are copied from that record (any sent here are ignored).
    profile_id: Optional[int] = None
    name: Optional[str] = Field(None, max_length=100)
    # Optional at every level
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=20)
    # Defaults to the person's designation in the directory
    title: Optional[str] = Field(None, max_length=100)
    level: str = Field(..., pattern="^(CEO|EXECUTIVE|MANAGER|TEAM_LEAD|MEMBER)$")
    parent_id: Optional[str] = None
    department: Optional[str] = Field(None, max_length=100)
    # Required when level is TEAM_LEAD: the team (from Team Management) this person leads.
    # The team name comes from it, so any team_name sent here is ignored.
    team_id: Optional[str] = Field(None, max_length=36)
    team_name: Optional[str] = Field(None, max_length=100)

    @field_validator("email", "phone", "department", "team_name", "parent_id", "team_id", mode="before")
    @classmethod
    def empty_as_none(cls, value):
        return _blank_to_none(value)


class EmployeeUpdate(BaseModel):
    # Move this person under someone else (same level rules as when adding)
    parent_id: Optional[str] = None
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=20)
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    department: Optional[str] = Field(None, max_length=100)
    team_name: Optional[str] = Field(None, max_length=100)
    is_active: Optional[bool] = None

    @field_validator("email", "phone", "department", "team_name", "parent_id", mode="before")
    @classmethod
    def empty_as_none(cls, value):
        return _blank_to_none(value)


class EmployeeResponse(BaseModel):
    id: str
    profile_id: Optional[int] = None
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    title: str
    level: str
    parent_id: Optional[str] = None
    department: Optional[str] = None
    team_name: Optional[str] = None
    is_active: bool
    has_photo: bool = False
    photo_url: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class EmployeeNode(EmployeeResponse):
    """A person in the tree, with their direct reports."""
    children: List["EmployeeNode"] = []


EmployeeNode.model_rebuild()


class EmployeeHierarchy(BaseModel):
    ceo: Optional[EmployeeNode] = None
    total: int = 0
    storage: str = "local"  # "s3" | "local" — so the UI can show a quiet note if needed
    access: dict


class BulkEmployeeCreateRequest(BaseModel):
    employees: List[EmployeeCreate] = Field(..., min_length=1)


class EmployeeSearchResponse(BaseModel):
    total_results: int
    employees: List[EmployeeResponse]
