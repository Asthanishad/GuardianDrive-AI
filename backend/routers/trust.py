"""
Trust Recommendations Router for GuardianDrive AI.
Provides:
- Listing and management of AI-generated trust recommendations
- Converting repeated approved unknown drivers into permanent enrolled trusted drivers
- Accessible only to Primary and Secondary Owners
"""

import logging
from datetime import datetime, timezone
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import (
    User,
    UserRole,
    Driver,
    FaceEmbedding,
    TrustRecommendation,
    TrustRecommendationStatus,
)
from backend.schemas.trust import (
    TrustRecommendationResponse,
    TrustDecisionRequest,
)
from backend.auth import require_owner
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("trust_router")

router = APIRouter(prefix="/api/trust", tags=["Trust Recommendations"])


@router.get("", response_model=list[TrustRecommendationResponse], summary="List Trust Recommendations")
def list_recommendations(
    status_filter: TrustRecommendationStatus | None = Query(None, description="Filter by status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    List AI trust recommendations.
    Restricted drivers receive 403 Forbidden.
    """
    query = db.query(TrustRecommendation)
    if status_filter:
        query = query.filter(TrustRecommendation.status == status_filter)

    records = query.order_by(TrustRecommendation.created_at.desc()).offset(skip).limit(limit).all()
    return [TrustRecommendationResponse.model_validate(r) for r in records]


@router.post("/{recommendation_id}/decision", response_model=TrustRecommendationResponse, summary="Review Trust Recommendation")
def review_recommendation(
    recommendation_id: str,
    payload: TrustDecisionRequest,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """
    Accept or dismiss a trust recommendation.
    If accepted:
    - Automatically enrolls the frequent driver into the authorized Driver database
    - Stores their aggregated biometric template
    - Grants verified access to future trips
    """
    rec = db.query(TrustRecommendation).filter(TrustRecommendation.id == recommendation_id).first()
    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trust recommendation '{recommendation_id}' not found.",
        )

    if rec.status != TrustRecommendationStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Recommendation already resolved with status '{rec.status.value}'.",
        )

    now = datetime.now(timezone.utc)
    rec.reviewed_at = now
    rec.reviewed_by_id = current_user.id
    rec.decision_notes = payload.notes

    if payload.action == "accept":
        # Enforce that only the Primary Owner can explicitly approve trusted driver enrollment
        if current_user.role != UserRole.PRIMARY_OWNER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the Primary Owner is authorized to approve trust recommendations and enroll drivers.",
            )

        driver_name = (payload.driver_name or "").strip()
        if not driver_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit driver name is required to enroll a trusted driver.",
            )

        rec.status = TrustRecommendationStatus.ACCEPTED

        # Enroll driver only upon explicit Primary Owner confirmation with biometric consent
        if rec.embedding_data:
            new_driver = Driver(
                name=driver_name,
                license_number="TRUST-CONVERTED",
                notes=f"Enrolled via explicit Primary Owner confirmation from Trust Recommendation ({rec.approval_count} consecutive owner approvals).",
                is_active=True,
                consent_given=True,
            )
            db.add(new_driver)
            db.flush()

            embedding_record = FaceEmbedding(
                driver_id=new_driver.id,
                embedding_data=rec.embedding_data,
                sample_count=rec.approval_count,
                average_sharpness=50.0,
            )
            db.add(embedding_record)

        db.commit()
        db.refresh(rec)

        record_audit_event(
            db=db,
            event_type="TRUST_RECOMMENDATION_ACCEPTED",
            status="SUCCESS",
            actor=current_user,
            resource_type="trust_recommendation",
            resource_id=rec.id,
            details={"driver_name": driver_name, "approval_count": rec.approval_count},
        )
        logger.info(f"Trust recommendation '{rec.id}' accepted by '{current_user.username}'. Enrolled as '{driver_name}'.")

    elif payload.action == "dismiss":
        rec.status = TrustRecommendationStatus.DISMISSED
        db.commit()
        db.refresh(rec)

        record_audit_event(
            db=db,
            event_type="TRUST_RECOMMENDATION_DISMISSED",
            status="SUCCESS",
            actor=current_user,
            resource_type="trust_recommendation",
            resource_id=rec.id,
            details={"notes": payload.notes},
        )
        logger.info(f"Trust recommendation '{rec.id}' dismissed by '{current_user.username}'.")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Action must be 'accept' or 'dismiss'.",
        )

    return TrustRecommendationResponse.model_validate(rec)
