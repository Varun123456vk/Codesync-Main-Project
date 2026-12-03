"""
Cryptographic single-use invitation token generation, hashing, optional SMTP dispatch,
and invitation serialization helpers.
"""
import asyncio
import hashlib
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.invitation import Invitation
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User
from app.schemas.project import InvitationResponse

logger = logging.getLogger("codesync.invitations")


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


async def send_invitation_email(
    recipient_email: str,
    project_name: str,
    inviter_name: str,
    assigned_role: str,
    invite_url: str,
) -> bool:
    """Send invitation email via SMTP when configured; returns False to trigger UI copy-link fallback."""
    if not settings.SMTP_HOST:
        return False

    msg = EmailMessage()
    msg["Subject"] = f"You have been invited to collaborate on {project_name} in CodeSync"
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = recipient_email
    msg.set_content(
        f"Hello,\n\n"
        f"{inviter_name} invited you to collaborate on '{project_name}' as {assigned_role.title()}.\n\n"
        f"Open this single-use link to accept or decline the invitation:\n{invite_url}\n"
    )

    def _dispatch() -> None:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as server:
            server.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)

    try:
        await asyncio.to_thread(_dispatch)
        return True
    except Exception as exc:
        logger.warning("SMTP dispatch failed for %s: %s", recipient_email, exc)
        return False


def serialize_invitation(
    inv: Invitation,
    *,
    project_name: Optional[str] = None,
    owner_name: Optional[str] = None,
    invited_by_name: Optional[str] = None,
    invite_url: Optional[str] = None,
    email_dispatched: bool = False,
) -> InvitationResponse:
    p_name = project_name or (inv.project.name if getattr(inv, "project", None) else "Workspace")
    o_name = owner_name
    if not o_name and getattr(inv, "project", None) and getattr(inv.project, "owner", None):
        o = inv.project.owner
        o_name = o.name or o.username
    i_name = invited_by_name or (
        (inv.inviter.name or inv.inviter.username) if getattr(inv, "inviter", None) else "Owner"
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
        email_dispatched=email_dispatched,
    )


async def create_or_refresh_project_invitation(
    *,
    project: Optional[Project],
    invited_email_raw: str,
    assigned_role: MemberRole,
    invited_by_user: User,
    db: AsyncSession,
    allow_existing_pending_refresh: bool = True,
) -> tuple[Invitation, str, bool]:
    """
    Create a single-use cryptographic pending invitation without granting membership up front.
    Returns `(Invitation, invite_url, email_dispatched)`.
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
    dispatched = await send_invitation_email(
        clean_email,
        project.name if project else "CodeSync Workspace",
        invited_by_user.name or invited_by_user.username,
        assigned_role.value,
        invite_url,
    )
    return inv, invite_url, dispatched
