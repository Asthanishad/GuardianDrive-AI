"""
User Management & RBAC Pydantic Schemas for GuardianDrive AI.
"""

from datetime import datetime
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from backend.models import UserRole


class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_\-]+$")
    email: str = Field(..., min_length=5, max_length=100)
    full_name: str = Field(..., min_length=2, max_length=100)
    role: UserRole = Field(default=UserRole.RESTRICTED_DRIVER)
    driver_id: str | None = Field(None, description="Optional linked driver ID for Restricted Driver accounts")


class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=128, description="Initial password")


class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    driver_id: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserStatusUpdate(BaseModel):
    is_active: bool = Field(..., description="Enable or disable user account")


class UserRoleUpdate(BaseModel):
    role: UserRole = Field(..., description="Assign new RBAC role")


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=6)
    new_password: str = Field(..., min_length=8, max_length=128)
