"""
Driver Pydantic Schemas for GuardianDrive AI.
Strict request/response models ensuring biometric privacy and input validation.
"""

from datetime import datetime
from pydantic import BaseModel, Field, field_validator, ConfigDict


class EnrollmentSampleQuality(BaseModel):
    """Quality metrics for an individual face enrollment sample."""
    sample_index: int
    accepted: bool
    sharpness: float
    brightness: float
    reason: str | None = None


class DriverBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Full name of driver")
    license_number: str | None = Field(None, max_length=50, description="Driver's license or ID tag")
    notes: str | None = Field(None, max_length=500, description="Administrative notes")


class DriverCreate(DriverBase):
    """Payload for enrolling a new driver."""
    consent_given: bool = Field(
        ...,
        description="Explicit user consent for biometric template extraction and storage"
    )
    samples: list[str] = Field(
        default_factory=list,
        description="List of base64-encoded JPEG/PNG face sample images"
    )
    capture_from_camera: bool = Field(
        False,
        description="If True, captures required face samples directly from the active camera feed"
    )

    @field_validator("consent_given")
    @classmethod
    def validate_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Explicit biometric consent is legally required to enroll a driver.")
        return v


class DriverReenroll(BaseModel):
    """Payload for updating an existing driver's biometric template."""
    consent_given: bool = Field(
        ...,
        description="Explicit user consent for updating biometric template"
    )
    samples: list[str] = Field(
        default_factory=list,
        description="List of base64-encoded JPEG/PNG face sample images"
    )
    capture_from_camera: bool = Field(
        False,
        description="If True, captures fresh samples from the active camera feed"
    )

    @field_validator("consent_given")
    @classmethod
    def validate_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Explicit biometric consent is required for re-enrollment.")
        return v


class DriverResponse(BaseModel):
    """Public driver profile. Raw biometric vectors are intentionally excluded."""
    id: str
    name: str
    license_number: str | None
    notes: str | None
    is_active: bool
    consent_given: bool
    enrolled_at: datetime
    updated_at: datetime
    sample_count: int

    model_config = ConfigDict(from_attributes=True)


class DriverEnrollResult(BaseModel):
    """Response returned upon completing driver enrollment."""
    status: str
    message: str
    driver: DriverResponse
    quality_report: list[EnrollmentSampleQuality]
