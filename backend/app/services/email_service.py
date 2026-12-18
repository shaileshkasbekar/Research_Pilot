"""Outgoing email (password reset and email verification links).

With SMTP settings in .env, messages are sent through that server (Gmail, Outlook,
SendGrid, Mailtrap...). Without SMTP_HOST nothing is sent: the link is written to the
server log so the feature still works on a local machine. Sending happens on a background
thread, so a slow mail server never delays an API response.
"""
import logging
import smtplib
import threading
from email.message import EmailMessage

from app.config import get_settings

logger = logging.getLogger(__name__)

# Messages "sent" while ENVIRONMENT=test, so tests can read and follow the links.
sent_messages: list[dict] = []


def _deliver(to: str, subject: str, text: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            if s.smtp_use_tls:
                smtp.starttls()
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password)
            smtp.send_message(msg)
        logger.info("Email sent", extra={"subject": subject})
    except Exception:  # noqa: BLE001 - mail problems must never break the request that caused them
        logger.exception("Could not send email '%s'", subject)


def send_email(to: str, subject: str, text: str, link: str) -> None:
    s = get_settings()
    if s.environment == "test":
        sent_messages.append({"to": to, "subject": subject, "text": text, "link": link})
        return
    if not s.smtp_host:
        logger.warning("SMTP is not configured; email not sent. %s link for %s: %s", subject, to, link)
        return
    threading.Thread(target=_deliver, args=(to, subject, text), daemon=True).start()


def email_configured() -> bool:
    return bool(get_settings().smtp_host)


def send_password_reset(to: str, name: str, link: str) -> None:
    minutes = get_settings().password_reset_ttl_minutes
    send_email(
        to,
        "Reset your ResearchPilot password",
        f"Hello {name},\n\nSomeone (hopefully you) asked to reset your ResearchPilot password.\n"
        f"Open this link to choose a new password (valid for {minutes} minutes, works once):\n\n{link}\n\n"
        "If you did not ask for this, you can ignore this email; your password stays the same.\n",
        link,
    )


def send_verification(to: str, name: str, link: str) -> None:
    send_email(
        to,
        "Confirm your email for ResearchPilot",
        f"Hello {name},\n\nPlease confirm this email address for your ResearchPilot account:\n\n{link}\n\n"
        "If you did not create an account, you can ignore this email.\n",
        link,
    )
