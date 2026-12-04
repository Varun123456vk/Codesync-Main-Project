"""
Helpers for persisting real ActivityEvents, delivering real-time Notifications,
and computing true online/offline presence.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.user import User
from app.models.workspace import ActivityEvent, Notification
from app.services.collab_manager import collab_manager


def is_user_truly_online(user: Optional[User]) -> bool:
    """Determine online state strictly from active WebSocket sessions or fresh heartbeat."""
    if not user:
        return False
    if collab_manager.is_user_online(str(user.id)):
        return True
    if (user.status or "").lower() == "offline":
        return False
    if not user.last_active:
        return False
    la = user.last_active if user.last_active.tzinfo is not None else user.last_active.replace(tzinfo=timezone.utc)
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=max(15, settings.ONLINE_PRESENCE_TTL_SECONDS))
    return la >= cutoff and (user.status or "").lower() == "online"


def compute_effective_status(user: Optional[User]) -> str:
    return "Online" if is_user_truly_online(user) else "Offline"


async def record_activity(
    db: AsyncSession,
    *,
    project_id: UUID,
    actor_user_id: Optional[UUID],
    event_type: str,
    description: str,
    target_user_id: Optional[UUID] = None,
    meta: Optional[dict[str, Any]] = None,
) -> ActivityEvent:
    ev = ActivityEvent(
        project_id=project_id,
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        event_type=event_type,
        description=description,
        meta=meta or {},
    )
    db.add(ev)
    return ev


async def create_notification(
    db: AsyncSession,
    *,
    recipient_user_id: UUID,
    event_type: str,
    title: str,
    description: str,
    actor_user_id: Optional[UUID] = None,
    project_id: Optional[UUID] = None,
    invitation_id: Optional[UUID] = None,
    action_url: Optional[str] = None,
    meta: Optional[dict[str, Any]] = None,
) -> Notification:
    notif = Notification(
        recipient_user_id=recipient_user_id,
        actor_user_id=actor_user_id,
        project_id=project_id,
        invitation_id=invitation_id,
        event_type=event_type,
        title=title,
        description=description,
        action_url=action_url,
        meta=meta or {},
    )
    db.add(notif)
    await db.flush()
    return notif


async def push_notification_ws(
    notif: Notification,
    *,
    actor_name: Optional[str] = None,
    project_name: Optional[str] = None,
    invitation_status: Optional[str] = None,
) -> None:
    payload = {
        "type": "notification",
        "notification": {
            "id": str(notif.id),
            "recipient_user_id": str(notif.recipient_user_id),
            "actor_user_id": str(notif.actor_user_id) if notif.actor_user_id else None,
            "actor_name": actor_name,
            "project_id": str(notif.project_id) if notif.project_id else None,
            "project_name": project_name,
            "invitation_id": str(notif.invitation_id) if notif.invitation_id else None,
            "invitation_status": invitation_status,
            "event_type": notif.event_type,
            "title": notif.title,
            "description": notif.description,
            "action_url": notif.action_url,
            "meta": notif.meta or {},
            "is_read": notif.is_read,
            "read_at": notif.read_at.isoformat() if notif.read_at else None,
            "created_at": notif.created_at.isoformat() if notif.created_at else datetime.now(timezone.utc).isoformat(),
        },
    }
    await collab_manager.push_user_notification(str(notif.recipient_user_id), payload)
