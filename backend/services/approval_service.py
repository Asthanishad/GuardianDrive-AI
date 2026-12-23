"""
Approval Workflow & Trust Recommendation Engine for GuardianDrive AI.
Provides:
- Two-owner approval/rejection state transitions (Primary Owner & Secondary Owner)
- Automatic generation of Trust Recommendations upon reaching >= 3 consecutive approvals
- Auditing and alert generation for owner review actions
"""

import hashlib
import logging
from datetime import datetime, timezone
import numpy as np
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from backend.config import settings
from backend.models import (
    ApprovalRequest,
    ApprovalStatus,
    SecurityAlert,
    AlertSeverity,
    TrustRecommendation,
    TrustRecommendationStatus,
    User,
    Driver,
    FaceEmbedding,
)
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("approval_service")


def compute_vector_similarity(vec1: np.ndarray, vec2: np.ndarray) -> float:
    """Cosine similarity between two normalized 128-D face embeddings."""
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(np.dot(vec1, vec2) / (norm1 * norm2))


def generate_deterministic_fingerprint(vec: np.ndarray) -> str:
    """Generate a deterministic cryptographic identity fingerprint using SHA-256."""
    quantized = np.round(vec, 2).tobytes()
    return f"fp_{hashlib.sha256(quantized).hexdigest()[:16]}"


def check_and_create_trust_recommendation(
    db: Session,
    current_approval: ApprovalRequest,
) -> TrustRecommendation | None:
    """
    Check if the approved driver's biometric template has accumulated >= 3 genuinely consecutive approvals.
    Enforces strict chronological sequence: an intervening rejection interrupts the streak.
    Never automatically enrolls a driver - generates a recommendation for Primary Owner review.
    """
    if not current_approval.embedding_data:
        return None

    try:
        current_vec = np.frombuffer(current_approval.embedding_data, dtype=np.float32)
        if current_vec.shape[0] != 128:
            return None
    except Exception:
        return None

    # Fetch all resolved requests chronologically newest first
    resolved_requests = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.status.in_([ApprovalStatus.APPROVED, ApprovalStatus.REJECTED]),
            ApprovalRequest.embedding_data.isnot(None),
        )
        .order_by(ApprovalRequest.reviewed_at.desc(), ApprovalRequest.created_at.desc())
        .all()
    )

    consecutive_approvals = 0
    for req in resolved_requests:
        try:
            req_vec = np.frombuffer(req.embedding_data, dtype=np.float32)
            if req_vec.shape[0] == 128:
                sim = compute_vector_similarity(current_vec, req_vec)
                if sim >= settings.FACE_VERIFIED_THRESHOLD:
                    if req.status == ApprovalStatus.APPROVED:
                        consecutive_approvals += 1
                    else:
                        # An explicit rejection was encountered in the timeline: reset / interrupt streak!
                        logger.info(f"Trust streak interrupted by rejection on request {req.id}")
                        break
        except Exception:
            continue

    logger.info(f"Trust engine: Found {consecutive_approvals} consecutive approvals for unknown identity.")

    if consecutive_approvals >= settings.CONSECUTIVE_APPROVALS_FOR_TRUST:
        # Check if already enrolled in the Driver database
        enrolled_embeddings = db.query(FaceEmbedding).all()
        for fe in enrolled_embeddings:
            try:
                enr_vec = np.frombuffer(fe.embedding_data, dtype=np.float32)
                if compute_vector_similarity(current_vec, enr_vec) >= settings.FACE_VERIFIED_THRESHOLD:
                    logger.info("Identity is already enrolled in the system. Skipping trust recommendation.")
                    return None
            except Exception:
                continue

        fingerprint = generate_deterministic_fingerprint(current_vec)
        existing_rec = (
            db.query(TrustRecommendation)
            .filter(
                TrustRecommendation.unknown_driver_fingerprint == fingerprint,
                TrustRecommendation.status == TrustRecommendationStatus.PENDING,
            )
            .first()
        )
        if existing_rec:
            existing_rec.approval_count = consecutive_approvals
            db.commit()
            return existing_rec

        # Create new TrustRecommendation for explicit Primary Owner review (never auto-enrolled)
        recommendation = TrustRecommendation(
            unknown_driver_fingerprint=fingerprint,
            driver_name_suggestion="Frequent Guest Driver",
            approval_count=consecutive_approvals,
            explanation=(
                f"This identity has accumulated {consecutive_approvals} consecutive owner approvals without rejection. "
                "Recommended for Primary Owner review to grant permanent trusted driver enrollment."
            ),
            status=TrustRecommendationStatus.PENDING,
            sample_snapshot_path=current_approval.snapshot_path,
            embedding_data=current_approval.embedding_data,
        )
        db.add(recommendation)
        db.flush()

        # Emit owner alert about new trust recommendation
        rec_alert = SecurityAlert(
            severity=AlertSeverity.INFO,
            alert_type="TRUST_RECOMMENDATION_GENERATED",
            title="New Trust Recommendation",
            description=f"Driver has reached {consecutive_approvals} consecutive approvals. Primary Owner review required to authorize enrollment.",
            is_read=False,
            approval_id=current_approval.id,
        )
        db.add(rec_alert)
        db.commit()
        db.refresh(recommendation)

        record_audit_event(
            db=db,
            event_type="TRUST_RECOMMENDATION_CREATED",
            status="SUCCESS",
            resource_type="trust_recommendation",
            resource_id=recommendation.id,
            details={"approval_count": consecutive_approvals, "fingerprint": fingerprint},
        )
        logger.info(f"Generated trust recommendation '{recommendation.id}' with {consecutive_approvals} consecutive approvals.")
        return recommendation

    return None


def review_approval_request(
    db: Session,
    approval_id: str,
    reviewer: User,
    action: str,
    notes: str | None = None,
) -> ApprovalRequest:
    """
    Execute owner decision on a pending approval request.
    Either Primary Owner or Secondary Owner can review.
    """
    approval = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval request with ID '{approval_id}' not found.",
        )

    if approval.status != ApprovalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot review approval request: already transitioned to '{approval.status.value}'.",
        )

    action_lower = action.lower()
    now = datetime.now(timezone.utc)

    if action_lower == "approve":
        approval.status = ApprovalStatus.APPROVED
        approval.reviewed_at = now
        approval.reviewed_by_id = reviewer.id
        approval.reviewed_by_username = reviewer.username
        approval.notes = notes

        # Create alert for approval
        alert = SecurityAlert(
            severity=AlertSeverity.INFO,
            alert_type="UNKNOWN_DRIVER_APPROVED",
            title="Driver Access Approved",
            description=f"Unknown driver approved by {reviewer.role.value} '{reviewer.username}'. Access temporarily authorized.",
            is_read=False,
            approval_id=approval.id,
        )
        db.add(alert)
        db.commit()
        db.refresh(approval)

        record_audit_event(
            db=db,
            event_type="APPROVAL_DECISION_APPROVED",
            status="SUCCESS",
            actor=reviewer,
            resource_type="approval_request",
            resource_id=approval.id,
            details={"action": "approve", "notes": notes},
        )

        # Trigger trust recommendation check
        check_and_create_trust_recommendation(db, approval)

    elif action_lower == "reject":
        approval.status = ApprovalStatus.REJECTED
        approval.reviewed_at = now
        approval.reviewed_by_id = reviewer.id
        approval.reviewed_by_username = reviewer.username
        approval.notes = notes

        # Create high-severity alert for rejection
        alert = SecurityAlert(
            severity=AlertSeverity.HIGH,
            alert_type="UNKNOWN_DRIVER_REJECTED",
            title="Driver Access Denied",
            description=f"Unknown driver rejected by {reviewer.role.value} '{reviewer.username}'. Vehicle access strictly forbidden.",
            is_read=False,
            approval_id=approval.id,
        )
        db.add(alert)
        db.commit()
        db.refresh(approval)

        record_audit_event(
            db=db,
            event_type="APPROVAL_DECISION_REJECTED",
            status="DENIED",
            actor=reviewer,
            resource_type="approval_request",
            resource_id=approval.id,
            details={"action": "reject", "notes": notes},
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid action '{action}'. Must be 'approve' or 'reject'.",
        )

    return approval
