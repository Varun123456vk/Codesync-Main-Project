"""
Authentication API routes: Registration, Login, Logout, and Current User profile.
"""
import re
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_

from app.db.database import get_db
from app.models.user import User
from app.schemas.user import UserRegister, UserLogin, Token, UserResponse
from app.core.security import hash_password, verify_password, create_access_token
from app.api.deps import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _derive_username(email: str, name: str | None) -> str:
    base = (name or email.split("@")[0]).lower()
    cleaned = re.sub(r"[^a-z0-9_]", "_", base).strip("_") or "dev"
    return cleaned[:42]


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserRegister, db: AsyncSession = Depends(get_db)):
    """Register a new user account with hashed password."""
    username = (user_in.username or "").strip()
    if not username:
        base = _derive_username(user_in.email, user_in.name)
        candidate = base
        idx = 1
        while True:
            existing_u = await db.execute(select(User).where(User.username == candidate))
            if not existing_u.scalar_one_or_none():
                username = candidate
                break
            idx += 1
            candidate = f"{base}_{idx}"

    display_name = (user_in.name or username).strip()

    existing = await db.execute(
        select(User).where(
            or_(User.email == user_in.email, User.username == username)
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email or username already exists",
        )

    new_user = User(
        name=display_name,
        email=user_in.email,
        username=username,
        password_hash=hash_password(user_in.password),
        status="Online",
        last_active=datetime.now(timezone.utc),
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user


@router.post("/login", response_model=Token)
async def login(credentials: UserLogin, db: AsyncSession = Depends(get_db)):
    """Authenticate credentials and issue JWT access token."""
    result = await db.execute(
        select(User).where(
            or_(
                User.username == credentials.username_or_email,
                User.email == credentials.username_or_email,
            )
        )
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user.status = "Online"
    user.last_active = datetime.now(timezone.utc)
    await db.commit()

    token = create_access_token(data={"sub": str(user.id), "username": user.username})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username,
        "name": user.name or user.username,
        "email": user.email,
    }


@router.post("/logout")
async def logout(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark current user offline on explicit sign-out."""
    current_user.status = "Offline"
    current_user.last_active = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "Signed out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Fetch profile of currently authenticated user."""
    return current_user
