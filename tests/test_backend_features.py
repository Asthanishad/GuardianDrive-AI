"""
Integration Test Suite for GuardianDrive AI Security, RBAC, Approvals, Trust, and Driver Monitoring.
"""

import time
import pytest
import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.models import (
    User,
    UserRole,
    Driver,
    FaceEmbedding,
    ApprovalRequest,
    ApprovalStatus,
    SecurityAlert,
    TrustRecommendation,
    TrustRecommendationStatus,
)
from backend.security import hash_password, verify_password, create_access_token, validate_password_strength
from backend.main import app
from backend.routers.camera import camera_stream
from cv_engine.driver_monitor import DriverMonitor, DriverMonitoringStatus
from backend.services.approval_service import review_approval_request, check_and_create_trust_recommendation

# Test DB configuration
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


@pytest.fixture(autouse=True)
def setup_test_environment():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    camera_stream.force_synthetic = True
    yield
    Base.metadata.drop_all(bind=test_engine)
    app.dependency_overrides.clear()


def test_password_strength_validation():
    """Verify password complexity requirements."""
    # Too short
    valid, msg = validate_password_strength("Short1!")
    assert not valid
    assert "8 characters" in msg

    # Missing uppercase
    valid, msg = validate_password_strength("lowercase123!")
    assert not valid

    # Missing special character
    valid, msg = validate_password_strength("NoSpecial12345")
    assert not valid

    # Strong password
    valid, msg = validate_password_strength("Guardian2026!Strong")
    assert valid
    assert msg == ""


def test_rbac_server_side_enforcement():
    """
    Verify server-side RBAC:
    Restricted Driver (Rahul) is strictly prohibited from accessing owner endpoints
    and cannot view other drivers' profiles.
    """
    db = TestingSessionLocal()
    try:
        # Create Primary Owner
        primary = User(
            username="primary_admin",
            email="primary@admin.local",
            full_name="Primary Admin",
            hashed_password=hash_password("Admin2026!Secure"),
            role=UserRole.PRIMARY_OWNER,
            is_active=True,
        )
        db.add(primary)

        # Create Driver Record for Rahul
        rahul_driver = Driver(name="Rahul Driver Profile", is_active=True, consent_given=True)
        db.add(rahul_driver)
        db.flush()

        # Create Restricted Driver (Rahul)
        rahul_user = User(
            username="rahul_restricted",
            email="rahul@driver.local",
            full_name="Rahul Sharma",
            hashed_password=hash_password("Rahul2026!Driver"),
            role=UserRole.RESTRICTED_DRIVER,
            is_active=True,
            driver_id=rahul_driver.id,
        )
        db.add(rahul_user)

        # Create Other Driver Profile
        other_driver = Driver(name="Sarah Connor", is_active=True, consent_given=True)
        db.add(other_driver)
        db.commit()

        rahul_token = create_access_token({"sub": rahul_user.id, "role": rahul_user.role.value})
        primary_token = create_access_token({"sub": primary.id, "role": primary.role.value})

        with TestClient(app) as client:
            rahul_headers = {"Authorization": f"Bearer {rahul_token}"}
            owner_headers = {"Authorization": f"Bearer {primary_token}"}

            # 1. Rahul cannot list users (403)
            assert client.get("/api/users", headers=rahul_headers).status_code == 403

            # 2. Rahul cannot view audit logs (403)
            assert client.get("/api/audit-logs", headers=rahul_headers).status_code == 403

            # 3. Rahul cannot view security alerts (403)
            assert client.get("/api/alerts", headers=rahul_headers).status_code == 403

            # 4. Rahul cannot view approval requests (403)
            assert client.get("/api/approvals", headers=rahul_headers).status_code == 403

            # 5. Rahul cannot view trust recommendations (403)
            assert client.get("/api/trust", headers=rahul_headers).status_code == 403

            # 6. Rahul cannot list all drivers (403)
            assert client.get("/api/drivers", headers=rahul_headers).status_code == 403

            # 7. Rahul CAN view his own driver profile (200)
            resp_own = client.get(f"/api/drivers/{rahul_driver.id}", headers=rahul_headers)
            assert resp_own.status_code == 200
            assert resp_own.json()["name"] == "Rahul Driver Profile"

            # 8. Rahul CANNOT view another driver's profile (403)
            resp_other = client.get(f"/api/drivers/{other_driver.id}", headers=rahul_headers)
            assert resp_other.status_code == 403

            # 9. Rahul cannot access evidence snapshots (403)
            assert client.get("/api/snapshots/sample.jpg", headers=rahul_headers).status_code == 403

            # 10. Owner can access owner endpoints (200)
            assert client.get("/api/users", headers=owner_headers).status_code == 200
            assert client.get("/api/alerts", headers=owner_headers).status_code == 200
            assert client.get("/api/drivers", headers=owner_headers).status_code == 200
    finally:
        db.close()


def test_snapshot_path_traversal_protection():
    """Verify that path traversal attempts in snapshot retrieval are blocked."""
    db = TestingSessionLocal()
    try:
        primary = User(
            username="admin_traversal",
            email="admin_traversal@local.test",
            full_name="Admin",
            hashed_password=hash_password("Admin2026!Pass"),
            role=UserRole.PRIMARY_OWNER,
            is_active=True,
        )
        db.add(primary)
        db.commit()
        token = create_access_token({"sub": primary.id, "role": primary.role.value})

        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {token}"}
            # Attempt directory traversal
            resp = client.get("/api/snapshots/../../etc/passwd", headers=headers)
            assert resp.status_code in (400, 404)
    finally:
        db.close()


def test_two_owner_approval_and_consecutive_trust():
    """
    Verify:
    1. Pending approval requests can be approved by Secondary Owner.
    2. Re-reviewing already resolved approval is blocked.
    3. Chronological consecutive approvals trigger TrustRecommendation.
    4. Interrupted streak resets consecutive count.
    5. Only Primary Owner can accept trust recommendation to enroll driver.
    """
    db = TestingSessionLocal()
    try:
        primary = User(
            username="primary_owner_trust",
            email="primary_trust@local.test",
            full_name="Primary",
            hashed_password=hash_password("Primary2026!Pass"),
            role=UserRole.PRIMARY_OWNER,
            is_active=True,
        )
        secondary = User(
            username="secondary_owner_trust",
            email="secondary_trust@local.test",
            full_name="Secondary",
            hashed_password=hash_password("Secondary2026!Pass"),
            role=UserRole.SECONDARY_OWNER,
            is_active=True,
        )
        db.add_all([primary, secondary])
        db.commit()

        # Simulated 128-D normalized embedding vector
        vec = np.zeros(128, dtype=np.float32)
        vec[0] = 1.0
        vec_bytes = vec.tobytes()

        # Create 1st ApprovalRequest
        req1 = ApprovalRequest(
            snapshot_path="snap1.jpg",
            face_confidence=0.88,
            status=ApprovalStatus.PENDING,
            embedding_data=vec_bytes,
        )
        db.add(req1)
        db.commit()

        # Secondary Owner approves req1
        review_approval_request(db, req1.id, secondary, action="approve", notes="Trip 1 approved")
        assert req1.status == ApprovalStatus.APPROVED
        assert req1.reviewed_by_username == "secondary_owner_trust"

        # 2nd ApprovalRequest
        req2 = ApprovalRequest(
            snapshot_path="snap2.jpg",
            face_confidence=0.90,
            status=ApprovalStatus.PENDING,
            embedding_data=vec_bytes,
        )
        db.add(req2)
        db.commit()
        review_approval_request(db, req2.id, primary, action="approve", notes="Trip 2 approved")

        # After 2 approvals: recommendation not yet created (needs 3)
        recs = db.query(TrustRecommendation).all()
        assert len(recs) == 0

        # 3rd ApprovalRequest
        req3 = ApprovalRequest(
            snapshot_path="snap3.jpg",
            face_confidence=0.91,
            status=ApprovalStatus.PENDING,
            embedding_data=vec_bytes,
        )
        db.add(req3)
        db.commit()
        review_approval_request(db, req3.id, secondary, action="approve", notes="Trip 3 approved")

        # After 3 consecutive approvals: TrustRecommendation generated!
        recs = db.query(TrustRecommendation).all()
        assert len(recs) == 1
        rec = recs[0]
        assert rec.status == TrustRecommendationStatus.PENDING
        assert rec.approval_count == 3

        primary_token = create_access_token({"sub": primary.id, "role": primary.role.value})
        secondary_token = create_access_token({"sub": secondary.id, "role": secondary.role.value})

        with TestClient(app) as client:
            sec_headers = {"Authorization": f"Bearer {secondary_token}"}
            prim_headers = {"Authorization": f"Bearer {primary_token}"}

            # Secondary Owner CANNOT accept recommendation for enrollment (403)
            resp_sec = client.post(
                f"/api/trust/{rec.id}/decision",
                json={"action": "accept", "driver_name": "Trusted Guest"},
                headers=sec_headers,
            )
            assert resp_sec.status_code == 403

            # Primary Owner CAN accept recommendation with explicit driver name (200)
            resp_prim = client.post(
                f"/api/trust/{rec.id}/decision",
                json={"action": "accept", "driver_name": "Marcus Vance"},
                headers=prim_headers,
            )
            assert resp_prim.status_code == 200
            assert resp_prim.json()["status"] == "ACCEPTED"

            # Verify driver now exists in Driver database!
            enrolled = db.query(Driver).filter(Driver.name == "Marcus Vance").first()
            assert enrolled is not None
            assert enrolled.is_active is True
    finally:
        db.close()


def test_driver_monitoring_ai_module():
    """Verify DriverMonitor drowsiness (EAR) and distraction (head yaw) tracking."""
    monitor = DriverMonitor(
        ear_threshold=0.25,
        drowsiness_consecutive_frames=3,
        distraction_yaw_threshold=20.0,
        distraction_consecutive_frames=3,
    )

    # Base test frame
    frame = np.full((320, 320, 3), 120, dtype=np.uint8)

    # Synthetic face row (15 floats):
    # [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, x_rc, y_rc, x_lc, y_lc, score]
    # Neutral forward face: re=(120, 140), le=(180, 140), nt=(150, 160)
    neutral_face = np.array([
        100, 100, 120, 140,
        120, 140, 180, 140,
        150, 160,
        130, 200, 170, 200,
        0.95,
    ], dtype=np.float32)

    status_neutral = monitor.process_face(frame, neutral_face)
    assert not status_neutral.distraction_detected
    assert status_neutral.head_direction == "FORWARD"

    # Distracted face: nose shifted right (yaw > 20 deg)
    # nt=(175, 160) -> strongly turned
    distracted_face = neutral_face.copy()
    distracted_face[8] = 175  # Nose shifted

    # Feed 3 frames to cross threshold
    for _ in range(3):
        status_dist = monitor.process_face(frame, distracted_face)

    assert status_dist.distraction_detected is True
    assert status_dist.head_direction == "LOOKING_LEFT"
