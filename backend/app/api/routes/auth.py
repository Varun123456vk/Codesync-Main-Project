"""
Authenticated Profile, Preferences & Session Status routes (identity verified exclusively via Supabase JWT).
"""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.user import UserProfileUpdate, UserResponse
from app.services.workspace_events import compute_effective_status

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _serialize_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        supabase_user_id=user.supabase_user_id,
        full_name=user.full_name,
        name=user.name,
        email=user.email,
        username=user.username,
        avatar_url=user.avatar_url,
        preferences=user.preferences or {},
        status=compute_effective_status(user),
        last_active=user.last_active,
        created_at=user.created_at,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the PostgreSQL profile synced from the verified Supabase JWT and mark active session."""
    current_user.status = "Online"
    current_user.last_active = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(current_user)
    return _serialize_user(current_user)


@router.patch("/me", response_model=UserResponse)
async def update_me(
    profile_in: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update display profile fields and persistent workspace preferences."""
    if profile_in.full_name is not None:
        current_user.full_name = profile_in.full_name.strip()
    if profile_in.avatar_url is not None:
        current_user.avatar_url = profile_in.avatar_url
    if profile_in.preferences is not None:
        merged = dict(current_user.preferences or {})
        merged.update(profile_in.preferences)
        current_user.preferences = merged
    current_user.status = "Online"
    current_user.last_active = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(current_user)
    return _serialize_user(current_user)


@router.post("/ping")
async def presence_ping(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Refresh live session heartbeat timestamp."""
    current_user.status = "Online"
    current_user.last_active = datetime.now(timezone.utc)
    await db.commit()
    return {"status": "Online", "last_active": current_user.last_active.isoformat()}


@router.post("/logout")
async def logout(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark the authenticated user offline on explicit sign-out."""
    current_user.status = "Offline"
    current_user.last_active = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "Signed out successfully"}
