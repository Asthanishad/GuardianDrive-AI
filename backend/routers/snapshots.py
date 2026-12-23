"""
Secure Evidence Snapshot Router for GuardianDrive AI.
Provides:
- Authenticated evidence retrieval
- Strict path-traversal prevention
- Verification that requested files exist inside the designated snapshot directory
"""

import os
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from backend.config import settings
from backend.models import User, UserRole
from backend.auth import get_current_user

logger = logging.getLogger("snapshots_router")

router = APIRouter(prefix="/api/snapshots", tags=["Evidence Snapshots"])


@router.get("/{filename}", summary="Retrieve Authenticated Evidence Snapshot")
def get_snapshot_file(
    filename: str,
    current_user: User = Depends(get_current_user),
):
    """
    Safely stream an evidence snapshot image.
    Enforces server-side authentication and prevents path-traversal attacks.
    Restricted drivers receive 403 Forbidden unless explicitly permitted.
    """
    if current_user.role == UserRole.RESTRICTED_DRIVER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted drivers are not authorized to view evidence snapshots.",
        )

    # Sanitize and validate file path to prevent directory traversal
    safe_base = os.path.abspath(settings.SNAPSHOT_DIR)
    target_path = os.path.abspath(os.path.join(safe_base, filename))

    # Verify target path is strictly within the snapshots directory
    try:
        common = os.path.commonpath([safe_base, target_path])
        if common != safe_base:
            logger.warning(f"Path traversal attempt detected from user '{current_user.username}': {filename}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file path or access violation.",
            )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path or access violation.",
        )

    if not os.path.isfile(target_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot '{filename}' not found.",
        )

    return FileResponse(
        target_path,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )
