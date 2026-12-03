"""
Authenticated Profile & Session Status routes (identity verified exclusively via Supabase JWT).
"""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.user import User
from app.schemas.user import UserResponse, UserProfileUpdate
from app.api.deps import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Return the PostgreSQL profile synced from the verified Supabase JWT."""
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    profile_in: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update display profile fields for the authenticated user."""
    if profile_in.full_name is not None:
        current_user.full_name = profile_in.full_name.strip()
    if profile_in.avatar_url is not None:
        current_user.avatar_url = profile_in.avatar_url
    current_user.last_active = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(current_user)
    return current_user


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
