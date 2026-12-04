"""
Microsoft Outlook OAuth 2.0 & Microsoft Graph API provider implementation.
"""
import base64
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx

from app.core.config import settings
from app.integrations.email.base import (
    EmailProviderClient,
    EmailProviderProfile,
    OAuthTokenSet,
    OutgoingEmailPayload,
    ProviderAttachmentMeta,
    ProviderAuthError,
    ProviderInboxPage,
    ProviderMessageDetail,
    ProviderMessageSummary,
    ProviderRequestError,
    ProviderSendResult,
)
from app.integrations.email.schemas import sanitize_email_html

logger = logging.getLogger("codesync.email.outlook")

OUTLOOK_SCOPES = [
    "openid",
    "profile",
    "email",
    "offline_access",
    "User.Read",
    "Mail.Send",
    "Mail.Read",
]

_GRAPH_BASE = "https://graph.microsoft.com/v1.0"


def _tenant_authority_base() -> str:
    tenant = (settings.MICROSOFT_TENANT_ID or "common").strip() or "common"
    return f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0"


def _recipient_objs(addresses: List[str]) -> List[Dict[str, Any]]:
    return [{"emailAddress": {"address": addr}} for addr in addresses]


def _extract_recipient_list(items: List[Dict[str, Any]]) -> List[str]:
    emails: List[str] = []
    for item in items or []:
        addr = ((item.get("emailAddress") or {}).get("address") or "").strip()
        if addr:
            emails.append(addr)
    return emails


class OutlookProviderClient(EmailProviderClient):
    provider_name = "outlook"
    required_scopes = list(OUTLOOK_SCOPES)

    def is_configured(self) -> tuple[bool, List[str]]:
        missing: List[str] = []
        if not settings.MICROSOFT_CLIENT_ID:
            missing.append("MICROSOFT_CLIENT_ID")
        if not settings.MICROSOFT_CLIENT_SECRET:
            missing.append("MICROSOFT_CLIENT_SECRET")
        return len(missing) == 0, missing

    def build_authorization_url(self, *, state: str, code_challenge: str) -> str:
        params = {
            "client_id": settings.MICROSOFT_CLIENT_ID,
            "redirect_uri": settings.effective_microsoft_redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "scope": " ".join(self.required_scopes),
            "prompt": "select_account",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{_tenant_authority_base()}/authorize?{urlencode(params)}"

    async def connect_account(self, *, code: str, code_verifier: str) -> tuple[OAuthTokenSet, EmailProviderProfile]:
        token_url = f"{_tenant_authority_base()}/token"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                token_url,
                data={
                    "client_id": settings.MICROSOFT_CLIENT_ID,
                    "client_secret": settings.MICROSOFT_CLIENT_SECRET,
                    "code": code,
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.effective_microsoft_redirect_uri,
                    "scope": " ".join(self.required_scopes),
                },
            )
        if resp.status_code >= 400:
            logger.warning("Microsoft OAuth token exchange rejected (%s)", resp.status_code)
            raise ProviderAuthError(
                "Microsoft OAuth authorization failed. Please reconnect your Outlook account.",
                status_code=400,
                connection_status="auth_failed",
            )
        data = resp.json()
        access_token = data.get("access_token")
        if not access_token:
            raise ProviderAuthError(
                "Microsoft OAuth response did not contain an access token.",
                status_code=400,
                connection_status="auth_failed",
            )
        expires_in = int(data.get("expires_in") or 3600)
        scopes = str(data.get("scope") or "").split() or list(self.required_scopes)
        token_set = OAuthTokenSet(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            scopes=scopes,
            token_type=data.get("token_type") or "Bearer",
        )
        profile = await self.get_profile(access_token=access_token)
        return token_set, profile

    async def refresh_access_token(self, *, refresh_token: str) -> OAuthTokenSet:
        token_url = f"{_tenant_authority_base()}/token"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                token_url,
                data={
                    "client_id": settings.MICROSOFT_CLIENT_ID,
                    "client_secret": settings.MICROSOFT_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                    "scope": " ".join(self.required_scopes),
                },
            )
        if resp.status_code >= 400:
            err_code = ""
            try:
                err_code = resp.json().get("error", "")
            except Exception:
                pass
            conn_status = "auth_failed" if err_code == "invalid_grant" else "expired"
            raise ProviderAuthError(
                "Microsoft Outlook authorization has expired or was revoked. Please reconnect Outlook in Settings.",
                status_code=401,
                connection_status=conn_status,
            )
        data = resp.json()
        access_token = data.get("access_token")
        if not access_token:
            raise ProviderAuthError("Failed to refresh Microsoft Outlook token.", status_code=401, connection_status="expired")
        expires_in = int(data.get("expires_in") or 3600)
        scopes = str(data.get("scope") or "").split()
        return OAuthTokenSet(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            scopes=scopes,
        )

    async def disconnect_account(self, *, access_token: Optional[str], refresh_token: Optional[str]) -> None:
        # Microsoft Graph tokens are cleared locally and invalidated via Graph revokeSignInSessions when permitted.
        if not access_token:
            return
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                await client.post(
                    f"{_GRAPH_BASE}/me/revokeSignInSessions",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        except Exception as exc:
            logger.info("Best-effort Microsoft session revocation notice: %s", type(exc).__name__)

    async def get_profile(self, *, access_token: str) -> EmailProviderProfile:
        headers = {"Authorization": f"Bearer {access_token}"}
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(
                f"{_GRAPH_BASE}/me",
                headers=headers,
                params={"$select": "id,displayName,mail,userPrincipalName"},
            )
        if resp.status_code == 401:
            raise ProviderAuthError("Microsoft Graph token expired or unauthorized.", status_code=401, connection_status="expired")
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Failed to retrieve Outlook profile ({resp.status_code}).")
        data = resp.json()
        email_addr = (data.get("mail") or data.get("userPrincipalName") or "").strip().lower()
        if not email_addr:
            raise ProviderRequestError("Microsoft profile response did not contain an email address.")
        return EmailProviderProfile(
            email_address=email_addr,
            display_name=data.get("displayName"),
            provider_user_id=str(data.get("id") or "") or None,
        )

    async def send_email(self, *, access_token: str, payload: OutgoingEmailPayload) -> ProviderSendResult:
        content_type = "HTML" if payload.html_body else "Text"
        content = payload.html_body if payload.html_body else (payload.text_body or "")
        message_obj: Dict[str, Any] = {
            "subject": payload.subject,
            "body": {"contentType": content_type, "content": content},
            "toRecipients": _recipient_objs(payload.to),
        }
        if payload.cc:
            message_obj["ccRecipients"] = _recipient_objs(payload.cc)
        if payload.bcc:
            message_obj["bccRecipients"] = _recipient_objs(payload.bcc)
        if payload.attachments:
            message_obj["attachments"] = [
                {
                    "@odata.type": "#microsoft.graph.fileAttachment",
                    "name": att.filename,
                    "contentType": att.content_type,
                    "contentBytes": base64.b64encode(att.data).decode("ascii"),
                }
                for att in payload.attachments
            ]

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{_GRAPH_BASE}/me/sendMail",
                headers={"Authorization": f"Bearer {access_token}"},
                json={"message": message_obj, "saveToSentItems": True},
            )
        if resp.status_code == 401:
            raise ProviderAuthError("Outlook token expired while sending email.", status_code=401, connection_status="expired")
        if resp.status_code >= 400:
            logger.warning("Microsoft Graph sendMail failed (%s): %s", resp.status_code, resp.text[:250])
            raise ProviderRequestError(
                f"Microsoft Graph rejected message submission ({resp.status_code}).",
                status_code=502 if resp.status_code >= 500 else 400,
            )
        return ProviderSendResult(
            provider_message_id=resp.headers.get("request-id"),
            sent_at=datetime.now(timezone.utc),
        )

    async def list_messages(
        self,
        *,
        access_token: str,
        limit: int = 20,
        page_token: Optional[str] = None,
        query: Optional[str] = None,
    ) -> ProviderInboxPage:
        headers = {"Authorization": f"Bearer {access_token}"}
        select_fields = "id,conversationId,subject,from,toRecipients,bodyPreview,receivedDateTime,isRead,hasAttachments"

        async with httpx.AsyncClient(timeout=20.0) as client:
            if page_token and page_token.startswith(_GRAPH_BASE):
                resp = await client.get(page_token, headers=headers)
            else:
                params: Dict[str, str] = {
                    "$top": str(max(1, min(limit, 50))),
                    "$select": select_fields,
                }
                if query and query.strip():
                    safe_q = query.strip().replace('"', "")
                    params["$search"] = f'"{safe_q}"'
                else:
                    params["$orderby"] = "receivedDateTime desc"
                if page_token:
                    params["$skiptoken"] = page_token
                resp = await client.get(
                    f"{_GRAPH_BASE}/me/mailFolders/inbox/messages",
                    headers=headers,
                    params=params,
                )

        if resp.status_code == 401:
            raise ProviderAuthError("Outlook session expired.", status_code=401, connection_status="expired")
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Unable to load Outlook inbox ({resp.status_code}).")

        data = resp.json()
        messages: List[ProviderMessageSummary] = []
        for item in data.get("value") or []:
            from_addr = (item.get("from") or {}).get("emailAddress") or {}
            messages.append(
                ProviderMessageSummary(
                    id=item["id"],
                    thread_id=item.get("conversationId"),
                    subject=item.get("subject") or "(No Subject)",
                    sender_name=from_addr.get("name"),
                    sender_email=from_addr.get("address") or "unknown",
                    to=_extract_recipient_list(item.get("toRecipients") or []),
                    snippet=item.get("bodyPreview") or "",
                    received_at=item.get("receivedDateTime"),
                    is_read=bool(item.get("isRead", True)),
                    has_attachments=bool(item.get("hasAttachments", False)),
                )
            )
        return ProviderInboxPage(
            messages=messages,
            next_page_token=data.get("@odata.nextLink"),
            result_size_estimate=None,
        )

    async def get_message(self, *, access_token: str, message_id: str) -> ProviderMessageDetail:
        headers = {"Authorization": f"Bearer {access_token}"}
        select_fields = (
            "id,conversationId,subject,from,toRecipients,ccRecipients,"
            "bodyPreview,body,receivedDateTime,isRead,hasAttachments"
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{_GRAPH_BASE}/me/messages/{message_id}",
                headers=headers,
                params={"$select": select_fields},
            )
            if resp.status_code == 401:
                raise ProviderAuthError("Outlook session expired.", status_code=401, connection_status="expired")
            if resp.status_code == 404:
                raise ProviderRequestError("Message not found in Outlook.", status_code=404)
            if resp.status_code >= 400:
                raise ProviderRequestError(f"Failed to retrieve Outlook message ({resp.status_code}).")
            item = resp.json()

            attachments: List[ProviderAttachmentMeta] = []
            if item.get("hasAttachments"):
                att_resp = await client.get(
                    f"{_GRAPH_BASE}/me/messages/{message_id}/attachments",
                    headers=headers,
                    params={"$select": "name,contentType,size"},
                )
                if att_resp.status_code < 400:
                    for att in (att_resp.json().get("value") or []):
                        attachments.append(
                            ProviderAttachmentMeta(
                                filename=att.get("name") or "attachment",
                                content_type=att.get("contentType"),
                                size_bytes=att.get("size"),
                            )
                        )

        from_addr = (item.get("from") or {}).get("emailAddress") or {}
        body_obj = item.get("body") or {}
        is_html = str(body_obj.get("contentType") or "").lower() == "html"
        raw_content = body_obj.get("content") or ""
        return ProviderMessageDetail(
            id=item["id"],
            thread_id=item.get("conversationId"),
            subject=item.get("subject") or "(No Subject)",
            sender_name=from_addr.get("name"),
            sender_email=from_addr.get("address") or "unknown",
            to=_extract_recipient_list(item.get("toRecipients") or []),
            cc=_extract_recipient_list(item.get("ccRecipients") or []),
            snippet=item.get("bodyPreview") or "",
            received_at=item.get("receivedDateTime"),
            is_read=bool(item.get("isRead", True)),
            text_body=None if is_html else raw_content,
            html_body=sanitize_email_html(raw_content) if is_html else None,
            has_attachments=bool(item.get("hasAttachments")) or len(attachments) > 0,
            attachments=attachments,
        )
