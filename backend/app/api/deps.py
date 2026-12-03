"""
FastAPI dependencies for Supabase authentication and role-based project authorization.
"""
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.supabase_auth import get_current_user
from app.models.user import User, ProjectMember, MemberRole
from app.models.project import Project

ROLE_PRIORITY = {
    MemberRole.VIEWER: 1,
    MemberRole.EDITOR: 2,
    MemberRole.ADMIN: 3,
    MemberRole.OWNER: 4,
}

__all__ = ["get_current_user", "verify_project_access", "ROLE_PRIORITY"]


async def verify_project_access(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    min_role: MemberRole = MemberRole.VIEWER,
) -> Project:
    """Verifies that the authenticated user has at least `min_role` access to the project."""
    res = await db.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if project.owner_id == user.id:
        return project

    mem_res = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user.id,
        )
    )
    membership = mem_res.scalar_one_or_none()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this project",
        )

    if ROLE_PRIORITY.get(membership.role, 0) < ROLE_PRIORITY.get(min_role, 0):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient project permissions",
        )

    return project
