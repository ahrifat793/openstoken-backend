import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")


def send_email(to: str, subject: str, body: str) -> None:
    """Send an email. Runs in the background, so a failure is logged and not raised."""
    if not settings.smtp_host:
        # Only possible on a developer's computer, see check_email_settings in core/config.py
        logger.warning("Email is not set up. Message for %s: %s", to, body)
        return

    message = EmailMessage()
    message["From"] = f"OPEN STOKEN AI <{settings.smtp_user}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException):
        logger.exception("Could not send the email '%s'", subject)
