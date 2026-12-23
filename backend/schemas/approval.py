"""
Approval Request Pydantic Schemas for GuardianDrive AI.
"""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from backend.models import ApprovalStatus


class ApprovalDecisionRequest(BaseModel):
    """Payload for approving or rejecting a driver access request."""
    action: Literal["approve", "reject"]
    notes: str | None = Field(default=None, max_length=500)


class ApprovalRequestResponse(BaseModel):
    """Public representation of an approval request with evidence metadata."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    event_id: str | None = None
    snapshot_path: str
    face_confidence: float
    location_status: str
    status: ApprovalStatus
    created_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by_id: str | None = None
    reviewed_by_username: str | None = None
    notes: str | None = None


class ApprovalSummary(BaseModel):
    """Aggregate counts for owner dashboards."""
    pending_count: int
    approved_count: int
    rejected_count: int
