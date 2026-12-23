"""
Authentication API Routes
Handles user registration, login, and token management
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel, EmailStr
import logging
import uuid

from app.core.database import get_db
from app.core.config import settings
from app.core.security import get_current_user, create_access_token, verify_token
from app.core.rbac import require_super_admin
from app.core.rate_limiter import login_rate_limiter
from app.models.user import User
from app.models.employee_profile import EmployeeProfile
from app.services.auth_service import AuthService
from app.services.department_service import DepartmentService


def _directory_employee_id(db: Session, employee_id: Optional[str], current: Optional[str] = None) -> str:
    """A login Employee ID must be the ID of a working directory person, unless it is the ID already saved."""
    text = (employee_id or "").strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enter the Employee ID from the Employee Directory",
        )
    if current and text.lower() == current.strip().lower():
        return current
    found = (
        db.query(EmployeeProfile)
        .filter(
            func.lower(EmployeeProfile.employee_id) == text.lower(),
            EmployeeProfile.is_active.is_(True),
        )
        .first()
    )
    if not found:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Employee ID must match a working person in the Employee Directory",
        )
    return found.employee_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ==================== Pydantic Models ====================

class UserRegisterRequest(BaseModel):
    """User registration request"""
    username: str
    email: EmailStr
    password: str
    full_name: Optional[str] = ""
    department: Optional[str] = None
    employee_id: Optional[str] = None


class UserRegisterResponse(BaseModel):
    """User registration response"""
    user_id: str
    username: str
    email: str
    full_name: Optional[str]
    phone: Optional[str]
    employee_id: Optional[str] = None
    department: Optional[str]
    role: str
    is_active: bool
    
    class Config:
        from_attributes = True


class UserLoginRequest(BaseModel):
    """User login request"""
    username: str
    password: str


class SupabaseSyncRequest(BaseModel):
    """Supabase user sync request (for frontend using Supabase Auth)"""
    email: EmailStr
    full_name: Optional[str] = None
    supabase_user_id: str  # The user ID from Supabase


class TokenResponse(BaseModel):
    """Token response"""
    access_token: str
    token_type: str = "bearer"
    user: "UserResponse"


class UserResponse(BaseModel):
    """User response (safe, no password)"""
    user_id: str
    username: str
    email: str
    full_name: Optional[str]
    phone: Optional[str]
    employee_id: Optional[str] = None
    department: Optional[str]
    role: str
    is_active: bool
    created_at: datetime
    last_login: Optional[datetime]
    
    class Config:
        from_attributes = True


class ChangePasswordRequest(BaseModel):
    """Change password request"""
    old_password: str
    new_password: str


class ResetPasswordRequest(BaseModel):
    """Admin password reset request (no old password verification)"""
    new_password: str


class AssignRoleRequest(BaseModel):
    """Assign role request"""
    role: str


class UserListResponse(BaseModel):
    """User list response"""
    total: int
    users: list[UserResponse]


class UpdateUserRequest(BaseModel):
    """Update user request"""
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    employee_id: Optional[str] = None
    username: Optional[str] = None


# ==================== Endpoints ====================

@router.post(
    "/register",
    response_model=UserRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user (Admin only)"
)
def register(
    request: UserRegisterRequest,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Register a new user
    
    Args:
        request: User registration details
    
    Returns:
        Created user information
    """
    try:
        # Validate password strength
        if len(request.password) < 6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 6 characters long"
            )
        
        department = None
        if request.department:
            try:
                department = DepartmentService.resolve_department_name(db, request.department)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        employee_id = _directory_employee_id(db, request.employee_id)

        # Create user
        user = AuthService.create_user(
            db,
            username=request.username,
            email=request.email,
            password=request.password,
            full_name=request.full_name,
            department=department,
            employee_id=employee_id,
            role="HR Executive"  # Default role for new users
        )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username, email, or employee ID already exists"
            )
        
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error registering user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error registering user"
        )


@router.get(
    "/debug",
    summary="Debug endpoint"
)
def debug_endpoint():
    """Debug endpoint to check auth service"""
    return {
        "status": "auth service ok",
        "timestamp": datetime.utcnow().isoformat()
    }


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login user and get access token"
)
def login(
    request: UserLoginRequest,
    http_request: Request,
    db: Session = Depends(get_db)
):
    """
    Authenticate user and return access token
    
    Args:
        request: Login credentials
    
    Returns:
        Access token and user information
    """
    forwarded = http_request.headers.get("x-forwarded-for", "")
    client_ip = (
        forwarded.split(",")[0].strip()
        if forwarded
        else (http_request.client.host if http_request.client else "unknown")
    )

    retry_after = login_rate_limiter.check_blocked(client_ip, request.username)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Please try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        # Authenticate user
        user = AuthService.authenticate_user(
            db,
            username=request.username,
            password=request.password
        )
        
        if not user:
            login_rate_limiter.record_failure(client_ip, request.username)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        login_rate_limiter.record_success(client_ip, request.username)
        
        # Create access token
        access_token = create_access_token(
            data={"sub": user.user_id}
        )
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": user
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Login failed: {str(e)}"
        )


@router.post(
    "/logout",
    response_model=dict,
    summary="Logout current user"
)
def logout():
    """
    Mark the end of a session.

    Tokens are stateless JWTs, so nothing is revoked server-side; the audit
    middleware records who signed out. No auth dependency on purpose, so a
    user whose token has already expired can still sign out cleanly.
    """
    return {"message": "Logged out successfully"}


@router.post(
    "/sync-supabase",
    response_model=TokenResponse,
    summary="Sync Supabase user and get backend access token"
)
def sync_supabase_user(
    request: SupabaseSyncRequest,
    db: Session = Depends(get_db)
):
    """
    Sync a Supabase-authenticated user with the backend.
    Creates or updates a local user account and returns a backend JWT token.
    
    This endpoint allows frontends using Supabase Auth to get a backend JWT
    for making API calls to this FastAPI backend.
    
    Args:
        request: Supabase user information (email, full_name, supabase_user_id)
    
    Returns:
        Access token and user information
    """
    try:
        logger.info(f"Syncing Supabase user: {request.email}")
        
        # Try to find existing user by email
        existing_user = db.query(User).filter(User.email == request.email).first()
        
        # Count total users to determine if this is the first user
        total_users = db.query(func.count(User.user_id)).scalar() or 0
        
        if existing_user:
            # Update existing user (activate if needed)
            if not existing_user.is_active:
                existing_user.is_active = True
                existing_user.last_login = datetime.utcnow()
                db.commit()
            user = existing_user
            logger.info(f"Updated existing Supabase user: {request.email}")
        else:
            # Create new user from Supabase info
            # Generate a username from email if needed
            username = request.email.split('@')[0]
            # Ensure unique username
            counter = 1
            base_username = username
            while db.query(User).filter(User.username == username).first():
                username = f"{base_username}{counter}"
                counter += 1
            
            # First user gets Super Admin role; subsequent users get HR Executive
            role = "Super Admin" if total_users == 0 else "HR Executive"
            
            user = User(
                user_id=str(uuid.uuid4()),
                username=username,
                email=request.email,
                full_name=request.full_name or request.email.split('@')[0],
                password_hash=None,  # No password for Supabase users (they auth via Supabase)
                role=role,
                is_active=True,
                created_at=datetime.utcnow(),
                last_login=datetime.utcnow(),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            logger.info(f"Created new Supabase user: {request.email} with role: {role}")
        
        # Create access token for backend use
        access_token = create_access_token(
            data={"sub": user.user_id}
        )
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": user
        }
    except Exception as e:
        logger.error(f"Error syncing Supabase user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error syncing user"
        )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user information"
)
def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """
    Get information about the current authenticated user
    
    Returns:
        Current user information
    """
    return current_user


@router.post(
    "/change-password",
    response_model=dict,
    summary="Change current user's password"
)
def change_password(
    request: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Change password for current user
    
    Args:
        request: Old and new password
    
    Returns:
        Success message
    """
    try:
        success = AuthService.change_password(
            db,
            current_user.user_id,
            request.old_password,
            request.new_password
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid old password or operation failed"
            )
        
        return {
            "message": "Password changed successfully"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error changing password: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error changing password"
        )


# ==================== Admin Endpoints ====================

@router.get(
    "/users",
    response_model=UserListResponse,
    summary="List all users (Admin only)"
)
def list_users(
    active_only: bool = True,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    List all users (Super Admin only)
    
    Args:
        active_only: Filter to active users only
    
    Returns:
        List of all users
    """
    try:
        users = AuthService.list_all_users(db, active_only=active_only)
        
        return {
            "total": len(users),
            "users": users
        }
    except Exception as e:
        logger.error(f"Error listing users: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error listing users"
        )


@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="Get user by ID (Admin only)"
)
def get_user(
    user_id: str,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Get specific user by ID (Super Admin only)
    
    Args:
        user_id: User ID
    
    Returns:
        User information
    """
    try:
        user = AuthService.get_user_by_id(db, user_id)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching user"
        )


@router.post(
    "/users/{user_id}/role",
    response_model=dict,
    summary="Assign role to user (Admin only)"
)
def assign_role(
    user_id: str,
    request: AssignRoleRequest,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Assign a role to a user (Super Admin only)
    
    Args:
        user_id: User ID
        request: Role to assign
    
    Returns:
        Success message with updated user role
    """
    try:
        # Verify role exists
        from app.models.role_permission import RolePermission
        role_exists = db.query(RolePermission).filter_by(
            role=request.role
        ).first()
        
        if not role_exists:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Role '{request.role}' does not exist"
            )
        
        # Assign role
        success = AuthService.assign_role(db, user_id, request.role)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Fetch updated user
        user = AuthService.get_user_by_id(db, user_id)
        
        return {
            "message": f"Role '{request.role}' assigned to user",
            "user_id": user_id,
            "role": user.role
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error assigning role: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error assigning role"
        )


@router.post(
    "/users/{user_id}/deactivate",
    response_model=dict,
    summary="Deactivate user (Admin only)"
)
def deactivate_user(
    user_id: str,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Deactivate a user (Super Admin only)
    
    Args:
        user_id: User ID
    
    Returns:
        Success message
    """
    try:
        success = AuthService.deactivate_user(db, user_id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {
            "message": "User deactivated successfully",
            "user_id": user_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deactivating user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error deactivating user"
        )


@router.post(
    "/users/{user_id}/activate",
    response_model=dict,
    summary="Activate user (Admin only)"
)
def activate_user(
    user_id: str,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Activate a user (Super Admin only)
    
    Args:
        user_id: User ID
    
    Returns:
        Success message
    """
    try:
        success = AuthService.activate_user(db, user_id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {
            "message": "User activated successfully",
            "user_id": user_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error activating user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error activating user"
        )


@router.put(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="Update user information (Admin only)"
)
def update_user(
    user_id: str,
    request: UpdateUserRequest,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Update user information (Super Admin only)
    
    Args:
        user_id: User ID
        request: Fields to update (email, full_name, phone, department, username)
    
    Returns:
        Updated user information
    """
    try:
        # Prepare update data - only include fields that are not None
        update_data = {}
        if request.email is not None:
            update_data['email'] = request.email
        if request.full_name is not None:
            update_data['full_name'] = request.full_name
        if request.phone is not None:
            update_data['phone'] = request.phone
        if request.username is not None:
            update_data['username'] = request.username
        if request.department is not None:
            existing = db.query(User).filter(User.user_id == user_id).first()
            try:
                update_data['department'] = DepartmentService.resolve_department_name(
                    db,
                    request.department,
                    current=existing.department if existing else None,
                )
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        if request.employee_id is not None:
            existing_user = db.query(User).filter(User.user_id == user_id).first()
            update_data['employee_id'] = _directory_employee_id(
                db,
                request.employee_id,
                current=existing_user.employee_id if existing_user else None,
            )
        
        # Update user
        user = AuthService.update_user(db, user_id, **update_data)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found or update failed (duplicate email/username/employee ID)"
            )
        
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error updating user"
        )


@router.delete(
    "/users/{user_id}",
    response_model=dict,
    summary="Deactivate user (Admin only)"
)
def deactivate_user(
    user_id: str,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Deactivate a user - marks user as inactive (soft delete) (Super Admin only)
    
    Args:
        user_id: User ID
    
    Returns:
        Success message
    """
    try:
        success = AuthService.deactivate_user_soft(db, user_id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {
            "message": "User deactivated successfully",
            "user_id": user_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error deleting user"
        )


@router.delete(
    "/users/{user_id}/hard-delete",
    response_model=dict,
    summary="Permanently delete user (Admin only)"
)
def hard_delete_user(
    user_id: str,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Permanently delete a user - removes from database (hard delete) (Super Admin only)
    
    Args:
        user_id: User ID to permanently delete
    
    Returns:
        Success message
    """
    try:
        success = AuthService.delete_user(db, user_id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {
            "message": "User permanently deleted",
            "user_id": user_id,
            "deleted": True
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error permanently deleting user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error permanently deleting user"
        )


@router.post(
    "/users/{user_id}/reset-password",
    response_model=dict,
    summary="Reset user password (Admin only)"
)
def reset_password(
    user_id: str,
    request: ResetPasswordRequest,
    current_user: User = Depends(require_super_admin()),
    db: Session = Depends(get_db)
):
    """
    Reset a user's password without requiring their current password (Super Admin only)
    
    Args:
        user_id: User ID
        request: New password
    
    Returns:
        Success message
    """
    try:
        # Validate password strength
        if len(request.new_password) < 6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 6 characters long"
            )
        
        success = AuthService.reset_password(
            db,
            user_id,
            request.new_password
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {
            "message": "Password reset successfully",
            "user_id": user_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resetting password: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error resetting password"
        )
