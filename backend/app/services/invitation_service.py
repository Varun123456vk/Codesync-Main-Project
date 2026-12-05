"""
Cryptographic single-use invitation token generation, hashing, Gmail SMTP delivery
with tracking, and invitation serialization helpers.
"""
import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.invitation import Invitation
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User
from app.schemas.project import InvitationResponse
from app.services.email_templates import (
    build_invitation_accepted_email,
    build_invitation_rejected_or_cancelled_email,
    build_project_collaboration_email,
    build_workspace_invitation_email,
)
from app.services.smtp_service import send_smtp_email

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


def _format_expiry_date(expires_at: Optional[datetime]) -> str:
    if not expires_at:
        return "In 7 days"
    exp = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=timezone.utc)
    return exp.strftime("%b %d, %Y at %H:%M UTC")


async def send_invitation_email(
    recipient_email: str,
    project_name: str,
    inviter_name: str,
    assigned_role: str,
    invite_url: str,
    *,
    expires_at: Optional[datetime] = None,
    **_unused,
) -> EmailDeliveryResult:
    """
    Dispatch workspace/project invitation email through official Gmail SMTP
    using CodeSync's unified Terra template.
    """
    subject, text_body, html_body = build_workspace_invitation_email(
        inviter_name=inviter_name,
        workspace_or_project_name=project_name,
        assigned_role=assigned_role,
        invite_url=invite_url,
        expires_at_label=_format_expiry_date(expires_at),
    )
    smtp_res = await send_smtp_email(
        to=recipient_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )
    return EmailDeliveryResult(
        dispatched=smtp_res.dispatched,
        status=smtp_res.status,
        provider=smtp_res.provider,
        provider_id=smtp_res.provider_id,
        error=smtp_res.error,
        sent_at=smtp_res.sent_at,
    )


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
    Notify the project owner/inviter via Gmail SMTP when an invitee accepts or rejects.
    """
    team_url = f"{settings.effective_frontend_url}/workspace/team"
    if decision in ("rejected", "declined", "cancelled", "revoked"):
        subject, text_body, html_body = build_invitation_rejected_or_cancelled_email(
            recipient_name=owner_name,
            actor_email=recipient_email,
            workspace_or_project_name=project_name,
            assigned_role=assigned_role,
            outcome=decision,
            workspace_url=team_url,
        )
    else:
        subject, text_body, html_body = build_invitation_accepted_email(
            owner_name=owner_name,
            collaborator_name=recipient_name,
            collaborator_email=recipient_email,
            workspace_or_project_name=project_name,
            assigned_role=assigned_role,
            workspace_url=team_url,
        )

    smtp_res = await send_smtp_email(
        to=owner_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )
    return EmailDeliveryResult(
        dispatched=smtp_res.dispatched,
        status=smtp_res.status,
        provider=smtp_res.provider,
        provider_id=smtp_res.provider_id,
        error=smtp_res.error,
        sent_at=smtp_res.sent_at,
    )


async def send_project_collaboration_email(
    *,
    recipient_email: str,
    recipient_name: str,
    shared_by_name: str,
    project_name: str,
    project_id: UUID,
    assigned_role: str,
) -> EmailDeliveryResult:
    """Send Project Collaboration Notification email via Gmail SMTP."""
    project_url = f"{settings.effective_frontend_url}/projects/{project_id}/ide"
    subject, text_body, html_body = build_project_collaboration_email(
        recipient_name=recipient_name,
        shared_by_name=shared_by_name,
        project_name=project_name,
        assigned_role=assigned_role,
        project_url=project_url,
    )
    smtp_res = await send_smtp_email(
        to=recipient_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )
    return EmailDeliveryResult(
        dispatched=smtp_res.dispatched,
        status=smtp_res.status,
        provider=smtp_res.provider,
        provider_id=smtp_res.provider_id,
        error=smtp_res.error,
        sent_at=smtp_res.sent_at,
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
    delivery = await send_invitation_email(
        clean_email,
        project.name if project else "CodeSync Workspace",
        invited_by_user.name or invited_by_user.username,
        assigned_role.value,
        invite_url,
        expires_at=expires_at,
    )
    apply_delivery_result(inv, delivery)
    return inv, invite_url, delivery
