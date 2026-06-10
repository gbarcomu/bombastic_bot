"""Send the report via Gmail SMTP (SSL) using an app password."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from .config import Config

log = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465  # SSL


def send_report(config: Config, subject: str, html_body: str, text_body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = config.gmail_address
    msg["To"] = config.email_to or config.gmail_address
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as smtp:
            smtp.login(config.gmail_address, config.gmail_app_password)
            smtp.send_message(msg)
        log.info("Report emailed to %s", msg["To"])
    except Exception as exc:  # noqa: BLE001 - don't crash the run over email
        log.error("Failed to send email: %s", exc)
