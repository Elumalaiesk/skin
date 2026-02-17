"""Email sending utilities (SMTP).

Used for OTP delivery in production.
"""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from app.config import (
    EMAIL_FROM,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USE_SSL,
    SMTP_USE_TLS,
    SMTP_USER,
)


def email_is_configured() -> bool:
    return bool(SMTP_HOST and SMTP_PORT and EMAIL_FROM)


def send_otp_email(to_email: str, code: str, purpose: str) -> None:
    """Send an OTP code email.

    Raises an exception if delivery fails.
    """
    if not email_is_configured():
        raise RuntimeError("SMTP is not configured (set SMTP_HOST/SMTP_PORT/EMAIL_FROM)")

    subject = f"Your verification code ({purpose})"
    body = (
        f"Your verification code is: {code}\n\n"
        "This code expires in 10 minutes. If you did not request it, you can ignore this email.\n"
    )

    msg = EmailMessage()
    msg["From"] = EMAIL_FROM
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    context = ssl.create_default_context()

    if SMTP_USE_SSL:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
            if SMTP_USER:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        return

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        if SMTP_USE_TLS:
            server.starttls(context=context)
            server.ehlo()
        if SMTP_USER:
            server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)
