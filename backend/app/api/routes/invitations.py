"""
Workspace Invitations, Single-Use Token Preview/Accept/Decline, and Team Directory API routes.
"""
import hmac
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, verify_project_access
from app.db.database import get_db
from app.models.invitation import Invitation
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User, WorkspaceMember
from app.schemas.project import (
    InvitationAcceptRequest,
    InvitationCreate,
    InvitationPreviewResponse,
    InvitationResponse,
)
from app.services.invitation_service import (
    apply_delivery_result,
    build_invite_url,
    create_or_refresh_project_invitation,
    expire_if_needed,
    generate_invitation_token,
    hash_invitation_token,
    send_invitation_email,
    send_owner_response_email,
    send_supabase_admin_invitation,
    serialize_invitation,
)
from app.services.workspace_events import (
    compute_effective_status,
    create_notification,
    push_notification_ws,
    record_activity,
)

router = APIRouter(tags=["Workspace & Invitations"])


def _load_invitation_query():
    return select(Invitation).options(
        selectinload(Invitation.project).selectinload(Project.owner),
        selectinload(Invitation.inviter),
    )


async def _get_invitation_or_404(invitation_id: UUID, db: AsyncSession) -> Invitation:
    res = await db.execute(
        _load_invitation_query().where(Invitation.id == invitation_id)
    )
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    return inv


@router.get("/invitations", response_model=List[InvitationResponse])
async def list_invitations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List workspace/project invitations visible to the current user (owner/admin/inviter/invitee)."""
    admin_proj_subq = select(ProjectMember.project_id).where(
        ProjectMember.user_id == current_user.id,
        ProjectMember.role.in_([MemberRole.OWNER, MemberRole.ADMIN]),
    )
    owned_subq = select(Project.id).where(Project.owner_id == current_user.id)
    res = await db.execute(
        _load_invitation_query()
        .where(
            or_(
                Invitation.invited_by == current_user.id,
                Invitation.project_id.in_(owned_subq),
                Invitation.project_id.in_(admin_proj_subq),
                func.lower(Invitation.invited_email) == current_user.email.lower(),
            )
        )
        .order_by(Invitation.created_at.desc())
    )
    invs = res.scalars().all()
    changed = any(expire_if_needed(inv) for inv in invs)
    if changed:
        await db.commit()
    return [serialize_invitation(inv) for inv in invs]


@router.get("/invitations/me", response_model=List[InvitationResponse])
async def list_my_invitations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve invitations sent to the authenticated user's verified email address."""
    res = await db.execute(
        _load_invitation_query()
        .where(func.lower(Invitation.invited_email) == current_user.email.lower())
        .order_by(Invitation.created_at.desc())
    )
    invs = res.scalars().all()
    changed = any(expire_if_needed(inv) for inv in invs)
    if changed:
        await db.commit()
    return [serialize_invitation(inv) for inv in invs]


@router.get("/invitations/preview", response_model=InvitationPreviewResponse)
async def preview_invitation(
    token: Optional[str] = Query(default=None),
    invitation_id: Optional[UUID] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Inspect a single-use invitation safely before explicit Accept/Decline confirmation."""
    inv: Optional[Invitation] = None
    if token:
        thash = hash_invitation_token(token)
        res = await db.execute(
            _load_invitation_query().where(Invitation.invitation_token_hash == thash)
        )
        inv = res.scalar_one_or_none()
    elif invitation_id:
        res = await db.execute(
            _load_invitation_query().where(Invitation.id == invitation_id)
        )
        inv = res.scalar_one_or_none()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation token or ID is required.",
        )

    if not inv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invitation link is invalid, expired, or has already been used.",
        )

    if expire_if_needed(inv):
        await db.commit()

    email_matches = inv.invited_email.lower() == current_user.email.lower()
    if not invitation_id and not email_matches:
        # Still report email_matches=False cleanly so frontend displays the wrong-account warning
        pass
    elif invitation_id and not email_matches:
        # Prevent arbitrary UUID enumeration by unrelated users
        proj_access = False
        if inv.project and inv.project.owner_id == current_user.id:
            proj_access = True
        if not proj_access:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this invitation.",
            )

    owner = inv.project.owner if (inv.project and getattr(inv.project, "owner", None)) else None
    owner_name = (owner.name or owner.username) if owner else (
        (inv.inviter.name or inv.inviter.username) if inv.inviter else "Project Owner"
    )
    owner_email = owner.email if owner else (inv.inviter.email if inv.inviter else None)
    can_accept = email_matches and inv.status == "pending"
    reason: Optional[str] = None
    if not email_matches:
        reason = f"This invitation was sent to {inv.invited_email}, while you are signed in as {current_user.email}."
    elif inv.status != "pending":
        reason = f"This invitation is no longer active (status: {inv.status})."

    return InvitationPreviewResponse(
        id=inv.id,
        workspace_id=getattr(inv, "workspace_id", None) or inv.invited_by,
        project_id=inv.project_id,
        assigned_project_ids=list(getattr(inv, "assigned_project_ids", None) or ([] if not inv.project_id else [inv.project_id])),
        project_name=inv.project.name if inv.project else "CodeSync Workspace",
        project_description=inv.project.description if inv.project else None,
        owner_name=owner_name,
        owner_email=owner_email,
        invited_email=inv.invited_email,
        invited_supabase_user_id=getattr(inv, "invited_supabase_user_id", None),
        assigned_role=inv.assigned_role,
        status=inv.status,
        created_at=inv.created_at,
        expires_at=inv.expires_at,
        responded_at=getattr(inv, "responded_at", None) or inv.accepted_at,
        email_matches=email_matches,
        can_accept=can_accept,
        reason=reason,
    )


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace_invitation(
    invite_in: InvitationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project: Optional[Project] = None
    owner_name: Optional[str] = None
    if invite_in.project_id:
        project = await verify_project_access(
            invite_in.project_id, current_user, db, MemberRole.ADMIN
        )
        o_res = await db.execute(select(User).where(User.id == project.owner_id))
        owner = o_res.scalar_one_or_none()
        owner_name = (owner.name or owner.username) if owner else None

    for extra_pid in invite_in.assigned_project_ids:
        if extra_pid != invite_in.project_id:
            await verify_project_access(extra_pid, current_user, db, MemberRole.ADMIN)

    inv, invite_url, delivery = await create_or_refresh_project_invitation(
        project=project,
        invited_email_raw=str(invite_in.email),
        assigned_role=invite_in.role,
        invited_by_user=current_user,
        db=db,
        assigned_project_ids=invite_in.assigned_project_ids,
    )
    await db.flush()
    pending_notif = None
    target_user = (
        await db.execute(select(User).where(func.lower(User.email) == inv.invited_email.lower()))
    ).scalar_one_or_none()
    proj_label = project.name if project else "CodeSync Workspace"
    if project:
        await record_activity(
            db,
            project_id=project.id,
            actor_user_id=current_user.id,
            target_user_id=target_user.id if target_user else None,
            event_type="member_invited",
            description=f"invited {inv.invited_email} as {inv.assigned_role.value.title()}",
            meta={"invited_email": inv.invited_email, "role": inv.assigned_role.value},
        )
    if target_user:
        pending_notif = await create_notification(
            db,
            recipient_user_id=target_user.id,
            actor_user_id=current_user.id,
            project_id=project.id if project else None,
            invitation_id=inv.id,
            event_type="project_invitation_received",
            title="New Project Invitation",
            description=f"You have been invited to join {proj_label} as {inv.assigned_role.value.title()}.",
            action_url=f"/invitations/{inv.id}",
            meta={"role": inv.assigned_role.value},
        )
    await db.commit()
    await db.refresh(inv)
    if pending_notif:
        await push_notification_ws(
            pending_notif,
            actor_name=current_user.name or current_user.username,
            project_name=proj_label,
            invitation_status="pending",
        )
    return serialize_invitation(
        inv,
        project_name=project.name if project else "Workspace",
        owner_name=owner_name,
        invited_by_name=current_user.name or current_user.username,
        invite_url=invite_url,
        email_dispatched=delivery.dispatched,
    )


@router.post("/invitations/{invitation_id}/accept", response_model=InvitationResponse)
async def accept_invitation(
    invitation_id: UUID,
    body: Optional[InvitationAcceptRequest] = None,
    token: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Explicitly accept a single-use project invitation after verifying recipient identity & expiry."""
    inv = await _get_invitation_or_404(invitation_id, db)

    raw_token = (body.token if body and body.token else token)
    if raw_token is not None:
        thash = hash_invitation_token(raw_token)
        if not inv.invitation_token_hash or not hmac.compare_digest(inv.invitation_token_hash, thash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation token is invalid or has already been used.",
            )

    if expire_if_needed(inv):
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This invitation has expired.",
        )

    if inv.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invitation has already been resolved ({inv.status}).",
        )

    if inv.invited_email.lower() != current_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authenticated email address does not match the invited email.",
        )

    now = datetime.now(timezone.utc)
    project_obj: Optional[Project] = None
    granted_role = (
        MemberRole.EDITOR if inv.assigned_role == MemberRole.OWNER else inv.assigned_role
    )
    target_workspace_id = getattr(inv, "workspace_id", None) or inv.invited_by
    if target_workspace_id and target_workspace_id != current_user.id:
        ws_res = await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == target_workspace_id,
                WorkspaceMember.user_id == current_user.id,
            )
        )
        if not ws_res.scalar_one_or_none():
            db.add(
                WorkspaceMember(
                    workspace_id=target_workspace_id,
                    user_id=current_user.id,
                    role=granted_role,
                    invited_by=inv.invited_by,
                )
            )

    project_targets = []
    for pid in ([inv.project_id] if inv.project_id else []) + list(
        getattr(inv, "assigned_project_ids", None) or []
    ):
        if pid and pid not in project_targets:
            project_targets.append(pid)

    for pid in project_targets:
        proj_res = await db.execute(select(Project).where(Project.id == pid))
        proj_item = proj_res.scalar_one_or_none()
        if not proj_item:
            if pid == inv.project_id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target project no longer exists")
            continue
        if pid == inv.project_id or project_obj is None:
            project_obj = proj_item
        existing_res = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == proj_item.id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not existing_res.scalar_one_or_none() and proj_item.owner_id != current_user.id:
            db.add(
                ProjectMember(
                    project_id=proj_item.id,
                    user_id=current_user.id,
                    role=granted_role,
                    invited_by=inv.invited_by,
                )
            )
        proj_item.visibility = "shared"

    inv.status = "accepted"
    inv.accepted_at = now
    inv.responded_at = now
    inv.invited_supabase_user_id = current_user.supabase_user_id
    inv.invitation_token_hash = None  # Invalidate single-use token immediately

    actor_name = current_user.name or current_user.username
    proj_name = project_obj.name if project_obj else "CodeSync Workspace"
    created_notifs = []
    if project_obj:
        await record_activity(
            db,
            project_id=project_obj.id,
            actor_user_id=current_user.id,
            event_type="invitation_accepted",
            description=f"accepted the invitation and joined as {granted_role.value.title()}",
            meta={"role": granted_role.value},
        )
    notify_targets = {inv.invited_by}
    if project_obj and project_obj.owner_id:
        notify_targets.add(project_obj.owner_id)
    notify_targets.discard(current_user.id)
    target_users: list[User] = []
    if notify_targets:
        t_res = await db.execute(select(User).where(User.id.in_(notify_targets)))
        target_users = list(t_res.scalars().all())
    for recipient_user in target_users:
        email_delivery = await send_owner_response_email(
            owner_email=recipient_user.email,
            owner_name=recipient_user.name or recipient_user.username,
            recipient_email=inv.invited_email,
            recipient_name=actor_name,
            project_name=proj_name,
            decision="accepted",
            assigned_role=granted_role.value,
        )
        n = await create_notification(
            db,
            recipient_user_id=recipient_user.id,
            actor_user_id=current_user.id,
            project_id=project_obj.id if project_obj else None,
            invitation_id=inv.id,
            event_type="invitation_accepted",
            title="Invitation Accepted",
            description=f"{actor_name} accepted your invitation and joined {proj_name} as {granted_role.value.title()}.",
            action_url=f"/projects/{project_obj.id}/ide" if project_obj else "/workspace/team",
            meta={
                "role": granted_role.value,
                "decision": "accepted",
                "response_email_dispatched": email_delivery.dispatched,
                "response_email_status": email_delivery.status,
                "response_email_error": email_delivery.error,
            },
        )
        created_notifs.append(n)

    await db.commit()
    for n in created_notifs:
        await push_notification_ws(
            n,
            actor_name=actor_name,
            project_name=proj_name,
            invitation_status="accepted",
        )
    inv = await _get_invitation_or_404(inv.id, db)
    return serialize_invitation(inv)


async def _handle_invitation_rejection(
    invitation_id: UUID,
    *,
    target_status: str,
    current_user: User,
    db: AsyncSession,
) -> InvitationResponse:
    """Reject or decline a pending invitation, record responded_at, and notify the owner in-app and by email."""
    inv = await _get_invitation_or_404(invitation_id, db)
    if expire_if_needed(inv):
        await db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This invitation has expired.")
    if inv.invited_email.lower() != current_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the invited recipient can reject this invitation.",
        )
    if inv.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invitation is no longer pending ({inv.status}).",
        )
    now = datetime.now(timezone.utc)
    inv.status = target_status
    inv.responded_at = now
    inv.invitation_token_hash = None
    actor_name = current_user.name or current_user.username
    proj_name = inv.project.name if inv.project else "CodeSync Workspace"
    if inv.project_id:
        await record_activity(
            db,
            project_id=inv.project_id,
            actor_user_id=current_user.id,
            event_type="invitation_declined",
            description=f"{target_status} the invitation to join as {inv.assigned_role.value.title()}",
            meta={"decision": target_status},
        )
    notify_targets = {inv.invited_by}
    if inv.project and inv.project.owner_id:
        notify_targets.add(inv.project.owner_id)
    notify_targets.discard(current_user.id)

    created_notifs = []
    if notify_targets:
        t_res = await db.execute(select(User).where(User.id.in_(notify_targets)))
        for owner_user in t_res.scalars().all():
            email_delivery = await send_owner_response_email(
                owner_email=owner_user.email,
                owner_name=owner_user.name or owner_user.username,
                recipient_email=inv.invited_email,
                recipient_name=actor_name,
                project_name=proj_name,
                decision=target_status,
                assigned_role=inv.assigned_role.value,
            )
            notif = await create_notification(
                db,
                recipient_user_id=owner_user.id,
                actor_user_id=current_user.id,
                project_id=inv.project_id,
                invitation_id=inv.id,
                event_type="invitation_declined",
                title="Invitation Rejected" if target_status == "rejected" else "Invitation Declined",
                description=f"Your invitation to {inv.invited_email} for {proj_name} was rejected.",
                action_url="/workspace/team",
                meta={
                    "role": inv.assigned_role.value,
                    "decision": target_status,
                    "recipient_email": inv.invited_email,
                    "response_email_dispatched": email_delivery.dispatched,
                    "response_email_status": email_delivery.status,
                    "response_email_error": email_delivery.error,
                },
            )
            created_notifs.append(notif)
    await db.commit()
    for notif in created_notifs:
        await push_notification_ws(
            notif,
            actor_name=actor_name,
            project_name=proj_name,
            invitation_status=target_status,
        )
    inv = await _get_invitation_or_404(inv.id, db)
    return serialize_invitation(inv)


@router.post("/invitations/{invitation_id}/decline", response_model=InvitationResponse)
async def decline_invitation(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Decline a pending invitation addressed to the authenticated user."""
    return await _handle_invitation_rejection(
        invitation_id, target_status="declined", current_user=current_user, db=db
    )


@router.post("/invitations/{invitation_id}/reject", response_model=InvitationResponse)
async def reject_invitation(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Reject a pending invitation addressed to the authenticated user."""
    return await _handle_invitation_rejection(
        invitation_id, target_status="rejected", current_user=current_user, db=db
    )


@router.post("/invitations/{invitation_id}/resend", response_model=InvitationResponse)
async def resend_invitation(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    inv = await _get_invitation_or_404(invitation_id, db)
    if inv.invited_by != current_user.id:
        if inv.project_id:
            await verify_project_access(inv.project_id, current_user, db, MemberRole.ADMIN)
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to resend this invitation")
    if inv.status == "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation has already been accepted")

    raw_token, token_hash = generate_invitation_token()
    inv.status = "pending"
    inv.invitation_token_hash = token_hash
    inv.expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    inv.invited_by = current_user.id
    invite_url = build_invite_url(raw_token)
    delivery, supabase_uid = await send_supabase_admin_invitation(
        recipient_email=inv.invited_email,
        invitation_id=inv.id,
        workspace_id=getattr(inv, "workspace_id", None) or inv.invited_by,
        project_id=inv.project_id,
        project_name=inv.project.name if inv.project else "CodeSync Workspace",
        inviter_name=current_user.name or current_user.username,
        assigned_role=inv.assigned_role.value,
        invite_url=invite_url,
        raw_token=raw_token,
    )
    if supabase_uid and not inv.invited_supabase_user_id:
        inv.invited_supabase_user_id = supabase_uid
    apply_delivery_result(inv, delivery)
    await db.commit()
    inv = await _get_invitation_or_404(inv.id, db)
    return serialize_invitation(inv, invite_url=invite_url, email_dispatched=delivery.dispatched)


@router.post("/invitations/{invitation_id}/cancel", response_model=InvitationResponse)
async def cancel_invitation(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    inv = await _get_invitation_or_404(invitation_id, db)
    if inv.invited_by != current_user.id:
        if inv.project_id:
            await verify_project_access(inv.project_id, current_user, db, MemberRole.ADMIN)
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to revoke this invitation")
    if inv.status == "accepted":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Accepted invitations cannot be cancelled.",
        )
    inv.status = "revoked"
    inv.responded_at = datetime.now(timezone.utc)
    inv.invitation_token_hash = None
    if inv.project_id:
        await record_activity(
            db,
            project_id=inv.project_id,
            actor_user_id=current_user.id,
            event_type="invitation_revoked",
            description=f"revoked pending invitation for {inv.invited_email}",
        )
    await db.commit()
    inv = await _get_invitation_or_404(inv.id, db)
    return serialize_invitation(inv)


@router.get("/workspace/team")
async def get_workspace_team(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate workspace team members, assigned projects, and recent revision/debug activity."""
    member_subq = select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
    proj_res = await db.execute(
        select(Project).where(or_(Project.owner_id == current_user.id, Project.id.in_(member_subq)))
    )
    projects = proj_res.scalars().all()
    project_ids = [p.id for p in projects]
    project_map = {p.id: p for p in projects}

    members_map: dict[UUID, dict] = {}
    prio = {"owner": 4, "admin": 3, "editor": 2, "viewer": 1}

    def _ensure_member_entry(u: User, role_val: str) -> dict:
        entry = members_map.get(u.id)
        if entry is None:
            entry = {
                "user_id": str(u.id),
                "name": u.name or u.username,
                "username": u.username,
                "email": u.email,
                "role": role_val,
                "status": compute_effective_status(u),
                "last_active": u.last_active.isoformat() if u.last_active else None,
                "joined_at": u.created_at.isoformat() if u.created_at else None,
                "projects": [],
            }
            members_map[u.id] = entry
        elif prio.get(role_val, 0) > prio.get(entry["role"], 0):
            entry["role"] = role_val
        return entry

    # Include current workspace owner and accepted WorkspaceMembers when workspace or project memberships exist
    ws_res = await db.execute(
        select(WorkspaceMember)
        .options(selectinload(WorkspaceMember.user), selectinload(WorkspaceMember.workspace_owner))
        .where(
            or_(
                WorkspaceMember.workspace_id == current_user.id,
                WorkspaceMember.user_id == current_user.id,
            )
        )
    )
    ws_rows = ws_res.scalars().all()
    if ws_rows or project_ids:
        _ensure_member_entry(current_user, "owner")
    for wm in ws_rows:
        if wm.workspace_owner:
            _ensure_member_entry(wm.workspace_owner, "owner")
        if wm.user:
            _ensure_member_entry(wm.user, wm.role.value)

    if project_ids:
        pm_res = await db.execute(
            select(ProjectMember)
            .options(selectinload(ProjectMember.user))
            .where(ProjectMember.project_id.in_(project_ids))
        )
        for pm in pm_res.scalars().all():
            if not pm.user:
                continue
            entry = _ensure_member_entry(pm.user, pm.role.value)
            proj = project_map.get(pm.project_id)
            if proj:
                entry["projects"].append(
                    {
                        "project_id": str(proj.id),
                        "name": proj.name,
                        "role": pm.role.value,
                    }
                )

    return {
        "members": list(members_map.values()),
        "shared_projects_count": sum(1 for p in projects if p.visibility == "shared"),
        "total_projects_count": len(projects),
    }
