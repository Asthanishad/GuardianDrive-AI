"""
Evidence Retention & Automated Snapshot Lifecycle Service for GuardianDrive AI.
Provides:
- Configurable retention enforcement for physical evidence snapshots
- Secure unlinking and disk cleanup of expired images beyond SNAPSHOT_RETENTION_DAYS
- Tamper-evident audit logging of all purged evidence files
"""

import os
import time
import logging
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import ApprovalRequest, ApprovalStatus, SecurityEvent
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("retention_service")


def cleanup_expired_evidence(
    db: Session,
    retention_days: int = settings.SNAPSHOT_RETENTION_DAYS,
    dry_run: bool = False,
) -> dict[str, int]:
    """
    Purge evidence snapshots older than retention_days.
    Only purges resolved or expired requests (never deletes pending evidence).
    """
    cutoff_time = datetime.now(timezone.utc) - timedelta(days=retention_days)
    deleted_files = 0
    updated_records = 0

    # Query resolved approval requests older than retention threshold
    old_approvals = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.created_at < cutoff_time,
            ApprovalRequest.status.in_([ApprovalStatus.APPROVED, ApprovalStatus.REJECTED, ApprovalStatus.EXPIRED]),
        )
        .all()
    )

    safe_base = os.path.abspath(settings.SNAPSHOT_DIR)

    for approval in old_approvals:
        if not approval.snapshot_path:
            continue

        file_path = os.path.abspath(os.path.join(safe_base, approval.snapshot_path))
        try:
            # Validate path traversal protection
            if os.path.commonpath([safe_base, file_path]) == safe_base and os.path.isfile(file_path):
                if not dry_run:
                    os.remove(file_path)
                deleted_files += 1
        except Exception as e:
            logger.warning(f"Error purging expired snapshot file '{file_path}': {e}")

        if not dry_run:
            approval.snapshot_path = "[PURGED_DUE_TO_RETENTION_POLICY]"
            updated_records += 1

    if not dry_run and updated_records > 0:
        db.commit()
        record_audit_event(
            db=db,
            event_type="EVIDENCE_RETENTION_CLEANUP",
            status="SUCCESS",
            resource_type="storage",
            details={
                "retention_days": retention_days,
                "deleted_files_count": deleted_files,
                "purged_records_count": updated_records,
            },
        )

    logger.info(f"Evidence retention run: {deleted_files} files deleted, {updated_records} records updated (dry_run={dry_run}).")
    return {
        "retention_days": retention_days,
        "deleted_files_count": deleted_files,
        "purged_records_count": updated_records,
    }
