"""
System Administration & Diagnostics Router for GuardianDrive AI.
Provides:
- High-level telemetry and status aggregation for dashboards
- Root administrative actions (Primary Owner only):
  - Ownership transfer with password re-authentication
  - Factory reset of operational data with phrase confirmation
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import (
    User,
    UserRole,
    Driver,
    ApprovalRequest,
    ApprovalStatus,
    SecurityAlert,
)
from backend.schemas.system import (
    OwnershipTransferRequest,
    SystemResetRequest,
    SystemSummaryResponse,
)
from backend.auth import require_owner, require_primary_owner
from backend.services.system_service import transfer_primary_ownership, reset_system
from backend.services.retention_service import cleanup_expired_evidence
from backend.routers.camera import camera_stream
from backend.config import settings

logger = logging.getLogger("system_router")

router = APIRouter(prefix="/api/system", tags=["System Administration"])


@router.get("/summary", response_model=SystemSummaryResponse, summary="System Diagnostic Summary")
def get_system_summary(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    Retrieve consolidated diagnostic and inventory summary.
    Owners only.
    """
    total_users = db.query(User).count()
    total_drivers = db.query(Driver).count()
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.status == ApprovalStatus.PENDING).count()
    unread_alerts = db.query(SecurityAlert).filter(SecurityAlert.is_read == False).count()

    telemetry = camera_stream.get_telemetry()

    return SystemSummaryResponse(
        environment=settings.ENVIRONMENT,
        version="1.0.0",
        total_users=total_users,
        total_drivers=total_drivers,
        pending_approvals=pending_approvals,
        unread_alerts=unread_alerts,
        camera_state=telemetry.state.value,
        camera_source=telemetry.source_type,
        motion_detected=telemetry.motion_detected,
    )


@router.post("/transfer-ownership", summary="Transfer Primary Ownership")
def transfer_ownership_endpoint(
    payload: OwnershipTransferRequest,
    current_user: User = Depends(require_primary_owner),
    db: Session = Depends(get_db),
):
    """
    Transfer Primary Owner authority to a Secondary Owner.
    Requires password re-authentication. Restricted to the current Primary Owner.
    """
    return transfer_primary_ownership(
        db=db,
        current_primary=current_user,
        target_user_id=payload.target_user_id,
        password=payload.primary_owner_password,
    )


@router.post("/reset", summary="Factory Reset Operational Data")
def reset_system_endpoint(
    payload: SystemResetRequest,
    current_user: User = Depends(require_primary_owner),
    db: Session = Depends(get_db),
):
    """
    Factory reset operational tables (approvals, alerts, recommendations, drivers).
    Preserves Primary Owner credentials. Requires password re-auth and confirmation phrase.
    """
    return reset_system(
        db=db,
        current_primary=current_user,
        password=payload.primary_owner_password,
        confirm_phrase=payload.confirm_phrase,
    )


@router.post("/cleanup-evidence", summary="Purge Expired Evidence Snapshots")
def cleanup_evidence_endpoint(
    retention_days: int = settings.SNAPSHOT_RETENTION_DAYS,
    dry_run: bool = False,
    current_user: User = Depends(require_primary_owner),
    db: Session = Depends(get_db),
):
    """
    Purge evidence snapshots older than retention threshold.
    Primary Owner only. Never removes pending evidence.
    """
    return cleanup_expired_evidence(
        db=db,
        retention_days=retention_days,
        dry_run=dry_run,
    )
