"""
Audit Logging Pydantic Schemas for GuardianDrive AI.
"""

from datetime import datetime
from pydantic import BaseModel, ConfigDict


class AuditLogResponse(BaseModel):
    id: str
    timestamp: datetime
    event_type: str
    actor_id: str | None
    actor_username: str | None
    actor_role: str | None
    resource_type: str | None
    resource_id: str | None
    status: str
    details: str | None
    ip_address: str | None

    model_config = ConfigDict(from_attributes=True)
