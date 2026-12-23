"""
Authentication & Role-Based Access Control (RBAC) Dependencies for GuardianDrive AI.
Provides:
- Token extraction from Authorization Bearer header or query parameter
- User identity verification
- Server-side role enforcement (Primary Owner, Secondary Owner, Restricted Driver)
- Automatic audit logging of unauthorized permission violations
"""

import logging
from typing import Callable
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, UserRole
from backend.security import decode_access_token
from backend.services.audit_service import record_audit_event

logger = logging.getLogger("auth")

security_bearer = HTTPBearer(auto_error=False)


def get_token_from_request(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(security_bearer),
) -> str | None:
    """
    Extract JWT token from either:
    1. Standard 'Authorization: Bearer <token>' header
    2. 'token' query parameter (vital for browser <img> tags streaming MJPEG video)
    """
    if creds and creds.credentials:
        return creds.credentials

    # Check query params for video streaming or websocket auth
    token_param = request.query_params.get("token")
    if token_param:
        return token_param

    return None


def get_current_user(
    request: Request,
    token: str | None = Depends(get_token_from_request),
    db: Session = Depends(get_db),
) -> User:
    """
    Authenticate the current user using the decoded JWT token.
    Raises HTTP 401 if missing, invalid, expired, or if user is inactive.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials. Please log in.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not token:
        raise credentials_exception

    payload = decode_access_token(token)
    if not payload:
        raise credentials_exception

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise credentials_exception

    if not user.is_active:
        record_audit_event(
            db=db,
            event_type="UNAUTHORIZED_ACCESS_ATTEMPT",
            status="DENIED",
            actor=user,
            resource_type="system",
            details="Access denied: account is disabled.",
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account has been disabled. Please contact the primary system owner.",
        )

    return user


def require_roles(*allowed_roles: UserRole) -> Callable:
    """
    Factory creating a dependency that enforces server-side role membership.
    Raises HTTP 403 Forbidden and logs the violation if the user lacks the required role.
    """
    def role_checker(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role not in allowed_roles:
            role_names = [r.value for r in allowed_roles]
            record_audit_event(
                db=db,
                event_type="UNAUTHORIZED_ACCESS_ATTEMPT",
                status="DENIED",
                actor=current_user,
                resource_type="endpoint",
                resource_id=request.url.path,
                details=f"Role violation: user role '{current_user.role.value}' not in required roles {role_names}.",
                ip_address=request.client.host if request.client else None,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: Insufficient privileges for action '{request.url.path}'.",
            )
        return current_user

    return role_checker


# Role-specific dependency shortcuts
require_primary_owner = require_roles(UserRole.PRIMARY_OWNER)
require_owner = require_roles(UserRole.PRIMARY_OWNER, UserRole.SECONDARY_OWNER)
require_authenticated = get_current_user
