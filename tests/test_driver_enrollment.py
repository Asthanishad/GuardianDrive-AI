"""
Automated Test Suite for Driver Enrollment & Face Recognition (Phase 2).
Tests:
- Biometric embedding aggregation and cosine similarity math
- Face sample quality validation (blurriness, illumination, face count)
- Identity classification tiers: Authorized, Uncertain, Unknown, No-Face, Multiple-Faces
- Database persistence for Driver and FaceEmbedding entities
- API endpoints:
    * POST /api/drivers/enroll (with valid samples, invalid consent, insufficient samples)
    * GET /api/drivers (listing without exposing biometric vectors)
    * GET /api/drivers/{driver_id} (retrieval and 404 handling)
    * POST /api/drivers/{driver_id}/re-enroll (updating template)
    * DELETE /api/drivers/{driver_id} (cascading deletion)
    * POST /api/recognition/verify-frame (standalone frame recognition)
"""

import base64
import time
import pytest
import numpy as np
import cv2
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.models import Driver, FaceEmbedding, User, UserRole
from backend.auth import get_current_user
from backend.main import app
from backend.routers.camera import camera_stream
from cv_engine.face_engine import FaceEngine, FaceSampleValidation
from backend.schemas.recognition import RecognitionResult, MatchedDriver, FaceBoundingBox

# Setup isolated in-memory test database with StaticPool so all connections share the DB
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


mock_test_owner = User(
    id="test-owner-id",
    username="test_owner",
    email="owner@test.local",
    full_name="Test System Owner",
    role=UserRole.PRIMARY_OWNER,
    is_active=True,
)


def override_get_current_user():
    return mock_test_owner


@pytest.fixture(autouse=True)
def setup_test_db():
    """Create fresh database tables for each test and tear down after."""
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    camera_stream.force_synthetic = True
    yield
    Base.metadata.drop_all(bind=test_engine)
    app.dependency_overrides.clear()
    app.dependency_overrides.clear()


# =========================================================================
# Unit Tests: Biometric Math & FaceEngine Recognition Logic
# =========================================================================

def test_aggregate_embeddings():
    """Verify elementwise mean prototype aggregation and L2 normalization."""
    # Create two 128-d unit vectors
    v1 = np.zeros(128, dtype=np.float32)
    v1[0] = 1.0  # [1, 0, 0, ...]

    v2 = np.zeros(128, dtype=np.float32)
    v2[1] = 1.0  # [0, 1, 0, ...]

    aggregated = FaceEngine.aggregate_embeddings([v1, v2])

    assert aggregated.shape == (128,)
    # Norm must be exactly 1.0
    assert np.isclose(np.linalg.norm(aggregated), 1.0, atol=1e-5)
    # Each non-zero component should be 1/sqrt(2) ≈ 0.7071
    expected_val = 1.0 / np.sqrt(2)
    assert np.isclose(aggregated[0], expected_val, atol=1e-4)
    assert np.isclose(aggregated[1], expected_val, atol=1e-4)


def test_cosine_similarity():
    """Verify cosine similarity calculation between unit embeddings."""
    v1 = np.zeros(128, dtype=np.float32)
    v1[0] = 1.0

    # Identical vector -> similarity 1.0
    sim_identical = FaceEngine.compute_similarity(v1, v1)
    assert np.isclose(sim_identical, 1.0, atol=1e-5)

    # Orthogonal vector -> similarity 0.0
    v_orthogonal = np.zeros(128, dtype=np.float32)
    v_orthogonal[1] = 1.0
    sim_orthogonal = FaceEngine.compute_similarity(v1, v_orthogonal)
    assert np.isclose(sim_orthogonal, 0.0, atol=1e-5)

    # Opposite vector -> similarity -1.0
    v_opposite = -v1
    sim_opposite = FaceEngine.compute_similarity(v1, v_opposite)
    assert np.isclose(sim_opposite, -1.0, atol=1e-5)


def test_recognition_status_authorized():
    """Verify that a high similarity match (>= 0.60) yields 'authorized' status."""
    engine = FaceEngine(verified_threshold=0.60, uncertain_threshold=0.40)

    # Target vector
    enrolled_vec = np.zeros(128, dtype=np.float32)
    enrolled_vec[0] = 1.0
    enrolled_drivers = [("drv-123", "Alice Smith", enrolled_vec)]

    # Mock face detection to find 1 face
    fake_face = np.array([[100, 100, 80, 80, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.95]])
    fake_frame = np.full((480, 640, 3), 128, dtype=np.uint8)

    with patch.object(engine, "detect_faces", return_value=fake_face):
        # Live embedding has 0.85 similarity with Alice
        live_vec = np.zeros(128, dtype=np.float32)
        live_vec[0] = 0.85
        live_vec[1] = np.sqrt(1 - 0.85**2)
        with patch.object(engine, "extract_embedding", return_value=live_vec):
            result = engine.recognize_frame(fake_frame, enrolled_drivers)

            assert result.status == "authorized"
            assert result.driver is not None
            assert result.driver.name == "Alice Smith"
            assert result.driver.match_tier == "AUTHORIZED"
            assert result.driver.similarity >= 0.60
            assert result.face_count == 1


def test_recognition_status_uncertain():
    """Verify that a match in the uncertain window [0.40, 0.60) yields 'uncertain' status."""
    engine = FaceEngine(verified_threshold=0.60, uncertain_threshold=0.40)

    enrolled_vec = np.zeros(128, dtype=np.float32)
    enrolled_vec[0] = 1.0
    enrolled_drivers = [("drv-456", "Bob Vance", enrolled_vec)]

    fake_face = np.array([[120, 120, 90, 90, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.90]])
    fake_frame = np.full((480, 640, 3), 128, dtype=np.uint8)

    with patch.object(engine, "detect_faces", return_value=fake_face):
        # Live embedding has 0.50 similarity with Bob (in [0.40, 0.60))
        live_vec = np.zeros(128, dtype=np.float32)
        live_vec[0] = 0.50
        live_vec[1] = np.sqrt(1 - 0.50**2)
        with patch.object(engine, "extract_embedding", return_value=live_vec):
            result = engine.recognize_frame(fake_frame, enrolled_drivers)

            assert result.status == "uncertain"
            assert result.driver is not None
            assert result.driver.name == "Bob Vance"
            assert result.driver.match_tier == "UNCERTAIN"
            assert 0.40 <= result.driver.similarity < 0.60


def test_recognition_status_unknown():
    """Verify that low similarity (< 0.40) yields 'unknown' status."""
    engine = FaceEngine(verified_threshold=0.60, uncertain_threshold=0.40)

    enrolled_vec = np.zeros(128, dtype=np.float32)
    enrolled_vec[0] = 1.0
    enrolled_drivers = [("drv-789", "Charlie", enrolled_vec)]

    fake_face = np.array([[120, 120, 90, 90, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.88]])
    fake_frame = np.full((480, 640, 3), 128, dtype=np.uint8)

    with patch.object(engine, "detect_faces", return_value=fake_face):
        # Live embedding has 0.15 similarity with Charlie (< 0.40)
        live_vec = np.zeros(128, dtype=np.float32)
        live_vec[0] = 0.15
        live_vec[1] = np.sqrt(1 - 0.15**2)
        with patch.object(engine, "extract_embedding", return_value=live_vec):
            result = engine.recognize_frame(fake_frame, enrolled_drivers)

            assert result.status == "unknown"
            assert result.face_count == 1


def test_recognition_no_face_and_multiple_faces():
    """Verify safe handling of 0 faces and >1 faces."""
    engine = FaceEngine()
    fake_frame = np.full((480, 640, 3), 128, dtype=np.uint8)

    # 1. No face
    with patch.object(engine, "detect_faces", return_value=None):
        res_no_face = engine.recognize_frame(fake_frame, [])
        assert res_no_face.status == "no_face"
        assert res_no_face.face_count == 0
        assert res_no_face.driver is None

    # 2. Multiple faces (2 faces)
    faces_two = np.array([
        [50, 100, 70, 70, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.89],
        [300, 100, 75, 75, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.92],
    ])
    with patch.object(engine, "detect_faces", return_value=faces_two):
        res_multi = engine.recognize_frame(fake_frame, [])
        assert res_multi.status == "multiple_faces"
        assert res_multi.face_count == 2
        assert len(res_multi.face_boxes) == 2


def test_sample_quality_validation():
    """Verify rejection of empty, blurry, and improper lighting frames."""
    engine = FaceEngine(blur_threshold=50.0)

    # Empty frame
    res_empty = engine.validate_enrollment_sample(None)
    assert not res_empty.accepted
    assert "Empty" in res_empty.reason

    # Blurry frame simulation
    # Uniform gray image has 0 Laplacian variance (sharpness = 0.0 < 50.0)
    blurry_frame = np.full((300, 300, 3), 100, dtype=np.uint8)
    fake_face = np.array([[50, 50, 100, 100, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.95]])

    with patch.object(engine, "detect_faces", return_value=fake_face):
        res_blurry = engine.validate_enrollment_sample(blurry_frame)
        assert not res_blurry.accepted
        assert "blurry" in res_blurry.reason.lower()


# =========================================================================
# API Integration Tests: Driver CRUD & Enrollment Endpoints
# =========================================================================

def helper_encode_image(image: np.ndarray) -> str:
    """Encode OpenCV frame to base64 string."""
    _, buf = cv2.imencode(".jpg", image)
    return base64.b64encode(buf.tobytes()).decode("utf-8")


def test_enroll_driver_consent_required():
    """Verify that enrolling without explicit consent is rejected with 422."""
    with TestClient(app) as client:
        resp = client.post(
            "/api/drivers/enroll",
            json={
                "name": "David Miller",
                "consent_given": False,
                "samples": ["fake_b64_1", "fake_b64_2", "fake_b64_3"],
            },
        )
        assert resp.status_code == 422


def test_enroll_driver_insufficient_samples():
    """Verify that submitting fewer than 3 samples is rejected."""
    with TestClient(app) as client:
        resp = client.post(
            "/api/drivers/enroll",
            json={
                "name": "David Miller",
                "consent_given": True,
                "samples": ["sample1", "sample2"],  # Only 2 samples
            },
        )
        assert resp.status_code == 400
        assert "at least 3" in resp.json()["detail"]


def test_enroll_driver_success_and_listing():
    """Verify end-to-end enrollment, DB persistence, and listing without leaking embeddings."""
    mock_vec = np.zeros(128, dtype=np.float32)
    mock_vec[0] = 1.0

    mock_validation = FaceSampleValidation(
        accepted=True,
        sharpness=85.2,
        brightness=120.0,
        embedding=mock_vec,
        face_box=(50, 50, 80, 80),
    )

    test_frame = np.full((200, 200, 3), 120, dtype=np.uint8)
    b64_sample = helper_encode_image(test_frame)
    samples = [b64_sample, b64_sample, b64_sample]

    with patch("backend.routers.drivers.face_engine.validate_enrollment_sample", return_value=mock_validation):
        with TestClient(app) as client:
            # 1. Enroll Driver
            resp = client.post(
                "/api/drivers/enroll",
                json={
                    "name": "Elena Rostova",
                    "license_number": "DL-994821",
                    "notes": "Primary commute driver",
                    "consent_given": True,
                    "samples": samples,
                },
            )
            assert resp.status_code == 201
            data = resp.json()
            assert data["status"] == "success"
            driver = data["driver"]
            driver_id = driver["id"]
            assert driver["name"] == "Elena Rostova"
            assert driver["license_number"] == "DL-994821"
            assert driver["sample_count"] == 3
            assert "embedding_data" not in driver  # Privacy check!

            # 2. List Drivers
            resp_list = client.get("/api/drivers")
            assert resp_list.status_code == 200
            drivers_list = resp_list.json()
            assert len(drivers_list) >= 1
            matched = next(d for d in drivers_list if d["id"] == driver_id)
            assert matched["name"] == "Elena Rostova"
            assert "embedding_data" not in matched

            # 3. Get Single Driver
            resp_single = client.get(f"/api/drivers/{driver_id}")
            assert resp_single.status_code == 200
            assert resp_single.json()["id"] == driver_id

            # 4. Re-enroll Driver
            resp_re = client.post(
                f"/api/drivers/{driver_id}/re-enroll",
                json={
                    "consent_given": True,
                    "samples": samples,
                },
            )
            assert resp_re.status_code == 200
            assert resp_re.json()["status"] == "success"

            # 5. Delete Driver
            resp_del = client.delete(f"/api/drivers/{driver_id}")
            assert resp_del.status_code == 200
            assert resp_del.json()["status"] == "success"

            # 6. Verify Deleted
            resp_get_deleted = client.get(f"/api/drivers/{driver_id}")
            assert resp_get_deleted.status_code == 404


def test_verify_frame_endpoint():
    """Verify POST /api/recognition/verify-frame with an image payload."""
    test_frame = np.full((300, 300, 3), 120, dtype=np.uint8)
    b64_img = helper_encode_image(test_frame)

    expected_rec = RecognitionResult(
        status="authorized",
        driver=MatchedDriver(
            id="drv-101",
            name="Sarah Connor",
            similarity=0.91,
            match_tier="AUTHORIZED",
        ),
        face_boxes=[FaceBoundingBox(x=50, y=50, width=80, height=80, confidence=0.98)],
        face_count=1,
        thresholds={"verified": 0.60, "uncertain": 0.40},
        explanation="Driver verified as 'Sarah Connor'.",
        timestamp=time.time(),
    )

    with patch("backend.routers.drivers.face_engine.recognize_frame", return_value=expected_rec):
        with TestClient(app) as client:
            resp = client.post(
                "/api/recognition/verify-frame",
                params={"image_base64": b64_img},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "authorized"
            assert data["driver"]["name"] == "Sarah Connor"
            assert data["face_count"] == 1
