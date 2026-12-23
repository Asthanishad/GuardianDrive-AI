"""
Face Detection & Recognition Engine for GuardianDrive AI.
Integrates OpenCV YuNet (ONNX Face Detection) and SFace (ONNX Feature Extraction).
Provides:
- Face detection with bounding box and landmark extraction
- Face alignment and 128-dimensional L2 normalized embedding generation
- Sample quality validation (sharpness, lighting, resolution, single-face guarantee)
- Vectorized cosine similarity matching with configurable threshold tiers
- Visual HUD overlays for driver recognition states
"""

import os
import logging
import threading
from dataclasses import dataclass
from typing import Literal
import cv2
import numpy as np

from backend.config import settings
from backend.schemas.recognition import RecognitionResult, MatchedDriver, FaceBoundingBox
from backend.schemas.driver import EnrollmentSampleQuality

logger = logging.getLogger("face_engine")


@dataclass
class FaceSampleValidation:
    accepted: bool
    sharpness: float
    brightness: float
    reason: str | None = None
    embedding: np.ndarray | None = None
    face_box: tuple[int, int, int, int] | None = None


class FaceEngine:
    """
    Computer vision pipeline for facial biometrics.
    Uses native OpenCV deep learning inference without external C++ compilers.
    """

    def __init__(
        self,
        detection_model_path: str = settings.FACE_MODEL_DETECTION_PATH,
        recognition_model_path: str = settings.FACE_MODEL_RECOGNITION_PATH,
        conf_threshold: float = settings.FACE_DETECTION_CONFIDENCE,
        verified_threshold: float = settings.FACE_VERIFIED_THRESHOLD,
        uncertain_threshold: float = settings.FACE_UNCERTAIN_THRESHOLD,
        min_face_size: int = settings.FACE_MIN_SIZE,
        blur_threshold: float = settings.FACE_BLUR_THRESHOLD,
    ):
        self.detection_model_path = detection_model_path
        self.recognition_model_path = recognition_model_path
        self.conf_threshold = conf_threshold
        self.verified_threshold = verified_threshold
        self.uncertain_threshold = uncertain_threshold
        self.min_face_size = min_face_size
        self.blur_threshold = blur_threshold

        self._model_lock = threading.Lock()
        self.detector: cv2.FaceDetectorYN | None = None
        self.recognizer: cv2.FaceRecognizerSF | None = None
        self._init_models()

    def _init_models(self):
        """Initialize YuNet detector and SFace recognizer if models are present on disk."""
        if os.path.exists(self.detection_model_path):
            try:
                self.detector = cv2.FaceDetectorYN.create(
                    self.detection_model_path,
                    "",
                    (320, 320),
                    score_threshold=self.conf_threshold,
                    nms_threshold=0.3,
                    top_k=5000,
                )
                logger.info(f"Loaded YuNet face detector from {self.detection_model_path}")
            except Exception as e:
                logger.warning(f"Could not initialize FaceDetectorYN: {e}")
                self.detector = None
        else:
            logger.warning(f"Detection model not found at {self.detection_model_path}")

        if os.path.exists(self.recognition_model_path):
            try:
                self.recognizer = cv2.FaceRecognizerSF.create(
                    self.recognition_model_path,
                    "",
                )
                logger.info(f"Loaded SFace recognizer from {self.recognition_model_path}")
            except Exception as e:
                logger.warning(f"Could not initialize FaceRecognizerSF: {e}")
                self.recognizer = None
        else:
            logger.warning(f"Recognition model not found at {self.recognition_model_path}")

    @property
    def is_operational(self) -> bool:
        """Return True if both neural networks are active."""
        return self.detector is not None and self.recognizer is not None

    def detect_faces(self, frame: np.ndarray) -> np.ndarray | None:
        """
        Detect faces in a BGR frame.
        Returns numpy array of detected faces or None.
        Each face row has 15 floats: [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, x_rc, y_rc, x_lc, y_lc, score]
        """
        if frame is None or frame.size == 0 or self.detector is None:
            return None

        with self._model_lock:
            h, w = frame.shape[:2]
            self.detector.setInputSize((w, h))
            retval, faces = self.detector.detect(frame)
            if retval == 0 or faces is None or len(faces) == 0:
                return None

            # Filter out faces that do not meet minimum dimension threshold
            valid_faces = []
            for face in faces:
                bw, bh = face[2], face[3]
                if bw >= self.min_face_size and bh >= self.min_face_size:
                    valid_faces.append(face)

            return np.array(valid_faces) if len(valid_faces) > 0 else None

    def extract_embedding(self, frame: np.ndarray, face_data: np.ndarray) -> np.ndarray | None:
        """
        Align face and extract 128-dimensional normalized L2 feature vector.
        """
        if self.recognizer is None or frame is None:
            return None

        with self._model_lock:
            try:
                aligned_face = self.recognizer.alignCrop(frame, face_data)
                feature = self.recognizer.feature(aligned_face)
                # Ensure unit-length L2 normalization
                norm = np.linalg.norm(feature)
                if norm > 0:
                    feature = feature / norm
                return feature.flatten().astype(np.float32)
            except Exception as e:
                logger.error(f"Error extracting face embedding: {e}")
                return None

    def validate_enrollment_sample(self, frame: np.ndarray, sample_index: int = 1) -> FaceSampleValidation:
        """
        Comprehensive quality assessment of a face enrollment candidate:
        - Must contain exactly 1 face
        - Face must exceed minimum resolution
        - Face must not be blurred (Laplacian variance >= threshold)
        - Face must have balanced illumination (not severely under/overexposed)
        """
        if frame is None or frame.size == 0:
            return FaceSampleValidation(
                accepted=False,
                sharpness=0.0,
                brightness=0.0,
                reason="Empty or unreadable image frame.",
            )

        faces = self.detect_faces(frame)
        if faces is None or len(faces) == 0:
            return FaceSampleValidation(
                accepted=False,
                sharpness=0.0,
                brightness=0.0,
                reason="No face detected. Ensure your face is centered and clearly visible.",
            )

        if len(faces) > 1:
            return FaceSampleValidation(
                accepted=False,
                sharpness=0.0,
                brightness=0.0,
                reason=f"Multiple faces detected ({len(faces)}). Enrollment requires exactly one person in frame.",
            )

        face = faces[0]
        x, y, w, h = int(face[0]), int(face[1]), int(face[2]), int(face[3])
        fh, fw = frame.shape[:2]

        # Clamp coordinates to frame boundaries
        x1 = max(0, x)
        y1 = max(0, y)
        x2 = min(fw, x + w)
        y2 = min(fh, y + h)

        face_crop = frame[y1:y2, x1:x2]
        if face_crop.size == 0:
            return FaceSampleValidation(
                accepted=False,
                sharpness=0.0,
                brightness=0.0,
                reason="Failed to extract valid face bounding box.",
            )

        gray_face = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY)

        # 1. Blur evaluation using Laplacian variance
        sharpness = float(cv2.Laplacian(gray_face, cv2.CV_64F).var())
        if sharpness < self.blur_threshold:
            return FaceSampleValidation(
                accepted=False,
                sharpness=round(sharpness, 1),
                brightness=round(float(np.mean(gray_face)), 1),
                reason=f"Sample too blurry (sharpness {sharpness:.1f} < {self.blur_threshold:.1f}). Please stay still.",
            )

        # 2. Illumination evaluation
        brightness = float(np.mean(gray_face))
        if brightness < 35.0:
            return FaceSampleValidation(
                accepted=False,
                sharpness=round(sharpness, 1),
                brightness=round(brightness, 1),
                reason=f"Lighting too dark (brightness {brightness:.1f} < 35.0). Please increase cabin illumination.",
            )
        if brightness > 230.0:
            return FaceSampleValidation(
                accepted=False,
                sharpness=round(sharpness, 1),
                brightness=round(brightness, 1),
                reason=f"Sample overexposed/glare (brightness {brightness:.1f} > 230.0). Avoid direct backlight.",
            )

        # 3. Extract embedding
        embedding = self.extract_embedding(frame, face)
        if embedding is None:
            return FaceSampleValidation(
                accepted=False,
                sharpness=round(sharpness, 1),
                brightness=round(brightness, 1),
                reason="Biometric feature extractor failed to compute vector for this sample.",
            )

        return FaceSampleValidation(
            accepted=True,
            sharpness=round(sharpness, 1),
            brightness=round(brightness, 1),
            reason=None,
            embedding=embedding,
            face_box=(x, y, w, h),
        )

    @staticmethod
    def aggregate_embeddings(embeddings: list[np.ndarray]) -> np.ndarray:
        """
        Compute the mean representative prototype vector from multiple valid face samples
        and re-normalize to unit length:
        e_avg = (sum e_i) / ||sum e_i||_2
        """
        if not embeddings:
            raise ValueError("Cannot aggregate empty list of embeddings.")

        stacked = np.vstack(embeddings)
        mean_vec = np.mean(stacked, axis=0)
        norm = np.linalg.norm(mean_vec)
        if norm > 0:
            mean_vec = mean_vec / norm
        return mean_vec.astype(np.float32)

    @staticmethod
    def compute_similarity(embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """
        Compute cosine similarity between two 128-d L2 normalized embeddings.
        Returns value between -1.0 and 1.0 (typically 0.0 to 1.0 for faces).
        """
        v1 = embedding1.flatten()
        v2 = embedding2.flatten()
        dot = float(np.dot(v1, v2))
        return max(-1.0, min(1.0, dot))

    def recognize_frame(
        self,
        frame: np.ndarray,
        enrolled_drivers: list[tuple[str, str, np.ndarray]],  # list of (driver_id, driver_name, embedding_vector)
        timestamp: float = 0.0,
    ) -> RecognitionResult:
        """
        Compare live frame against enrolled driver templates.
        Categorizes result into:
        - 'no_face': No face detected
        - 'multiple_faces': More than 1 face present in cabin
        - 'authorized': Exactly 1 face with similarity >= verified_threshold
        - 'uncertain': Exactly 1 face with uncertain_threshold <= similarity < verified_threshold
        - 'unknown': Exactly 1 face with similarity < uncertain_threshold (or no enrolled drivers)
        """
        thresholds = {
            "verified": self.verified_threshold,
            "uncertain": self.uncertain_threshold,
            "confidence": self.conf_threshold,
        }

        faces = self.detect_faces(frame)

        if faces is None or len(faces) == 0:
            return RecognitionResult(
                status="no_face",
                driver=None,
                face_boxes=[],
                face_count=0,
                thresholds=thresholds,
                explanation="No face detected in camera viewport.",
                timestamp=timestamp,
            )

        face_boxes = [
            FaceBoundingBox(
                x=int(f[0]),
                y=int(f[1]),
                width=int(f[2]),
                height=int(f[3]),
                confidence=round(float(f[14]), 3),
            )
            for f in faces
        ]

        if len(faces) > 1:
            return RecognitionResult(
                status="multiple_faces",
                driver=None,
                face_boxes=face_boxes,
                face_count=len(faces),
                thresholds=thresholds,
                explanation=f"Multiple faces detected ({len(faces)}) in camera feed. Verification deferred.",
                timestamp=timestamp,
            )

        # Exactly 1 face detected
        primary_face = faces[0]
        live_embedding = self.extract_embedding(frame, primary_face)

        if live_embedding is None:
            return RecognitionResult(
                status="unknown",
                driver=None,
                face_boxes=face_boxes,
                face_count=1,
                thresholds=thresholds,
                explanation="Face detected but biometric feature extraction failed.",
                timestamp=timestamp,
            )

        if not enrolled_drivers:
            return RecognitionResult(
                status="unknown",
                driver=None,
                face_boxes=face_boxes,
                face_count=1,
                thresholds=thresholds,
                explanation="Face detected, but no enrolled drivers exist in database.",
                timestamp=timestamp,
            )

        # Match against all enrolled drivers
        best_sim = -1.0
        best_driver: tuple[str, str, np.ndarray] | None = None

        for driver_id, driver_name, enrolled_vec in enrolled_drivers:
            sim = self.compute_similarity(live_embedding, enrolled_vec)
            if sim > best_sim:
                best_sim = sim
                best_driver = (driver_id, driver_name, enrolled_vec)

        best_sim_rounded = round(best_sim, 3)

        if best_sim >= self.verified_threshold and best_driver:
            driver_id, driver_name, _ = best_driver
            return RecognitionResult(
                status="authorized",
                driver=MatchedDriver(
                    id=driver_id,
                    name=driver_name,
                    similarity=best_sim_rounded,
                    match_tier="AUTHORIZED",
                ),
                face_boxes=face_boxes,
                face_count=1,
                thresholds=thresholds,
                explanation=f"Driver verified as '{driver_name}' (similarity {best_sim_rounded:.2f} >= {self.verified_threshold:.2f}).",
                timestamp=timestamp,
            )

        elif best_sim >= self.uncertain_threshold and best_driver:
            driver_id, driver_name, _ = best_driver
            return RecognitionResult(
                status="uncertain",
                driver=MatchedDriver(
                    id=driver_id,
                    name=driver_name,
                    similarity=best_sim_rounded,
                    match_tier="UNCERTAIN",
                ),
                face_boxes=face_boxes,
                face_count=1,
                thresholds=thresholds,
                explanation=f"Uncertain identity match for '{driver_name}' (similarity {best_sim_rounded:.2f} in uncertain window [{self.uncertain_threshold:.2f}, {self.verified_threshold:.2f})). Requires verification.",
                timestamp=timestamp,
            )

        else:
            return RecognitionResult(
                status="unknown",
                driver=MatchedDriver(
                    id="unknown",
                    name="Unknown Driver",
                    similarity=best_sim_rounded,
                    match_tier="UNKNOWN",
                ) if best_sim > 0 else None,
                face_boxes=face_boxes,
                face_count=1,
                thresholds=thresholds,
                explanation=f"Unknown driver detected (max similarity {best_sim_rounded:.2f} < {self.uncertain_threshold:.2f}).",
                timestamp=timestamp,
            )

    def draw_annotations(self, frame: np.ndarray, result: RecognitionResult) -> np.ndarray:
        """Render face detection boxes and recognition tags directly onto video frame."""
        annotated = frame.copy()

        if result.status == "no_face":
            return annotated

        # Choose box color and text based on recognition status
        if result.status == "authorized" and result.driver:
            box_color = (0, 255, 128)  # Emerald Green
            label = f"AUTHORIZED: {result.driver.name} ({result.driver.similarity:.2f})"
        elif result.status == "uncertain" and result.driver:
            box_color = (0, 165, 255)  # Amber
            label = f"UNCERTAIN: {result.driver.name}? ({result.driver.similarity:.2f})"
        elif result.status == "multiple_faces":
            box_color = (255, 120, 0)  # Blue/Cyan
            label = f"MULTIPLE OCCUPANTS ({result.face_count})"
        else:
            box_color = (0, 0, 255)    # Red
            sim_str = f" ({result.driver.similarity:.2f})" if result.driver else ""
            label = f"UNKNOWN DRIVER{sim_str}"

        for box in result.face_boxes:
            x, y, w, h = box.x, box.y, box.width, box.height
            # Draw primary bounding rectangle
            cv2.rectangle(annotated, (x, y), (x + w, y + h), box_color, 2)

            # Draw corner accents for high-tech HUD look
            cl = max(10, min(w, h) // 4)
            # Top-left corner
            cv2.line(annotated, (x, y), (x + cl, y), box_color, 3)
            cv2.line(annotated, (x, y), (x, y + cl), box_color, 3)
            # Top-right corner
            cv2.line(annotated, (x + w, y), (x + w - cl, y), box_color, 3)
            cv2.line(annotated, (x + w, y), (x + w, y + cl), box_color, 3)
            # Bottom-left corner
            cv2.line(annotated, (x, y + h), (x + cl, y + h), box_color, 3)
            cv2.line(annotated, (x, y + h), (x, y + h - cl), box_color, 3)
            # Bottom-right corner
            cv2.line(annotated, (x + w, y + h), (x + w - cl, y + h), box_color, 3)
            cv2.line(annotated, (x + w, y + h), (x + w, y + h - cl), box_color, 3)

            # Text tag
            tag_y = max(20, y - 8)
            cv2.putText(
                annotated,
                label,
                (x, tag_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                box_color,
                1,
                cv2.LINE_AA,
            )

        return annotated
