"""
WebSocket Real-Time Notification Router for GuardianDrive AI.
Provides:
- Authenticated real-time streaming of security alerts, approval requests, and monitoring telemetry
- Strict role isolation: restricted drivers are rejected from owner notification channels
"""

import json
import logging
import asyncio
from typing import Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, status

from backend.database import SessionLocal
from backend.models import User, UserRole
from backend.security import decode_access_token
from backend.services.notification_service import register_ws_broadcaster

logger = logging.getLogger("ws_router")

router = APIRouter(tags=["Real-Time Notifications"])


class ConnectionManager:
    """Manages active authenticated WebSocket connections."""

    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        async with self._lock:
            self.active_connections.append(websocket)
        logger.info(f"WebSocket client connected. Total active: {len(self.active_connections)}")

    async def disconnect(self, websocket: WebSocket):
        async with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
        logger.info(f"WebSocket client disconnected. Total active: {len(self.active_connections)}")

    async def broadcast(self, message: dict[str, Any]):
        """Broadcast payload to all connected clients, pruning stale connections."""
        payload_str = json.dumps(message)
        dead_connections = []

        async with self._lock:
            for connection in self.active_connections:
                try:
                    await connection.send_text(payload_str)
                except Exception as e:
                    logger.debug(f"Error sending to WebSocket client: {e}")
                    dead_connections.append(connection)

            for dead in dead_connections:
                if dead in self.active_connections:
                    self.active_connections.remove(dead)


manager = ConnectionManager()


# Register broadcaster callback with notification_service
def _sync_broadcast_wrapper(event_type: str, data: dict[str, Any]):
    """Allow background threads to dispatch events to the asyncio WebSocket manager."""
    try:
        loop = asyncio.get_running_loop()
        message = {"type": event_type, "payload": data}
        asyncio.run_coroutine_threadsafe(manager.broadcast(message), loop)
    except RuntimeError:
        pass


register_ws_broadcaster(_sync_broadcast_wrapper)


@router.websocket("/api/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(..., description="JWT Bearer access token"),
):
    """
    Real-time security event feed.
    Requires valid JWT token belonging to a Primary Owner or Secondary Owner.
    Restricted drivers receive policy violation close code 1008.
    """
    # 1. Authenticate JWT token
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired access token.")
        return

    user_id = payload["sub"]
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user or not user.is_active:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="User account disabled or not found.")
            return

        # 2. RBAC check: Owners only
        if user.role not in (UserRole.PRIMARY_OWNER, UserRole.SECONDARY_OWNER):
            await websocket.close(
                code=status.WS_1008_POLICY_VIOLATION,
                reason="Restricted drivers are not authorized to subscribe to real-time security alerts.",
            )
            return

        username = user.username
        role_name = user.role.value
    finally:
        db.close()

    # 3. Accept connection
    await manager.connect(websocket)

    # Send initial welcome confirmation
    await websocket.send_text(
        json.dumps({
            "type": "CONNECTION_ESTABLISHED",
            "payload": {
                "user": username,
                "role": role_name,
                "message": "Connected to GuardianDrive AI real-time event stream.",
            },
        })
    )

    try:
        while True:
            # Keep connection alive, listen for client heartbeat ping
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                if msg.get("type") == "PING":
                    await websocket.send_text(json.dumps({"type": "PONG", "timestamp": asyncio.get_event_loop().time()}))
            except Exception:
                pass
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
    except Exception as e:
        logger.debug(f"WebSocket session terminated: {e}")
        await manager.disconnect(websocket)
