"""
Workspace Invitations & Team Directory API routes.
"""
from uuid import UUID
from datetime import datetime, timedelta, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.deps import get_current_user, verify_project_access
from app.models.user import User, ProjectMember, MemberRole
from app.models.project import Project
from app.models.invitation import Invitation
from app.schemas.project import InvitationCreate, InvitationResponse

router = APIRouter(tags=["Workspace & Invitations"])


@router.get("/invitations", response_model=List[InvitationResponse])
async def list_invitations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List workspace/project invitations visible to the current user."""
    owned_subq = select(Project.id).where(Project.owner_id == current_user.id)
    res = await db.execute(
        select(Invitation)
        .options(selectinload(Invitation.project), selectinload(Invitation.inviter))
        .where(
            or_(
                Invitation.invited_by == current_user.id,
                Invitation.project_id.in_(owned_subq),
                Invitation.email == current_user.email,
            )
        )
        .order_by(Invitation.created_at.desc())
    )
    invs = res.scalars().all()
    return [
        InvitationResponse(
            id=inv.id,
            project_id=inv.project_id,
            project_name=inv.project.name if inv.project else "Workspace",
            email=inv.email,
            role=inv.role,
            status=inv.status,
            invited_by=inv.invited_by,
            invited_by_name=(inv.inviter.name or inv.inviter.username) if inv.inviter else "Admin",
            created_at=inv.created_at,
            expires_at=inv.expires_at,
        )
        for inv in invs
    ]


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace_invitation(
    invite_in: InvitationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project_name = "Workspace"
    if invite_in.role == MemberRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project ownership cannot be assigned via invitation.",
        )
    if invite_in.project_id:
        proj = await verify_project_access(
            invite_in.project_id, current_user, db, MemberRole.ADMIN
        )
        project_name = proj.name

    user_res = await db.execute(
        select(User).where(func.lower(User.email) == invite_in.email.lower())
    )
    existing_user = user_res.scalar_one_or_none()
    if existing_user and invite_in.project_id:
        mem_res = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == invite_in.project_id,
                ProjectMember.user_id == existing_user.id,
            )
        )
        if not mem_res.scalar_one_or_none():
            db.add(ProjectMember(project_id=invite_in.project_id, user_id=existing_user.id, role=invite_in.role))
            proj.visibility = "shared"

    inv = Invitation(
        project_id=invite_in.project_id,
        email=invite_in.email,
        role=invite_in.role,
        status="pending" if not (existing_user and invite_in.project_id) else "accepted",
        invited_by=current_user.id,
    )
    db.add(inv)
    await db.commit()
    await db.refresh(inv)
    return InvitationResponse(
        id=inv.id,
        project_id=inv.project_id,
        project_name=project_name,
        email=inv.email,
        role=inv.role,
        status=inv.status,
        invited_by=inv.invited_by,
        invited_by_name=current_user.name or current_user.username,
        created_at=inv.created_at,
        expires_at=inv.expires_at,
    )


@router.post("/invitations/{invitation_id}/resend", response_model=InvitationResponse)
async def resend_invitation(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Invitation)
        .options(selectinload(Invitation.project), selectinload(Invitation.inviter))
        .where(Invitation.id == invitation_id)
    )
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if inv.invited_by != current_user.id:
        if inv.project_id:
            await verify_project_access(inv.project_id, current_user, db, MemberRole.ADMIN)
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to resend this invitation")
    inv.status = "pending"
    inv.expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    await db.commit()
    await db.refresh(inv)
    return InvitationResponse(
        id=inv.id,
        project_id=inv.project_id,
        project_name=inv.project.name if inv.project else "Workspace",
        email=inv.email,
        role=inv.role,
        status=inv.status,
        invited_by=inv.invited_by,
        invited_by_name=(inv.inviter.name or inv.inviter.username) if inv.inviter else "Admin",
        created_at=inv.created_at,
        expires_at=inv.expires_at,
    )


@router.post("/invitations/{invitation_id}/cancel", response_model=InvitationResponse)
async def cancel_invitation(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Invitation)
        .options(selectinload(Invitation.project), selectinload(Invitation.inviter))
        .where(Invitation.id == invitation_id)
    )
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if inv.invited_by != current_user.id:
        if inv.project_id:
            await verify_project_access(inv.project_id, current_user, db, MemberRole.ADMIN)
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to cancel this invitation")
    inv.status = "cancelled"
    await db.commit()
    await db.refresh(inv)
    return InvitationResponse(
        id=inv.id,
        project_id=inv.project_id,
        project_name=inv.project.name if inv.project else "Workspace",
        email=inv.email,
        role=inv.role,
        status=inv.status,
        invited_by=inv.invited_by,
        invited_by_name=(inv.inviter.name or inv.inviter.username) if inv.inviter else "Admin",
        created_at=inv.created_at,
        expires_at=inv.expires_at,
    )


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
    if project_ids:
        pm_res = await db.execute(
            select(ProjectMember)
            .options(selectinload(ProjectMember.user))
            .where(ProjectMember.project_id.in_(project_ids))
        )
        for pm in pm_res.scalars().all():
            if not pm.user:
                continue
            u = pm.user
            entry = members_map.setdefault(
                u.id,
                {
                    "user_id": str(u.id),
                    "name": u.name or u.username,
                    "username": u.username,
                    "email": u.email,
                    "role": pm.role.value,
                    "status": u.status or "Online",
                    "last_active": u.last_active.isoformat() if u.last_active else None,
                    "joined_at": u.created_at.isoformat() if u.created_at else None,
                    "projects": [],
                },
            )
            proj = project_map.get(pm.project_id)
            if proj:
                entry["projects"].append(
                    {
                        "project_id": str(proj.id),
                        "name": proj.name,
                        "role": pm.role.value,
                    }
                )
            # Highest role wins for workspace-level summary
            prio = {"owner": 4, "admin": 3, "editor": 2, "viewer": 1}
            if prio.get(pm.role.value, 0) > prio.get(entry["role"], 0):
                entry["role"] = pm.role.value

    return {
        "members": list(members_map.values()),
        "shared_projects_count": sum(1 for p in projects if p.visibility == "shared"),
        "total_projects_count": len(projects),
    }
