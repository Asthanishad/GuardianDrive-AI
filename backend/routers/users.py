"""
User Management Router for GuardianDrive AI.
Provides:
- User listing and account creation (Primary Owner & Secondary Owner)
- Account activation/deactivation
- Role assignments (Primary Owner exclusive)
- Strict server-side RBAC enforcement
"""

import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, UserRole, Driver
from backend.schemas.user import (
    UserCreate,
    UserResponse,
    UserStatusUpdate,
    UserRoleUpdate,
)
from backend.security import hash_password, normalize_identifier
from backend.auth import require_owner, require_primary_owner
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("users_router")

router = APIRouter(prefix="/api/users", tags=["User Management"])


@router.get("", response_model=list[UserResponse], summary="List All Users")
def list_users(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    List user accounts in the system.
    Reserved for Primary and Secondary Owners. Restricted Drivers receive 403 Forbidden.
    """
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserResponse.model_validate(u) for u in users]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED, summary="Create User Account")
def create_user(
    payload: UserCreate,
    request: Request,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    Create a new user account.
    Authorization Rules:
    - Primary Owner can create Secondary Owners and Restricted Drivers.
    - Secondary Owner can ONLY create Restricted Drivers (cannot create any owner accounts).
    - Public self-registration is strictly disallowed.
    """
    norm_username = normalize_identifier(payload.username)
    norm_email = normalize_identifier(payload.email)

    # Secondary Owner privilege check
    if current_user.role == UserRole.SECONDARY_OWNER:
        if payload.role in (UserRole.PRIMARY_OWNER, UserRole.SECONDARY_OWNER):
            record_audit_event(
                db=db,
                event_type="UNAUTHORIZED_PRIVILEGE_ESCALATION",
                status="DENIED",
                actor=current_user,
                resource_type="user",
                details=f"Secondary owner attempted to create account with role '{payload.role.value}'.",
                ip_address=request.client.host if request.client else None,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Secondary Owners are only permitted to create Restricted Driver accounts.",
            )

    # Prevent creating duplicate primary owners if one already exists
    if payload.role == UserRole.PRIMARY_OWNER:
        existing_primary = db.query(User).filter(User.role == UserRole.PRIMARY_OWNER).first()
        if existing_primary:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="System already possesses a Primary Owner. Use ownership transfer to change.",
            )

    # Check for username / email collisions
    existing = (
        db.query(User)
        .filter((User.username == norm_username) | (User.email == norm_email))
        .first()
    )
    if existing:
        detail_msg = "Username already taken." if existing.username == norm_username else "Email address already registered."
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail_msg,
        )

    # Verify optional linked driver profile
    if payload.driver_id:
        driver = db.query(Driver).filter(Driver.id == payload.driver_id).first()
        if not driver:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Linked driver with ID '{payload.driver_id}' not found.",
            )

    # Hash password with Argon2
    hashed = hash_password(payload.password)

    new_user = User(
        username=norm_username,
        email=norm_email,
        full_name=payload.full_name.strip(),
        hashed_password=hashed,
        role=payload.role,
        is_active=True,
        driver_id=payload.driver_id,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    record_audit_event(
        db=db,
        event_type="USER_CREATE",
        status="SUCCESS",
        actor=current_user,
        resource_type="user",
        resource_id=new_user.id,
        details=f"Created user '{new_user.username}' with role '{new_user.role.value}'.",
        ip_address=request.client.host if request.client else None,
    )

    return UserResponse.model_validate(new_user)


@router.patch("/{user_id}/status", response_model=UserResponse, summary="Enable or Disable User Account")
def update_user_status(
    user_id: str,
    payload: UserStatusUpdate,
    request: Request,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    Enable or disable a user account.
    Rules:
    - Primary Owner can toggle any account except their own.
    - Secondary Owner can only toggle Restricted Driver accounts.
    """
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID '{user_id}' not found.",
        )

    if target_user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot change status of your own account.",
        )

    if current_user.role == UserRole.SECONDARY_OWNER and target_user.role != UserRole.RESTRICTED_DRIVER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secondary Owners can only modify status of Restricted Drivers.",
        )

    target_user.is_active = payload.is_active
    target_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(target_user)

    action_str = "ENABLED" if payload.is_active else "DISABLED"
    record_audit_event(
        db=db,
        event_type=f"USER_{action_str}",
        status="SUCCESS",
        actor=current_user,
        resource_type="user",
        resource_id=target_user.id,
        details=f"Account status set to {'active' if payload.is_active else 'disabled'}.",
        ip_address=request.client.host if request.client else None,
    )

    return UserResponse.model_validate(target_user)


@router.patch("/{user_id}/role", response_model=UserResponse, summary="Change User Role")
def update_user_role(
    user_id: str,
    payload: UserRoleUpdate,
    request: Request,
    current_user: User = Depends(require_primary_owner),
    db: Session = Depends(get_db),
):
    """
    Change user role.
    Exclusive privilege of the Primary Owner.
    """
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID '{user_id}' not found.",
        )

    if target_user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Primary Owner cannot demote their own role directly.",
        )

    old_role = target_user.role.value
    target_user.role = payload.role
    target_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(target_user)

    record_audit_event(
        db=db,
        event_type="USER_ROLE_CHANGE",
        status="SUCCESS",
        actor=current_user,
        resource_type="user",
        resource_id=target_user.id,
        details=f"Changed role of '{target_user.username}' from '{old_role}' to '{payload.role.value}'.",
        ip_address=request.client.host if request.client else None,
    )

    return UserResponse.model_validate(target_user)
