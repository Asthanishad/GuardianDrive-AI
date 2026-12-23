"""
Unknown Driver Processing & Evidence Capture Service for GuardianDrive AI.
Handles:
- Cooldown and deduplication to prevent snapshot flooding
- High-resolution evidence capture saved to secure storage
- Creation of SecurityEvents, ApprovalRequests, and owner SecurityAlerts
- Explicit GPS status handling ('Location unavailable' when GPS is absent)
"""

import os
import time
import uuid
import threading
import logging
import cv2
import numpy as np
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import (
    SecurityEvent,
    ApprovalRequest,
    ApprovalStatus,
    SecurityAlert,
    AlertSeverity,
)
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("unknown_driver_service")

# In-memory cooldown state lock
_cooldown_lock = threading.Lock()
_last_unknown_event_time: float = 0.0
COOLDOWN_SECONDS: float = 30.0


def process_unknown_driver_detection(
    db: Session,
    frame: np.ndarray,
    face_box: tuple[int, int, int, int] | None = None,
    face_confidence: float = 0.0,
    embedding: np.ndarray | None = None,
    force: bool = False,
) -> ApprovalRequest | None:
    """
    Handle detection of an unknown or unrecognized person at the vehicle:
    - Enforces deduplication cooldown unless forced
    - Stores evidence snapshot securely to disk
    - Explicitly sets 'Location unavailable' when GPS hardware is absent
    - Creates a PENDING ApprovalRequest and owner-only SecurityAlert
    """
    global _last_unknown_event_time

    now = time.time()
    with _cooldown_lock:
        if not force and (now - _last_unknown_event_time) < COOLDOWN_SECONDS:
            logger.debug("Unknown driver event suppressed due to active cooldown window.")
            return None
        _last_unknown_event_time = now

    # Ensure snapshot directory exists
    os.makedirs(settings.SNAPSHOT_DIR, exist_ok=True)

    # 1. Save evidence snapshot
    snapshot_filename = f"unknown_{uuid.uuid4().hex[:12]}_{int(now)}.jpg"
    snapshot_abs_path = os.path.join(settings.SNAPSHOT_DIR, snapshot_filename)

    # Annotate bounding box if available
    annotated_frame = frame.copy()
    if face_box:
        x, y, w, h = face_box
        cv2.rectangle(annotated_frame, (x, y), (x + w, y + h), (0, 0, 255), 2)
        cv2.putText(
            annotated_frame,
            f"UNKNOWN DRIVER ({face_confidence:.2f})",
            (x, max(20, y - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 0, 255),
            2,
        )

    # Stamp evidence banner with UTC timestamp and GPS status
    h_f, w_f = annotated_frame.shape[:2]
    cv2.rectangle(annotated_frame, (0, h_f - 30), (w_f, h_f), (0, 0, 0), -1)
    banner_text = f"EVIDENCE | UTC: {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(now))} | Location: Location unavailable"
    cv2.putText(
        annotated_frame,
        banner_text,
        (10, h_f - 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (255, 255, 255),
        1,
    )

    cv2.imwrite(snapshot_abs_path, annotated_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

    # 2. Create SecurityEvent
    sec_event = SecurityEvent(
        event_type="UNKNOWN_DRIVER",
        snapshot_path=snapshot_filename,
        location_status="Location unavailable",
        details=f"Unrecognized individual detected in driver seat with confidence {face_confidence:.2f}.",
    )
    db.add(sec_event)
    db.flush()

    # 3. Create ApprovalRequest
    raw_embedding_bytes = embedding.tobytes() if embedding is not None else None
    approval = ApprovalRequest(
        event_id=sec_event.id,
        snapshot_path=snapshot_filename,
        face_confidence=float(face_confidence),
        location_status="Location unavailable",
        status=ApprovalStatus.PENDING,
        cooldown_key=f"cluster_{int(now // 300)}",
        embedding_data=raw_embedding_bytes,
    )
    db.add(approval)
    db.flush()

    # 4. Create owner-only SecurityAlert
    alert = SecurityAlert(
        severity=AlertSeverity.HIGH,
        alert_type="UNKNOWN_DRIVER_DETECTED",
        title="Unknown Driver Detected",
        description="An unrecognized person was detected attempting to access or operate the vehicle. Owner review required.",
        is_read=False,
        event_id=sec_event.id,
        approval_id=approval.id,
    )
    db.add(alert)
    db.commit()
    db.refresh(approval)

    # 5. Record Audit Log
    record_audit_event(
        db=db,
        event_type="SECURITY_EVENT_UNKNOWN_DRIVER",
        status="PENDING",
        resource_type="approval_request",
        resource_id=approval.id,
        details={
            "snapshot": snapshot_filename,
            "confidence": face_confidence,
            "location": "Location unavailable",
        },
    )

    logger.info(f"Created pending approval request '{approval.id}' for unknown driver detection.")
    return approval
