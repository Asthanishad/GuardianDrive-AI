"""
Driver Management & Face Recognition Router for GuardianDrive AI.
Provides:
- Driver enrollment with explicit consent and multi-sample quality validation
- Driver listing, retrieval, re-enrollment, and deletion
- Standalone single-frame verification endpoint (/api/recognition/verify-frame)
- Strict biometric privacy: raw embeddings are never exposed in API responses
"""

import base64
import time
from datetime import datetime, timezone
import logging
import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Driver, FaceEmbedding, User, UserRole
from backend.auth import require_owner, require_authenticated
from backend.schemas.driver import (
    DriverCreate,
    DriverReenroll,
    DriverResponse,
    DriverEnrollResult,
    EnrollmentSampleQuality,
)
from backend.schemas.recognition import RecognitionResult
from backend.config import settings
from cv_engine.face_engine import FaceEngine
from backend.routers.camera import camera_stream

logger = logging.getLogger("drivers_router")

router = APIRouter(tags=["Driver Enrollment & Recognition"])

# Singleton FaceEngine instance
face_engine = FaceEngine(
    conf_threshold=settings.FACE_DETECTION_CONFIDENCE,
    verified_threshold=settings.FACE_VERIFIED_THRESHOLD,
    uncertain_threshold=settings.FACE_UNCERTAIN_THRESHOLD,
    min_face_size=settings.FACE_MIN_SIZE,
    blur_threshold=settings.FACE_BLUR_THRESHOLD,
)


def decode_base64_image(b64_string: str) -> np.ndarray:
    """Decode a base64 encoded image string to a BGR OpenCV numpy array."""
    try:
        if "," in b64_string:
            b64_string = b64_string.split(",", 1)[1]
        image_bytes = base64.b64decode(b64_string)
        np_arr = np.frombuffer(image_bytes, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if frame is None or frame.size == 0:
            raise ValueError("Decoded image buffer is empty or corrupted.")
        return frame
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid base64 image data: {str(e)}",
        )


def load_enrolled_driver_embeddings(db: Session) -> list[tuple[str, str, np.ndarray]]:
    """
    Load all active enrolled driver embeddings from the database.
    Returns a list of tuples: (driver_id, driver_name, embedding_vector)
    """
    records = (
        db.query(Driver, FaceEmbedding)
        .join(FaceEmbedding, Driver.id == FaceEmbedding.driver_id)
        .filter(Driver.is_active == True)
        .all()
    )

    enrolled = []
    for driver, embedding in records:
        try:
            vec = np.frombuffer(embedding.embedding_data, dtype=np.float32)
            if vec.shape[0] == 128:
                enrolled.append((driver.id, driver.name, vec))
        except Exception as e:
            logger.warning(f"Error loading embedding for driver {driver.id}: {e}")

    return enrolled


def capture_samples_from_camera(count: int = 3, interval: float = 0.25) -> list[np.ndarray]:
    """Capture multiple distinct frames from the active camera stream for enrollment."""
    samples = []
    for _ in range(count * 2):  # Try up to double to capture stable frames
        frame = camera_stream.get_latest_frame(annotated=False)
        if frame is not None and frame.size > 0:
            samples.append(frame.copy())
            if len(samples) >= count:
                break
        time.sleep(interval)

    if len(samples) < count:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Unable to capture {count} frames from camera stream. Ensure camera is running.",
        )
    return samples


def process_enrollment_samples(
    frames: list[np.ndarray],
    required_count: int,
) -> tuple[list[EnrollmentSampleQuality], list[np.ndarray]]:
    """Validate each frame sample and collect valid biometric embeddings."""
    quality_reports: list[EnrollmentSampleQuality] = []
    valid_embeddings: list[np.ndarray] = []

    for idx, frame in enumerate(frames, start=1):
        val = face_engine.validate_enrollment_sample(frame, sample_index=idx)
        quality_reports.append(
            EnrollmentSampleQuality(
                sample_index=idx,
                accepted=val.accepted,
                sharpness=val.sharpness,
                brightness=val.brightness,
                reason=val.reason,
            )
        )
        if val.accepted and val.embedding is not None:
            valid_embeddings.append(val.embedding)

    return quality_reports, valid_embeddings


@router.get("/api/drivers", response_model=list[DriverResponse], summary="List Enrolled Drivers")
def list_drivers(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    List all enrolled drivers.
    Returns basic driver profiles and enrollment metrics without exposing raw biometric templates.
    Restricted to Primary and Secondary Owners.
    """
    drivers = db.query(Driver).order_by(Driver.enrolled_at.desc()).all()
    response = []
    for d in drivers:
        sample_count = d.embeddings[0].sample_count if d.embeddings else 0
        response.append(
            DriverResponse(
                id=d.id,
                name=d.name,
                license_number=d.license_number,
                notes=d.notes,
                is_active=d.is_active,
                consent_given=d.consent_given,
                enrolled_at=d.enrolled_at,
                updated_at=d.updated_at,
                sample_count=sample_count,
            )
        )
    return response


@router.get("/api/drivers/{driver_id}", response_model=DriverResponse, summary="Get Driver Details")
def get_driver(
    driver_id: str,
    current_user: User = Depends(require_authenticated),
    db: Session = Depends(get_db),
):
    """
    Retrieve details for a specific enrolled driver.
    Restricted drivers may only access their own linked driver profile.
    """
    if current_user.role == UserRole.RESTRICTED_DRIVER:
        if current_user.driver_id != driver_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Restricted drivers are not authorized to view other driver profiles.",
            )

    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Driver with ID '{driver_id}' not found.",
        )
    sample_count = driver.embeddings[0].sample_count if driver.embeddings else 0
    return DriverResponse(
        id=driver.id,
        name=driver.name,
        license_number=driver.license_number,
        notes=driver.notes,
        is_active=driver.is_active,
        consent_given=driver.consent_given,
        enrolled_at=driver.enrolled_at,
        updated_at=driver.updated_at,
        sample_count=sample_count,
    )


@router.post(
    "/api/drivers/enroll",
    response_model=DriverEnrollResult,
    status_code=status.HTTP_201_CREATED,
    summary="Enroll New Driver",
)
def enroll_driver(
    payload: DriverCreate,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    Enroll a new driver with verified consent and multi-sample biometric extraction:
    - Enforces legal user consent
    - Evaluates each sample for blurriness, lighting, and single-face presence
    - Requires at least FACE_ENROLL_SAMPLES_REQUIRED usable samples
    - Computes and securely persists the aggregated L2 normalized template
    """
    if not payload.consent_given:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Biometric consent is mandatory for driver enrollment.",
        )

    # 1. Acquire raw frames
    if payload.capture_from_camera:
        frames = capture_samples_from_camera(count=settings.FACE_ENROLL_SAMPLES_REQUIRED)
    elif payload.samples:
        if len(payload.samples) < settings.FACE_ENROLL_SAMPLES_REQUIRED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Enrollment requires at least {settings.FACE_ENROLL_SAMPLES_REQUIRED} face samples. Received: {len(payload.samples)}.",
            )
        frames = [decode_base64_image(s) for s in payload.samples]
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide either 'samples' (list of base64 images) or set 'capture_from_camera=True'.",
        )

    # 2. Validate sample quality and extract embeddings
    quality_reports, valid_embeddings = process_enrollment_samples(
        frames, required_count=settings.FACE_ENROLL_SAMPLES_REQUIRED
    )

    if len(valid_embeddings) < settings.FACE_ENROLL_SAMPLES_REQUIRED:
        rejected_reasons = [q.reason for q in quality_reports if not q.accepted]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": f"Insufficient usable face samples: {len(valid_embeddings)} accepted out of {settings.FACE_ENROLL_SAMPLES_REQUIRED} required.",
                "quality_reports": [q.model_dump() for q in quality_reports],
                "rejection_reasons": rejected_reasons,
            },
        )

    # 3. Aggregate embeddings into normalized prototype template
    aggregated_vector = face_engine.aggregate_embeddings(valid_embeddings)
    avg_sharpness = float(np.mean([q.sharpness for q in quality_reports if q.accepted]))

    # 4. Save driver record and embedding to database
    driver = Driver(
        name=payload.name.strip(),
        license_number=payload.license_number.strip() if payload.license_number else None,
        notes=payload.notes.strip() if payload.notes else None,
        is_active=True,
        consent_given=True,
    )
    db.add(driver)
    db.flush()  # Populates driver.id

    embedding_record = FaceEmbedding(
        driver_id=driver.id,
        embedding_data=aggregated_vector.tobytes(),
        sample_count=len(valid_embeddings),
        average_sharpness=avg_sharpness,
    )
    db.add(embedding_record)
    db.commit()
    db.refresh(driver)

    logger.info(f"Successfully enrolled driver '{driver.name}' ({driver.id}) with {len(valid_embeddings)} samples.")

    driver_response = DriverResponse(
        id=driver.id,
        name=driver.name,
        license_number=driver.license_number,
        notes=driver.notes,
        is_active=driver.is_active,
        consent_given=driver.consent_given,
        enrolled_at=driver.enrolled_at,
        updated_at=driver.updated_at,
        sample_count=len(valid_embeddings),
    )

    return DriverEnrollResult(
        status="success",
        message=f"Driver '{driver.name}' successfully enrolled with {len(valid_embeddings)} verified face samples.",
        driver=driver_response,
        quality_report=quality_reports,
    )


@router.post(
    "/api/drivers/{driver_id}/re-enroll",
    response_model=DriverEnrollResult,
    summary="Re-enroll Existing Driver",
)
def reenroll_driver(
    driver_id: str,
    payload: DriverReenroll,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Update an existing driver's biometric template with fresh face samples."""
    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Driver with ID '{driver_id}' not found.",
        )

    if payload.capture_from_camera:
        frames = capture_samples_from_camera(count=settings.FACE_ENROLL_SAMPLES_REQUIRED)
    elif payload.samples:
        if len(payload.samples) < settings.FACE_ENROLL_SAMPLES_REQUIRED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Re-enrollment requires at least {settings.FACE_ENROLL_SAMPLES_REQUIRED} face samples. Received: {len(payload.samples)}.",
            )
        frames = [decode_base64_image(s) for s in payload.samples]
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide either 'samples' or set 'capture_from_camera=True'.",
        )

    quality_reports, valid_embeddings = process_enrollment_samples(
        frames, required_count=settings.FACE_ENROLL_SAMPLES_REQUIRED
    )

    if len(valid_embeddings) < settings.FACE_ENROLL_SAMPLES_REQUIRED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": f"Insufficient usable face samples: {len(valid_embeddings)} accepted out of {settings.FACE_ENROLL_SAMPLES_REQUIRED} required.",
                "quality_reports": [q.model_dump() for q in quality_reports],
            },
        )

    aggregated_vector = face_engine.aggregate_embeddings(valid_embeddings)
    avg_sharpness = float(np.mean([q.sharpness for q in quality_reports if q.accepted]))

    # Remove existing embeddings
    db.query(FaceEmbedding).filter(FaceEmbedding.driver_id == driver.id).delete()

    # Add new embedding template
    new_embedding = FaceEmbedding(
        driver_id=driver.id,
        embedding_data=aggregated_vector.tobytes(),
        sample_count=len(valid_embeddings),
        average_sharpness=avg_sharpness,
    )
    db.add(new_embedding)
    driver.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(driver)

    logger.info(f"Re-enrolled driver '{driver.name}' ({driver.id}) with {len(valid_embeddings)} new samples.")

    driver_response = DriverResponse(
        id=driver.id,
        name=driver.name,
        license_number=driver.license_number,
        notes=driver.notes,
        is_active=driver.is_active,
        consent_given=driver.consent_given,
        enrolled_at=driver.enrolled_at,
        updated_at=driver.updated_at,
        sample_count=len(valid_embeddings),
    )

    return DriverEnrollResult(
        status="success",
        message=f"Biometric template for '{driver.name}' successfully updated.",
        driver=driver_response,
        quality_report=quality_reports,
    )


@router.delete("/api/drivers/{driver_id}", summary="Delete Enrolled Driver")
def delete_driver(
    driver_id: str,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Permanently delete a driver and their associated biometric templates."""
    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Driver with ID '{driver_id}' not found.",
        )

    driver_name = driver.name
    db.delete(driver)
    db.commit()

    logger.info(f"Deleted driver '{driver_name}' (ID: {driver_id}) and biometric templates.")
    return {
        "status": "success",
        "message": f"Driver '{driver_name}' and all associated biometric data permanently deleted.",
        "deleted_driver_id": driver_id,
    }


@router.post(
    "/api/recognition/verify-frame",
    response_model=RecognitionResult,
    summary="Verify Driver from Single Frame",
)
def verify_frame(
    image_base64: str | None = None,
    current_user: User = Depends(require_authenticated),
    db: Session = Depends(get_db),
):
    """
    Analyze a frame for facial biometrics against all enrolled drivers:
    - If image_base64 is provided: decodes and processes the submitted image
    - If omitted: captures the current live frame from the active camera stream
    - Returns structured RecognitionResult ('authorized', 'uncertain', 'unknown', 'no_face', 'multiple_faces')
    """
    if image_base64:
        frame = decode_base64_image(image_base64)
    else:
        frame = camera_stream.get_latest_frame(annotated=False)
        if frame is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Camera feed not active and no image was provided.",
            )

    enrolled = load_enrolled_driver_embeddings(db)
    result = face_engine.recognize_frame(frame, enrolled, timestamp=time.time())
    return result
