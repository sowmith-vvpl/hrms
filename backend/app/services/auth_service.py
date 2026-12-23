"""
Authentication Service - User authentication and role management
"""

from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import text
from passlib.context import CryptContext
from app.models.user import User
import logging
import uuid

logger = logging.getLogger(__name__)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthService:
    """Service for authentication operations"""
    
    @staticmethod
    def hash_password(password: str) -> str:
        """
        Hash a password using bcrypt
        
        Args:
            password: Plain text password
        
        Returns:
            Hashed password
        """
        return pwd_context.hash(password)
    
    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """
        Verify a password against its hash
        
        Args:
            plain_password: Plain text password
            hashed_password: Hashed password to verify against
        
        Returns:
            True if password matches
        """
        return pwd_context.verify(plain_password, hashed_password)
    
    @staticmethod
    def create_user(
        db: Session,
        username: str,
        email: str,
        password: str,
        full_name: str = "",
        department: str = None,
        employee_id: str = None,
        role: str = "HR Executive"
    ) -> Optional[User]:
        """
        Create a new user
        
        Args:
            db: Database session
            username: Unique username
            email: User email
            password: Plain text password
            full_name: User's full name
            department: Optional department name
            employee_id: Business employee ID (required for staff)
            role: Role to assign (default: HR Executive)
        
        Returns:
            Created user or None if failed
        """
        try:
            # Check if user already exists
            existing_user = db.query(User).filter(
                (User.username == username) | (User.email == email)
            ).first()
            
            if existing_user:
                logger.warning(f"User already exists: {username}")
                return None

            normalized_employee_id = (employee_id or "").strip() or None
            if normalized_employee_id:
                existing_emp = db.query(User).filter(
                    User.employee_id == normalized_employee_id
                ).first()
                if existing_emp:
                    logger.warning(f"Employee ID already exists: {normalized_employee_id}")
                    return None
            
            # Create new user
            user_id = str(uuid.uuid4())
            new_user = User(
                user_id=user_id,
                username=username,
                email=email,
                password_hash=AuthService.hash_password(password),
                full_name=full_name,
                department=department,
                employee_id=normalized_employee_id,
                role=role,
                is_active=True
            )
            
            db.add(new_user)
            db.commit()
            logger.info(f"Created user: {username} with role: {role}")
            return new_user
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating user: {e}")
            return None
    
    @staticmethod
    def authenticate_user(
        db: Session,
        username: str,
        password: str
    ) -> Optional[User]:
        """
        Authenticate user by username or email and password
        Optimized query to use index on username first
        
        Args:
            db: Database session
            username: Username or email
            password: Plain text password
        
        Returns:
            User if authentication successful, None otherwise
        """
        try:
            # Try username first (usually faster)
            user = db.query(User).filter(User.username == username).first()
            
            # If not found by username, try email
            if not user:
                user = db.query(User).filter(User.email == username).first()
            
            if not user:
                logger.warning(f"User not found: {username}")
                return None
            
            if not user.is_active:
                logger.warning(f"User is inactive: {username}")
                return None
            
            # Skip password check if user has no password hash (e.g., Supabase users)
            if user.password_hash is None:
                logger.warning(f"User has no password hash (Supabase user): {username}")
                return None
            
            if not AuthService.verify_password(password, user.password_hash):
                logger.warning(f"Invalid password for user: {username}")
                return None
            
            # Update last login
            user.last_login = datetime.utcnow()
            db.commit()
            logger.info(f"User authenticated: {username}")
            return user
        except Exception as e:
            logger.error(f"Error authenticating user: {e}")
            return None
        except Exception as e:
            logger.error(f"Error authenticating user: {e}")
            return None
    
    @staticmethod
    def get_user_by_username(db: Session, username: str) -> Optional[User]:
        """Get user by username"""
        try:
            return db.query(User).filter(User.username == username).first()
        except Exception as e:
            logger.error(f"Error fetching user: {e}")
            return None
    
    @staticmethod
    def get_user_by_email(db: Session, email: str) -> Optional[User]:
        """Get user by email"""
        try:
            return db.query(User).filter(User.email == email).first()
        except Exception as e:
            logger.error(f"Error fetching user: {e}")
            return None
    
    @staticmethod
    def get_user_by_id(db: Session, user_id: str) -> Optional[User]:
        """Get user by ID"""
        try:
            return db.query(User).filter(User.user_id == user_id).first()
        except Exception as e:
            logger.error(f"Error fetching user: {e}")
            return None
    
    @staticmethod
    def assign_role(
        db: Session,
        user_id: str,
        role: str
    ) -> bool:
        """
        Assign a role to a user
        
        Args:
            db: Database session
            user_id: User ID
            role: Role to assign
        
        Returns:
            True if successful
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return False
            
            user.role = role
            db.commit()
            logger.info(f"Assigned role '{role}' to user: {user_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error assigning role: {e}")
            return False
    
    @staticmethod
    def change_password(
        db: Session,
        user_id: str,
        old_password: str,
        new_password: str
    ) -> bool:
        """
        Change user password
        
        Args:
            db: Database session
            user_id: User ID
            old_password: Current password
            new_password: New password
        
        Returns:
            True if successful
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return False
            
            # Verify old password
            if not AuthService.verify_password(old_password, user.password_hash):
                logger.warning(f"Invalid old password for user: {user_id}")
                return False
            
            user.password_hash = AuthService.hash_password(new_password)
            user.updated_at = datetime.utcnow()
            db.commit()
            logger.info(f"Password changed for user: {user_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error changing password: {e}")
            return False
    
    @staticmethod
    def reset_password(
        db: Session,
        user_id: str,
        new_password: str
    ) -> bool:
        """
        Reset user password (admin-only, no old password verification)
        
        Args:
            db: Database session
            user_id: User ID
            new_password: New password
        
        Returns:
            True if successful
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return False
            
            user.password_hash = AuthService.hash_password(new_password)
            user.updated_at = datetime.utcnow()
            db.commit()
            logger.info(f"Password reset for user: {user_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error resetting password: {e}")
            return False
    
    @staticmethod
    def deactivate_user(db: Session, user_id: str) -> bool:
        """
        Deactivate a user
        
        Args:
            db: Database session
            user_id: User ID
        
        Returns:
            True if successful
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return False
            
            user.is_active = False
            user.updated_at = datetime.utcnow()
            db.commit()
            logger.info(f"Deactivated user: {user_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error deactivating user: {e}")
            return False
    
    @staticmethod
    def activate_user(db: Session, user_id: str) -> bool:
        """
        Activate a user
        
        Args:
            db: Database session
            user_id: User ID
        
        Returns:
            True if successful
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return False
            
            user.is_active = True
            user.updated_at = datetime.utcnow()
            db.commit()
            logger.info(f"Activated user: {user_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error activating user: {e}")
            return False
    
    @staticmethod
    def list_all_users(db: Session, active_only: bool = True):
        """
        List all users
        
        Args:
            db: Database session
            active_only: If True, only return active users
        
        Returns:
            List of users
        """
        try:
            query = db.query(User)
            
            if active_only:
                query = query.filter(User.is_active == True)
            
            return query.all()
        except Exception as e:
            logger.error(f"Error listing users: {e}")
            return []
    
    @staticmethod
    def get_users_by_role(db: Session, role: str, active_only: bool = True):
        """
        Get all users with a specific role
        
        Args:
            db: Database session
            role: Role name
            active_only: If True, only return active users
        
        Returns:
            List of users with given role
        """
        try:
            query = db.query(User).filter(User.role == role)
            
            if active_only:
                query = query.filter(User.is_active == True)
            
            return query.all()
        except Exception as e:
            logger.error(f"Error fetching users by role: {e}")
            return []
    
    @staticmethod
    def update_user(
        db: Session,
        user_id: str,
        **kwargs
    ) -> Optional[User]:
        """
        Update user information
        
        Args:
            db: Database session
            user_id: User ID to update
            **kwargs: Fields to update (email, full_name, phone, department)
        
        Returns:
            Updated user or None if failed
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return None
            
            # List of allowed fields to update (exclude sensitive ones like password_hash)
            allowed_fields = ['email', 'full_name', 'phone', 'username', 'department', 'employee_id']
            
            for key, value in kwargs.items():
                if key in allowed_fields and value is not None:
                    # ✅ PHASE 1: Reject empty strings - convert to None for nullable fields
                    if isinstance(value, str):
                        stripped_value = value.strip()
                        if not stripped_value:
                            # Empty string - convert to None for nullable fields
                            if key in ['department', 'phone', 'full_name', 'employee_id']:
                                logger.info(f"[VALIDATION] Empty string received for {key}, converting to NULL")
                                value = None
                            else:
                                # Required fields (email, username) cannot be empty
                                logger.warning(f"[VALIDATION] Empty string not allowed for {key}")
                                return None
                        else:
                            value = stripped_value
                    
                    # Skip if value became None
                    if value is None and key in ['department', 'phone', 'full_name', 'employee_id']:
                        setattr(user, key, None)
                        logger.info(f"[UPDATE] Setting {key}=NULL")
                        continue
                    elif value is None:
                        continue
                    
                    # ✅ LOG WHAT'S BEING SET
                    logger.info(f"[UPDATE] Setting {key}={repr(value)}")
                    
                    # Validate email uniqueness if email is being updated
                    if key == 'email' and value != user.email:
                        existing_email = db.query(User).filter(User.email == value).first()
                        if existing_email:
                            logger.warning(f"Email already exists: {value}")
                            return None
                    
                    # Validate username uniqueness if username is being updated
                    if key == 'username' and value != user.username:
                        existing_username = db.query(User).filter(User.username == value).first()
                        if existing_username:
                            logger.warning(f"Username already exists: {value}")
                            return None

                    # Validate employee_id uniqueness if being updated
                    if key == 'employee_id' and value != user.employee_id:
                        existing_emp = db.query(User).filter(User.employee_id == value).first()
                        if existing_emp:
                            logger.warning(f"Employee ID already exists: {value}")
                            return None
                    
                    setattr(user, key, value)
            
            user.updated_at = datetime.utcnow()
            db.commit()
            logger.info(f"Updated user: {user_id}")
            return user
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating user: {e}")
            return None
    
    @staticmethod
    def deactivate_user_soft(db: Session, user_id: str) -> bool:
        """
        Soft deactivate a user (mark as inactive, keep data)
        
        Args:
            db: Database session
            user_id: User ID to deactivate
        
        Returns:
            True if successful
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return False
            
            # Soft deactivate - just mark as inactive
            user.is_active = False
            user.updated_at = datetime.utcnow()
            db.commit()
            logger.info(f"Deactivated user (soft): {user_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error deactivating user: {e}")
            return False
    
    @staticmethod
    def delete_user(db: Session, user_id: str) -> bool:
        """
        Hard delete a user (permanently remove from database)
        
        Args:
            db: Database session
            user_id: User ID to delete
        
        Returns:
            True if successful
        """
        try:
            user = db.query(User).filter(User.user_id == user_id).first()
            
            if not user:
                logger.warning(f"User not found: {user_id}")
                return False
            
            # Hard delete - permanently remove from database
            db.delete(user)
            db.commit()
            logger.info(f"Deleted user (hard): {user_id}")
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting user: {e}")
            return False
