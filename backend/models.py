"""
SQLAlchemy ORM Models for GuardianDrive AI.
Defines schemas for:
- User accounts and Role-Based Access Control (RBAC)
- Driver records and biometric FaceEmbeddings
- Security Audit Logs for tracking logins, driver changes, and access violations
- Security Events and Unknown Driver Evidence Snapshots
- Dual-Owner Approval Requests (Pending, Approved, Rejected, Expired)
- Owner-only Security Alerts with severity levels
- Trust Recommendations based on consecutive approvals
"""

import uuid
from enum import Enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Boolean,
    DateTime,
    Float,
    Integer,
    LargeBinary,
    ForeignKey,
    Text,
    Enum as SQLEnum,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, Enum):
    """Role-Based Access Control tier definitions."""
    PRIMARY_OWNER = "PRIMARY_OWNER"
    SECONDARY_OWNER = "SECONDARY_OWNER"
    RESTRICTED_DRIVER = "RESTRICTED_DRIVER"


class ApprovalStatus(str, Enum):
    """Unknown driver access approval workflow states."""
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class AlertSeverity(str, Enum):
    """Security alert severity tiers."""
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TrustRecommendationStatus(str, Enum):
    """Trust recommendation review states."""
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DISMISSED = "DISMISSED"


class User(Base):
    """
    Authenticated user account.
    Supports Primary Owners, Secondary Owners, and Restricted Drivers (e.g. Rahul).
    """
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    full_name = Column(String(100), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(SQLEnum(UserRole), nullable=False, default=UserRole.RESTRICTED_DRIVER, index=True)
    is_active = Column(Boolean, default=True, nullable=False)

    # Brute-force protection & account locking
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime, nullable=True)

    # Optional link to an enrolled Driver profile for Restricted Drivers
    driver_id = Column(String(36), ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True, index=True)

    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    driver = relationship("Driver", back_populates="user_account")
    reviewed_approvals = relationship("ApprovalRequest", back_populates="reviewed_by_user", foreign_keys="ApprovalRequest.reviewed_by_id")


class Driver(Base):
    """Enrolled driver entity."""
    __tablename__ = "drivers"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    name = Column(String(100), nullable=False, index=True)
    license_number = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    consent_given = Column(Boolean, default=True, nullable=False)
    enrolled_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    # Biometric embeddings associated with this driver
    embeddings = relationship(
        "FaceEmbedding",
        back_populates="driver",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    # Optional linked user account
    user_account = relationship(
        "User",
        back_populates="driver",
        uselist=False,
    )


class FaceEmbedding(Base):
    """
    Biometric template representation.
    Stores the 128-dimensional normalized L2 vector extracted from face samples.
    Raw image frames are NEVER stored permanently.
    """
    __tablename__ = "face_embeddings"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    driver_id = Column(String(36), ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False, index=True)
    embedding_data = Column(LargeBinary, nullable=False)  # Float32 byte buffer (128 floats = 512 bytes)
    sample_count = Column(Integer, default=1, nullable=False)
    average_sharpness = Column(Float, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    driver = relationship("Driver", back_populates="embeddings")


class AuditLog(Base):
    """
    Tamper-evident security audit log.
    Tracks authentication events, administrative actions, driver modifications,
    and unauthorized access attempts. Does NOT store passwords, tokens, or biometric templates.
    """
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    timestamp = Column(DateTime, default=utc_now, nullable=False, index=True)
    event_type = Column(String(50), nullable=False, index=True)
    actor_id = Column(String(36), nullable=True, index=True)
    actor_username = Column(String(50), nullable=True)
    actor_role = Column(String(30), nullable=True)
    resource_type = Column(String(50), nullable=True)
    resource_id = Column(String(100), nullable=True)
    status = Column(String(20), nullable=False)  # "SUCCESS", "FAILED", "DENIED"
    details = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)


class SecurityEvent(Base):
    """
    Audit record of computer vision and camera-triggered physical security events.
    """
    __tablename__ = "security_events"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    timestamp = Column(DateTime, default=utc_now, nullable=False, index=True)
    event_type = Column(String(50), nullable=False, index=True)  # UNKNOWN_DRIVER, MOTION_ANOMALY, etc.
    snapshot_path = Column(String(255), nullable=True)
    location_status = Column(String(100), default="Location unavailable", nullable=False)
    details = Column(Text, nullable=True)

    # Relationships
    approval_request = relationship("ApprovalRequest", back_populates="event", uselist=False)


class ApprovalRequest(Base):
    """
    Two-owner approval request generated when an unknown or unauthorized driver is detected.
    Either Primary Owner or Secondary Owner can review and approve or reject.
    """
    __tablename__ = "approval_requests"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    event_id = Column(String(36), ForeignKey("security_events.id", ondelete="SET NULL"), nullable=True, index=True)
    snapshot_path = Column(String(255), nullable=False)
    face_confidence = Column(Float, nullable=False, default=0.0)
    location_status = Column(String(100), default="Location unavailable", nullable=False)
    status = Column(SQLEnum(ApprovalStatus), default=ApprovalStatus.PENDING, nullable=False, index=True)
    cooldown_key = Column(String(64), nullable=True, index=True)

    # Biometric template of unknown driver for cluster tracking and trust recommendations
    embedding_data = Column(LargeBinary, nullable=True)

    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewed_by_username = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)

    # Relationships
    event = relationship("SecurityEvent", back_populates="approval_request")
    reviewed_by_user = relationship("User", back_populates="reviewed_approvals", foreign_keys=[reviewed_by_id])


class SecurityAlert(Base):
    """
    Persistent, owner-only security alerts.
    Restricted drivers (e.g. Rahul) are strictly prohibited from viewing or receiving alerts.
    """
    __tablename__ = "security_alerts"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    timestamp = Column(DateTime, default=utc_now, nullable=False, index=True)
    severity = Column(SQLEnum(AlertSeverity), default=AlertSeverity.MEDIUM, nullable=False, index=True)
    alert_type = Column(String(50), nullable=False, index=True)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    read_at = Column(DateTime, nullable=True)
    read_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    event_id = Column(String(36), nullable=True, index=True)
    approval_id = Column(String(36), nullable=True, index=True)


class TrustRecommendation(Base):
    """
    Automated recommendation created when an unknown driver reaches threshold consecutive approvals (>= 3).
    Allows owners to quickly convert a frequent guest into a trusted enrolled driver.
    """
    __tablename__ = "trust_recommendations"

    id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    unknown_driver_fingerprint = Column(String(64), nullable=False, index=True)
    driver_name_suggestion = Column(String(100), default="Frequent Driver", nullable=False)
    approval_count = Column(Integer, default=3, nullable=False)
    explanation = Column(Text, nullable=False)
    status = Column(SQLEnum(TrustRecommendationStatus), default=TrustRecommendationStatus.PENDING, nullable=False, index=True)
    sample_snapshot_path = Column(String(255), nullable=True)
    embedding_data = Column(LargeBinary, nullable=True)

    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decision_notes = Column(Text, nullable=True)

