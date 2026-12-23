"""
Pydantic Schemas Package for GuardianDrive AI.
"""

from .driver import (
    DriverCreate,
    DriverReenroll,
    DriverResponse,
    DriverEnrollResult,
    EnrollmentSampleQuality,
)
from .recognition import (
    FaceBoundingBox,
    MatchedDriver,
    RecognitionResult,
)
from .auth import (
    LoginRequest,
    TokenResponse,
    MessageResponse,
)
from .user import (
    UserCreate,
    UserResponse,
    UserStatusUpdate,
    UserRoleUpdate,
    PasswordChangeRequest,
)
from .audit import AuditLogResponse
from .approval import (
    ApprovalDecisionRequest,
    ApprovalRequestResponse,
    ApprovalSummary,
)
from .alert import (
    SecurityAlertResponse,
    AlertMarkReadRequest,
    AlertSummary,
)
from .trust import (
    TrustDecisionRequest,
    TrustRecommendationResponse,
)
from .system import (
    OwnershipTransferRequest,
    SystemResetRequest,
    SystemSummaryResponse,
)

__all__ = [
    "DriverCreate",
    "DriverReenroll",
    "DriverResponse",
    "DriverEnrollResult",
    "EnrollmentSampleQuality",
    "FaceBoundingBox",
    "MatchedDriver",
    "RecognitionResult",
    "LoginRequest",
    "TokenResponse",
    "MessageResponse",
    "UserCreate",
    "UserResponse",
    "UserStatusUpdate",
    "UserRoleUpdate",
    "PasswordChangeRequest",
    "AuditLogResponse",
    "ApprovalDecisionRequest",
    "ApprovalRequestResponse",
    "ApprovalSummary",
    "SecurityAlertResponse",
    "AlertMarkReadRequest",
    "AlertSummary",
    "TrustDecisionRequest",
    "TrustRecommendationResponse",
    "OwnershipTransferRequest",
    "SystemResetRequest",
    "SystemSummaryResponse",
]
