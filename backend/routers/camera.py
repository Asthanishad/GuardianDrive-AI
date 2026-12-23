"""
Camera & Video Streaming Router for GuardianDrive AI.
Provides:
- Real-time MJPEG video streaming (/api/stream/video_feed)
- Live camera telemetry and detection metrics (/api/camera/status)
- Hardware stream controls: start, stop, restart, recalibrate (/api/camera/control)
- Snapshot captures for evidence logging (/api/camera/snapshot)
"""

import time
import logging
from typing import Literal
from fastapi import APIRouter, HTTPException, Query, Response, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from cv_engine.camera_stream import CameraStream
from cv_engine.motion_detector import MotionDetector
from backend.config import settings
from backend.models import User
from backend.auth import get_current_user, require_owner, require_authenticated

logger = logging.getLogger("camera_router")

router = APIRouter(tags=["Camera & Video Feed"])

# Initialize singleton computer vision pipeline
motion_detector = MotionDetector(
    min_area=settings.MOTION_MIN_AREA,
    threshold=settings.MOTION_THRESHOLD,
    blur_size=settings.MOTION_BLUR_SIZE,
)

camera_stream = CameraStream(
    camera_index=settings.CAMERA_INDEX,
    width=settings.FRAME_WIDTH,
    height=settings.FRAME_HEIGHT,
    target_fps=settings.TARGET_FPS,
    use_synthetic_fallback=settings.USE_SYNTHETIC_FALLBACK,
    motion_detector=motion_detector,
)


class CameraControlRequest(BaseModel):
    action: Literal["start", "stop", "restart", "reset_background"]


def generate_mjpeg_stream():
    """Generator function that yields MJPEG multipart frame chunks."""
    target_interval = 1.0 / max(1, settings.TARGET_FPS)

    while True:
        start_time = time.time()
        frame_bytes = camera_stream.get_jpeg_frame(annotated=True, quality=80)

        if frame_bytes is not None:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Content-Length: " + str(len(frame_bytes)).encode() + b"\r\n\r\n"
                + frame_bytes + b"\r\n"
            )
        else:
            time.sleep(0.05)

        elapsed = time.time() - start_time
        sleep_needed = target_interval - elapsed
        if sleep_needed > 0:
            time.sleep(sleep_needed)


@router.get("/api/stream/video_feed", summary="Live MJPEG Video Stream")
def video_feed(current_user: User = Depends(get_current_user)):
    """
    Continuous multipart MJPEG stream displaying live camera feed with
    real-time motion detection bounding boxes, telemetry overlays, and status indicators.
    Consumable natively in HTML <img> tags or React dashboard components.
    Requires authentication via Bearer token or 'token' query parameter.
    """
    if camera_stream.state.value == "STOPPED":
        # Auto-start stream if idle
        camera_stream.start()

    return StreamingResponse(
        generate_mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/api/camera/status", summary="Live Camera & Detection Telemetry")
def get_camera_status(current_user: User = Depends(require_authenticated)):
    """Retrieve atomic telemetry of camera state, motion percentage, FPS, and bounding boxes."""
    telemetry = camera_stream.get_telemetry()
    return {
        "status": "success",
        "data": {
            "state": telemetry.state.value,
            "source_type": telemetry.source_type,
            "fps": telemetry.fps,
            "frame_count": telemetry.frame_count,
            "motion_detected": telemetry.motion_detected,
            "motion_percentage": telemetry.motion_percentage,
            "motion_area": telemetry.motion_area,
            "bounding_boxes": [
                {"x": b[0], "y": b[1], "width": b[2], "height": b[3]}
                for b in telemetry.bounding_boxes
            ],
            "active_driver": telemetry.active_driver_name,
            "verification_status": telemetry.verification_status,
            "timestamp": telemetry.last_frame_timestamp,
            "drowsiness_detected": telemetry.drowsiness_detected,
            "eye_openness": telemetry.eye_openness,
            "distraction_detected": telemetry.distraction_detected,
            "head_direction": telemetry.head_direction,
            "head_yaw": telemetry.head_yaw,
            "head_pitch": telemetry.head_pitch,
            "monitoring_status": telemetry.monitoring_status_message,
        },
    }


@router.post("/api/camera/control", summary="Control Camera Stream")
def control_camera(req: CameraControlRequest, current_user: User = Depends(require_owner)):
    """Start, stop, restart, or recalibrate the camera capture pipeline. Owners only."""
    action = req.action
    logger.info(f"Camera control action requested: {action} by {current_user.username}")

    if action == "start":
        camera_stream.start()
        message = "Camera stream started."
    elif action == "stop":
        camera_stream.stop()
        message = "Camera stream safely stopped and hardware released."
    elif action == "restart":
        camera_stream.restart()
        message = "Camera stream restarted."
    elif action == "reset_background":
        motion_detector.reset_background()
        message = "Motion detector background baseline recalibrated."
    else:
        raise HTTPException(status_code=400, detail=f"Invalid action: {action}")

    telemetry = camera_stream.get_telemetry()
    return {
        "status": "success",
        "message": message,
        "current_state": telemetry.state.value,
        "source_type": telemetry.source_type,
    }


@router.get("/api/camera/snapshot", summary="Capture Single Snapshot")
def get_snapshot(
    annotated: bool = Query(True, description="Whether to include HUD overlay"),
    current_user: User = Depends(require_owner),
):
    """Capture and download a single JPEG snapshot of the current frame."""
    frame_bytes = camera_stream.get_jpeg_frame(annotated=annotated, quality=90)
    if not frame_bytes:
        raise HTTPException(status_code=503, detail="Camera feed not active or frame unavailable.")

    return Response(content=frame_bytes, media_type="image/jpeg")
