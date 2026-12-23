"""
Authentication Pydantic Schemas for GuardianDrive AI.
"""

from pydantic import BaseModel, Field
from backend.schemas.user import UserResponse


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, description="Username or email")
    password: str = Field(..., min_length=6, max_length=128, description="Account password")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


class MessageResponse(BaseModel):
    status: str
    message: str
