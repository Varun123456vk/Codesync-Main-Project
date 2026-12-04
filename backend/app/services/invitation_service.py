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
from typing import List, Optional
from urllib.parse import quote
from uuid import UUID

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


async def _send_email_message(
    *,
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> EmailDeliveryResult:
    """
    Dispatch a transactional email via Resend HTTPS API or SMTP when configured.
    Tracks real provider acceptance or failure without faking delivery.
    """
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


async def send_supabase_admin_invitation(
    *,
    recipient_email: str,
    invitation_id: UUID,
    workspace_id: UUID,
    project_id: Optional[UUID],
    project_name: str,
    inviter_name: str,
    assigned_role: str,
    invite_url: str,
    raw_token: str,
) -> tuple[EmailDeliveryResult, Optional[UUID]]:
    """
    Send workspace/project invitation using Supabase Auth Admin API (`inviteUserByEmail`).
    Uses `SUPABASE_SERVICE_ROLE_KEY` exclusively on the backend.
    Never uses SMTP, Gmail API, Microsoft Graph, or Resend for invitation delivery.
    Returns `(EmailDeliveryResult, invited_supabase_user_id)`.
    """
    supabase_url = (settings.SUPABASE_URL or "").strip().rstrip("/")
    service_role_key = (settings.SUPABASE_SERVICE_ROLE_KEY or "").strip()

    if not supabase_url or not service_role_key:
        return (
            EmailDeliveryResult(
                dispatched=False,
                status="not_configured",
                provider="supabase_auth",
                error=(
                    "SUPABASE_SERVICE_ROLE_KEY is not configured on the backend. "
                    "Add it to codesync/.env to send invitation emails via Supabase Auth."
                ),
            ),
            None,
        )

    redirect_target = f"/invitations/accept?token={raw_token}"
    redirect_to = (
        f"{settings.effective_frontend_url}/auth/callback"
        f"?redirect={quote(redirect_target, safe='')}"
    )
    invite_endpoint = f"{supabase_url}/auth/v1/invite"
    headers = {
        "Authorization": f"Bearer {service_role_key}",
        "apikey": service_role_key,
        "Content-Type": "application/json",
    }
    payload = {
        "email": recipient_email,
        "data": {
            "invitation_id": str(invitation_id),
            "workspace_id": str(workspace_id),
            "project_id": str(project_id) if project_id else None,
            "workspace_name": project_name,
            "project_name": project_name,
            "inviter_name": inviter_name,
            "assigned_role": assigned_role,
            "invite_url": invite_url,
            "expires_in_days": 7,
        },
        "redirect_to": redirect_to,
    }

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                invite_endpoint,
                params={"redirect_to": redirect_to},
                headers=headers,
                json=payload,
            )
        if 200 <= resp.status_code < 300:
            data = resp.json() if resp.content else {}
            raw_uid = data.get("id") or (data.get("user") or {}).get("id")
            parsed_uid: Optional[UUID] = None
            if raw_uid:
                try:
                    parsed_uid = UUID(str(raw_uid))
                except ValueError:
                    parsed_uid = None
            return (
                EmailDeliveryResult(
                    dispatched=True,
                    status="sent",
                    provider="supabase_auth",
                    provider_id=str(parsed_uid) if parsed_uid else None,
                    sent_at=_utc_now(),
                ),
                parsed_uid,
            )

        err_text = resp.text[:300]
        lower_err = err_text.lower()
        # Handle existing registered Supabase users cleanly without blocking invitation creation
        if resp.status_code == 422 and (
            "already" in lower_err or "registered" in lower_err or "email_exists" in lower_err
        ):
            return (
                EmailDeliveryResult(
                    dispatched=True,
                    status="existing_user",
                    provider="supabase_auth",
                    error="User already has a Supabase Auth account; pending invitation delivered in-app and via link.",
                    sent_at=_utc_now(),
                ),
                None,
            )

        logger.warning(
            "Supabase Admin inviteUserByEmail rejected (%s) for %s: %s",
            resp.status_code,
            recipient_email,
            err_text,
        )
        return (
            EmailDeliveryResult(
                dispatched=False,
                status="failed",
                provider="supabase_auth",
                error=f"Supabase Auth invite rejected ({resp.status_code}): {err_text}",
            ),
            None,
        )
    except Exception as exc:
        logger.warning("Supabase Admin inviteUserByEmail network failure for %s: %s", recipient_email, exc)
        return (
            EmailDeliveryResult(
                dispatched=False,
                status="failed",
                provider="supabase_auth",
                error=f"Supabase Auth request failed: {str(exc)[:250]}",
            ),
            None,
        )


async def send_invitation_email(
    recipient_email: str,
    project_name: str,
    inviter_name: str,
    assigned_role: str,
    invite_url: str,
    *,
    invitation_id: Optional[UUID] = None,
    workspace_id: Optional[UUID] = None,
    project_id: Optional[UUID] = None,
    raw_token: str = "",
) -> EmailDeliveryResult:
    """Dispatch workspace/project invitation via Supabase Admin API (`inviteUserByEmail`)."""
    delivery, _ = await send_supabase_admin_invitation(
        recipient_email=recipient_email,
        invitation_id=invitation_id or UUID(int=0),
        workspace_id=workspace_id or UUID(int=0),
        project_id=project_id,
        project_name=project_name,
        inviter_name=inviter_name,
        assigned_role=assigned_role,
        invite_url=invite_url,
        raw_token=raw_token,
    )
    return delivery


async def send_owner_response_email(
    *,
    owner_email: str,
    owner_name: str,
    recipient_email: str,
    recipient_name: str,
    project_name: str,
    decision: str,
    assigned_role: str,
) -> EmailDeliveryResult:
    """
    Notify the project owner/inviter by email when an invitee accepts or rejects an invitation.
    """
    role_label = assigned_role.strip().title() or "Editor"
    team_url = f"{settings.FRONTEND_ORIGIN.rstrip('/')}/workspace/team"
    rejected = decision in ("rejected", "declined")
    if rejected:
        subject = f"Invitation rejected for {project_name} — CodeSync"
        headline = f"Your invitation to {recipient_email} for {project_name} was rejected."
        detail_line = (
            f"{recipient_name} ({recipient_email}) rejected the {role_label} invitation "
            f"to collaborate on {project_name}."
        )
        accent_bg = "#FDECEB"
        accent_fg = "#9E3530"
        status_label = "Rejected"
    else:
        subject = f"Invitation accepted for {project_name} — CodeSync"
        headline = f"{recipient_name} accepted your invitation for {project_name}."
        detail_line = (
            f"{recipient_name} ({recipient_email}) accepted your {role_label} invitation "
            f"and now has access to {project_name}."
        )
        accent_bg = "#E8F3EB"
        accent_fg = "#2F5B3D"
        status_label = "Accepted"

    text_body = (
        f"Hi {owner_name},\n\n"
        f"{headline}\n\n"
        f"{detail_line}\n\n"
        f"Manage project invitations and collaborators:\n"
        f"{team_url}\n\n"
        "— CodeSync Team\n"
    )
    safe_owner = html.escape(owner_name)
    safe_headline = html.escape(headline)
    safe_detail = html.escape(detail_line)
    safe_team_url = html.escape(team_url, quote=True)
    html_body = (
        '<div style="font-family:Inter,system-ui,sans-serif;background:#FAF6F0;padding:32px;color:#242821;">'
        '<div style="max-width:540px;margin:0 auto;background:#FFFFFF;border:1px solid #E6DED1;border-radius:16px;padding:28px;">'
        '<div style="font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#4A7C59;font-weight:700;margin-bottom:8px;">CodeSync Workspace</div>'
        f'<h2 style="margin:0 0 12px;font-size:20px;color:#242821;">{safe_headline}</h2>'
        f'<p style="margin:0 0 14px;font-size:14px;line-height:1.6;color:#4E5149;">Hi <strong>{safe_owner}</strong>,</p>'
        f'<p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#4E5149;">{safe_detail}</p>'
        f'<p style="margin:0 0 22px;font-size:13px;">Status: '
        f'<span style="display:inline-block;padding:3px 10px;border-radius:999px;background:{accent_bg};color:{accent_fg};font-weight:600;">{status_label}</span></p>'
        f'<p style="margin:0 0 20px;"><a href="{safe_team_url}" '
        'style="display:inline-block;padding:11px 20px;background:#4A7C59;color:#FFFFFF;'
        'text-decoration:none;border-radius:10px;font-size:13.5px;font-weight:600;">Open Team Workspace</a></p>'
        '<p style="margin:0;font-size:13px;font-weight:600;color:#242821;">— CodeSync Team</p>'
        '</div></div>'
    )
    return await _send_email_message(
        recipient_email=owner_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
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
    project_description: Optional[str] = None,
    owner_name: Optional[str] = None,
    owner_email: Optional[str] = None,
    invited_by_name: Optional[str] = None,
    invite_url: Optional[str] = None,
    email_dispatched: Optional[bool] = None,
) -> InvitationResponse:
    proj = getattr(inv, "project", None)
    p_name = project_name or (proj.name if proj else "Workspace")
    p_desc = project_description if project_description is not None else (proj.description if proj else None)
    o_name = owner_name
    o_email = owner_email
    if proj and getattr(proj, "owner", None):
        o = proj.owner
        o_name = o_name or (o.name or o.username)
        o_email = o_email or o.email
    elif getattr(inv, "inviter", None):
        o_email = o_email or inv.inviter.email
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
        workspace_id=getattr(inv, "workspace_id", None) or inv.invited_by,
        project_id=inv.project_id,
        assigned_project_ids=list(getattr(inv, "assigned_project_ids", None) or ([] if not inv.project_id else [inv.project_id])),
        project_name=p_name,
        project_description=p_desc,
        owner_name=o_name,
        owner_email=o_email,
        email=inv.invited_email,
        invited_email=inv.invited_email,
        invited_supabase_user_id=getattr(inv, "invited_supabase_user_id", None),
        role=inv.assigned_role,
        assigned_role=inv.assigned_role,
        status=inv.status,
        invited_by=inv.invited_by,
        inviter_id=inv.invited_by,
        invited_by_name=i_name,
        accepted_at=inv.accepted_at,
        responded_at=getattr(inv, "responded_at", None) or inv.accepted_at,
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
    allow_existing_pending_refresh: bool = False,
    assigned_project_ids: Optional[List[UUID]] = None,
) -> tuple[Invitation, str, EmailDeliveryResult]:
    """
    Create a single-use cryptographic pending invitation without granting membership up front,
    and dispatch the invitation through Supabase Auth Admin `inviteUserByEmail`.
    Returns `(Invitation, invite_url, EmailDeliveryResult)`.
    """
    from app.models.user import WorkspaceMember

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
            detail="You cannot invite yourself to a workspace you already own.",
        )

    workspace_id = project.owner_id if project is not None else invited_by_user.id

    resolved_project_ids: List[UUID] = []
    for pid in ([project.id] if project else []) + list(assigned_project_ids or []):
        if pid not in resolved_project_ids:
            resolved_project_ids.append(pid)

    user_res = await db.execute(select(User).where(func.lower(User.email) == clean_email))
    target_user = user_res.scalar_one_or_none()

    if project is not None:
        owner_res = await db.execute(select(User).where(User.id == project.owner_id))
        owner = owner_res.scalar_one_or_none()
        if owner and owner.email.lower() == clean_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This user is already the project owner.",
            )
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
    elif target_user:
        ws_mem_res = await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == target_user.id,
            )
        )
        if ws_mem_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This user is already an accepted member of your workspace.",
            )

    # Prevent duplicate pending invitations for the same workspace/project & email
    dup_query = select(Invitation).where(
        func.lower(Invitation.invited_email) == clean_email,
        Invitation.status == "pending",
    )
    if project is not None:
        dup_query = dup_query.where(Invitation.project_id == project.id)
    else:
        dup_query = dup_query.where(
            Invitation.workspace_id == workspace_id,
            Invitation.project_id.is_(None),
        )
    existing_inv = (await db.execute(dup_query)).scalar_one_or_none()
    if existing_inv is not None:
        if expire_if_needed(existing_inv):
            existing_inv = None
        elif not allow_existing_pending_refresh:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A pending invitation has already been sent to this email address.",
            )

    raw_token, token_hash = generate_invitation_token()
    now = _utc_now()
    expires_at = now + timedelta(days=7)

    if existing_inv is not None:
        existing_inv.assigned_role = assigned_role
        existing_inv.invited_by = invited_by_user.id
        existing_inv.workspace_id = workspace_id
        existing_inv.assigned_project_ids = resolved_project_ids
        existing_inv.invitation_token_hash = token_hash
        existing_inv.expires_at = expires_at
        existing_inv.status = "pending"
        inv = existing_inv
    else:
        inv = Invitation(
            workspace_id=workspace_id,
            project_id=project.id if project else None,
            assigned_project_ids=resolved_project_ids,
            invited_email=clean_email,
            invited_supabase_user_id=target_user.supabase_user_id if target_user else None,
            assigned_role=assigned_role,
            invitation_token_hash=token_hash,
            status="pending",
            invited_by=invited_by_user.id,
            expires_at=expires_at,
        )
        db.add(inv)
        await db.flush()

    invite_url = build_invite_url(raw_token)
    delivery, supabase_uid = await send_supabase_admin_invitation(
        recipient_email=clean_email,
        invitation_id=inv.id,
        workspace_id=workspace_id,
        project_id=project.id if project else None,
        project_name=project.name if project else "CodeSync Workspace",
        inviter_name=invited_by_user.name or invited_by_user.username,
        assigned_role=assigned_role.value,
        invite_url=invite_url,
        raw_token=raw_token,
    )
    if supabase_uid and not inv.invited_supabase_user_id:
        inv.invited_supabase_user_id = supabase_uid
    apply_delivery_result(inv, delivery)
    return inv, invite_url, delivery
