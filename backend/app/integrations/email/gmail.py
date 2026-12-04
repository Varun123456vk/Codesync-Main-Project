"""
Google Gmail OAuth 2.0 & Gmail API provider implementation.
"""
import asyncio
import base64
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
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

logger = logging.getLogger("codesync.email.gmail")

GMAIL_SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
]

_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
_REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
_USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v2/userinfo"
_GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def _decode_b64url(data: Optional[str]) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _parse_headers(headers_list: List[Dict[str, str]]) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for h in headers_list or []:
        name = (h.get("name") or "").lower()
        if name:
            result[name] = h.get("value") or ""
    return result


def _extract_gmail_parts(
    payload: Dict[str, Any],
) -> tuple[Optional[str], Optional[str], List[ProviderAttachmentMeta]]:
    text_parts: List[str] = []
    html_parts: List[str] = []
    attachments: List[ProviderAttachmentMeta] = []

    def _walk(part: Dict[str, Any]) -> None:
        if not part:
            return
        mime = (part.get("mimeType") or "").lower()
        filename = (part.get("filename") or "").strip()
        body = part.get("body") or {}

        if filename:
            attachments.append(
                ProviderAttachmentMeta(
                    filename=filename,
                    content_type=mime or None,
                    size_bytes=body.get("size"),
                )
            )
        elif mime == "text/plain" and body.get("data"):
            text_parts.append(_decode_b64url(body["data"]))
        elif mime == "text/html" and body.get("data"):
            html_parts.append(_decode_b64url(body["data"]))

        for sub in part.get("parts") or []:
            _walk(sub)

    _walk(payload)
    text_body = "\n".join(p for p in text_parts if p).strip() or None
    raw_html = "\n".join(p for p in html_parts if p).strip() or None
    return text_body, sanitize_email_html(raw_html), attachments


class GmailProviderClient(EmailProviderClient):
    provider_name = "gmail"
    required_scopes = list(GMAIL_SCOPES)

    def is_configured(self) -> tuple[bool, List[str]]:
        missing: List[str] = []
        if not settings.GOOGLE_CLIENT_ID:
            missing.append("GOOGLE_CLIENT_ID")
        if not settings.GOOGLE_CLIENT_SECRET:
            missing.append("GOOGLE_CLIENT_SECRET")
        return len(missing) == 0, missing

    def build_authorization_url(self, *, state: str, code_challenge: str) -> str:
        params = {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": settings.effective_google_redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.required_scopes),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{_AUTH_ENDPOINT}?{urlencode(params)}"

    async def connect_account(self, *, code: str, code_verifier: str) -> tuple[OAuthTokenSet, EmailProviderProfile]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                _TOKEN_ENDPOINT,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "code": code,
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.effective_google_redirect_uri,
                },
            )
        if resp.status_code >= 400:
            logger.warning("Google token exchange rejected (%s)", resp.status_code)
            raise ProviderAuthError(
                "Google OAuth authorization code exchange failed. Please reconnect your Gmail account.",
                status_code=400,
                connection_status="auth_failed",
            )
        data = resp.json()
        access_token = data.get("access_token")
        if not access_token:
            raise ProviderAuthError("Google OAuth response did not include an access token.", status_code=400, connection_status="auth_failed")
        expires_in = int(data.get("expires_in") or 3600)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        scopes = str(data.get("scope") or "").split() or list(self.required_scopes)
        token_set = OAuthTokenSet(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_at=expires_at,
            scopes=scopes,
            token_type=data.get("token_type") or "Bearer",
        )
        profile = await self.get_profile(access_token=access_token)
        return token_set, profile

    async def refresh_access_token(self, *, refresh_token: str) -> OAuthTokenSet:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                _TOKEN_ENDPOINT,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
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
                "Gmail authorization has expired or was revoked. Please reconnect Gmail in Settings.",
                status_code=401,
                connection_status=conn_status,
            )
        data = resp.json()
        access_token = data.get("access_token")
        if not access_token:
            raise ProviderAuthError("Failed to refresh Gmail access token.", status_code=401, connection_status="expired")
        expires_in = int(data.get("expires_in") or 3600)
        scopes = str(data.get("scope") or "").split()
        return OAuthTokenSet(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            scopes=scopes,
        )

    async def disconnect_account(self, *, access_token: Optional[str], refresh_token: Optional[str]) -> None:
        token_to_revoke = refresh_token or access_token
        if not token_to_revoke:
            return
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                await client.post(_REVOKE_ENDPOINT, data={"token": token_to_revoke})
        except Exception as exc:
            logger.info("Best-effort Google token revocation did not complete cleanly: %s", type(exc).__name__)

    async def get_profile(self, *, access_token: str) -> EmailProviderProfile:
        headers = {"Authorization": f"Bearer {access_token}"}
        async with httpx.AsyncClient(timeout=12.0) as client:
            user_resp = await client.get(_USERINFO_ENDPOINT, headers=headers)
            if user_resp.status_code == 401:
                raise ProviderAuthError("Gmail access token is expired or unauthorized.", status_code=401, connection_status="expired")
            if user_resp.status_code < 400:
                u = user_resp.json()
                email_addr = (u.get("email") or "").strip().lower()
                if email_addr:
                    return EmailProviderProfile(
                        email_address=email_addr,
                        display_name=u.get("name"),
                        provider_user_id=str(u.get("id") or "") or None,
                    )

            # Fallback to Gmail profile endpoint if OpenID userinfo lacks email
            gmail_resp = await client.get(f"{_GMAIL_API_BASE}/profile", headers=headers)
            if gmail_resp.status_code == 401:
                raise ProviderAuthError("Gmail access token is expired or unauthorized.", status_code=401, connection_status="expired")
            if gmail_resp.status_code >= 400:
                raise ProviderRequestError(f"Failed to retrieve Gmail profile ({gmail_resp.status_code}).")
            gp = gmail_resp.json()
            email_addr = (gp.get("emailAddress") or "").strip().lower()
            if not email_addr:
                raise ProviderRequestError("Gmail profile did not include an email address.")
            return EmailProviderProfile(
                email_address=email_addr,
                display_name=None,
                provider_user_id=email_addr,
            )

    async def send_email(self, *, access_token: str, payload: OutgoingEmailPayload) -> ProviderSendResult:
        msg = EmailMessage()
        msg["From"] = formataddr((payload.from_name or "", payload.from_email))
        msg["To"] = ", ".join(payload.to)
        if payload.cc:
            msg["Cc"] = ", ".join(payload.cc)
        if payload.bcc:
            msg["Bcc"] = ", ".join(payload.bcc)
        msg["Subject"] = payload.subject

        text_content = payload.text_body or (
            re.sub(r"<[^>]+>", "", payload.html_body or "") if payload.html_body else ""
        )
        msg.set_content(text_content or "")
        if payload.html_body:
            msg.add_alternative(payload.html_body, subtype="html")

        for att in payload.attachments:
            maintype, _, subtype = att.content_type.partition("/")
            msg.add_attachment(
                att.data,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=att.filename,
            )

        raw_encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{_GMAIL_API_BASE}/messages/send",
                headers={"Authorization": f"Bearer {access_token}"},
                json={"raw": raw_encoded},
            )
        if resp.status_code == 401:
            raise ProviderAuthError("Gmail token expired while sending email.", status_code=401, connection_status="expired")
        if resp.status_code >= 400:
            logger.warning("Gmail API send failed (%s): %s", resp.status_code, resp.text[:250])
            raise ProviderRequestError(
                f"Gmail API rejected message submission ({resp.status_code}).",
                status_code=502 if resp.status_code >= 500 else 400,
            )
        data = resp.json()
        return ProviderSendResult(
            provider_message_id=data.get("id"),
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
        params: List[tuple[str, str]] = [
            ("maxResults", str(max(1, min(limit, 50)))),
            ("labelIds", "INBOX"),
        ]
        if page_token:
            params.append(("pageToken", page_token))
        if query and query.strip():
            params.append(("q", query.strip()))

        async with httpx.AsyncClient(timeout=20.0) as client:
            list_resp = await client.get(f"{_GMAIL_API_BASE}/messages", headers=headers, params=params)
            if list_resp.status_code == 401:
                raise ProviderAuthError("Gmail session expired.", status_code=401, connection_status="expired")
            if list_resp.status_code >= 400:
                raise ProviderRequestError(f"Unable to load Gmail inbox ({list_resp.status_code}).")

            list_data = list_resp.json()
            refs = list_data.get("messages") or []

            async def _fetch_meta(ref: Dict[str, Any]) -> Optional[ProviderMessageSummary]:
                msg_id = ref.get("id")
                if not msg_id:
                    return None
                r = await client.get(
                    f"{_GMAIL_API_BASE}/messages/{msg_id}",
                    headers=headers,
                    params=[
                        ("format", "metadata"),
                        ("metadataHeaders", "Subject"),
                        ("metadataHeaders", "From"),
                        ("metadataHeaders", "To"),
                        ("metadataHeaders", "Date"),
                    ],
                )
                if r.status_code >= 400:
                    return None
                item = r.json()
                hdrs = _parse_headers((item.get("payload") or {}).get("headers") or [])
                sender_name, sender_email = parseaddr(hdrs.get("from", ""))
                labels = item.get("labelIds") or []
                return ProviderMessageSummary(
                    id=item["id"],
                    thread_id=item.get("threadId"),
                    subject=hdrs.get("subject") or "(No Subject)",
                    sender_name=sender_name or None,
                    sender_email=sender_email or hdrs.get("from") or "unknown",
                    to=[x.strip() for x in hdrs.get("to", "").split(",") if x.strip()],
                    snippet=html.unescape(item.get("snippet") or ""),
                    received_at=hdrs.get("date"),
                    is_read="UNREAD" not in labels,
                    has_attachments=False,
                )

            fetched = await asyncio.gather(*(_fetch_meta(r) for r in refs))
            messages = [m for m in fetched if m is not None]
            return ProviderInboxPage(
                messages=messages,
                next_page_token=list_data.get("nextPageToken"),
                result_size_estimate=list_data.get("resultSizeEstimate"),
            )

    async def get_message(self, *, access_token: str, message_id: str) -> ProviderMessageDetail:
        headers = {"Authorization": f"Bearer {access_token}"}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{_GMAIL_API_BASE}/messages/{message_id}",
                headers=headers,
                params={"format": "full"},
            )
        if resp.status_code == 401:
            raise ProviderAuthError("Gmail session expired.", status_code=401, connection_status="expired")
        if resp.status_code == 404:
            raise ProviderRequestError("Message not found in Gmail.", status_code=404)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Failed to retrieve Gmail message ({resp.status_code}).")

        item = resp.json()
        payload = item.get("payload") or {}
        hdrs = _parse_headers(payload.get("headers") or [])
        sender_name, sender_email = parseaddr(hdrs.get("from", ""))
        text_body, html_body, attachments = _extract_gmail_parts(payload)
        labels = item.get("labelIds") or []

        return ProviderMessageDetail(
            id=item["id"],
            thread_id=item.get("threadId"),
            subject=hdrs.get("subject") or "(No Subject)",
            sender_name=sender_name or None,
            sender_email=sender_email or hdrs.get("from") or "unknown",
            to=[x.strip() for x in hdrs.get("to", "").split(",") if x.strip()],
            cc=[x.strip() for x in hdrs.get("cc", "").split(",") if x.strip()],
            snippet=html.unescape(item.get("snippet") or ""),
            received_at=hdrs.get("date"),
            is_read="UNREAD" not in labels,
            text_body=text_body,
            html_body=html_body,
            has_attachments=len(attachments) > 0,
            attachments=attachments,
        )
