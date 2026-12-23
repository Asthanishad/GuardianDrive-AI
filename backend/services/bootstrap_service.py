"""
Bootstrap & System Seeding Service for GuardianDrive AI.
Ensures the system always has an authoritative Primary Owner on initial boot,
and provides reproducible demo accounts (Secondary Owner & Restricted Driver).
"""

import logging
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from backend.config import settings
from backend.models import User, UserRole, Driver, FaceEmbedding
from backend.security import hash_password
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("bootstrap_service")


def bootstrap_initial_users(db: Session) -> dict[str, str]:
    """
    Ensure the primary owner and baseline testing accounts exist.
    Safe and idempotent: skips if already populated.
    """
    created_accounts = {}

    # 1. Primary Owner Bootstrap
    primary_owner = db.query(User).filter(User.role == UserRole.PRIMARY_OWNER).first()
    if not primary_owner and settings.BOOTSTRAP_PRIMARY_OWNER:
        # Check if username or email is already taken
        existing = (
            db.query(User)
            .filter(
                (User.username == settings.BOOTSTRAP_OWNER_USERNAME)
                | (User.email == settings.BOOTSTRAP_OWNER_EMAIL)
            )
            .first()
        )
        if not existing:
            primary_owner = User(
                username=settings.BOOTSTRAP_OWNER_USERNAME,
                email=settings.BOOTSTRAP_OWNER_EMAIL,
                full_name=settings.BOOTSTRAP_OWNER_NAME,
                hashed_password=hash_password(settings.BOOTSTRAP_OWNER_PASSWORD),
                role=UserRole.PRIMARY_OWNER,
                is_active=True,
            )
            db.add(primary_owner)
            db.commit()
            db.refresh(primary_owner)
            record_audit_event(
                db=db,
                event_type="SYSTEM_BOOTSTRAP_PRIMARY_OWNER",
                status="SUCCESS",
                actor=primary_owner,
                resource_type="user",
                resource_id=primary_owner.id,
                details=f"Primary Owner '{primary_owner.username}' automatically initialized.",
            )
            logger.info(f"Initialized Primary Owner account: {primary_owner.username}")
            created_accounts["primary_owner"] = primary_owner.username

    # 2. Secondary Owner Bootstrap (Only when demo accounts enabled, e.g. development/testing)
    if settings.BOOTSTRAP_DEMO_ACCOUNTS:
        secondary_owner = db.query(User).filter(User.username == "secondary_owner").first()
        if not secondary_owner:
            secondary_owner = User(
                username="secondary_owner",
                email="secondary@guardiandrive.local",
                full_name="Secondary Fleet Owner",
                hashed_password=hash_password(settings.BOOTSTRAP_SECONDARY_PASSWORD),
                role=UserRole.SECONDARY_OWNER,
                is_active=True,
            )
            db.add(secondary_owner)
            db.commit()
            db.refresh(secondary_owner)
            record_audit_event(
                db=db,
                event_type="SYSTEM_BOOTSTRAP_SECONDARY_OWNER",
                status="SUCCESS",
                actor=secondary_owner,
                resource_type="user",
                resource_id=secondary_owner.id,
                details="Secondary Owner account initialized for dual-owner testing.",
            )
            logger.info("Initialized Secondary Owner account: secondary_owner")
            created_accounts["secondary_owner"] = secondary_owner.username

        # 3. Restricted Driver Bootstrap (Rahul Sharma for role isolation testing)
        rahul_driver = db.query(Driver).filter(Driver.name == "Rahul Sharma").first()
        if not rahul_driver:
            rahul_driver = Driver(
                name="Rahul Sharma",
                license_number="DL-2026-RAHUL-01",
                notes="Authorized restricted driver for delivery and vehicle transport.",
                is_active=True,
                consent_given=True,
            )
            db.add(rahul_driver)
            db.flush()

        rahul_user = db.query(User).filter(User.username == "rahul_driver").first()
        if not rahul_user:
            rahul_user = User(
                username="rahul_driver",
                email="rahul@guardiandrive.local",
                full_name="Rahul Sharma",
                hashed_password=hash_password(settings.BOOTSTRAP_DRIVER_PASSWORD),
                role=UserRole.RESTRICTED_DRIVER,
                is_active=True,
                driver_id=rahul_driver.id,
            )
            db.add(rahul_user)
            db.commit()
            db.refresh(rahul_user)
            record_audit_event(
                db=db,
                event_type="SYSTEM_BOOTSTRAP_RESTRICTED_DRIVER",
                status="SUCCESS",
                actor=rahul_user,
                resource_type="user",
                resource_id=rahul_user.id,
                details="Restricted Driver account initialized (Rahul Sharma).",
            )
            logger.info("Initialized Restricted Driver account: rahul_driver")
            created_accounts["restricted_driver"] = rahul_user.username

    return created_accounts
