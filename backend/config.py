"""
Application Configuration Module for GuardianDrive AI.
Loads settings securely from environment variables and .env file using Pydantic Settings.
"""

import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly typed application configuration."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Environment
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    DEBUG: bool = True
    TESTING: bool = False

    # Security & Tokens
    SECRET_KEY: str = "guardiandrive_dev_secret_key_92837482910481239_32byte_min"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    # Rate Limiting & Account Lockout
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    # Explicit CORS Origins for development and production (no wildcard when credentials enabled)
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Initial Primary Owner Bootstrap
    BOOTSTRAP_PRIMARY_OWNER: bool = True
    BOOTSTRAP_OWNER_USERNAME: str = "primary_owner"
    BOOTSTRAP_OWNER_EMAIL: str = "owner@guardiandrive.local"
    BOOTSTRAP_OWNER_PASSWORD: str = "GuardianDrive2026!Owner"
    BOOTSTRAP_OWNER_NAME: str = "Primary System Owner"

    # Database
    DATABASE_URL: str = "sqlite:///./data/guardiandrive.db"

    # Camera & Video Stream
    CAMERA_INDEX: int = 0
    FRAME_WIDTH: int = 640
    FRAME_HEIGHT: int = 480
    TARGET_FPS: int = 20
    USE_SYNTHETIC_FALLBACK: bool = True

    # Motion Detection
    MOTION_MIN_AREA: int = 1500
    MOTION_THRESHOLD: int = 25
    MOTION_BLUR_SIZE: int = 21

    # Face Recognition Thresholds
    FACE_DETECTION_CONFIDENCE: float = 0.75
    FACE_VERIFIED_THRESHOLD: float = 0.60
    FACE_UNCERTAIN_THRESHOLD: float = 0.40
    FACE_MIN_SIZE: int = 50
    FACE_BLUR_THRESHOLD: float = 40.0
    FACE_ENROLL_SAMPLES_REQUIRED: int = 3
    FACE_MODEL_DETECTION_PATH: str = "./models/face_detection_yunet_2023mar.onnx"
    FACE_MODEL_RECOGNITION_PATH: str = "./models/face_recognition_sface_2021dec.onnx"

    # Evidence Storage
    SNAPSHOT_DIR: str = "./data/snapshots"
    SNAPSHOT_RETENTION_DAYS: int = 14

    # Two-Owner Approval Rules
    CONSECUTIVE_APPROVALS_FOR_TRUST: int = 3

    # Demo Accounts Bootstrap (Disabled by default in production)
    BOOTSTRAP_DEMO_ACCOUNTS: bool = True
    BOOTSTRAP_SECONDARY_PASSWORD: str = os.getenv("BOOTSTRAP_SECONDARY_PASSWORD", "GuardianDrive2026!Secondary")
    BOOTSTRAP_DRIVER_PASSWORD: str = os.getenv("BOOTSTRAP_DRIVER_PASSWORD", "GuardianDrive2026!Driver")

    # Driver Monitoring AI: Drowsiness & Distraction
    DROWSINESS_EAR_THRESHOLD: float = 0.22
    DROWSINESS_CONSECUTIVE_FRAMES: int = 15
    DISTRACTION_YAW_THRESHOLD: float = 25.0
    DISTRACTION_CONSECUTIVE_FRAMES: int = 25
    DISTRACTION_MAX_SECONDS: float = 3.0

    # Silent Notifications
    NOTIFICATION_ENABLED: bool = False
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    PRIMARY_OWNER_EMAIL: str | None = None
    SECONDARY_OWNER_EMAIL: str | None = None
    SMTP_TIMEOUT_SECONDS: int = 10

    def validate_production(self):
        """Validate critical configuration safeguards when deploying in production."""
        if self.ENVIRONMENT.lower() == "production":
            if (
                not self.SECRET_KEY
                or len(self.SECRET_KEY) < 32
                or "dev_secret_key" in self.SECRET_KEY
                or "change_this" in self.SECRET_KEY
            ):
                raise ValueError(
                    "INSECURE CONFIGURATION ERROR: A strong, random SECRET_KEY (minimum 32 characters) "
                    "must be supplied via environment variable in production."
                )
            if self.DEBUG:
                raise ValueError("INSECURE CONFIGURATION ERROR: DEBUG must be set to False in production.")
            if self.BOOTSTRAP_DEMO_ACCOUNTS:
                raise ValueError("INSECURE CONFIGURATION ERROR: BOOTSTRAP_DEMO_ACCOUNTS must be False in production.")



# Singleton settings instance
settings = Settings()

# Ensure critical data directories exist
os.makedirs("./data", exist_ok=True)
os.makedirs(settings.SNAPSHOT_DIR, exist_ok=True)
