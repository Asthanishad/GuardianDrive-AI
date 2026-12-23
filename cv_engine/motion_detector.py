"""
Motion Detection Module for GuardianDrive AI.
Implements frame differencing with running background estimation,
morphological noise reduction, and contour analysis for vehicular security.
"""

from dataclasses import dataclass, field
import cv2
import numpy as np


@dataclass
class MotionResult:
    """Structured telemetry output of motion analysis."""
    motion_detected: bool
    motion_area: int
    motion_percentage: float
    bounding_boxes: list[tuple[int, int, int, int]] = field(default_factory=list)
    motion_centroid: tuple[int, int] | None = None
    mask: np.ndarray | None = None


class MotionDetector:
    """
    Real-time motion detector tailored for vehicle cabin/perimeter monitoring.
    Uses running average background estimation to adapt to gradual lighting changes
    while immediately isolating abrupt movements.
    """

    def __init__(
        self,
        min_area: int = 1500,
        threshold: int = 25,
        blur_size: int = 21,
        learning_rate: float = 0.05,
    ):
        self.min_area = min_area
        self.threshold = threshold
        # Ensure blur kernel size is odd
        self.blur_size = blur_size if blur_size % 2 == 1 else blur_size + 1
        self.learning_rate = learning_rate
        self.background_model: np.ndarray | None = None
        self._consecutive_motion_frames = 0

    def reset_background(self):
        """Reset the baseline background model."""
        self.background_model = None
        self._consecutive_motion_frames = 0

    def process_frame(self, frame: np.ndarray) -> MotionResult:
        """
        Analyze a BGR image frame for motion.
        Returns a MotionResult with detection metrics and bounding boxes.
        """
        if frame is None or frame.size == 0:
            return MotionResult(
                motion_detected=False,
                motion_area=0,
                motion_percentage=0.0,
                bounding_boxes=[],
            )

        h, w = frame.shape[:2]
        total_pixels = h * w

        # Convert to grayscale and apply Gaussian blur to suppress camera sensor noise
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (self.blur_size, self.blur_size), 0)

        # Initialize background model if empty or dimensions changed
        if self.background_model is None or self.background_model.shape != blurred.shape:
            self.background_model = blurred.astype(np.float32)
            return MotionResult(
                motion_detected=False,
                motion_area=0,
                motion_percentage=0.0,
                bounding_boxes=[],
                mask=np.zeros((h, w), dtype=np.uint8),
            )

        # Compute absolute difference between current frame and background model
        frame_delta = cv2.absdiff(blurred, cv2.convertScaleAbs(self.background_model))

        # Threshold the delta image to isolate moving pixels
        _, thresh = cv2.threshold(
            frame_delta, self.threshold, 255, cv2.THRESH_BINARY
        )

        # Morphological dilation to bridge fragmented contours
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        dilated = cv2.dilate(thresh, kernel, iterations=2)

        # Extract contours of moving regions
        contours, _ = cv2.findContours(
            dilated.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        bounding_boxes: list[tuple[int, int, int, int]] = []
        total_motion_area = 0
        sum_x, sum_y = 0, 0

        for contour in contours:
            area = cv2.contourArea(contour)
            if area >= self.min_area:
                x, y, bw, bh = cv2.boundingRect(contour)
                bounding_boxes.append((x, y, bw, bh))
                total_motion_area += int(area)
                sum_x += (x + bw // 2) * area
                sum_y += (y + bh // 2) * area

        motion_detected = len(bounding_boxes) > 0
        motion_percentage = round((total_motion_area / total_pixels) * 100, 2)

        centroid = None
        if total_motion_area > 0:
            centroid = (int(sum_x / total_motion_area), int(sum_y / total_motion_area))

        # Adaptively update background model:
        # If no massive motion, update background gradually to handle ambient light shift
        # If motion detected, update background at a slower rate so moving objects don't immediately blend in
        effective_lr = self.learning_rate * 0.2 if motion_detected else self.learning_rate
        cv2.accumulateWeighted(blurred, self.background_model, effective_lr)

        if motion_detected:
            self._consecutive_motion_frames += 1
        else:
            self._consecutive_motion_frames = 0

        return MotionResult(
            motion_detected=motion_detected,
            motion_area=total_motion_area,
            motion_percentage=motion_percentage,
            bounding_boxes=bounding_boxes,
            motion_centroid=centroid,
            mask=dilated,
        )

    def draw_annotations(
        self,
        frame: np.ndarray,
        motion_result: MotionResult,
        box_color: tuple[int, int, int] = (0, 255, 255),
    ) -> np.ndarray:
        """Render motion bounding boxes and telemetry overlay onto the frame."""
        annotated = frame.copy()

        for (x, y, bw, bh) in motion_result.bounding_boxes:
            cv2.rectangle(annotated, (x, y), (x + bw, y + bh), box_color, 2)
            cv2.putText(
                annotated,
                "MOTION",
                (x, max(15, y - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                box_color,
                1,
                cv2.LINE_AA,
            )

        if motion_result.motion_centroid:
            cx, cy = motion_result.motion_centroid
            cv2.circle(annotated, (cx, cy), 4, (0, 165, 255), -1)

        return annotated
