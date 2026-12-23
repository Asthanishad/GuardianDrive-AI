"""
Approval Requests & Access Authorization Router for GuardianDrive AI.
Provides:
- Listing and filtering of pending and resolved driver access requests
- Two-owner approval and rejection state transitions
- Triggering simulated unknown driver detection events for live verification
"""

import logging
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, ApprovalRequest, ApprovalStatus
from backend.schemas.approval import (
    ApprovalRequestResponse,
    ApprovalDecisionRequest,
    ApprovalSummary,
)
from backend.auth import require_owner
from backend.services.approval_service import review_approval_request
from backend.services.unknown_driver_service import process_unknown_driver_detection
from backend.routers.camera import camera_stream
from backend.routers.drivers import face_engine

logger = logging.getLogger("approvals_router")

router = APIRouter(prefix="/api/approvals", tags=["Unknown Driver Approvals"])


@router.get("", response_model=list[ApprovalRequestResponse], summary="List Approval Requests")
def list_approvals(
    status_filter: ApprovalStatus | None = Query(None, description="Filter by approval status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    List driver access approval requests.
    Accessible only to Primary and Secondary Owners. Restricted drivers receive 403 Forbidden.
    """
    query = db.query(ApprovalRequest)
    if status_filter:
        query = query.filter(ApprovalRequest.status == status_filter)

    records = query.order_by(ApprovalRequest.created_at.desc()).offset(skip).limit(limit).all()
    return [ApprovalRequestResponse.model_validate(r) for r in records]


@router.get("/summary", response_model=ApprovalSummary, summary="Approval Counts Summary")
def get_approvals_summary(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Get aggregate counts of pending, approved, and rejected access requests."""
    pending = db.query(ApprovalRequest).filter(ApprovalRequest.status == ApprovalStatus.PENDING).count()
    approved = db.query(ApprovalRequest).filter(ApprovalRequest.status == ApprovalStatus.APPROVED).count()
    rejected = db.query(ApprovalRequest).filter(ApprovalRequest.status == ApprovalStatus.REJECTED).count()

    return ApprovalSummary(
        pending_count=pending,
        approved_count=approved,
        rejected_count=rejected,
    )


@router.get("/{approval_id}", response_model=ApprovalRequestResponse, summary="Get Single Approval Request")
def get_approval(
    approval_id: str,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Retrieve full metadata for a specific approval request."""
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval request '{approval_id}' not found.",
        )
    return ApprovalRequestResponse.model_validate(req)


@router.post("/{approval_id}/decision", response_model=ApprovalRequestResponse, summary="Submit Approval Decision")
def submit_decision(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    Approve or reject a pending driver access request.
    Either Primary Owner or Secondary Owner may authorize.
    """
    updated_req = review_approval_request(
        db=db,
        approval_id=approval_id,
        reviewer=current_user,
        action=payload.action,
        notes=payload.notes,
    )
    return ApprovalRequestResponse.model_validate(updated_req)


@router.post("/trigger-unknown", response_model=ApprovalRequestResponse, summary="Simulate Unknown Driver Detection")
def trigger_unknown_driver_simulation(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    Simulate an unknown driver detection event from the active camera stream or synthetic generator.
    Captures current frame, runs face extraction, and produces an immediate PENDING approval request.
    """
    frame = camera_stream.get_latest_frame(annotated=False)
    if frame is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera stream is not active or unable to capture frame.",
        )

    # Detect faces in frame
    faces = face_engine.detect_faces(frame)
    face_box = None
    confidence = 0.85
    embedding = None

    if faces:
        face = faces[0]
        face_box = (face.x, face.y, face.width, face.height)
        confidence = face.confidence
        try:
            embedding = face_engine.extract_feature(frame, face)
        except Exception as e:
            logger.warning(f"Error extracting simulation embedding: {e}")

    approval = process_unknown_driver_detection(
        db=db,
        frame=frame,
        face_box=face_box,
        face_confidence=confidence,
        embedding=embedding,
        force=True,  # Bypass cooldown for manual trigger
    )

    if not approval:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate unknown driver approval event.",
        )

    return ApprovalRequestResponse.model_validate(approval)
