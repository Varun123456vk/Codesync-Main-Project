"""
Unified Email Integration service orchestrating OAuth lifecycle, ownership enforcement,
sending, inbox retrieval, and provider error normalization without code duplication.
"""
from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.integrations.email.base import (
    DecodedAttachment,
    EmailProviderClient,
    OutgoingEmailPayload,
    ProviderAuthError,
    ProviderRequestError,
)
from app.integrations.email.encryption import decrypt_token, encrypt_token
from app.integrations.email.gmail import GmailProviderClient
from app.integrations.email.oauth import consume_oauth_state, create_oauth_state
from app.integrations.email.outlook import OutlookProviderClient
from app.integrations.email.schemas import (
    MAX_TOTAL_ATTACHMENT_BYTES,
    EmailAttachmentMetadata,
    EmailInboxListResponse,
    EmailIntegrationAccountResponse,
    EmailIntegrationsListResponse,
    EmailMessageDetailResponse,
    EmailMessageSummary,
    EmailOAuthStartResponse,
    EmailProfileResponse,
    EmailProviderAvailability,
    EmailProviderName,
    EmailSendRequest,
    EmailSendResponse,
)
from app.integrations.email.token_manager import ensure_valid_access_token
from app.models.email_integration import EmailIntegration
from app.models.user import User

_PROVIDERS: Dict[str, EmailProviderClient] = {
    "gmail": GmailProviderClient(),
    "outlook": OutlookProviderClient(),
}


def get_provider_client(provider: str) -> EmailProviderClient:
    client = _PROVIDERS.get(provider.lower())
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unsupported email provider '{provider}'. Supported providers: gmail, outlook.",
        )
    return client


async def get_owned_integration_or_404(
    db: AsyncSession,
    *,
    integration_id: UUID,
    user: User,
) -> EmailIntegration:
    res = await db.execute(
        select(EmailIntegration).where(EmailIntegration.id == integration_id)
    )
    integration = res.scalar_one_or_none()
    if not integration:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email integration not found.")
    if integration.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access another user's email integration.",
        )
    return integration


async def list_user_email_integrations(
    db: AsyncSession,
    *,
    user: User,
) -> EmailIntegrationsListResponse:
    res = await db.execute(
        select(EmailIntegration)
        .where(
            EmailIntegration.user_id == user.id,
            EmailIntegration.connection_status != "disconnected",
        )
        .order_by(EmailIntegration.created_at.desc())
    )
    accounts = list(res.scalars().all())
    availabilities: List[EmailProviderAvailability] = []
    for name in ("gmail", "outlook"):
        client = _PROVIDERS[name]
        ok, missing = client.is_configured()
        availabilities.append(
            EmailProviderAvailability(
                provider=name,  # type: ignore[arg-type]
                configured=ok,
                missing_env_vars=missing,
            )
        )
    enc_configured = bool((settings.EMAIL_TOKEN_ENCRYPTION_KEY or "").strip())
    return EmailIntegrationsListResponse(
        accounts=[EmailIntegrationAccountResponse.model_validate(a) for a in accounts],
        providers=availabilities,
        encryption_configured=enc_configured,
    )


async def start_provider_oauth(
    db: AsyncSession,
    *,
    user: User,
    provider: EmailProviderName,
    redirect_after: Optional[str] = None,
) -> EmailOAuthStartResponse:
    client = get_provider_client(provider)
    configured, missing = client.is_configured()
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{provider.title()} OAuth is not configured on the backend. Missing: {', '.join(missing)}.",
        )
    raw_state, challenge, expires_at = await create_oauth_state(
        db,
        user=user,
        provider=provider,
        redirect_after=redirect_after,
    )
    auth_url = client.build_authorization_url(state=raw_state, code_challenge=challenge)
    return EmailOAuthStartResponse(
        provider=provider,
        authorization_url=auth_url,
        expires_at=expires_at,
    )


async def complete_provider_oauth_callback(
    db: AsyncSession,
    *,
    provider: EmailProviderName,
    code: str,
    raw_state: str,
) -> tuple[EmailIntegration, str]:
    """
    Validate single-use OAuth state, exchange authorization code for tokens, fetch provider profile,
    encrypt tokens at rest, and upsert the EmailIntegration record.
    Returns `(EmailIntegration, redirect_after)`.
    """
    state_row, code_verifier = await consume_oauth_state(db, raw_state=raw_state, provider=provider)
    client = get_provider_client(provider)
    token_set, profile = await client.connect_account(code=code, code_verifier=code_verifier)

    now = datetime.now(timezone.utc)
    access_enc = encrypt_token(token_set.access_token)
    refresh_enc = encrypt_token(token_set.refresh_token) if token_set.refresh_token else None

    existing_res = await db.execute(
        select(EmailIntegration).where(
            EmailIntegration.user_id == state_row.user_id,
            EmailIntegration.provider == provider,
            EmailIntegration.email_address == profile.email_address.lower(),
        )
    )
    integration = existing_res.scalar_one_or_none()
    if integration:
        integration.display_name = profile.display_name or integration.display_name
        integration.provider_user_id = profile.provider_user_id or integration.provider_user_id
        integration.access_token_encrypted = access_enc
        if refresh_enc:
            integration.refresh_token_encrypted = refresh_enc
        integration.token_expires_at = token_set.expires_at
        integration.scopes = token_set.scopes or list(client.required_scopes)
        integration.connection_status = "connected"
        integration.last_error = None
        integration.last_synced_at = now
        integration.connected_at = now
        integration.disconnected_at = None
        integration.updated_at = now
    else:
        integration = EmailIntegration(
            user_id=state_row.user_id,
            supabase_user_id=state_row.supabase_user_id,
            provider=provider,
            email_address=profile.email_address.lower(),
            display_name=profile.display_name,
            provider_user_id=profile.provider_user_id,
            access_token_encrypted=access_enc,
            refresh_token_encrypted=refresh_enc,
            token_expires_at=token_set.expires_at,
            scopes=token_set.scopes or list(client.required_scopes),
            connection_status="connected",
            last_error=None,
            last_synced_at=now,
            connected_at=now,
        )
        db.add(integration)

    await db.commit()
    await db.refresh(integration)
    redirect_after = state_row.redirect_after or f"{settings.effective_frontend_url}/settings?tab=integrations"
    return integration, redirect_after


async def disconnect_integration(
    db: AsyncSession,
    *,
    integration_id: UUID,
    user: User,
) -> EmailIntegrationAccountResponse:
    integration = await get_owned_integration_or_404(db, integration_id=integration_id, user=user)
    client = get_provider_client(integration.provider)

    access_tok: Optional[str] = None
    refresh_tok: Optional[str] = None
    try:
        if integration.access_token_encrypted:
            access_tok = decrypt_token(integration.access_token_encrypted)
        if integration.refresh_token_encrypted:
            refresh_tok = decrypt_token(integration.refresh_token_encrypted)
    except HTTPException:
        pass

    await client.disconnect_account(access_token=access_tok, refresh_token=refresh_tok)

    now = datetime.now(timezone.utc)
    integration.access_token_encrypted = None
    integration.refresh_token_encrypted = None
    integration.token_expires_at = None
    integration.connection_status = "disconnected"
    integration.last_error = None
    integration.disconnected_at = now
    integration.updated_at = now
    await db.commit()
    await db.refresh(integration)
    return EmailIntegrationAccountResponse.model_validate(integration)


async def fetch_integration_profile(
    db: AsyncSession,
    *,
    integration_id: UUID,
    user: User,
) -> EmailProfileResponse:
    integration = await get_owned_integration_or_404(db, integration_id=integration_id, user=user)
    client = get_provider_client(integration.provider)
    access_token = await ensure_valid_access_token(db, integration, client)

    try:
        profile = await client.get_profile(access_token=access_token)
    except ProviderAuthError:
        access_token = await ensure_valid_access_token(db, integration, client, force_refresh=True)
        profile = await client.get_profile(access_token=access_token)
    except ProviderRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    integration.email_address = profile.email_address.lower()
    integration.display_name = profile.display_name or integration.display_name
    integration.provider_user_id = profile.provider_user_id or integration.provider_user_id
    integration.connection_status = "connected"
    integration.last_error = None
    integration.last_synced_at = now
    await db.commit()
    await db.refresh(integration)

    return EmailProfileResponse(
        integration_id=integration.id,
        provider=integration.provider,  # type: ignore[arg-type]
        email_address=integration.email_address,
        display_name=integration.display_name,
        provider_user_id=integration.provider_user_id,
        connection_status=integration.connection_status,
        last_synced_at=integration.last_synced_at,
    )


async def send_email_via_integration(
    db: AsyncSession,
    *,
    integration_id: UUID,
    user: User,
    req: EmailSendRequest,
    commit: bool = True,
) -> EmailSendResponse:
    if not (req.text_body and req.text_body.strip()) and not (req.html_body and req.html_body.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email message body (plain text or HTML) is required.",
        )

    decoded_attachments: List[DecodedAttachment] = []
    total_size = 0
    for att in req.attachments:
        try:
            raw = att.decoded_bytes()
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        total_size += len(raw)
        if total_size > MAX_TOTAL_ATTACHMENT_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Combined attachments exceed 10 MB total limit.",
            )
        decoded_attachments.append(
            DecodedAttachment(filename=att.filename, content_type=att.content_type, data=raw)
        )

    integration = await get_owned_integration_or_404(db, integration_id=integration_id, user=user)
    client = get_provider_client(integration.provider)
    access_token = await ensure_valid_access_token(db, integration, client)

    # Sender spoofing protection: From address always comes from authenticated connected account
    payload = OutgoingEmailPayload(
        from_email=integration.email_address,
        from_name=integration.display_name or user.name,
        to=[str(x) for x in req.to],
        cc=[str(x) for x in req.cc],
        bcc=[str(x) for x in req.bcc],
        subject=req.subject,
        text_body=req.text_body,
        html_body=req.html_body,
        attachments=decoded_attachments,
    )

    try:
        result = await client.send_email(access_token=access_token, payload=payload)
    except ProviderAuthError:
        access_token = await ensure_valid_access_token(db, integration, client, force_refresh=True)
        result = await client.send_email(access_token=access_token, payload=payload)
    except ProviderRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    integration.last_synced_at = datetime.now(timezone.utc)
    integration.last_error = None
    if commit:
        await db.commit()

    return EmailSendResponse(
        success=True,
        provider=integration.provider,  # type: ignore[arg-type]
        integration_id=integration.id,
        message_id=result.provider_message_id,
        from_email=integration.email_address,
        to=req.to,
        sent_at=result.sent_at,
        detail=f"Email submitted via {integration.provider.title()} ({integration.email_address}).",
    )


async def list_inbox_via_integration(
    db: AsyncSession,
    *,
    integration_id: UUID,
    user: User,
    limit: int = 20,
    page_token: Optional[str] = None,
    query: Optional[str] = None,
) -> EmailInboxListResponse:
    integration = await get_owned_integration_or_404(db, integration_id=integration_id, user=user)
    client = get_provider_client(integration.provider)
    access_token = await ensure_valid_access_token(db, integration, client)

    try:
        page = await client.list_messages(
            access_token=access_token, limit=limit, page_token=page_token, query=query
        )
    except ProviderAuthError:
        access_token = await ensure_valid_access_token(db, integration, client, force_refresh=True)
        page = await client.list_messages(
            access_token=access_token, limit=limit, page_token=page_token, query=query
        )
    except ProviderRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    synced_at = datetime.now(timezone.utc)
    integration.last_synced_at = synced_at
    integration.connection_status = "connected"
    integration.last_error = None
    await db.commit()

    return EmailInboxListResponse(
        integration_id=integration.id,
        provider=integration.provider,  # type: ignore[arg-type]
        email_address=integration.email_address,
        messages=[
            EmailMessageSummary(
                id=m.id,
                thread_id=m.thread_id,
                subject=m.subject,
                sender_name=m.sender_name,
                sender_email=m.sender_email,
                to=m.to,
                snippet=m.snippet,
                received_at=m.received_at,
                is_read=m.is_read,
                has_attachments=m.has_attachments,
            )
            for m in page.messages
        ],
        next_page_token=page.next_page_token,
        result_size_estimate=page.result_size_estimate,
        synced_at=synced_at,
    )


async def get_message_via_integration(
    db: AsyncSession,
    *,
    integration_id: UUID,
    user: User,
    message_id: str,
) -> EmailMessageDetailResponse:
    integration = await get_owned_integration_or_404(db, integration_id=integration_id, user=user)
    client = get_provider_client(integration.provider)
    access_token = await ensure_valid_access_token(db, integration, client)

    try:
        detail = await client.get_message(access_token=access_token, message_id=message_id)
    except ProviderAuthError:
        access_token = await ensure_valid_access_token(db, integration, client, force_refresh=True)
        detail = await client.get_message(access_token=access_token, message_id=message_id)
    except ProviderRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return EmailMessageDetailResponse(
        integration_id=integration.id,
        provider=integration.provider,  # type: ignore[arg-type]
        id=detail.id,
        thread_id=detail.thread_id,
        subject=detail.subject,
        sender_name=detail.sender_name,
        sender_email=detail.sender_email,
        to=detail.to,
        cc=detail.cc,
        snippet=detail.snippet,
        received_at=detail.received_at,
        is_read=detail.is_read,
        text_body=detail.text_body,
        html_body=detail.html_body,
        has_attachments=detail.has_attachments,
        attachments=[
            EmailAttachmentMetadata(
                filename=a.filename,
                content_type=a.content_type,
                size_bytes=a.size_bytes,
            )
            for a in detail.attachments
        ],
    )


async def refresh_integration_connection(
    db: AsyncSession,
    *,
    integration_id: UUID,
    user: User,
) -> EmailIntegrationAccountResponse:
    integration = await get_owned_integration_or_404(db, integration_id=integration_id, user=user)
    client = get_provider_client(integration.provider)
    access_token = await ensure_valid_access_token(db, integration, client, force_refresh=True)
    profile = await client.validate_connection(access_token=access_token)
    now = datetime.now(timezone.utc)
    integration.email_address = profile.email_address.lower()
    integration.display_name = profile.display_name or integration.display_name
    integration.last_synced_at = now
    integration.connection_status = "connected"
    integration.last_error = None
    await db.commit()
    await db.refresh(integration)
    return EmailIntegrationAccountResponse.model_validate(integration)
