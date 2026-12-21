import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import Settings
from app.core.errors import Problem


def deliver(settings: Settings, recipient: str, purpose: str, code: str) -> None:
    failure = Problem(
        503,
        "mail_unavailable",
        "Email delivery is unavailable. Please try again later.",
    )
    if not settings.smtp_host or not settings.email_from:
        raise failure
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = recipient
    message["Subject"] = (
        "PosterAI password reset"
        if purpose == "reset"
        else "Verify your PosterAI email"
    )
    message.set_content(
        f"Your one-time code is {code}. It expires in five minutes. Never share this code."
    )
    context = ssl.create_default_context()
    try:
        if settings.smtp_tls == "ssl":
            client = smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=10, context=context
            )
        else:
            client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
        with client:
            if settings.smtp_tls == "starttls":
                client.starttls(context=context)
            if settings.smtp_username and settings.smtp_password:
                client.login(
                    settings.smtp_username, settings.smtp_password.get_secret_value()
                )
            client.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError):
        raise failure from None


def deliver_private(*args) -> None:
    # Recovery delivery runs after the generic response, including on SMTP failure.
    try:
        deliver(*args)
    except Problem:
        logging.getLogger(__name__).warning("OTP delivery failed")
