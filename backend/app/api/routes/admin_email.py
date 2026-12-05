"""
Admin SMTP Email Status & Live Test Delivery Endpoints.
Never exposes SMTP_PASSWORD or raw credentials to the frontend.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.database import get_db
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User, WorkspaceMember
from app.services.smtp_service import get_smtp_status_snapshot, test_smtp_connection

router = APIRouter(prefix="/admin/email", tags=["Admin Email Configuration"])


class SmtpStatusResponse(BaseModel):
    configured: bool
    last_test_status: str
    last_test_at: Optional[datetime] = None
    last_error: Optional[str] = None


class SmtpTestRequest(BaseModel):
    recipient_email: Optional[EmailStr] = None


class SmtpTestResponse(BaseModel):
    ok: bool
    message: str
    status: SmtpStatusResponse


async def _require_workspace_admin_or_owner(user: User, db: AsyncSession) -> None:
    """Allow workspace owners/admins; deny collaborator-only editor/viewer accounts."""
    owned = (await db.execute(select(Project.id).where(Project.owner_id == user.id).limit(1))).scalar_one_or_none()
    if owned:
        return
    admin_pm = (
        await db.execute(
            select(ProjectMember.id).where(
                ProjectMember.user_id == user.id,
                ProjectMember.role.in_([MemberRole.OWNER, MemberRole.ADMIN]),
            ).limit(1)
        )
    ).scalar_one_or_none()
    if admin_pm:
        return
    non_admin_mem = (
        await db.execute(
            select(ProjectMember.id).where(ProjectMember.user_id == user.id).limit(1)
        )
    ).scalar_one_or_none()
    ws_non_admin = (
        await db.execute(
            select(WorkspaceMember.id).where(
                WorkspaceMember.user_id == user.id,
                WorkspaceMember.role.notin_([MemberRole.OWNER, MemberRole.ADMIN]),
            ).limit(1)
        )
    ).scalar_one_or_none()
    if non_admin_mem or ws_non_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace owners or administrators can manage SMTP email configuration.",
        )


def _to_status_response(snap) -> SmtpStatusResponse:
    return SmtpStatusResponse(
        configured=snap.configured,
        last_test_status=snap.last_test_status,
        last_test_at=snap.last_test_at,
        last_error=snap.last_error,
    )


@router.get("/status", response_model=SmtpStatusResponse)
async def get_admin_smtp_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_workspace_admin_or_owner(current_user, db)
    return _to_status_response(get_smtp_status_snapshot())


@router.post("/test", response_model=SmtpTestResponse)
async def test_admin_smtp_delivery(
    payload: SmtpTestRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_workspace_admin_or_owner(current_user, db)
    recipient = str(payload.recipient_email) if payload.recipient_email else current_user.email
    ok, msg, snap = await test_smtp_connection(test_recipient=recipient)
    return SmtpTestResponse(ok=ok, message=msg, status=_to_status_response(snap))
