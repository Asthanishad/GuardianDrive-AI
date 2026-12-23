"""
Security Alert Pydantic Schemas for GuardianDrive AI.
"""

from datetime import datetime
from pydantic import BaseModel, ConfigDict
from backend.models import AlertSeverity


class SecurityAlertResponse(BaseModel):
    """Owner-facing security alert representation."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    timestamp: datetime
    severity: AlertSeverity
    alert_type: str
    title: str
    description: str
    is_read: bool
    read_at: datetime | None = None
    event_id: str | None = None
    approval_id: str | None = None


class AlertMarkReadRequest(BaseModel):
    """Payload for marking one or more alerts as read."""
    alert_ids: list[str] = []


class AlertSummary(BaseModel):
    """Aggregate alert counts for owner status bars."""
    total_count: int
    unread_count: int
    critical_count: int
