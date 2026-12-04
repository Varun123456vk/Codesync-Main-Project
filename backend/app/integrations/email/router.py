"""
FastAPI routes for Personal Email Integrations (Gmail OAuth 2.0 + Microsoft Graph Outlook OAuth 2.0).
Protected endpoints verify Supabase JWT and strictly enforce record ownership (`user_id == current_user.id`).
"""
from typing import Optional
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.database import get_db
from app.integrations.email.base import ProviderAuthError, ProviderRequestError
from app.integrations.email.oauth import consume_oauth_state
from app.integrations.email.schemas import (
    EmailInboxListResponse,
    EmailIntegrationAccountResponse,
    EmailIntegrationsListResponse,
    EmailMessageDetailResponse,
    EmailOAuthStartResponse,
    EmailProfileResponse,
    EmailProviderName,
    EmailSendRequest,
    EmailSendResponse,
)
from app.integrations.email.service import (
    complete_provider_oauth_callback,
    disconnect_integration,
    fetch_integration_profile,
    get_message_via_integration,
    list_inbox_via_integration,
    list_user_email_integrations,
    refresh_integration_connection,
    send_email_via_integration,
    start_provider_oauth,
)
from app.models.user import User

router = APIRouter(prefix="/integrations/email", tags=["Email Integrations"])


def _append_query(base_url: str, params: dict) -> str:
    sep = "&" if "?" in base_url else "?"
    return f"{base_url}{sep}{urlencode(params)}"


@router.get("", response_model=EmailIntegrationsListResponse)
async def get_email_integrations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated user's connected Gmail/Outlook email integrations and backend provider availability."""
    return await list_user_email_integrations(db, user=current_user)


@router.get("/{provider}/connect", response_model=EmailOAuthStartResponse)
async def connect_email_provider(
    provider: EmailProviderName,
    redirect: bool = Query(default=False, description="Set true to redirect directly to provider consent screen."),
    redirect_after: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate a single-use CSRF/PKCE state and return (or redirect to) Google/Microsoft OAuth 2.0 consent URL."""
    started = await start_provider_oauth(
        db,
        user=current_user,
        provider=provider,
        redirect_after=redirect_after,
    )
    if redirect:
        return RedirectResponse(url=started.authorization_url, status_code=status.HTTP_302_FOUND)
    return started


@router.get("/{provider}/callback")
async def email_oauth_callback(
    provider: EmailProviderName,
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    error_description: Optional[str] = Query(default=None),
    format: Optional[str] = Query(default=None, description="Set 'json' for programmatic inspection instead of redirect."),
    db: AsyncSession = Depends(get_db),
):
    """
    OAuth 2.0 callback handler for Google Gmail and Microsoft Outlook.
    Validates single-use stored OAuth state, exchanges authorization code securely on backend,
    encrypts tokens, and redirects cleanly back to Settings -> Integrations without exposing secrets.
    """
    fallback_redirect = f"{settings.effective_frontend_url}/settings?tab=integrations"

    if error:
        target = fallback_redirect
        if state:
            try:
                state_row, _ = await consume_oauth_state(db, raw_state=state, provider=provider)
                if state_row.redirect_after:
                    target = state_row.redirect_after
            except HTTPException:
                pass
        safe_err = (error_description or error or "OAuth authorization cancelled.")[:200]
        if format == "json":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=safe_err)
        return RedirectResponse(
            url=_append_query(
                target,
                {
                    "email_oauth": "error",
                    "email_provider": provider,
                    "email_error": safe_err,
                },
            ),
            status_code=status.HTTP_302_FOUND,
        )

    if not code or not state:
        if format == "json":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing OAuth authorization code or state parameter.",
            )
        return RedirectResponse(
            url=_append_query(
                fallback_redirect,
                {
                    "email_oauth": "error",
                    "email_provider": provider,
                    "email_error": "Missing OAuth authorization code or state parameter.",
                },
            ),
            status_code=status.HTTP_302_FOUND,
        )

    try:
        integration, redirect_after = await complete_provider_oauth_callback(
            db,
            provider=provider,
            code=code,
            raw_state=state,
        )
    except HTTPException as exc:
        if format == "json":
            raise
        return RedirectResponse(
            url=_append_query(
                fallback_redirect,
                {
                    "email_oauth": "error",
                    "email_provider": provider,
                    "email_error": str(exc.detail)[:200],
                },
            ),
            status_code=status.HTTP_302_FOUND,
        )
    except (ProviderAuthError, ProviderRequestError) as exc:
        if format == "json":
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        return RedirectResponse(
            url=_append_query(
                fallback_redirect,
                {
                    "email_oauth": "error",
                    "email_provider": provider,
                    "email_error": str(exc)[:200],
                },
            ),
            status_code=status.HTTP_302_FOUND,
        )

    if format == "json":
        return {
            "connected": True,
            "account": EmailIntegrationAccountResponse.model_validate(integration),
        }

    return RedirectResponse(
        url=_append_query(
            redirect_after,
            {
                "email_oauth": "connected",
                "email_provider": provider,
                "email_account": integration.email_address,
            },
        ),
        status_code=status.HTTP_302_FOUND,
    )


@router.post("/{integration_id}/disconnect", response_model=EmailIntegrationAccountResponse)
async def disconnect_email_account(
    integration_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Revoke OAuth tokens cleanly and mark the user's email integration disconnected."""
    return await disconnect_integration(db, integration_id=integration_id, user=current_user)


@router.get("/{integration_id}/profile", response_model=EmailProfileResponse)
async def get_email_account_profile(
    integration_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch verified email profile for the connected account (refreshing expired OAuth tokens when needed)."""
    return await fetch_integration_profile(db, integration_id=integration_id, user=current_user)


@router.post("/{integration_id}/send", response_model=EmailSendResponse)
async def send_email_from_connected_account(
    integration_id: UUID,
    payload: EmailSendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send an email directly via the user's connected Gmail or Outlook account (with From locked to verified owner email)."""
    return await send_email_via_integration(
        db,
        integration_id=integration_id,
        user=current_user,
        req=payload,
    )


@router.get("/{integration_id}/messages", response_model=EmailInboxListResponse)
async def list_email_inbox_messages(
    integration_id: UUID,
    limit: int = Query(default=20, ge=1, le=50),
    page_token: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch paginated read-only inbox summaries from Gmail API or Microsoft Graph API."""
    return await list_inbox_via_integration(
        db,
        integration_id=integration_id,
        user=current_user,
        limit=limit,
        page_token=page_token,
        query=q,
    )


@router.get("/{integration_id}/messages/{message_id}", response_model=EmailMessageDetailResponse)
async def get_email_message_detail(
    integration_id: UUID,
    message_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Open and read an individual email message with XSS-sanitized HTML and attachment metadata."""
    return await get_message_via_integration(
        db,
        integration_id=integration_id,
        user=current_user,
        message_id=message_id,
    )


@router.post("/{integration_id}/refresh", response_model=EmailIntegrationAccountResponse)
async def refresh_email_account_token(
    integration_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Explicitly refresh OAuth access token and verify connection liveness."""
    return await refresh_integration_connection(db, integration_id=integration_id, user=current_user)
