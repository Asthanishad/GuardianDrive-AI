"""
System Administration Pydantic Schemas for GuardianDrive AI.
"""

from pydantic import BaseModel, Field


class OwnershipTransferRequest(BaseModel):
    """Payload to transfer primary ownership with password re-authentication."""
    target_user_id: str
    primary_owner_password: str = Field(..., min_length=1)


class SystemResetRequest(BaseModel):
    """Payload to perform factory reset of operational data with safety confirmations."""
    primary_owner_password: str = Field(..., min_length=1)
    confirm_phrase: str = Field(..., description="Must match 'RESET GUARDIANDRIVE'")


class SystemSummaryResponse(BaseModel):
    """Top-level diagnostic summary for the administrative dashboard."""
    environment: str
    version: str
    total_users: int
    total_drivers: int
    pending_approvals: int
    unread_alerts: int
    camera_state: str
    camera_source: str
    motion_detected: bool
