"""Optional password-reset email delivery.

In development (when SMTP_HOST is empty), reset messages are written to
`DEV_OUTBOX_DIR` on disk instead of sent over the network. Reset tokens and
passwords are NEVER logged in production.
"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger("milkcast.email")


def send_password_reset_email(*, to_email: str, user_name: str, reset_url: str, expires_minutes: int) -> bool:
    """Returns True if delivered over SMTP, False if written to dev outbox or skipped."""
    settings = get_settings()
    subject = "MILKCAST Password Reset Request"
    body = (
        f"Hello {user_name},\n\n"
        f"A password reset was requested for your MILKCAST account ({to_email}).\n"
        f"Use the single-use link below within {expires_minutes} minutes:\n\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can safely ignore this message.\n"
    )

    if settings.email_enabled:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM
        msg["To"] = to_email
        msg.set_content(body)
        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
                if settings.SMTP_STARTTLS:
                    smtp.starttls()
                if settings.SMTP_USERNAME:
                    smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD or "")
                smtp.send_message(msg)
            logger.info("Password reset email dispatched via SMTP")
            return True
        except Exception:
            logger.exception("Failed to dispatch password reset email via SMTP")
            return False

    if not settings.is_production:
        outbox = Path(settings.DEV_OUTBOX_DIR)
        outbox.mkdir(parents=True, exist_ok=True)
        safe_name = to_email.replace("@", "_at_").replace("/", "_")
        target = outbox / f"reset_{safe_name}.txt"
        target.write_text(f"To: {to_email}\nSubject: {subject}\n\n{body}", encoding="utf-8")
        logger.info("Development password reset written to %s", target)
    else:
        logger.warning("SMTP is not configured in production; password reset email not sent")
    return False
