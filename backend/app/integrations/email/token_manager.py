"""
Centralized OAuth token retrieval, expiry checking, automatic refresh, and rotation persistence.
Shared across both Gmail and Outlook email providers.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.email.base import EmailProviderClient, ProviderAuthError
from app.integrations.email.encryption import decrypt_token, encrypt_token
from app.models.email_integration import EmailIntegration

logger = logging.getLogger("codesync.email.tokens")

_REFRESH_BUFFER_SECONDS = 90
_REFRESH_LOCKS: Dict[UUID, asyncio.Lock] = {}


def _get_lock(integration_id: UUID) -> asyncio.Lock:
    lock = _REFRESH_LOCKS.get(integration_id)
    if lock is None:
        lock = asyncio.Lock()
        _REFRESH_LOCKS[integration_id] = lock
    return lock


async def persist_refreshed_tokens(
    db: AsyncSession,
    integration: EmailIntegration,
    *,
    access_token: str,
    refresh_token: str | None,
    expires_at: datetime | None,
    scopes: list[str] | None = None,
) -> None:
    integration.access_token_encrypted = encrypt_token(access_token)
    if refresh_token:
        integration.refresh_token_encrypted = encrypt_token(refresh_token)
    integration.token_expires_at = expires_at
    if scopes:
        integration.scopes = scopes
    integration.connection_status = "connected"
    integration.last_error = None
    integration.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(integration)


async def ensure_valid_access_token(
    db: AsyncSession,
    integration: EmailIntegration,
    client: EmailProviderClient,
    *,
    force_refresh: bool = False,
) -> str:
    """
    Return a valid plaintext access token for `integration`.
    Automatically refreshes and persists rotated OAuth tokens when near expiry.
    """
    if integration.connection_status == "disconnected":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email account has been disconnected. Reconnect it in Settings.",
        )

    now = datetime.now(timezone.utc)
    exp = integration.token_expires_at
    is_expiring = bool(exp is not None and exp <= (now + timedelta(seconds=_REFRESH_BUFFER_SECONDS)))

    if not force_refresh and not is_expiring and integration.access_token_encrypted:
        if integration.connection_status not in ("expired", "auth_failed"):
            return decrypt_token(integration.access_token_encrypted)

    lock = _get_lock(integration.id)
    async with lock:
        now = datetime.now(timezone.utc)
        exp = integration.token_expires_at
        is_expiring = bool(exp is not None and exp <= (now + timedelta(seconds=_REFRESH_BUFFER_SECONDS)))

        if not force_refresh and not is_expiring and integration.access_token_encrypted and integration.connection_status == "connected":
            return decrypt_token(integration.access_token_encrypted)

        if not integration.refresh_token_encrypted:
            integration.connection_status = "expired"
            integration.last_error = "OAuth access token expired and no refresh token is available."
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Your email connection has expired. Please reconnect your account in Settings.",
            )

        refresh_tok = decrypt_token(integration.refresh_token_encrypted)
        try:
            refreshed = await client.refresh_access_token(refresh_token=refresh_tok)
        except ProviderAuthError as exc:
            logger.warning(
                "OAuth token refresh failed for integration %s (%s)",
                integration.id,
                integration.provider,
            )
            integration.connection_status = exc.connection_status
            integration.last_error = str(exc)[:300]
            await db.commit()
            raise HTTPException(
                status_code=exc.status_code,
                detail=str(exc),
            ) from exc

        await persist_refreshed_tokens(
            db,
            integration,
            access_token=refreshed.access_token,
            refresh_token=refreshed.refresh_token,
            expires_at=refreshed.expires_at,
            scopes=refreshed.scopes or None,
        )
        return refreshed.access_token
