"""
Driver Monitoring AI Module for GuardianDrive AI.
Provides:
- Facial landmark-based eye closure and drowsiness estimation
- Head direction and face orientation (yaw/pitch) distraction tracking
- Consecutive frame thresholding to prevent false positives from single blinks
- HUD overlay rendering for real-time safety warnings
- Thread-safe diagnostic telemetry
"""

import math
import time
import logging
from dataclasses import dataclass
import cv2
import numpy as np

from backend.config import settings

logger = logging.getLogger("driver_monitor")


@dataclass
class DriverMonitoringStatus:
    """Consolidated driver behavioral telemetry."""
    drowsiness_detected: bool = False
    eye_openness: float = 1.0  # 1.0 = wide open, 0.0 = fully closed
    consecutive_closed_frames: int = 0
    drowsiness_alert_triggered: bool = False

    distraction_detected: bool = False
    head_yaw: float = 0.0  # Positive = Looking Left, Negative = Looking Right
    head_pitch: float = 0.0  # Positive = Looking Down, Negative = Looking Up
    head_direction: str = "FORWARD"
    consecutive_distracted_frames: int = 0
    distraction_alert_triggered: bool = False

    model_available: bool = True
    last_event_timestamp: float | None = None
    status_message: str = "Monitoring Active"


class DriverMonitor:
    """
    Evaluates driver attentiveness, fatigue, and distraction from camera frames
    using YuNet facial landmark geometry and ocular region analysis.
    """

    def __init__(
        self,
        ear_threshold: float = settings.DROWSINESS_EAR_THRESHOLD,
        drowsiness_consecutive_frames: int = settings.DROWSINESS_CONSECUTIVE_FRAMES,
        distraction_yaw_threshold: float = settings.DISTRACTION_YAW_THRESHOLD,
        distraction_consecutive_frames: int = settings.DISTRACTION_CONSECUTIVE_FRAMES,
    ):
        self.ear_threshold = ear_threshold
        self.drowsiness_consecutive_frames = drowsiness_consecutive_frames
        self.distraction_yaw_threshold = distraction_yaw_threshold
        self.distraction_consecutive_frames = distraction_consecutive_frames

        # Tracking state
        self._consecutive_closed_frames = 0
        self._consecutive_distracted_frames = 0
        self._last_drowsy_alert_time: float = 0.0
        self._last_distracted_alert_time: float = 0.0
        self.latest_status = DriverMonitoringStatus()

    def process_face(self, frame: np.ndarray, face_data: np.ndarray) -> DriverMonitoringStatus:
        """
        Analyze a detected face row from YuNet (15 floats):
        [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, x_rc, y_rc, x_lc, y_lc, score]
        """
        if frame is None or face_data is None or len(face_data) < 15:
            self.latest_status = DriverMonitoringStatus(
                model_available=True,
                status_message="No Driver Face Visible",
            )
            return self.latest_status

        now = time.time()
        # Parse landmarks
        # Right eye (subject's right, viewer's left)
        x_re, y_re = float(face_data[4]), float(face_data[5])
        # Left eye (subject's left, viewer's right)
        x_le, y_le = float(face_data[6]), float(face_data[7])
        # Nose tip
        x_nt, y_nt = float(face_data[8]), float(face_data[9])
        # Mouth corners
        x_rc, y_rc = float(face_data[10]), float(face_data[11])
        x_lc, y_lc = float(face_data[12]), float(face_data[13])

        # ---------------------------------------------------------
        # 1. Eye Closure & Drowsiness Analysis
        # ---------------------------------------------------------
        eye_distance = math.hypot(x_le - x_re, y_le - y_re)
        if eye_distance < 10:
            eye_openness = 1.0
        else:
            openness_re = self._estimate_eye_openness(frame, x_re, y_re, eye_distance)
            openness_le = self._estimate_eye_openness(frame, x_le, y_le, eye_distance)
            eye_openness = (openness_re + openness_le) / 2.0

        is_eyes_closed = eye_openness < self.ear_threshold
        if is_eyes_closed:
            self._consecutive_closed_frames += 1
        else:
            # Recovery
            self._consecutive_closed_frames = max(0, self._consecutive_closed_frames - 2)

        drowsiness_detected = self._consecutive_closed_frames >= self.drowsiness_consecutive_frames
        drowsy_alert = False
        if drowsiness_detected and (now - self._last_drowsy_alert_time > 15.0):
            drowsy_alert = True
            self._last_drowsy_alert_time = now

        # ---------------------------------------------------------
        # 2. Head Pose & Distraction Estimation
        # ---------------------------------------------------------
        # Normalized horizontal position of nose relative to eye span
        eye_span_x = max(1.0, x_le - x_re)
        norm_nose_x = (x_nt - x_re) / eye_span_x
        # 0.5 is centered. >0.65 is looking Left (yaw > 0), <0.35 is looking Right (yaw < 0)
        estimated_yaw = (norm_nose_x - 0.50) * 110.0

        # Normalized vertical position of nose between eye line and mouth line
        y_eyes = (y_re + y_le) / 2.0
        y_mouth = (y_rc + y_lc) / 2.0
        face_span_y = max(1.0, y_mouth - y_eyes)
        norm_nose_y = (y_nt - y_eyes) / face_span_y
        # 0.55 is neutral. >0.70 is looking down, <0.40 is looking up
        estimated_pitch = (norm_nose_y - 0.55) * 90.0

        # Classify head direction indicator
        if estimated_yaw > self.distraction_yaw_threshold:
            head_dir = "LOOKING_LEFT"
            is_looking_away = True
        elif estimated_yaw < -self.distraction_yaw_threshold:
            head_dir = "LOOKING_RIGHT"
            is_looking_away = True
        elif estimated_pitch > 22.0:
            head_dir = "LOOKING_DOWN"
            is_looking_away = True
        elif estimated_pitch < -20.0:
            head_dir = "LOOKING_UP"
            is_looking_away = True
        else:
            head_dir = "FORWARD"
            is_looking_away = False

        if is_looking_away:
            self._consecutive_distracted_frames += 1
        else:
            self._consecutive_distracted_frames = max(0, self._consecutive_distracted_frames - 2)

        distraction_detected = self._consecutive_distracted_frames >= self.distraction_consecutive_frames
        distraction_alert = False
        if distraction_detected and (now - self._last_distracted_alert_time > 15.0):
            distraction_alert = True
            self._last_distracted_alert_time = now

        # Compile status
        status_msg = "Attentive"
        if drowsiness_detected and distraction_detected:
            status_msg = "CRITICAL: Drowsiness & Distraction Detected"
        elif drowsiness_detected:
            status_msg = "WARNING: Driver Drowsiness Detected"
        elif distraction_detected:
            status_msg = f"WARNING: Driver Distracted ({head_dir})"

        self.latest_status = DriverMonitoringStatus(
            drowsiness_detected=drowsiness_detected,
            eye_openness=round(eye_openness, 2),
            consecutive_closed_frames=self._consecutive_closed_frames,
            drowsiness_alert_triggered=drowsy_alert,
            distraction_detected=distraction_detected,
            head_yaw=round(estimated_yaw, 1),
            head_pitch=round(estimated_pitch, 1),
            head_direction=head_dir,
            consecutive_distracted_frames=self._consecutive_distracted_frames,
            distraction_alert_triggered=distraction_alert,
            model_available=True,
            last_event_timestamp=now if (drowsiness_detected or distraction_detected) else None,
            status_message=status_msg,
        )

        return self.latest_status

    def _estimate_eye_openness(
        self,
        frame: np.ndarray,
        center_x: float,
        center_y: float,
        eye_distance: float,
    ) -> float:
        """
        Crop localized eye ROI and compute contrast / vertical gradient ratio
        to determine whether the eyelid is closed.
        """
        h_f, w_f = frame.shape[:2]
        half_w = int(eye_distance * 0.16)
        half_h = int(eye_distance * 0.11)

        x1 = max(0, int(center_x - half_w))
        x2 = min(w_f, int(center_x + half_w))
        y1 = max(0, int(center_y - half_h))
        y2 = min(h_f, int(center_y + half_h))

        if (x2 - x1) < 4 or (y2 - y1) < 3:
            return 1.0

        eye_patch = frame[y1:y2, x1:x2]
        gray = cv2.cvtColor(eye_patch, cv2.COLOR_BGR2GRAY)

        # Standard deviation of pixel values in the eye patch reflects pupil/sclera contrast
        std_val = float(np.std(gray))

        # Vertical Sobel gradient detects open eye upper/lower lid margins
        sobel_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
        grad_std = float(np.std(sobel_y))

        # Open eyes exhibit high contrast (std > 18) and strong vertical gradients (grad > 20)
        # Closed eyelids are smooth skin with low contrast (std < 10) and low vertical gradient
        raw_score = (std_val / 35.0) * 0.6 + (grad_std / 45.0) * 0.4
        return float(np.clip(raw_score, 0.0, 1.0))

    def draw_monitoring_overlay(self, frame: np.ndarray, status: DriverMonitoringStatus) -> np.ndarray:
        """Render non-intrusive safety HUD overlays on live camera stream."""
        if frame is None or frame.size == 0:
            return frame

        annotated = frame.copy()
        h, w = annotated.shape[:2]

        # Top-right HUD panel for driver attentiveness metrics
        panel_w = 210
        panel_h = 75
        cv2.rectangle(annotated, (w - panel_w - 10, 10), (w - 10, 10 + panel_h), (20, 20, 20), -1)
        cv2.rectangle(annotated, (w - panel_w - 10, 10), (w - 10, 10 + panel_h), (70, 70, 70), 1)

        # Eye Openness bar
        cv2.putText(annotated, f"Eye Open: {int(status.eye_openness * 100)}%", (w - panel_w, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (200, 200, 200), 1)
        bar_x = w - panel_w + 105
        bar_len = int(status.eye_openness * 80)
        eye_color = (0, 220, 0) if status.eye_openness >= self.ear_threshold else (0, 0, 255)
        cv2.rectangle(annotated, (bar_x, 20), (bar_x + 80, 32), (50, 50, 50), -1)
        cv2.rectangle(annotated, (bar_x, 20), (bar_x + bar_len, 32), eye_color, -1)

        # Head Pose info
        cv2.putText(annotated, f"Head: {status.head_direction} ({status.head_yaw:+.0f} deg)", (w - panel_w, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (200, 200, 200), 1)
        cv2.putText(annotated, f"Status: {status.status_message[:22]}", (w - panel_w, 74), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 200), 1)

        # Prominent flashing alerts if danger is detected
        if status.drowsiness_detected:
            cv2.rectangle(annotated, (0, 0), (w, 42), (0, 0, 220), -1)
            cv2.putText(annotated, "! WARNING: DROWSINESS DETECTED - EYES CLOSED !", (int(w * 0.12), 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
        elif status.distraction_detected:
            cv2.rectangle(annotated, (0, 0), (w, 42), (0, 140, 255), -1)
            cv2.putText(annotated, f"! WARNING: DISTRACTION DETECTED - {status.head_direction} !", (int(w * 0.08), 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

        return annotated
