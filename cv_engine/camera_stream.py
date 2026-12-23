"""
Camera Stream Manager for GuardianDrive AI.
Provides a thread-safe, resilient video ingestion pipeline:
- Native Windows DirectShow (CAP_DSHOW) webcam capture with CAP_MSMF fallback
- Automatic fallback to synthetic cabin simulation when webcam is unavailable
- Non-blocking threaded frame acquisition
- Real-time motion detection integration
- High-performance JPEG encoder for MJPEG HTTP streaming
"""

import time
import threading
import logging
from enum import Enum
from dataclasses import dataclass, field
import cv2
import numpy as np

from .motion_detector import MotionDetector, MotionResult
from .test_video import SyntheticVideoGenerator
from .driver_monitor import DriverMonitor, DriverMonitoringStatus

logger = logging.getLogger("camera_stream")


class CameraState(str, Enum):
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    STREAMING = "STREAMING"
    FALLBACK = "FALLBACK"
    ERROR = "ERROR"


@dataclass
class CameraTelemetry:
    """Live telemetry data for the camera feed."""
    state: CameraState
    source_type: str  # "WEBCAM", "FILE", "SYNTHETIC"
    fps: float
    frame_count: int
    motion_detected: bool
    motion_percentage: float
    motion_area: int
    bounding_boxes: list[tuple[int, int, int, int]] = field(default_factory=list)
    active_driver_name: str | None = None
    verification_status: str = "INITIALIZING"  # "AUTHORIZED", "UNKNOWN", "UNCERTAIN", "NONE"
    last_frame_timestamp: float = 0.0
    drowsiness_detected: bool = False
    eye_openness: float = 1.0
    distraction_detected: bool = False
    head_direction: str = "FORWARD"
    head_yaw: float = 0.0
    head_pitch: float = 0.0
    monitoring_status_message: str = "Normal"


class CameraStream:
    """
    Robust threaded camera stream pipeline.
    Maintains a dedicated reader thread to prevent frame buffer lag and ensure smooth streaming.
    """

    def __init__(
        self,
        camera_index: int = 0,
        video_source: str | None = None,
        width: int = 640,
        height: int = 480,
        target_fps: int = 20,
        use_synthetic_fallback: bool = True,
        force_synthetic: bool = False,
        motion_detector: MotionDetector | None = None,
    ):
        self.camera_index = camera_index
        self.video_source = video_source  # Can be a file path or URL
        self.width = width
        self.height = height
        self.target_fps = target_fps
        self.use_synthetic_fallback = use_synthetic_fallback
        self.force_synthetic = force_synthetic

        self.motion_detector = motion_detector or MotionDetector()
        self.synthetic_gen = SyntheticVideoGenerator(width=width, height=height, fps=target_fps)

        # Threading and synchronization
        self._lock = threading.Lock()
        self._cap_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._running = False
        self._cap: cv2.VideoCapture | None = None

        # State tracking
        self.state = CameraState.STOPPED
        self.source_type = "NONE"
        self._latest_raw_frame: np.ndarray | None = None
        self._latest_annotated_frame: np.ndarray | None = None
        self._latest_motion_result = MotionResult(False, 0, 0.0)

        # Telemetry metrics
        self.frame_count = 0
        self.fps = 0.0
        self._fps_counter = 0
        self._fps_timer = time.time()
        self.last_frame_time = 0.0

        # Verification tag (injected by face engine)
        self.active_driver_name: str | None = None
        self.verification_status: str = "NONE"
        self.face_recognizer_callback = None
        self.face_annotator_callback = None
        self._face_frame_skip = 4
        self._face_frame_counter = 0
        self._latest_recognition_result = None

        # Driver Monitoring AI
        self.driver_monitor = DriverMonitor()

    def set_face_pipeline(self, recognizer_func, annotator_func=None, frame_skip: int = 4):
        """Register callbacks for periodic face recognition and annotation rendering."""
        with self._lock:
            self.face_recognizer_callback = recognizer_func
            self.face_annotator_callback = annotator_func
            self._face_frame_skip = max(1, frame_skip)

    def start(self):
        """Start the video capture pipeline in a dedicated background thread."""
        with self._lock:
            if self._running:
                logger.info("Camera stream already running.")
                return

            self._running = True
            self.state = CameraState.STARTING
            self._thread = threading.Thread(target=self._capture_loop, daemon=True, name="CameraCaptureThread")
            self._thread.start()
            logger.info("Camera stream thread initiated.")

    def stop(self):
        """Stop the video capture pipeline and release camera hardware safely."""
        with self._lock:
            if not self._running and self.state == CameraState.STOPPED:
                return
            self._running = False

        if self._thread and self._thread.is_alive():
            if threading.current_thread() != self._thread:
                self._thread.join(timeout=3.0)
            self._thread = None

        self._release_camera()
        with self._lock:
            self.state = CameraState.STOPPED
            logger.info("Camera stream safely terminated and hardware released.")

    def restart(self):
        """Restart the camera capture pipeline."""
        self.stop()
        time.sleep(0.3)
        self.start()

    def _init_hardware_capture(self) -> bool:
        """Attempt to initialize OpenCV hardware webcam with Windows-optimized backends."""
        if self.force_synthetic:
            return False

        if not self._running:
            return False

        with self._cap_lock:
            if self.video_source:
                logger.info(f"Opening video file source: {self.video_source}")
                self._cap = cv2.VideoCapture(self.video_source)
                if self._cap.isOpened():
                    self.source_type = "FILE"
                    return True

            # On Windows, DirectShow (CAP_DSHOW) is substantially faster and avoids camera locking issues
            logger.info(f"Attempting to open camera index {self.camera_index} with cv2.CAP_DSHOW...")
            try:
                self._cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
            except Exception:
                self._cap = None

            if self._cap is None or not self._cap.isOpened():
                logger.info("DirectShow unavailable or failed. Retrying with default backend...")
                try:
                    self._cap = cv2.VideoCapture(self.camera_index)
                except Exception:
                    self._cap = None

            if self._cap and self._cap.isOpened():
                # Configure camera hardware properties
                self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                self._cap.set(cv2.CAP_PROP_FPS, self.target_fps)

                # Test-read a single frame to verify real feed
                ret, test_frame = self._cap.read()
                if ret and test_frame is not None and test_frame.size > 0:
                    self.source_type = "WEBCAM"
                    logger.info(f"Hardware camera index {self.camera_index} initialized successfully ({test_frame.shape[1]}x{test_frame.shape[0]}).")
                    return True
                else:
                    logger.warning("Hardware camera opened but failed to yield valid initial frame.")
                    try:
                        self._cap.release()
                    except Exception:
                        pass
                    self._cap = None

            return False

    def _release_camera(self):
        """Release VideoCapture resources cleanly."""
        with self._cap_lock:
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception as e:
                    logger.warning(f"Error releasing VideoCapture: {e}")
                finally:
                    self._cap = None

    def _capture_loop(self):
        """Continuous background capture loop."""
        hardware_ok = self._init_hardware_capture()

        if hardware_ok:
            self.state = CameraState.STREAMING
        elif self.use_synthetic_fallback:
            logger.warning("Physical webcam unavailable. Engaging synthetic video fallback generator.")
            self.state = CameraState.FALLBACK
            self.source_type = "SYNTHETIC"
        else:
            logger.error("Webcam unavailable and synthetic fallback is disabled.")
            self.state = CameraState.ERROR
            self._running = False
            return

        frame_interval = 1.0 / max(1, self.target_fps)

        while self._running:
            loop_start = time.time()
            frame = None

            if self.state == CameraState.STREAMING and self._cap:
                ret, raw = self._cap.read()
                if ret and raw is not None and raw.size > 0:
                    frame = raw
                else:
                    # Camera connection dropped or video file finished
                    if self.source_type == "FILE":
                        # Loop video file for continuous testing
                        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret, raw = self._cap.read()
                        if ret and raw is not None:
                            frame = raw
                    elif self.use_synthetic_fallback:
                        logger.warning("Camera read failure during streaming. Switching to fallback.")
                        self._release_camera()
                        self.state = CameraState.FALLBACK
                        self.source_type = "SYNTHETIC"

            if frame is None and self.state == CameraState.FALLBACK:
                frame = self.synthetic_gen.generate_frame()

            if frame is not None:
                # Ensure target resolution
                if frame.shape[1] != self.width or frame.shape[0] != self.height:
                    frame = cv2.resize(frame, (self.width, self.height))

                # Process motion detection
                motion_result = self.motion_detector.process_frame(frame)
                annotated = self.motion_detector.draw_annotations(frame, motion_result)

                # Process face recognition callback if registered
                if self.face_recognizer_callback is not None:
                    self._face_frame_counter += 1
                    if self._face_frame_counter >= self._face_frame_skip:
                        self._face_frame_counter = 0
                        try:
                            rec_result = self.face_recognizer_callback(frame)
                            self._latest_recognition_result = rec_result
                            if rec_result:
                                if rec_result.status == "authorized" and rec_result.driver:
                                    self.active_driver_name = rec_result.driver.name
                                    self.verification_status = "AUTHORIZED"
                                elif rec_result.status == "uncertain" and rec_result.driver:
                                    self.active_driver_name = f"{rec_result.driver.name}?"
                                    self.verification_status = "UNCERTAIN"
                                elif rec_result.status == "unknown":
                                    self.active_driver_name = "Unknown Driver"
                                    self.verification_status = "UNKNOWN"
                                elif rec_result.status == "multiple_faces":
                                    self.active_driver_name = f"Multiple ({rec_result.face_count})"
                                    self.verification_status = "MULTIPLE_FACES"
                                elif rec_result.status == "no_face":
                                    self.active_driver_name = None
                                    self.verification_status = "NONE"
                        except Exception as e:
                            logger.error(f"Error in face recognizer callback: {e}")

                # Draw face recognition annotations if available
                if self._latest_recognition_result is not None and self.face_annotator_callback is not None:
                    try:
                        annotated = self.face_annotator_callback(annotated, self._latest_recognition_result)
                    except Exception as e:
                        logger.error(f"Error in face annotator callback: {e}")

                # Draw driver attentiveness & drowsiness monitoring HUD
                try:
                    annotated = self.driver_monitor.draw_monitoring_overlay(annotated, self.driver_monitor.latest_status)
                except Exception as e:
                    logger.error(f"Error rendering driver monitoring overlay: {e}")

                # Render System HUD Header
                annotated = self._render_hud(annotated, motion_result)

                # Update state safely
                with self._lock:
                    self._latest_raw_frame = frame
                    self._latest_annotated_frame = annotated
                    self._latest_motion_result = motion_result
                    self.frame_count += 1
                    self.last_frame_time = time.time()

                # Calculate smoothed FPS
                self._fps_counter += 1
                now = time.time()
                if now - self._fps_timer >= 1.0:
                    self.fps = round(self._fps_counter / (now - self._fps_timer), 1)
                    self._fps_counter = 0
                    self._fps_timer = now

            # Throttle to target FPS
            elapsed = time.time() - loop_start
            sleep_time = frame_interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

        self._release_camera()

    def _render_hud(self, frame: np.ndarray, motion: MotionResult) -> np.ndarray:
        """Render GuardianDrive AI operational status header on the video frame."""
        h, w = frame.shape[:2]

        # Top status bar background
        cv2.rectangle(frame, (0, 0), (w, 32), (18, 22, 28), -1)
        cv2.line(frame, (0, 32), (w, 32), (45, 55, 72), 1)

        # Source indicator
        source_color = (0, 220, 100) if self.source_type == "WEBCAM" else (0, 180, 255)
        cv2.circle(frame, (12, 16), 5, source_color, -1)
        cv2.putText(
            frame,
            f"GUARDIANDRIVE AI | {self.source_type}",
            (24, 21),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

        # Motion status pill
        m_color = (0, 0, 255) if motion.motion_detected else (100, 120, 140)
        m_text = f"MOTION: {motion.motion_percentage:.1f}%" if motion.motion_detected else "MOTION: NONE"
        cv2.putText(
            frame,
            m_text,
            (w - 240, 21),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.40,
            m_color,
            1,
            cv2.LINE_AA,
        )

        # FPS indicator
        cv2.putText(
            frame,
            f"{self.fps:.0f} FPS",
            (w - 70, 21),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.40,
            (160, 180, 200),
            1,
            cv2.LINE_AA,
        )

        # Driver Identification Footer if active
        if self.active_driver_name:
            v_color = (0, 255, 128) if self.verification_status == "AUTHORIZED" else (0, 140, 255)
            cv2.rectangle(frame, (0, h - 28), (w, h), (18, 22, 28), -1)
            cv2.putText(
                frame,
                f"DRIVER: {self.active_driver_name} [{self.verification_status}]",
                (12, h - 9),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                v_color,
                1,
                cv2.LINE_AA,
            )

        return frame

    def get_latest_frame(self, annotated: bool = True) -> np.ndarray | None:
        """Get the latest captured image frame."""
        with self._lock:
            frame = self._latest_annotated_frame if annotated else self._latest_raw_frame
            return frame.copy() if frame is not None else None

    def get_jpeg_frame(self, annotated: bool = True, quality: int = 80) -> bytes | None:
        """Encode the latest frame to compressed JPEG bytes."""
        frame = self.get_latest_frame(annotated=annotated)
        if frame is None:
            return None
        success, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if success:
            return buffer.tobytes()
        return None

    def get_telemetry(self) -> CameraTelemetry:
        """Retrieve atomic snapshot of current camera stream telemetry."""
        with self._lock:
            mon = self.driver_monitor.latest_status
            return CameraTelemetry(
                state=self.state,
                source_type=self.source_type,
                fps=self.fps,
                frame_count=self.frame_count,
                motion_detected=self._latest_motion_result.motion_detected,
                motion_percentage=self._latest_motion_result.motion_percentage,
                motion_area=self._latest_motion_result.motion_area,
                bounding_boxes=list(self._latest_motion_result.bounding_boxes),
                active_driver_name=self.active_driver_name,
                verification_status=self.verification_status,
                last_frame_timestamp=self.last_frame_time,
                drowsiness_detected=mon.drowsiness_detected,
                eye_openness=mon.eye_openness,
                distraction_detected=mon.distraction_detected,
                head_direction=mon.head_direction,
                head_yaw=mon.head_yaw,
                head_pitch=mon.head_pitch,
                monitoring_status_message=mon.status_message,
            )
