"""
GuardianDrive AI - Computer Vision Engine Package.
Modules:
- camera_stream: Threaded camera capture, device fallback, MJPEG encoding.
- motion_detector: Frame differencing, contour analysis, sensitivity tuning.
- test_video: Synthetic animated video pattern generator for testing without webcam.
"""

from .motion_detector import MotionDetector, MotionResult
from .camera_stream import CameraStream, CameraState
from .test_video import SyntheticVideoGenerator
from .face_engine import FaceEngine, FaceSampleValidation
from .driver_monitor import DriverMonitor, DriverMonitoringStatus

__all__ = [
    "MotionDetector",
    "MotionResult",
    "CameraStream",
    "CameraState",
    "SyntheticVideoGenerator",
    "FaceEngine",
    "FaceSampleValidation",
    "DriverMonitor",
    "DriverMonitoringStatus",
]
