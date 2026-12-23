"""
Authentication Router for GuardianDrive AI.
Provides:
- User login with Argon2 verification and brute-force lockout protection
- JWT generation with role claims
- Identity profile retrieval (/api/auth/me)
- Password changes and logout audit logging
"""

import logging
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, UserRole
from backend.schemas.auth import LoginRequest, TokenResponse, MessageResponse
from backend.schemas.user import UserResponse, PasswordChangeRequest
from backend.security import (
    verify_password,
    hash_password,
    create_access_token,
    normalize_identifier,
)
from backend.services.audit_service import record_audit_event
from backend.auth import get_current_user
from backend.config import settings

logger = logging.getLogger("auth_router")

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse, summary="User Login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """
    Authenticate user credentials, enforce lockout protections, and issue a signed JWT access token.
    Records successful and failed attempts in the security audit log.
    """
    ip_addr = request.client.host if request.client else None
    clean_identifier = normalize_identifier(payload.username)

    user = (
        db.query(User)
        .filter(
            (User.username == clean_identifier) | (User.email == clean_identifier)
        )
        .first()
    )

    if not user:
        record_audit_event(
            db=db,
            event_type="LOGIN_FAILURE",
            status="FAILED",
            actor_username=clean_identifier,
            resource_type="auth",
            details="Login failed: username or email not found.",
            ip_address=ip_addr,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 1. Check account lockout status
    now = datetime.now(timezone.utc)
    # Ensure timezone awareness for SQLite DateTime comparisons
    user_locked_until = user.locked_until
    if user_locked_until and user_locked_until.tzinfo is None:
        user_locked_until = user_locked_until.replace(tzinfo=timezone.utc)

    if user_locked_until and user_locked_until > now:
        remaining_minutes = int((user_locked_until - now).total_seconds() // 60) + 1
        record_audit_event(
            db=db,
            event_type="LOGIN_LOCKED",
            status="DENIED",
            actor=user,
            resource_type="auth",
            details=f"Login rejected: account is temporarily locked for {remaining_minutes} more minutes.",
            ip_address=ip_addr,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is temporarily locked due to excessive failed attempts. Try again in {remaining_minutes} minute(s).",
        )

    # 2. Check active state
    if not user.is_active:
        record_audit_event(
            db=db,
            event_type="LOGIN_DISABLED",
            status="DENIED",
            actor=user,
            resource_type="auth",
            details="Login rejected: account has been disabled.",
            ip_address=ip_addr,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled. Please contact the primary system owner.",
        )

    # 3. Verify password hash using Argon2
    is_valid = verify_password(payload.password, user.hashed_password)
    if not is_valid:
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.LOGIN_MAX_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            lock_msg = f"Account locked for {settings.LOGIN_LOCKOUT_MINUTES} minutes after {user.failed_login_attempts} failed attempts."
        else:
            lock_msg = f"Failed attempt {user.failed_login_attempts} of {settings.LOGIN_MAX_ATTEMPTS}."

        db.commit()

        record_audit_event(
            db=db,
            event_type="LOGIN_FAILURE",
            status="FAILED",
            actor=user,
            resource_type="auth",
            details=lock_msg,
            ip_address=ip_addr,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 4. Successful login: reset failed attempts
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()

    # 5. Issue JWT access token
    access_token = create_access_token(
        data={
            "sub": user.id,
            "username": user.username,
            "role": user.role.value,
        }
    )

    record_audit_event(
        db=db,
        event_type="LOGIN_SUCCESS",
        status="SUCCESS",
        actor=user,
        resource_type="auth",
        details="User successfully authenticated via password.",
        ip_address=ip_addr,
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse, summary="Get Current User Profile")
def get_me(current_user: User = Depends(get_current_user)):
    """Retrieve identity profile and permissions of the currently authenticated user."""
    return UserResponse.model_validate(current_user)


@router.post("/change-password", response_model=MessageResponse, summary="Change Password")
def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update current user password. Requires verification of the existing password."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        record_audit_event(
            db=db,
            event_type="PASSWORD_CHANGE_FAILED",
            status="FAILED",
            actor=current_user,
            resource_type="auth",
            details="Password change rejected: current password incorrect.",
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    current_user.hashed_password = hash_password(payload.new_password)
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()

    record_audit_event(
        db=db,
        event_type="PASSWORD_CHANGE_SUCCESS",
        status="SUCCESS",
        actor=current_user,
        resource_type="auth",
        details="User updated password.",
        ip_address=request.client.host if request.client else None,
    )

    return MessageResponse(status="success", message="Password successfully updated.")


@router.post("/logout", response_model=MessageResponse, summary="User Logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Log user sign-out event."""
    record_audit_event(
        db=db,
        event_type="LOGOUT",
        status="SUCCESS",
        actor=current_user,
        resource_type="auth",
        details="User logged out.",
        ip_address=request.client.host if request.client else None,
    )
    return MessageResponse(status="success", message="Successfully logged out.")
