"""
GuardianDrive AI - FastAPI Application Entrypoint.
Comprehensive AI-Powered Driver Security & Access Management Backend.
"""

import os
from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.database import Base, engine, SessionLocal
from cv_engine.camera_stream import CameraState
from backend.routers.camera import router as camera_router, camera_stream
from backend.routers.drivers import (
    router as drivers_router,
    face_engine,
    load_enrolled_driver_embeddings,
)
from backend.routers.auth import router as auth_router
from backend.routers.users import router as users_router
from backend.routers.audit import router as audit_router
from backend.routers.approvals import router as approvals_router
from backend.routers.alerts import router as alerts_router
from backend.routers.trust import router as trust_router
from backend.routers.system import router as system_router
from backend.routers.snapshots import router as snapshots_router
from backend.routers.ws import router as ws_router
from backend.models import SecurityAlert, AlertSeverity
from backend.services.bootstrap_service import bootstrap_initial_users
from backend.services.unknown_driver_service import process_unknown_driver_detection

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("guardiandrive")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager to handle database initialization, bootstrap, and camera lifecycle."""
    logger.info("Initializing GuardianDrive AI Backend & Database...")
    # 1. Initialize database schema
    Base.metadata.create_all(bind=engine)

    # 2. Bootstrap primary owner and demo accounts
    db = SessionLocal()
    try:
        bootstrap_initial_users(db)
    except Exception as e:
        logger.warning(f"Bootstrap initialization notice: {e}")
    finally:
        db.close()

    # 3. Wire live face recognition, driver monitoring, and unknown driver processing
    def live_face_recognizer(frame):
        db_session = SessionLocal()
        try:
            # Run face detection and attentiveness monitoring
            faces = face_engine.detect_faces(frame)
            if faces is not None and len(faces) > 0:
                mon_status = camera_stream.driver_monitor.process_face(frame, faces[0])
                if mon_status.drowsiness_alert_triggered:
                    drowsy_alert = SecurityAlert(
                        severity=AlertSeverity.HIGH,
                        alert_type="DROWSINESS_DETECTED",
                        title="Driver Drowsiness Alert",
                        description=f"Driver eyes closed for {mon_status.consecutive_closed_frames} consecutive frames. Fatigue warning.",
                        is_read=False,
                    )
                    db_session.add(drowsy_alert)
                    db_session.commit()
                elif mon_status.distraction_alert_triggered:
                    dist_alert = SecurityAlert(
                        severity=AlertSeverity.MEDIUM,
                        alert_type="DISTRACTION_DETECTED",
                        title="Driver Distraction Alert",
                        description=f"Driver looking away from road direction ({mon_status.head_direction}, yaw {mon_status.head_yaw}°).",
                        is_read=False,
                    )
                    db_session.add(dist_alert)
                    db_session.commit()

            enrolled = load_enrolled_driver_embeddings(db_session)
            res = face_engine.recognize_frame(frame, enrolled)

            # If an unknown person is detected in the driver seat, trigger approval request
            if res.status == "unknown" and res.face_boxes:
                primary_face = res.face_boxes[0]
                face_box = (primary_face.x, primary_face.y, primary_face.width, primary_face.height)
                # Extract embedding if possible for cluster tracking
                unknown_embedding = None
                try:
                    if faces is not None and len(faces) > 0:
                        unknown_embedding = face_engine.extract_feature(frame, faces[0])
                except Exception:
                    pass

                process_unknown_driver_detection(
                    db=db_session,
                    frame=frame,
                    face_box=face_box,
                    face_confidence=primary_face.confidence,
                    embedding=unknown_embedding,
                    force=False,
                )

            return res
        except Exception as e:
            logger.error(f"Error in live face recognition callback: {e}")
            return None
        finally:
            db_session.close()

    camera_stream.set_face_pipeline(
        recognizer_func=live_face_recognizer,
        annotator_func=face_engine.draw_annotations,
        frame_skip=4,
    )

    # 4. Auto-start video ingestion pipeline when not testing
    if not settings.TESTING and os.environ.get("TESTING") != "1":
        camera_stream.start()
        logger.info("GuardianDrive AI Camera Stream initiated successfully.")

    yield

    logger.info("Shutting down GuardianDrive AI Backend...")
    # Safe hardware release
    if camera_stream.state != CameraState.STOPPED:
        camera_stream.stop()
        logger.info("GuardianDrive AI Hardware safely released.")


app = FastAPI(
    title="GuardianDrive AI - Driver Security & Access Management",
    description="Edge-ready AI prototype for driver verification, dual-owner access control, and anomaly detection.",
    version="1.0.0",
    lifespan=lifespan,
)

# Cross-Origin Resource Sharing (CORS) restricted to explicit trusted origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register All API Routers
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(camera_router)
app.include_router(drivers_router)
app.include_router(approvals_router)
app.include_router(alerts_router)
app.include_router(trust_router)
app.include_router(system_router)
app.include_router(audit_router)
app.include_router(snapshots_router)
app.include_router(ws_router)


@app.get("/", summary="Root Health Check")
def root_status():
    """Service status and API descriptor."""
    return {
        "service": "GuardianDrive AI",
        "status": "OPERATIONAL",
        "version": "1.0.0",
        "environment": settings.ENVIRONMENT,
        "docs_url": "/docs",
    }


@app.get("/api/health", summary="System Health & Diagnostic Telemetry")
def health_check():
    """Detailed health check including camera and hardware pipeline status."""
    telemetry = camera_stream.get_telemetry()
    return {
        "status": "healthy",
        "camera": {
            "state": telemetry.state.value,
            "source": telemetry.source_type,
            "fps": telemetry.fps,
            "frame_count": telemetry.frame_count,
        },
        "motion": {
            "detected": telemetry.motion_detected,
            "percentage": telemetry.motion_percentage,
        },
    }
