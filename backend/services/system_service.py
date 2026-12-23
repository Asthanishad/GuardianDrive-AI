"""
System Administration & Ownership Management Service for GuardianDrive AI.
Provides:
- Ownership transfer to Secondary Owner with mandatory password re-authentication
- Complete operational factory reset with security validation
"""

import logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from backend.models import (
    User,
    UserRole,
    Driver,
    FaceEmbedding,
    ApprovalRequest,
    SecurityAlert,
    TrustRecommendation,
    SecurityEvent,
    AuditLog,
)
from backend.security import verify_password
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("system_service")


def transfer_primary_ownership(
    db: Session,
    current_primary: User,
    target_user_id: str,
    password: str,
) -> dict[str, str]:
    """
    Transfer Primary Owner root privileges to a Secondary Owner.
    Requires password re-authentication of the current Primary Owner.
    """
    if current_primary.role != UserRole.PRIMARY_OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the active Primary Owner can transfer primary ownership.",
        )

    # 1. Re-authenticate password
    if not verify_password(password, current_primary.hashed_password):
        record_audit_event(
            db=db,
            event_type="OWNERSHIP_TRANSFER_FAILED",
            status="DENIED",
            actor=current_primary,
            resource_type="system",
            details="Password re-authentication failed during ownership transfer attempt.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Ownership transfer aborted.",
        )

    # 2. Validate target user
    target_user = db.query(User).filter(User.id == target_user_id).first()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Target user with ID '{target_user_id}' not found.",
        )

    if target_user.role != UserRole.SECONDARY_OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ownership can only be transferred to an active Secondary Owner account.",
        )

    if not target_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target user account is disabled. Ownership transfer refused.",
        )

    # 3. Swap roles
    old_primary_name = current_primary.username
    new_primary_name = target_user.username

    target_user.role = UserRole.PRIMARY_OWNER
    current_primary.role = UserRole.SECONDARY_OWNER

    now = datetime.now(timezone.utc)
    target_user.updated_at = now
    current_primary.updated_at = now

    db.commit()

    record_audit_event(
        db=db,
        event_type="OWNERSHIP_TRANSFERRED",
        status="SUCCESS",
        actor=current_primary,
        resource_type="user",
        resource_id=target_user.id,
        details=f"Primary ownership successfully transferred from '{old_primary_name}' to '{new_primary_name}'.",
    )

    logger.info(f"Ownership successfully transferred: {old_primary_name} -> {new_primary_name}")
    return {
        "status": "success",
        "message": f"Primary ownership successfully transferred to '{new_primary_name}'. Your account is now a Secondary Owner.",
        "previous_primary_owner": old_primary_name,
        "new_primary_owner": new_primary_name,
    }


def reset_system(
    db: Session,
    current_primary: User,
    password: str,
    confirm_phrase: str,
) -> dict[str, str]:
    """
    Factory reset operational data while strictly preserving Primary Owner access.
    Requires password re-authentication and exact match on 'RESET GUARDIANDRIVE'.
    """
    if current_primary.role != UserRole.PRIMARY_OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the active Primary Owner can perform a system reset.",
        )

    if confirm_phrase != "RESET GUARDIANDRIVE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation phrase mismatch. Must type 'RESET GUARDIANDRIVE'.",
        )

    if not verify_password(password, current_primary.hashed_password):
        record_audit_event(
            db=db,
            event_type="SYSTEM_RESET_FAILED",
            status="DENIED",
            actor=current_primary,
            resource_type="system",
            details="Password re-authentication failed during system reset attempt.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. System reset aborted.",
        )

    # Clear operational and biometric tables
    db.query(TrustRecommendation).delete()
    db.query(SecurityAlert).delete()
    db.query(ApprovalRequest).delete()
    db.query(SecurityEvent).delete()
    db.query(FaceEmbedding).delete()

    # Clear non-owner drivers and non-owner users
    # Delete drivers first so foreign key constraints stay clean
    db.query(Driver).delete()
    db.query(User).filter(User.role != UserRole.PRIMARY_OWNER).delete()

    db.commit()

    record_audit_event(
        db=db,
        event_type="SYSTEM_FACTORY_RESET",
        status="SUCCESS",
        actor=current_primary,
        resource_type="system",
        details="Operational tables, drivers, approvals, alerts, and non-owner accounts cleared by Primary Owner.",
    )

    logger.info(f"System factory reset performed by Primary Owner: {current_primary.username}")
    return {
        "status": "success",
        "message": "GuardianDrive AI operational state successfully reset. Primary Owner account preserved.",
    }
