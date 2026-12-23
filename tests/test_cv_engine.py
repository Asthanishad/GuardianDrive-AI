"""
Automated Unit and Integration Tests for Computer Vision & Camera Pipeline.
Tests:
- Motion detector algorithm (background adaptation, delta thresholding, bounding boxes)
- Synthetic video fallback generator
- Threaded CameraStream lifecycle (start, acquire frame, stop, resource release)
- FastAPI camera endpoints & telemetry payloads
"""

import time
import pytest
import numpy as np
import cv2
from fastapi.testclient import TestClient

from cv_engine.motion_detector import MotionDetector, MotionResult
from cv_engine.test_video import SyntheticVideoGenerator
from cv_engine.camera_stream import CameraStream, CameraState
from backend.main import app


def test_motion_detector_init():
    """Verify motion detector parameter defaults and initialization."""
    detector = MotionDetector(min_area=1200, threshold=20, blur_size=15)
    assert detector.min_area == 1200
    assert detector.threshold == 20
    assert detector.blur_size == 15
    assert detector.background_model is None


def test_motion_detector_no_motion():
    """Verify that identical static frames produce zero motion detection."""
    detector = MotionDetector(min_area=500, threshold=25)

    # Base gray frame
    base_frame = np.full((480, 640, 3), 120, dtype=np.uint8)

    # First frame seeds background model
    res1 = detector.process_frame(base_frame)
    assert not res1.motion_detected
    assert res1.motion_area == 0

    # Second identical frame must detect NO motion
    res2 = detector.process_frame(base_frame)
    assert not res2.motion_detected
    assert res2.motion_percentage == 0.0
    assert len(res2.bounding_boxes) == 0


def test_motion_detector_with_motion():
    """Verify that an altered region triggers motion detection and bounding boxes."""
    detector = MotionDetector(min_area=500, threshold=25)

    frame_baseline = np.full((480, 640, 3), 100, dtype=np.uint8)
    detector.process_frame(frame_baseline)
    detector.process_frame(frame_baseline)

    # Introduce a 100x100 white block (area = 10,000 > min_area 500)
    frame_with_motion = frame_baseline.copy()
    cv2.rectangle(frame_with_motion, (200, 150), (300, 250), (255, 255, 255), -1)

    result = detector.process_frame(frame_with_motion)

    assert result.motion_detected is True
    assert result.motion_area >= 500
    assert result.motion_percentage > 0.0
    assert len(result.bounding_boxes) >= 1

    # Verify annotation rendering
    annotated = detector.draw_annotations(frame_with_motion, result)
    assert annotated.shape == frame_with_motion.shape
    assert annotated.dtype == np.uint8


def test_synthetic_video_generator():
    """Verify synthetic cabin stream generates valid frames with expected dimensions."""
    generator = SyntheticVideoGenerator(width=640, height=480, fps=20)

    frame1 = generator.generate_frame()
    assert isinstance(frame1, np.ndarray)
    assert frame1.shape == (480, 640, 3)
    assert frame1.dtype == np.uint8
    assert np.mean(frame1) > 0  # Not a blank black screen

    # Check incrementing frame count
    assert generator.frame_count == 1
    frame2 = generator.generate_frame()
    assert generator.frame_count == 2


def test_camera_stream_synthetic_fallback():
    """Verify CameraStream safely falls back to synthetic video on non-existent hardware."""
    # Use invalid camera index 999 to force fallback
    stream = CameraStream(
        camera_index=999,
        width=320,
        height=240,
        target_fps=15,
        use_synthetic_fallback=True,
    )

    try:
        stream.start()
        # Allow thread to initialize
        time.sleep(0.5)

        telemetry = stream.get_telemetry()
        assert telemetry.state in (CameraState.FALLBACK, CameraState.STREAMING)
        assert telemetry.source_type in ("SYNTHETIC", "WEBCAM")

        # Verify frame extraction
        frame = stream.get_latest_frame(annotated=True)
        assert frame is not None
        assert frame.shape == (240, 320, 3)

        # Verify JPEG encoding header (0xFF, 0xD8)
        jpeg_bytes = stream.get_jpeg_frame(annotated=True)
        assert jpeg_bytes is not None
        assert len(jpeg_bytes) > 100
        assert jpeg_bytes[:2] == b"\xff\xd8"
    finally:
        stream.stop()
        assert stream.state == CameraState.STOPPED


def test_fastapi_camera_endpoints():
    """Verify FastAPI root and camera telemetry endpoints with authentication checks."""
    from backend.routers.camera import camera_stream
    from backend.auth import get_current_user
    from backend.models import User, UserRole

    camera_stream.force_synthetic = True

    with TestClient(app) as client:
        # Test Root Status (Public)
        resp_root = client.get("/")
        assert resp_root.status_code == 200
        data_root = resp_root.json()
        assert data_root["status"] == "OPERATIONAL"
        assert data_root["service"] == "GuardianDrive AI"

        # Test Health Check (Public)
        resp_health = client.get("/api/health")
        assert resp_health.status_code == 200
        data_health = resp_health.json()
        assert data_health["status"] == "healthy"
        assert "camera" in data_health

        # Test Unauthenticated access to protected camera endpoints (must return 401)
        resp_unauth = client.get("/api/camera/status")
        assert resp_unauth.status_code == 401
        resp_unauth_ctrl = client.post("/api/camera/control", json={"action": "reset_background"})
        assert resp_unauth_ctrl.status_code == 401

        # Test Authenticated Owner access
        mock_owner = User(
            id="test-cv-owner",
            username="owner_tester",
            email="owner_tester@guardiandrive.local",
            full_name="CV Test Owner",
            role=UserRole.PRIMARY_OWNER,
            is_active=True,
        )
        app.dependency_overrides[get_current_user] = lambda: mock_owner
        try:
            # Test Telemetry Status
            resp_status = client.get("/api/camera/status")
            assert resp_status.status_code == 200
            data_status = resp_status.json()
            assert data_status["status"] == "success"
            assert "state" in data_status["data"]
            assert "fps" in data_status["data"]

            # Test Camera Control: Reset Background
            resp_ctrl = client.post("/api/camera/control", json={"action": "reset_background"})
            assert resp_ctrl.status_code == 200
            assert resp_ctrl.json()["status"] == "success"
        finally:
            app.dependency_overrides.pop(get_current_user, None)
