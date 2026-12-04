"""
Notifications, Workspace Activity Feed, and Email Webhook Tracking routes.
"""
from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, verify_project_access
from app.core.config import settings
from app.db.database import get_db
from app.models.invitation import Invitation
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User
from app.models.workspace import ActivityEvent, Notification
from app.schemas.project import ActivityEventResponse, NotificationResponse
from app.services.workspace_events import create_notification

router = APIRouter(tags=["Notifications & Activity"])


def _serialize_notification(n: Notification) -> NotificationResponse:
    return NotificationResponse(
        id=n.id,
        recipient_user_id=n.recipient_user_id,
        actor_user_id=n.actor_user_id,
        actor_name=(n.actor.name or n.actor.username) if getattr(n, "actor", None) else None,
        project_id=n.project_id,
        project_name=n.project.name if getattr(n, "project", None) else None,
        invitation_id=n.invitation_id,
        invitation_status=n.invitation.status if getattr(n, "invitation", None) else None,
        event_type=n.event_type,
        title=n.title,
        description=n.description,
        action_url=n.action_url,
        meta=n.meta or {},
        is_read=bool(n.is_read),
        read_at=n.read_at,
        created_at=n.created_at,
    )


@router.get("/notifications", response_model=List[NotificationResponse])
async def list_notifications(
    limit: int = Query(default=40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve persistent notifications strictly belonging to the authenticated user."""
    # Backfill notification for any pending invitation addressed to this user that predates signup
    pending_res = await db.execute(
        select(Invitation)
        .options(selectinload(Invitation.project))
        .where(
            func.lower(Invitation.invited_email) == current_user.email.lower(),
            Invitation.status == "pending",
        )
    )
    pending_invs = pending_res.scalars().all()
    backfilled = False
    for inv in pending_invs:
        exists = await db.execute(
            select(Notification.id).where(
                Notification.recipient_user_id == current_user.id,
                Notification.invitation_id == inv.id,
                Notification.event_type == "project_invitation_received",
            )
        )
        if not exists.scalar_one_or_none():
            pname = inv.project.name if inv.project else "CodeSync Workspace"
            await create_notification(
                db,
                recipient_user_id=current_user.id,
                actor_user_id=inv.invited_by,
                project_id=inv.project_id,
                invitation_id=inv.id,
                event_type="project_invitation_received",
                title="New Project Invitation",
                description=f"You have been invited to join {pname} as {inv.assigned_role.value.title()}.",
                action_url=f"/invitations/{inv.id}",
                meta={"role": inv.assigned_role.value},
            )
            backfilled = True
    if backfilled:
        await db.commit()

    res = await db.execute(
        select(Notification)
        .options(
            selectinload(Notification.actor),
            selectinload(Notification.project),
            selectinload(Notification.invitation),
        )
        .where(Notification.recipient_user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    items = res.scalars().all()
    return [_serialize_notification(item) for item in items]


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Notification)
        .options(
            selectinload(Notification.actor),
            selectinload(Notification.project),
            selectinload(Notification.invitation),
        )
        .where(Notification.id == notification_id)
    )
    notif = res.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if notif.recipient_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to modify this notification")

    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(notif)
    return _serialize_notification(notif)


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    await db.execute(
        update(Notification)
        .where(
            Notification.recipient_user_id == current_user.id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, read_at=now)
    )
    await db.commit()
    return {"status": "ok"}


@router.get("/workspace/activity", response_model=List[ActivityEventResponse])
async def list_workspace_activity(
    project_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return real persisted activity events scoped to projects the authenticated user accesses."""
    if project_id:
        await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
        proj_filter = [ActivityEvent.project_id == project_id]
    else:
        member_subq = select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
        owned_subq = select(Project.id).where(Project.owner_id == current_user.id)
        proj_filter = [or_(ActivityEvent.project_id.in_(owned_subq), ActivityEvent.project_id.in_(member_subq))]

    res = await db.execute(
        select(ActivityEvent)
        .options(
            selectinload(ActivityEvent.actor),
            selectinload(ActivityEvent.target_user),
            selectinload(ActivityEvent.project),
        )
        .where(*proj_filter)
        .order_by(ActivityEvent.created_at.desc())
        .limit(limit)
    )
    events = res.scalars().all()
    return [
        ActivityEventResponse(
            id=ev.id,
            actor_user_id=ev.actor_user_id,
            actor_name=(ev.actor.name or ev.actor.username) if ev.actor else "System",
            project_id=ev.project_id,
            project_name=ev.project.name if ev.project else "Project",
            event_type=ev.event_type,
            target_user_id=ev.target_user_id,
            target_user_name=(ev.target_user.name or ev.target_user.username) if ev.target_user else None,
            description=ev.description,
            meta=ev.meta or {},
            created_at=ev.created_at,
        )
        for ev in events
    ]


@router.post("/webhooks/resend")
async def resend_webhook(
    request: Request,
    svix_id: Optional[str] = Header(default=None),
    x_webhook_secret: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Update email delivery/bounce status when Resend delivers webhook events."""
    if settings.RESEND_WEBHOOK_SECRET and x_webhook_secret != settings.RESEND_WEBHOOK_SECRET:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook secret")

    payload = await request.json()
    ev_type = str(payload.get("type") or "")
    data = payload.get("data") or {}
    email_id = data.get("email_id")
    if not email_id:
        return {"status": "ignored"}

    res = await db.execute(
        select(Invitation)
        .where(Invitation.email_provider_id == str(email_id))
        .order_by(Invitation.created_at.desc())
    )
    inv = res.scalars().first()
    if not inv:
        return {"status": "unknown_email_id"}

    if ev_type == "email.delivered":
        inv.email_delivery_status = "delivered"
        inv.email_delivery_error = None
    elif ev_type in ("email.bounced", "email.delivery_delayed", "email.complained"):
        inv.email_delivery_status = "bounced" if ev_type == "email.bounced" else "failed"
        inv.email_delivery_error = f"Webhook event: {ev_type}"
    await db.commit()
    return {"status": "updated", "event_id": svix_id}
