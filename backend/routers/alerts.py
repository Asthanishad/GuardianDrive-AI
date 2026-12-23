"""
Security Alerts Router for GuardianDrive AI.
Provides:
- Real-time and historical security alerts (Unknown driver, denied access, tamper events)
- Filtering and mark-as-read controls
- Strict owner-only access: Restricted drivers (e.g. Rahul) receive 403 Forbidden
"""

import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, SecurityAlert, AlertSeverity
from backend.schemas.alert import SecurityAlertResponse, AlertSummary, AlertMarkReadRequest
from backend.auth import require_owner

logger = logging.getLogger("alerts_router")

router = APIRouter(prefix="/api/alerts", tags=["Security Alerts"])


@router.get("", response_model=list[SecurityAlertResponse], summary="List Security Alerts")
def list_alerts(
    unread_only: bool = Query(False, description="Filter for unread alerts only"),
    severity: AlertSeverity | None = Query(None, description="Filter by severity level"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    List security alerts.
    Exclusively available to Primary and Secondary Owners. Restricted drivers receive 403 Forbidden.
    """
    query = db.query(SecurityAlert)
    if unread_only:
        query = query.filter(SecurityAlert.is_read == False)
    if severity:
        query = query.filter(SecurityAlert.severity == severity)

    records = query.order_by(SecurityAlert.timestamp.desc()).offset(skip).limit(limit).all()
    return [SecurityAlertResponse.model_validate(r) for r in records]


@router.get("/summary", response_model=AlertSummary, summary="Alert Counts Summary")
def get_alert_summary(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Retrieve counts of unread and critical alerts for header badge notification."""
    total = db.query(SecurityAlert).count()
    unread = db.query(SecurityAlert).filter(SecurityAlert.is_read == False).count()
    critical = (
        db.query(SecurityAlert)
        .filter(
            SecurityAlert.is_read == False,
            SecurityAlert.severity.in_([AlertSeverity.HIGH, AlertSeverity.CRITICAL]),
        )
        .count()
    )

    return AlertSummary(
        total_count=total,
        unread_count=unread,
        critical_count=critical,
    )


@router.post("/{alert_id}/read", response_model=SecurityAlertResponse, summary="Mark Alert as Read")
def mark_alert_read(
    alert_id: str,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Mark a specific security alert as acknowledged/read."""
    alert = db.query(SecurityAlert).filter(SecurityAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Security alert with ID '{alert_id}' not found.",
        )

    if not alert.is_read:
        alert.is_read = True
        alert.read_at = datetime.now(timezone.utc)
        alert.read_by_id = current_user.id
        db.commit()
        db.refresh(alert)

    return SecurityAlertResponse.model_validate(alert)


@router.post("/mark-all-read", summary="Mark All Alerts as Read")
def mark_all_alerts_read(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Acknowledge all unread security alerts."""
    now = datetime.now(timezone.utc)
    updated_count = (
        db.query(SecurityAlert)
        .filter(SecurityAlert.is_read == False)
        .update(
            {"is_read": True, "read_at": now, "read_by_id": current_user.id},
            synchronize_session=False,
        )
    )
    db.commit()

    return {
        "status": "success",
        "message": f"Successfully marked {updated_count} alerts as read.",
        "updated_count": updated_count,
    }
