"""
Cryptographic single-use invitation token generation, hashing, Resend / SMTP delivery
with tracking, and invitation serialization helpers.
"""
import asyncio
import html
import hashlib
import logging
import secrets
import smtplib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.invitation import Invitation
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User
from app.schemas.project import InvitationResponse

logger = logging.getLogger("codesync.invitations")


@dataclass
class EmailDeliveryResult:
    dispatched: bool
    status: str  # sent | failed | not_configured
    provider: Optional[str] = None
    provider_id: Optional[str] = None
    error: Optional[str] = None
    sent_at: Optional[datetime] = None


def generate_invitation_token() -> tuple[str, str]:
    """Return `(raw_token, sha256_hex_hash)` for a cryptographically secure single-use invitation."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_invitation_token(raw)


def hash_invitation_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an invitation token."""
    return hashlib.sha256((raw_token or "").strip().encode("utf-8")).hexdigest()


def build_invite_url(raw_token: str) -> str:
    base = (settings.FRONTEND_ORIGIN or "http://localhost:5173").rstrip("/")
    return f"{base}/invitations/accept?token={raw_token}"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_expired(expires_at: Optional[datetime], now: datetime) -> bool:
    if not expires_at:
        return False
    exp = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=timezone.utc)
    return exp <= now


def expire_if_needed(inv: Invitation, now: Optional[datetime] = None) -> bool:
    cur = now or _utc_now()
    if inv.status == "pending" and _is_expired(inv.expires_at, cur):
        inv.status = "expired"
        inv.invitation_token_hash = None
        return True
    return False


def _build_invitation_email_bodies(
    *,
    project_name: str,
    inviter_name: str,
    assigned_role: str,
    invite_url: str,
) -> tuple[str, str]:
    role_title = assigned_role.title()
    text_body = (
        "Hello,\n\n"
        f"{inviter_name} has invited you to collaborate on {project_name} in CodeSync.\n\n"
        f"Your assigned role: {role_title}\n\n"
        f"Click below to accept the invitation:\n{invite_url}\n\n"
        "This invitation expires in 7 days.\n\n"
        "If you were not expecting this invitation, you can ignore this email.\n\n"
        "— CodeSync Team\n"
    )
    safe_inviter = html.escape(inviter_name)
    safe_project = html.escape(project_name)
    safe_role = html.escape(role_title)
    safe_url = html.escape(invite_url, quote=True)
    html_body = (
        '<div style="font-family:Inter,Arial,sans-serif;background:#FAF6F0;padding:32px 16px;color:#242821;">'
        '<div style="max-width:520px;margin:0 auto;background:#FFFFFF;border:1px solid #E6DED1;'
        'border-radius:16px;padding:28px;">'
        '<div style="font-size:12px;font-weight:600;color:#4A7C59;letter-spacing:0.06em;'
        'text-transform:uppercase;margin-bottom:8px;">CodeSync Workspace</div>'
        '<h2 style="margin:0 0 16px;font-size:22px;color:#242821;">Hello,</h2>'
        f'<p style="margin:0 0 14px;font-size:14px;line-height:1.6;"><strong>{safe_inviter}</strong> '
        f'has invited you to collaborate on <strong>{safe_project}</strong> in CodeSync.</p>'
        f'<p style="margin:0 0 22px;font-size:14px;">Your assigned role: '
        f'<span style="display:inline-block;padding:3px 10px;border-radius:999px;background:#E8F3EB;'
        f'color:#2F5B3D;font-weight:600;">{safe_role}</span></p>'
        f'<p style="margin:0 0 22px;"><a href="{safe_url}" '
        'style="display:inline-block;padding:12px 22px;background:#4A7C59;color:#FFFFFF;'
        'text-decoration:none;border-radius:10px;font-size:14px;font-weight:600;">Accept Invitation</a></p>'
        '<p style="margin:0 0 8px;font-size:12.5px;color:#6F7169;">This invitation expires in 7 days.</p>'
        '<p style="margin:0 0 18px;font-size:12.5px;color:#6F7169;">'
        'If you were not expecting this invitation, you can ignore this email.</p>'
        '<p style="margin:0;font-size:13px;font-weight:600;color:#242821;">— CodeSync Team</p>'
        '</div></div>'
    )
    return text_body, html_body


async def send_invitation_email(
    recipient_email: str,
    project_name: str,
    inviter_name: str,
    assigned_role: str,
    invite_url: str,
) -> EmailDeliveryResult:
    """
    Dispatch invitation email via Resend HTTPS API or SMTP when configured.
    Tracks real provider acceptance or failure without faking delivery.
    """
    subject = "You're invited to collaborate on CodeSync"
    text_body, html_body = _build_invitation_email_bodies(
        project_name=project_name,
        inviter_name=inviter_name,
        assigned_role=assigned_role,
        invite_url=invite_url,
    )
    from_addr = (settings.EMAIL_FROM or settings.SMTP_FROM_EMAIL or "noreply@codesync.io").strip()

    # 1. Resend HTTPS API
    if settings.RESEND_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "from": from_addr,
                        "to": [recipient_email],
                        "subject": subject,
                        "text": text_body,
                        "html": html_body,
                    },
                )
            if 200 <= resp.status_code < 300:
                data = resp.json() if resp.content else {}
                return EmailDeliveryResult(
                    dispatched=True,
                    status="sent",
                    provider="resend",
                    provider_id=data.get("id"),
                    sent_at=_utc_now(),
                )
            err_msg = resp.text[:300]
            logger.warning("Resend API error (%s) for %s: %s", resp.status_code, recipient_email, err_msg)
            return EmailDeliveryResult(
                dispatched=False,
                status="failed",
                provider="resend",
                error=f"Email provider rejected request ({resp.status_code}): {err_msg}",
            )
        except Exception as exc:
            logger.warning("Resend dispatch exception for %s: %s", recipient_email, exc)
            return EmailDeliveryResult(
                dispatched=False,
                status="failed",
                provider="resend",
                error=str(exc)[:300],
            )

    # 2. SMTP fallback (e.g., Gmail Workspace SMTP / transactional relay)
    if settings.SMTP_HOST:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = recipient_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        def _dispatch() -> None:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)

        try:
            await asyncio.to_thread(_dispatch)
            return EmailDeliveryResult(
                dispatched=True,
                status="sent",
                provider="smtp",
                sent_at=_utc_now(),
            )
        except Exception as exc:
            logger.warning("SMTP dispatch failed for %s: %s", recipient_email, exc)
            return EmailDeliveryResult(
                dispatched=False,
                status="failed",
                provider="smtp",
                error=str(exc)[:300],
            )

    return EmailDeliveryResult(
        dispatched=False,
        status="not_configured",
        provider=None,
        error="No transactional email provider (RESEND_API_KEY or SMTP_HOST) configured on backend.",
    )


def apply_delivery_result(inv: Invitation, delivery: EmailDeliveryResult) -> None:
    inv.email_delivery_status = delivery.status
    inv.email_provider = delivery.provider
    inv.email_provider_id = delivery.provider_id
    inv.email_delivery_error = delivery.error
    inv.email_sent_at = delivery.sent_at


def serialize_invitation(
    inv: Invitation,
    *,
    project_name: Optional[str] = None,
    owner_name: Optional[str] = None,
    invited_by_name: Optional[str] = None,
    invite_url: Optional[str] = None,
    email_dispatched: Optional[bool] = None,
) -> InvitationResponse:
    p_name = project_name or (inv.project.name if getattr(inv, "project", None) else "Workspace")
    o_name = owner_name
    if not o_name and getattr(inv, "project", None) and getattr(inv.project, "owner", None):
        o = inv.project.owner
        o_name = o.name or o.username
    i_name = invited_by_name or (
        (inv.inviter.name or inv.inviter.username) if getattr(inv, "inviter", None) else "Owner"
    )
    dispatched = (
        email_dispatched
        if email_dispatched is not None
        else (inv.email_delivery_status in ("sent", "delivered"))
    )
    return InvitationResponse(
        id=inv.id,
        project_id=inv.project_id,
        project_name=p_name,
        owner_name=o_name,
        email=inv.invited_email,
        invited_email=inv.invited_email,
        role=inv.assigned_role,
        assigned_role=inv.assigned_role,
        status=inv.status,
        invited_by=inv.invited_by,
        invited_by_name=i_name,
        accepted_at=inv.accepted_at,
        created_at=inv.created_at,
        expires_at=inv.expires_at,
        invite_url=invite_url,
        email_dispatched=dispatched,
        email_delivery_status=inv.email_delivery_status or "not_configured",
        email_provider=inv.email_provider,
        email_delivery_error=inv.email_delivery_error,
        email_sent_at=inv.email_sent_at,
    )


async def create_or_refresh_project_invitation(
    *,
    project: Optional[Project],
    invited_email_raw: str,
    assigned_role: MemberRole,
    invited_by_user: User,
    db: AsyncSession,
    allow_existing_pending_refresh: bool = True,
) -> tuple[Invitation, str, EmailDeliveryResult]:
    """
    Create a single-use cryptographic pending invitation without granting membership up front.
    Returns `(Invitation, invite_url, EmailDeliveryResult)`.
    """
    if assigned_role == MemberRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project ownership cannot be assigned via invitation.",
        )
    clean_email = invited_email_raw.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid collaborator email address.",
        )
    if clean_email == invited_by_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot invite yourself to a project you already access.",
        )

    if project is not None:
        owner_res = await db.execute(select(User).where(User.id == project.owner_id))
        owner = owner_res.scalar_one_or_none()
        if owner and owner.email.lower() == clean_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This user is already the project owner.",
            )
        user_res = await db.execute(select(User).where(func.lower(User.email) == clean_email))
        target_user = user_res.scalar_one_or_none()
        if target_user:
            mem_res = await db.execute(
                select(ProjectMember).where(
                    ProjectMember.project_id == project.id,
                    ProjectMember.user_id == target_user.id,
                )
            )
            if mem_res.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This user is already an accepted collaborator on the project.",
                )

    raw_token, token_hash = generate_invitation_token()
    now = _utc_now()
    expires_at = now + timedelta(days=7)

    existing_inv: Optional[Invitation] = None
    if project is not None and allow_existing_pending_refresh:
        ex_res = await db.execute(
            select(Invitation).where(
                Invitation.project_id == project.id,
                func.lower(Invitation.invited_email) == clean_email,
                Invitation.status == "pending",
            )
        )
        existing_inv = ex_res.scalar_one_or_none()

    if existing_inv is not None:
        existing_inv.assigned_role = assigned_role
        existing_inv.invited_by = invited_by_user.id
        existing_inv.invitation_token_hash = token_hash
        existing_inv.expires_at = expires_at
        existing_inv.status = "pending"
        inv = existing_inv
    else:
        inv = Invitation(
            project_id=project.id if project else None,
            invited_email=clean_email,
            assigned_role=assigned_role,
            invitation_token_hash=token_hash,
            status="pending",
            invited_by=invited_by_user.id,
            expires_at=expires_at,
        )
        db.add(inv)

    invite_url = build_invite_url(raw_token)
    delivery = await send_invitation_email(
        clean_email,
        project.name if project else "CodeSync Workspace",
        invited_by_user.name or invited_by_user.username,
        assigned_role.value,
        invite_url,
    )
    apply_delivery_result(inv, delivery)
    return inv, invite_url, delivery
