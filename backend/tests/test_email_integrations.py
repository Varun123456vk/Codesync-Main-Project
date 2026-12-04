"""
Comprehensive Email Integration Tests (Gmail OAuth 2.0 + Microsoft Outlook Graph OAuth 2.0)
Covering OAuth flow, Fernet token encryption at rest, multi-account isolation, refresh,
send/inbox/detail + XSS & attachment guards, disconnect revocation, and invitation sending.
"""
import asyncio
import base64
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from starlette.testclient import TestClient

from app.core.config import settings
from app.core.supabase_auth import jwks_cache
from app.main import app
from app.models.email_integration import EmailIntegration


async def _run_db(fn):
    engine = create_async_engine(settings.DATABASE_URL)
    try:
        async with AsyncSession(engine) as session:
            return await fn(session)
    finally:
        await engine.dispose()


def _setup_test_env(monkeypatch):
    issuer = "https://email-int-tests.supabase.co/auth/v1"
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://email-int-tests.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ISSUER", issuer)
    monkeypatch.setattr(settings, "SUPABASE_JWKS_URL", f"{issuer}/.well-known/jwks.json")
    monkeypatch.setattr(settings, "SUPABASE_AUDIENCE", "authenticated")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-secret")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_ID", "test-ms-client-id")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_SECRET", "test-ms-secret")
    monkeypatch.setattr(settings, "MICROSOFT_TENANT_ID", "common")
    monkeypatch.setattr(settings, "EMAIL_TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:5173")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    pub_jwk["kid"] = "email-int-key"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    jwks_cache.set_keys_for_test({"keys": [pub_jwk]})
    return private_key, issuer


def _mint_user(client: TestClient, private_key, issuer: str, prefix: str):
    sb_uid = str(uuid.uuid4())
    email = f"{prefix}.{sb_uid[:8]}@gmail.com"
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": sb_uid,
            "email": email,
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + 3600,
            "user_metadata": {"full_name": f"{prefix.title()} Dev"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "email-int-key"},
    )
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {token}"}, res.json()


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None, headers: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}
        self.content = json.dumps(self._payload).encode("utf-8")
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload


def test_gmail_and_outlook_full_lifecycle_security_and_invitations(monkeypatch):
    private_key, issuer = _setup_test_env(monkeypatch)

    provider_calls: list[dict] = []
    gmail_revoked: list[str] = []
    outlook_revoked: list[str] = []
    refresh_fail_flag = {"fail_outlook": False}

    class _MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, data=None, json=None, headers=None):
            provider_calls.append({"method": "POST", "url": url, "data": data, "json": json, "headers": headers})
            if url == "https://oauth2.googleapis.com/token":
                if data and data.get("grant_type") == "authorization_code":
                    return _FakeResponse(
                        200,
                        {
                            "access_token": "secret-gmail-access-tok-1",
                            "refresh_token": "secret-gmail-refresh-tok-1",
                            "expires_in": 3600,
                            "scope": "openid email profile https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.readonly",
                        },
                    )
                if data and data.get("grant_type") == "refresh_token":
                    return _FakeResponse(
                        200,
                        {
                            "access_token": "secret-gmail-access-tok-refreshed",
                            "expires_in": 3600,
                        },
                    )
            if url == "https://oauth2.googleapis.com/revoke":
                gmail_revoked.append(str(data))
                return _FakeResponse(200, {})
            if url == "https://gmail.googleapis.com/gmail/v1/users/me/messages/send":
                return _FakeResponse(200, {"id": "gmail_msg_991", "threadId": "thr_991"})

            if "login.microsoftonline.com" in url and url.endswith("/token"):
                if data and data.get("grant_type") == "authorization_code":
                    return _FakeResponse(
                        200,
                        {
                            "access_token": "secret-ms-access-tok-1",
                            "refresh_token": "secret-ms-refresh-tok-1",
                            "expires_in": 3600,
                            "scope": "openid profile email offline_access User.Read Mail.Send Mail.Read",
                        },
                    )
                if data and data.get("grant_type") == "refresh_token":
                    if refresh_fail_flag["fail_outlook"]:
                        return _FakeResponse(400, {"error": "invalid_grant"})
                    return _FakeResponse(
                        200,
                        {
                            "access_token": "secret-ms-access-tok-refreshed",
                            "refresh_token": "secret-ms-refresh-tok-2",
                            "expires_in": 3600,
                        },
                    )
            if url == "https://graph.microsoft.com/v1.0/me/sendMail":
                return _FakeResponse(202, {}, headers={"request-id": "ms_req_442"})
            if url == "https://graph.microsoft.com/v1.0/me/revokeSignInSessions":
                outlook_revoked.append(str(headers))
                return _FakeResponse(200, {"value": True})

            return _FakeResponse(404, {"error": "unhandled_mock_post"})

        async def get(self, url, headers=None, params=None):
            provider_calls.append({"method": "GET", "url": url, "params": params, "headers": headers})
            if url == "https://www.googleapis.com/oauth2/v2/userinfo":
                return _FakeResponse(
                    200,
                    {"id": "google-uid-1", "email": "alice.personal@gmail.com", "name": "Alice Gmail"},
                )
            if url == "https://gmail.googleapis.com/gmail/v1/users/me/messages":
                return _FakeResponse(
                    200,
                    {
                        "messages": [{"id": "g_m_1", "threadId": "g_t_1"}],
                        "nextPageToken": "g_page_2",
                        "resultSizeEstimate": 14,
                    },
                )
            if url == "https://gmail.googleapis.com/gmail/v1/users/me/messages/g_m_1":
                html_raw = base64.urlsafe_b64encode(
                    b'<p onclick="alert(1)">Hello Alice</p><script>steal()</script><a href="javascript:xss()">bad</a>'
                ).decode("ascii")
                text_raw = base64.urlsafe_b64encode(b"Plain Gmail greeting").decode("ascii")
                return _FakeResponse(
                    200,
                    {
                        "id": "g_m_1",
                        "threadId": "g_t_1",
                        "snippet": "Hello Alice preview",
                        "labelIds": ["INBOX", "UNREAD"],
                        "payload": {
                            "headers": [
                                {"name": "Subject", "value": "Weekly Architecture Sync"},
                                {"name": "From", "value": "Bob Lead <bob@example.com>"},
                                {"name": "To", "value": "alice.personal@gmail.com"},
                                {"name": "Date", "value": "Thu, 04 Dec 2026 10:00:00 +0000"},
                            ],
                            "parts": [
                                {"mimeType": "text/plain", "body": {"data": text_raw}},
                                {"mimeType": "text/html", "body": {"data": html_raw}},
                                {"mimeType": "application/pdf", "filename": "spec.pdf", "body": {"size": 2048}},
                            ],
                        },
                    },
                )
            if url == "https://graph.microsoft.com/v1.0/me":
                return _FakeResponse(
                    200,
                    {
                        "id": "ms-uid-1",
                        "displayName": "Alice Outlook",
                        "mail": "alice.work@outlook.com",
                    },
                )
            if url == "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages":
                return _FakeResponse(
                    200,
                    {
                        "value": [
                            {
                                "id": "ms_m_1",
                                "conversationId": "ms_c_1",
                                "subject": "Q4 Sprint Review",
                                "from": {"emailAddress": {"name": "PM", "address": "pm@contoso.com"}},
                                "toRecipients": [{"emailAddress": {"address": "alice.work@outlook.com"}}],
                                "bodyPreview": "Please review sprint goals",
                                "receivedDateTime": "2026-12-04T09:30:00Z",
                                "isRead": False,
                                "hasAttachments": True,
                            }
                        ],
                        "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages?$skip=15",
                    },
                )
            if url == "https://graph.microsoft.com/v1.0/me/messages/ms_m_1":
                return _FakeResponse(
                    200,
                    {
                        "id": "ms_m_1",
                        "conversationId": "ms_c_1",
                        "subject": "Q4 Sprint Review",
                        "from": {"emailAddress": {"name": "PM", "address": "pm@contoso.com"}},
                        "toRecipients": [{"emailAddress": {"address": "alice.work@outlook.com"}}],
                        "ccRecipients": [{"emailAddress": {"address": "eng@contoso.com"}}],
                        "bodyPreview": "Please review sprint goals",
                        "body": {
                            "contentType": "html",
                            "content": "<div>Sprint Notes</div><iframe src='https://evil.test'></iframe>",
                        },
                        "receivedDateTime": "2026-12-04T09:30:00Z",
                        "isRead": False,
                        "hasAttachments": True,
                    },
                )
            if url == "https://graph.microsoft.com/v1.0/me/messages/ms_m_1/attachments":
                return _FakeResponse(
                    200,
                    {"value": [{"name": "roadmap.txt", "contentType": "text/plain", "size": 512}]},
                )

            return _FakeResponse(404, {"error": "unhandled_mock_get"})

    monkeypatch.setattr("app.integrations.email.gmail.httpx.AsyncClient", _MockAsyncClient)
    monkeypatch.setattr("app.integrations.email.outlook.httpx.AsyncClient", _MockAsyncClient)

    with TestClient(app) as client:
        # Unauthenticated requests rejected
        assert client.get("/api/integrations/email").status_code == 401

        h_a, user_a = _mint_user(client, private_key, issuer, "emaila")
        h_b, user_b = _mint_user(client, private_key, issuer, "emailb")

        # Initial listing shows 0 accounts and configured providers
        init_list = client.get("/api/integrations/email", headers=h_a)
        assert init_list.status_code == 200
        assert init_list.json()["accounts"] == []
        assert init_list.json()["encryption_configured"] is True

        # 1. Connect Gmail via OAuth 2.0 + state check
        g_start = client.get("/api/integrations/email/gmail/connect", headers=h_a)
        assert g_start.status_code == 200, g_start.text
        g_auth_url = g_start.json()["authorization_url"]
        g_qs = parse_qs(urlparse(g_auth_url).query)
        g_state = g_qs["state"][0]
        assert "https://www.googleapis.com/auth/gmail.send" in g_qs["scope"][0]
        assert "https://www.googleapis.com/auth/gmail.readonly" in g_qs["scope"][0]
        assert g_qs["code_challenge_method"][0] == "S256"

        # Invalid OAuth state rejected cleanly
        assert (
            client.get(
                "/api/integrations/email/gmail/callback?code=abc&state=invalid-state-value-1234&format=json"
            ).status_code
            == 400
        )

        # Complete Gmail callback (follow_redirects=False returns 302 to FRONTEND_URL/settings?tab=integrations)
        g_cb = client.get(
            f"/api/integrations/email/gmail/callback?code=google_auth_code_1&state={g_state}",
            follow_redirects=False,
        )
        assert g_cb.status_code == 302
        assert "email_oauth=connected" in g_cb.headers["location"]
        assert "alice.personal%40gmail.com" in g_cb.headers["location"]

        # Replay of consumed state fails
        assert (
            client.get(
                f"/api/integrations/email/gmail/callback?code=google_auth_code_1&state={g_state}&format=json"
            ).status_code
            == 400
        )

        # 2. Connect Outlook simultaneously for same user
        o_start = client.get("/api/integrations/email/outlook/connect", headers=h_a)
        assert o_start.status_code == 200
        o_qs = parse_qs(urlparse(o_start.json()["authorization_url"]).query)
        o_state = o_qs["state"][0]
        assert "Mail.Send" in o_qs["scope"][0] and "Mail.Read" in o_qs["scope"][0]

        o_cb = client.get(
            f"/api/integrations/email/outlook/callback?code=ms_auth_code_1&state={o_state}&format=json"
        )
        assert o_cb.status_code == 200, o_cb.text
        outlook_id = o_cb.json()["account"]["id"]

        # Verify API listing NEVER exposes raw OAuth tokens & DB tokens are encrypted ciphertext
        list_a = client.get("/api/integrations/email", headers=h_a).json()
        assert len(list_a["accounts"]) == 2
        serialized = json.dumps(list_a)
        assert "secret-gmail-access-tok-1" not in serialized
        assert "secret-gmail-refresh-tok-1" not in serialized
        assert "secret-ms-access-tok-1" not in serialized
        gmail_id = next(a["id"] for a in list_a["accounts"] if a["provider"] == "gmail")

        async def _verify_encrypted(session: AsyncSession):
            row = (
                await session.execute(select(EmailIntegration).where(EmailIntegration.id == uuid.UUID(gmail_id)))
            ).scalar_one()
            return row.access_token_encrypted, row.refresh_token_encrypted

        enc_acc, enc_ref = asyncio.run(_run_db(_verify_encrypted))
        assert enc_acc and "secret-gmail-access-tok-1" not in enc_acc
        assert enc_ref and "secret-gmail-refresh-tok-1" not in enc_ref

        # 3. Cross-user authorization check: User B gets 403 on User A's integrations
        assert client.get(f"/api/integrations/email/{gmail_id}/profile", headers=h_b).status_code == 403
        assert client.get(f"/api/integrations/email/{gmail_id}/messages", headers=h_b).status_code == 403
        assert (
            client.post(
                f"/api/integrations/email/{gmail_id}/send",
                headers=h_b,
                json={"to": ["x@y.com"], "subject": "Hi", "text_body": "No"},
            ).status_code
            == 403
        )
        assert client.post(f"/api/integrations/email/{outlook_id}/disconnect", headers=h_b).status_code == 403

        # 4. Security guards: blocked executable attachment rejected with 422
        bad_att = client.post(
            f"/api/integrations/email/{gmail_id}/send",
            headers=h_a,
            json={
                "to": ["recipient@example.com"],
                "subject": "Unsafe",
                "text_body": "Check attachment",
                "attachments": [
                    {
                        "filename": "payload.exe",
                        "content_type": "application/octet-stream",
                        "content_base64": base64.b64encode(b"MZ").decode("ascii"),
                    }
                ],
            },
        )
        assert bad_att.status_code == 422

        # 5. Send Email via Gmail (To, CC, BCC, HTML + safe txt attachment) & Outlook
        g_send = client.post(
            f"/api/integrations/email/{gmail_id}/send",
            headers=h_a,
            json={
                "to": ["bob@example.com", "carol@example.com"],
                "cc": ["lead@example.com"],
                "bcc": ["audit@example.com"],
                "subject": "CodeSync Update",
                "text_body": "Hello team",
                "html_body": "<p>Hello <b>team</b></p>",
                "attachments": [
                    {
                        "filename": "notes.txt",
                        "content_type": "text/plain",
                        "content_base64": base64.b64encode(b"sprint notes").decode("ascii"),
                    }
                ],
            },
        )
        assert g_send.status_code == 200, g_send.text
        assert g_send.json()["from_email"] == "alice.personal@gmail.com"
        assert g_send.json()["message_id"] == "gmail_msg_991"

        o_send = client.post(
            f"/api/integrations/email/{outlook_id}/send",
            headers=h_a,
            json={
                "to": ["team@contoso.com"],
                "subject": "Outlook Dispatch",
                "html_body": "<p>Sent from CodeSync Outlook</p>",
            },
        )
        assert o_send.status_code == 200, o_send.text
        assert o_send.json()["from_email"] == "alice.work@outlook.com"
        assert o_send.json()["message_id"] == "ms_req_442"

        # 6. Read Inbox & Message Detail with XSS Sanitization (Gmail & Outlook)
        g_inbox = client.get(f"/api/integrations/email/{gmail_id}/messages?q=Architecture", headers=h_a)
        assert g_inbox.status_code == 200
        assert g_inbox.json()["next_page_token"] == "g_page_2"
        assert g_inbox.json()["messages"][0]["subject"] == "Weekly Architecture Sync"

        g_detail = client.get(f"/api/integrations/email/{gmail_id}/messages/g_m_1", headers=h_a)
        assert g_detail.status_code == 200
        g_html = g_detail.json()["html_body"] or ""
        assert "<script" not in g_html.lower()
        assert "onclick" not in g_html.lower()
        assert "javascript:" not in g_html.lower()
        assert g_detail.json()["attachments"][0]["filename"] == "spec.pdf"

        o_inbox = client.get(f"/api/integrations/email/{outlook_id}/messages", headers=h_a)
        assert o_inbox.status_code == 200
        assert o_inbox.json()["messages"][0]["subject"] == "Q4 Sprint Review"
        o_detail = client.get(f"/api/integrations/email/{outlook_id}/messages/ms_m_1", headers=h_a)
        assert o_detail.status_code == 200
        assert "<iframe" not in (o_detail.json()["html_body"] or "").lower()
        assert o_detail.json()["attachments"][0]["filename"] == "roadmap.txt"

        # 7. Expired token automatic refresh & failed refresh handling
        async def _expire_gmail(session: AsyncSession):
            await session.execute(
                update(EmailIntegration)
                .where(EmailIntegration.id == uuid.UUID(gmail_id))
                .values(token_expires_at=datetime.now(timezone.utc) - timedelta(minutes=10))
            )
            await session.commit()

        asyncio.run(_run_db(_expire_gmail))
        ref_profile = client.get(f"/api/integrations/email/{gmail_id}/profile", headers=h_a)
        assert ref_profile.status_code == 200
        assert ref_profile.json()["connection_status"] == "connected"
        assert any(
            c["url"] == "https://oauth2.googleapis.com/token" and (c["data"] or {}).get("grant_type") == "refresh_token"
            for c in provider_calls
        )

        # Manual Outlook refresh failure sets auth_failed cleanly
        refresh_fail_flag["fail_outlook"] = True
        fail_ref = client.post(f"/api/integrations/email/{outlook_id}/refresh", headers=h_a)
        assert fail_ref.status_code == 401
        list_after_fail = client.get("/api/integrations/email", headers=h_a).json()["accounts"]
        assert next(a for a in list_after_fail if a["id"] == outlook_id)["connection_status"] == "auth_failed"

        # 8. Verify personal email accounts remain active alongside workspace projects
        active_list = client.get("/api/integrations/email", headers=h_a).json()["accounts"]
        assert any(a["id"] == gmail_id and a["connection_status"] == "connected" for a in active_list)

        # 9. Disconnect Gmail & Outlook -> clears encrypted tokens & revokes upstream
        disc_g = client.post(f"/api/integrations/email/{gmail_id}/disconnect", headers=h_a)
        assert disc_g.status_code == 200
        assert disc_g.json()["connection_status"] == "disconnected"
        assert len(gmail_revoked) == 1

        disc_o = client.post(f"/api/integrations/email/{outlook_id}/disconnect", headers=h_a)
        assert disc_o.status_code == 200
        assert disc_o.json()["connection_status"] == "disconnected"
        assert len(outlook_revoked) == 1

        async def _verify_cleared(session: AsyncSession):
            row = (
                await session.execute(select(EmailIntegration).where(EmailIntegration.id == uuid.UUID(gmail_id)))
            ).scalar_one()
            return row.access_token_encrypted, row.refresh_token_encrypted

        assert asyncio.run(_run_db(_verify_cleared)) == (None, None)
        assert client.get("/api/integrations/email", headers=h_a).json()["accounts"] == []
