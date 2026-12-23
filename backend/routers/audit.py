"""
Security Audit Log Router for GuardianDrive AI.
Provides:
- Paginated, filterable view of security events and audit trails
- Server-side restriction: Owners only. Restricted drivers receive 403 Forbidden.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, AuditLog
from backend.schemas.audit import AuditLogResponse
from backend.auth import require_owner

router = APIRouter(prefix="/api/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogResponse], summary="Retrieve Security Audit Logs")
def get_audit_logs(
    skip: int = Query(0, ge=0, description="Offset records"),
    limit: int = Query(50, ge=1, le=200, description="Page limit"),
    event_type: str | None = Query(None, description="Filter by event type"),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    View system security audit trail.
    Only permitted owner roles (Primary Owner, Secondary Owner) can view audit logs.
    Restricted drivers are blocked with HTTP 403 Forbidden.
    """
    query = db.query(AuditLog)
    if event_type:
        query = query.filter(AuditLog.event_type == event_type.strip())

    logs = query.order_by(AuditLog.timestamp.desc()).offset(skip).limit(limit).all()
    return [AuditLogResponse.model_validate(log) for log in logs]
