"""
OAuth 2.0 CSRF State, PKCE generation, and strict redirect validation for Email Integrations.
"""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.integrations.email.encryption import (
    decrypt_token,
    encrypt_token,
    generate_pkce_pair,
    hash_oauth_state,
)
from app.models.email_integration import EmailOAuthState
from app.models.user import User


def validate_post_oauth_redirect(redirect_after: Optional[str]) -> str:
    """Strictly allow only safe relative paths or the configured FRONTEND_URL origin."""
    default_target = f"{settings.effective_frontend_url}/settings?tab=integrations"
    if not redirect_after:
        return default_target

    trimmed = redirect_after.strip()
    if trimmed.startswith("/") and not trimmed.startswith("//"):
        return f"{settings.effective_frontend_url}{trimmed}"

    parsed = urlparse(trimmed)
    allowed_origins = {
        urlparse(settings.effective_frontend_url).netloc,
        urlparse(settings.FRONTEND_ORIGIN).netloc,
        "localhost:5173",
        "127.0.0.1:5173",
    }
    if parsed.scheme in ("http", "https") and parsed.netloc in allowed_origins:
        return trimmed

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid redirect target for email OAuth flow.",
    )


async def create_oauth_state(
    db: AsyncSession,
    *,
    user: User,
    provider: str,
    redirect_after: Optional[str] = None,
    ttl_minutes: int = 10,
) -> tuple[str, str, datetime]:
    """
    Create and persist a single-use cryptographic OAuth state + encrypted PKCE verifier.
    Returns `(raw_state, code_challenge, expires_at)`.
    """
    safe_redirect = validate_post_oauth_redirect(redirect_after)
    raw_state = secrets.token_urlsafe(32)
    state_hash = hash_oauth_state(raw_state)
    verifier, challenge = generate_pkce_pair()
    verifier_enc = encrypt_token(verifier)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)

    row = EmailOAuthState(
        state_hash=state_hash,
        user_id=user.id,
        supabase_user_id=user.supabase_user_id,
        provider=provider,
        code_verifier_encrypted=verifier_enc,
        redirect_after=safe_redirect,
        expires_at=expires_at,
    )
    db.add(row)
    await db.commit()
    return raw_state, challenge, expires_at


async def consume_oauth_state(
    db: AsyncSession,
    *,
    raw_state: str,
    provider: str,
) -> tuple[EmailOAuthState, str]:
    """
    Validate and atomically consume an OAuth state token for `provider`.
    Prevents CSRF, provider swap, replay, and expired callback reuse.
    """
    if not raw_state or len(raw_state) < 16:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing or malformed OAuth state parameter.",
        )

    state_hash = hash_oauth_state(raw_state)
    res = await db.execute(
        select(EmailOAuthState).where(EmailOAuthState.state_hash == state_hash)
    )
    row = res.scalar_one_or_none()
    if not row or row.provider != provider:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OAuth state parameter.",
        )
    if row.consumed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This OAuth authorization state has already been consumed.",
        )

    now = datetime.now(timezone.utc)
    if row.expires_at <= now:
        row.consumed_at = now
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth authorization session expired. Please try connecting again.",
        )

    row.consumed_at = now
    await db.commit()
    verifier = decrypt_token(row.code_verifier_encrypted) if row.code_verifier_encrypted else ""
    return row, verifier
