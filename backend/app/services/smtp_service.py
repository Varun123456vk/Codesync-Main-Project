"""
Secure Gmail SMTP delivery service for CodeSync using Python's standard `smtplib` & `email`
with STARTTLS (port 587), bounded timeouts, transient retry handling, and credential redaction.
"""
import asyncio
import logging
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from typing import Iterable, List, Optional, Sequence, Tuple

from app.core.config import settings

logger = logging.getLogger("codesync.smtp")


@dataclass
class SmtpDeliveryResult:
    dispatched: bool
    status: str  # sent | failed | not_configured
    provider: str = "gmail_smtp"
    provider_id: Optional[str] = None
    error: Optional[str] = None
    sent_at: Optional[datetime] = None


@dataclass
class SmtpAttachment:
    filename: str
    content_type: str
    data: bytes


@dataclass
class SmtpHealthSnapshot:
    configured: bool
    smtp_host: str
    smtp_port: int
    smtp_from_email: str
    smtp_from_name: str
    smtp_use_tls: bool
    last_test_status: str = "untested"  # untested | ok | failed | not_configured
    last_test_at: Optional[datetime] = None
    last_error: Optional[str] = None


_health_state = {
    "last_test_status": "untested",
    "last_test_at": None,
    "last_error": None,
}


def redact_sensitive_text(raw: Optional[str]) -> Optional[str]:
    """Ensure SMTP password or App Password never leaks into API responses or logs."""
    if not raw:
        return None
    text = str(raw)
    secret = (settings.SMTP_PASSWORD or "").strip()
    if secret:
        text = text.replace(secret, "[REDACTED]")
        # Also redact space-stripped variant of 16-char App Password if echoed
        compact = secret.replace(" ", "")
        if compact:
            text = text.replace(compact, "[REDACTED]")
    return text[:300]


def get_smtp_status_snapshot() -> SmtpHealthSnapshot:
    configured = settings.is_smtp_configured
    last_status = _health_state["last_test_status"]
    if not configured and last_status == "untested":
        last_status = "not_configured"
    return SmtpHealthSnapshot(
        configured=configured,
        smtp_host=(settings.SMTP_HOST or "smtp.gmail.com").strip(),
        smtp_port=int(settings.SMTP_PORT or 587),
        smtp_from_email=settings.effective_smtp_from_email,
        smtp_from_name=(settings.SMTP_FROM_NAME or "CodeSync Team").strip(),
        smtp_use_tls=bool(settings.SMTP_USE_TLS),
        last_test_status=last_status,
        last_test_at=_health_state["last_test_at"],
        last_error=redact_sensitive_text(_health_state["last_error"]),
    )


def _open_authenticated_smtp(timeout_seconds: float = 12.0) -> smtplib.SMTP:
    host = (settings.SMTP_HOST or "smtp.gmail.com").strip()
    port = int(settings.SMTP_PORT or 587)
    username = settings.effective_smtp_username
    password = (settings.SMTP_PASSWORD or "").strip()
    if "gmail" in host.lower():
        password = password.replace(" ", "")

    server = smtplib.SMTP(host, port, timeout=timeout_seconds)
    try:
        server.ehlo()
        if settings.SMTP_USE_TLS:
            ssl_ctx = ssl.create_default_context()
            server.starttls(context=ssl_ctx)
            server.ehlo()
        server.login(username, password)
        return server
    except Exception:
        try:
            server.quit()
        except Exception:
            pass
        raise


def _build_mime_message(
    *,
    to_emails: Sequence[str],
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
    reply_to: Optional[str] = None,
    attachments: Optional[Iterable[SmtpAttachment]] = None,
) -> EmailMessage:
    from_email = settings.effective_smtp_from_email
    from_name = (settings.SMTP_FROM_NAME or "CodeSync Team").strip()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, from_email))
    msg["To"] = ", ".join(to_emails)
    msg["Reply-To"] = (reply_to or from_email).strip()
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    for att in attachments or ():
        maintype, _, subtype = (att.content_type or "application/octet-stream").partition("/")
        msg.add_attachment(
            att.data,
            maintype=maintype or "application",
            subtype=subtype or "octet-stream",
            filename=att.filename,
        )
    return msg


async def send_smtp_email(
    *,
    to: str | Sequence[str],
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
    reply_to: Optional[str] = None,
    attachments: Optional[Sequence[SmtpAttachment]] = None,
    timeout_seconds: float = 12.0,
    max_attempts: int = 2,
) -> SmtpDeliveryResult:
    """
    Send an email via Gmail SMTP (STARTTLS on port 587) with bounded timeout and limited
    retry for transient connection drops. Never logs or leaks SMTP credentials.
    """
    recipients: List[str] = [to] if isinstance(to, str) else [x.strip() for x in to if x and x.strip()]
    if not recipients:
        return SmtpDeliveryResult(
            dispatched=False,
            status="failed",
            error="At least one recipient email address is required.",
        )

    if not settings.is_smtp_configured:
        err = (
            "Gmail SMTP is not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, "
            "SMTP_PASSWORD, and SMTP_FROM_EMAIL in backend .env."
        )
        return SmtpDeliveryResult(dispatched=False, status="not_configured", error=err)

    mime_msg = _build_mime_message(
        to_emails=recipients,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        reply_to=reply_to,
        attachments=attachments,
    )

    def _send_sync() -> str:
        with _open_authenticated_smtp(timeout_seconds=timeout_seconds) as server:
            refused = server.send_message(mime_msg)
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)
        return mime_msg["Message-ID"] or f"smtp-{int(datetime.now(timezone.utc).timestamp())}"

    last_exc: Optional[Exception] = None
    attempts = max(1, min(max_attempts, 3))
    for attempt in range(1, attempts + 1):
        try:
            msg_id = await asyncio.to_thread(_send_sync)
            now = datetime.now(timezone.utc)
            _health_state["last_error"] = None
            return SmtpDeliveryResult(
                dispatched=True,
                status="sent",
                provider="gmail_smtp",
                provider_id=msg_id,
                sent_at=now,
            )
        except smtplib.SMTPAuthenticationError as exc:
            # Never retry bad credentials
            safe_err = redact_sensitive_text(
                f"SMTP authentication failed ({exc.smtp_code}): verify Gmail App Password and SMTP_USERNAME."
            )
            logger.warning("SMTP authentication failed for %s", settings.effective_smtp_username)
            _health_state["last_error"] = safe_err
            return SmtpDeliveryResult(dispatched=False, status="failed", error=safe_err)
        except (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, OSError, TimeoutError) as exc:
            last_exc = exc
            logger.warning("Transient SMTP error on attempt %d/%d: %s", attempt, attempts, type(exc).__name__)
        except Exception as exc:
            last_exc = exc
            break

    safe_err = redact_sensitive_text(f"SMTP delivery failed: {type(last_exc).__name__}: {last_exc}")
    _health_state["last_error"] = safe_err
    return SmtpDeliveryResult(dispatched=False, status="failed", error=safe_err)


async def test_smtp_connection(
    *,
    test_recipient: Optional[str] = None,
) -> Tuple[bool, str, SmtpHealthSnapshot]:
    """
    Verify real STARTTLS + SMTP AUTH against configured SMTP server, and optionally send
    a real test email to `test_recipient`. Updates tracked health state honestly.
    """
    now = datetime.now(timezone.utc)
    if not settings.is_smtp_configured:
        msg = "SMTP is not configured. Set SMTP_USERNAME and SMTP_PASSWORD in backend .env."
        _health_state.update({"last_test_status": "not_configured", "last_test_at": now, "last_error": msg})
        return False, msg, get_smtp_status_snapshot()

    def _verify_auth() -> None:
        with _open_authenticated_smtp(timeout_seconds=12.0) as server:
            server.noop()

    try:
        await asyncio.to_thread(_verify_auth)
    except smtplib.SMTPAuthenticationError as exc:
        msg = redact_sensitive_text(
            f"SMTP authentication failed ({exc.smtp_code}): check Gmail App Password."
        ) or "SMTP authentication failed."
        _health_state.update({"last_test_status": "failed", "last_test_at": now, "last_error": msg})
        return False, msg, get_smtp_status_snapshot()
    except Exception as exc:
        msg = redact_sensitive_text(f"SMTP connection failed: {type(exc).__name__}: {exc}") or "SMTP connection failed."
        _health_state.update({"last_test_status": "failed", "last_test_at": now, "last_error": msg})
        return False, msg, get_smtp_status_snapshot()

    if test_recipient and test_recipient.strip():
        from app.services.email_templates import build_account_notification_email

        subject, text_body, html_body = build_account_notification_email(
            recipient_name="CodeSync Administrator",
            event_title="Gmail SMTP Delivery Verification",
            summary="Your CodeSync backend successfully authenticated with smtp.gmail.com (STARTTLS, port 587) and delivered this test email.",
            details=[
                ("Sender", f"{settings.SMTP_FROM_NAME} <{settings.effective_smtp_from_email}>"),
                ("SMTP Host", f"{settings.SMTP_HOST}:{settings.SMTP_PORT} (STARTTLS)"),
                ("Timestamp", now.strftime("%Y-%m-%d %H:%M:%S UTC")),
            ],
            cta_label="Open CodeSync Settings",
            cta_url=f"{settings.effective_frontend_url}/settings",
        )
        res = await send_smtp_email(
            to=test_recipient.strip(),
            subject=subject,
            text_body=text_body,
            html_body=html_body,
        )
        if not res.dispatched:
            _health_state.update({"last_test_status": "failed", "last_test_at": now, "last_error": res.error})
            return False, res.error or "Test email delivery failed.", get_smtp_status_snapshot()

        ok_msg = f"SMTP authenticated and test email delivered to {test_recipient.strip()}."
        _health_state.update({"last_test_status": "ok", "last_test_at": now, "last_error": None})
        return True, ok_msg, get_smtp_status_snapshot()

    ok_msg = f"SMTP STARTTLS authentication succeeded ({settings.SMTP_HOST}:{settings.SMTP_PORT})."
    _health_state.update({"last_test_status": "ok", "last_test_at": now, "last_error": None})
    return True, ok_msg, get_smtp_status_snapshot()
