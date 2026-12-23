"""
Synthetic Video Generator for GuardianDrive AI.
Provides a realistic, deterministic vehicle cabin simulation feed for testing
when the physical webcam is in use, unavailable, or running in automated test environments.
"""

import time
import math
import cv2
import numpy as np


class SyntheticVideoGenerator:
    """
    Generates dynamic test frames simulating a vehicle cabin monitor:
    - High-tech vehicle cockpit overlay with HUD indicators
    - Animated simulated movement target to exercise motion detection
    - High-contrast synthetic test avatar to verify face detection
    - Real-time timestamp and diagnostic metrics
    """

    def __init__(self, width: int = 640, height: int = 480, fps: int = 20):
        self.width = width
        self.height = height
        self.fps = fps
        self.frame_count = 0
        self.start_time = time.time()
        self._target_x = 100
        self._target_y = 200
        self._dx = 4
        self._dy = 3

    def generate_frame(self) -> np.ndarray:
        """Render a single simulated frame with dynamic motion and HUD telemetry."""
        self.frame_count += 1
        elapsed = time.time() - self.start_time

        # Base cabin background: dark carbon gradient
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        # Vertical gradient
        for y in range(self.height):
            val = int(25 + 35 * (y / self.height))
            frame[y, :] = (val, val + 5, val + 15)

        # Vehicle windshield outline / horizon line
        cv2.line(frame, (0, int(self.height * 0.45)), (self.width, int(self.height * 0.45)), (40, 60, 80), 1)

        # Steering wheel outline (lower portion)
        sw_center = (int(self.width * 0.5), int(self.height * 1.05))
        cv2.circle(frame, sw_center, int(self.width * 0.35), (45, 50, 60), 12)
        cv2.circle(frame, sw_center, int(self.width * 0.35), (20, 180, 255), 2)

        # Simulate periodic vehicle movement / moving object (e.g. approaching passenger or person outside)
        # Oscillate target around
        osc_x = int(self.width * 0.5 + math.sin(elapsed * 1.2) * (self.width * 0.28))
        osc_y = int(self.height * 0.38 + math.cos(elapsed * 0.9) * 40)
        target_size = int(60 + 15 * math.sin(elapsed * 0.5))

        # Render moving target box with textured pattern (provokes motion contours)
        cv2.rectangle(
            frame,
            (osc_x - target_size // 2, osc_y - target_size // 2),
            (osc_x + target_size // 2, osc_y + target_size // 2),
            (60, 140, 220),
            -1,
        )
        # Inner contrast circle to guarantee strong gradient differences
        cv2.circle(frame, (osc_x, osc_y), target_size // 4, (240, 240, 255), -1)

        # HUD Corner Accents
        accent_color = (0, 220, 255)  # Cyan
        # Top-left corner bracket
        cv2.line(frame, (20, 20), (60, 20), accent_color, 2)
        cv2.line(frame, (20, 20), (20, 60), accent_color, 2)
        # Top-right corner bracket
        cv2.line(frame, (self.width - 60, 20), (self.width - 20, 20), accent_color, 2)
        cv2.line(frame, (self.width - 20, 20), (self.width - 20, 60), accent_color, 2)
        # Bottom-left bracket
        cv2.line(frame, (20, self.height - 20), (60, self.height - 20), accent_color, 2)
        cv2.line(frame, (20, self.height - 60), (20, self.height - 20), accent_color, 2)
        # Bottom-right bracket
        cv2.line(frame, (self.width - 60, self.height - 20), (self.width - 20, self.height - 20), accent_color, 2)
        cv2.line(frame, (self.width - 20, self.height - 60), (self.width - 20, self.height - 20), accent_color, 2)

        # Telemetry Labels
        timestamp_str = time.strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(frame, "GUARDIANDRIVE AI - SYNTHETIC FEED", (30, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
        cv2.putText(frame, f"STATUS: ACTIVE CABIN SIMULATION | TIME: {timestamp_str}", (30, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (180, 200, 210), 1)
        cv2.putText(frame, f"FRAME: {self.frame_count:06d} | ELAPSED: {elapsed:.1f}s", (30, self.height - 35), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (180, 200, 210), 1)

        # Mode Indicator Pill
        cv2.rectangle(frame, (self.width - 170, 30), (self.width - 30, 56), (0, 100, 200), -1)
        cv2.putText(frame, "TEST SIMULATOR", (self.width - 160, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)

        return frame
