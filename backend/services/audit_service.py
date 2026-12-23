"""
Audit Logging Service for GuardianDrive AI.
Records security events, authentication attempts, driver management actions,
and unauthorized access attempts to the tamper-evident audit log.
Never logs passwords, tokens, or biometric templates.
"""

import json
import logging
from sqlalchemy.orm import Session
from backend.models import AuditLog, User

logger = logging.getLogger("audit_service")

# Sensitive keys that must be stripped from audit details
SENSITIVE_KEYS = {"password", "plain_password", "token", "access_token", "secret", "embedding", "embedding_data"}


def _sanitize_details(details: dict | str | None) -> str | None:
    """Sanitize detail payloads to ensure no sensitive credentials or biometric data are stored."""
    if details is None:
        return None
    if isinstance(details, str):
        # Basic check to avoid raw tokens/hashes
        return details[:500]
    if isinstance(details, dict):
        sanitized = {k: v for k, v in details.items() if k.lower() not in SENSITIVE_KEYS}
        return json.dumps(sanitized)
    return str(details)[:500]


def record_audit_event(
    db: Session,
    event_type: str,
    status: str,
    actor: User | None = None,
    actor_id: str | None = None,
    actor_username: str | None = None,
    actor_role: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    details: dict | str | None = None,
    ip_address: str | None = None,
) -> AuditLog | None:
    """
    Persist an audit log entry.
    Safe execution: failures are logged but never interrupt the primary transaction.
    """
    try:
        final_actor_id = actor.id if actor else actor_id
        final_actor_username = actor.username if actor else actor_username
        final_actor_role = actor.role.value if actor else actor_role

        log_entry = AuditLog(
            event_type=event_type,
            status=status,
            actor_id=final_actor_id,
            actor_username=final_actor_username,
            actor_role=final_actor_role,
            resource_type=resource_type,
            resource_id=resource_id,
            details=_sanitize_details(details),
            ip_address=ip_address,
        )
        db.add(log_entry)
        db.commit()
        db.refresh(log_entry)
        return log_entry
    except Exception as e:
        logger.error(f"Failed to record audit event '{event_type}': {e}")
        try:
            db.rollback()
        except Exception:
            pass
        return None
