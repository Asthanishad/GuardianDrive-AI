"""
Trust Recommendation Pydantic Schemas for GuardianDrive AI.
"""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from backend.models import TrustRecommendationStatus


class TrustDecisionRequest(BaseModel):
    """Payload for accepting or dismissing a trust recommendation."""
    action: Literal["accept", "dismiss"]
    driver_name: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=500)


class TrustRecommendationResponse(BaseModel):
    """Owner-facing trust recommendation data."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    unknown_driver_fingerprint: str
    driver_name_suggestion: str
    approval_count: int
    explanation: str
    status: TrustRecommendationStatus
    sample_snapshot_path: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
    decision_notes: str | None = None
