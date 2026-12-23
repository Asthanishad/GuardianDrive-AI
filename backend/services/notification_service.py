"""
Notification Service for GuardianDrive AI.
Provides:
- In-app notification and security alert dispatch
- Real-time WebSocket broadcasting to connected owner dashboards
- Production-safe SMTP email delivery with confirmed delivery validation
- Graceful degradation when SMTP is not configured
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
from typing import Any

from backend.config import settings

logger = logging.getLogger("notification_service")

# Callback hook for WebSocket broadcasting (registered by ws router)
_ws_broadcaster = None


def register_ws_broadcaster(callback):
    """Register WebSocket broadcast callback."""
    global _ws_broadcaster
    _ws_broadcaster = callback


def broadcast_realtime_event(event_type: str, data: dict[str, Any]):
    """Send real-time event message to all connected owner WebSocket clients."""
    if _ws_broadcaster:
        try:
            _ws_broadcaster(event_type, data)
        except Exception as e:
            logger.debug(f"Failed to broadcast real-time event '{event_type}': {e}")


def send_email_notification(
    subject: str,
    body: str,
    recipient: str | None = None,
) -> bool:
    """
    Safely send an email notification via SMTP.
    Returns True ONLY if transmission was confirmed by the remote SMTP server.
    Returns False if SMTP is disabled, unconfigured, or if any network error occurred.
    """
    if not settings.NOTIFICATION_ENABLED:
        logger.debug("Notifications are disabled in settings. Skipping email dispatch.")
        return False

    if not settings.SMTP_HOST:
        logger.debug("SMTP host not configured. Skipping email dispatch.")
        return False

    target_email = recipient or settings.PRIMARY_OWNER_EMAIL
    if not target_email:
        logger.debug("No recipient email specified or configured. Skipping email dispatch.")
        return False

    sender_email = settings.SMTP_USER or "alerts@guardiandrive.local"

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[GuardianDrive AI] {subject}"
        msg["From"] = sender_email
        msg["To"] = target_email

        # Plaintext and HTML versions
        text_part = MIMEText(body, "plain")
        html_content = f"""
        <html>
          <body style="font-family: Arial, sans-serif; background-color: #0f172a; color: #f8fafc; padding: 20px;">
            <div style="max-width: 600px; margin: auto; background-color: #1e293b; border-radius: 8px; padding: 24px; border: 1px solid #334155;">
              <h2 style="color: #38bdf8; margin-top: 0;">GuardianDrive AI Security Alert</h2>
              <div style="background-color: #0f172a; border-left: 4px solid #ef4444; padding: 12px; margin: 16px 0; border-radius: 4px;">
                <p style="margin: 0; font-size: 16px;"><strong>{subject}</strong></p>
                <p style="margin: 8px 0 0 0; color: #94a3b8;">{body}</p>
              </div>
              <p style="color: #64748b; font-size: 12px; margin-bottom: 0;">
                This is an automated safety alert from GuardianDrive AI edge monitoring system.
              </p>
            </div>
          </body>
        </html>
        """
        html_part = MIMEText(html_content, "html")
        msg.attach(text_part)
        msg.attach(html_part)

        logger.info(f"Connecting to SMTP server {settings.SMTP_HOST}:{settings.SMTP_PORT}...")
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.SMTP_TIMEOUT_SECONDS) as server:
            if settings.SMTP_PORT == 587:
                server.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)

        logger.info(f"Confirmed delivery of email alert to {target_email}: '{subject}'")
        return True

    except smtplib.SMTPException as e:
        logger.warning(f"SMTP protocol error sending email to {target_email}: {e}")
        return False
    except Exception as e:
        logger.warning(f"Failed to deliver email notification to {target_email}: {e}")
        return False


def notify_security_event(
    event_type: str,
    title: str,
    description: str,
    severity: str = "HIGH",
    extra_data: dict[str, Any] | None = None,
):
    """
    Publish a security event across active channels:
    1. Real-time WebSocket broadcasting
    2. Confirmed SMTP email dispatch (if configured)
    """
    payload = {
        "event_type": event_type,
        "title": title,
        "description": description,
        "severity": severity,
        "data": extra_data or {},
    }

    # 1. Real-time WebSocket broadcast
    broadcast_realtime_event("SECURITY_ALERT", payload)

    # 2. Email dispatch if high/critical
    if severity in ("HIGH", "CRITICAL") and settings.NOTIFICATION_ENABLED:
        email_body = f"Event: {event_type}\nSeverity: {severity}\n\nDetails:\n{description}"
        send_email_notification(subject=title, body=email_body)
