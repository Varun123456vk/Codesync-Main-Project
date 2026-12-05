"""
Pure-ASGI Security Headers and Sliding-Window Rate Limiting Middleware for CodeSync.
Exempts WebSocket connections (`scope["type"] != "http"`) and `/health`.
"""
import json
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings


SECURITY_HEADERS: list[tuple[bytes, bytes]] = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"cross-origin-opener-policy", b"same-origin"),
]


class SecurityHeadersMiddleware:
    """Attach baseline OWASP/Helmet-equivalent HTTP security headers cleanly."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        is_preview = "/preview/" in path

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing_keys = {k.lower() for k, _ in headers}
                for key, value in SECURITY_HEADERS:
                    if is_preview and key == b"x-frame-options":
                        continue
                    if key not in existing_keys:
                        headers.append((key, value))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


class RateLimitMiddleware:
    """In-memory per-IP sliding-window API rate limiter for HTTP endpoints."""

    def __init__(self, app: ASGIApp, window_seconds: int = 60) -> None:
        self.app = app
        self.window_seconds = max(1, window_seconds)
        self._buckets: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        self._buckets.clear()

    def _classify_limit(self, path: str, method: str = "GET") -> tuple[str, int]:
        if path.startswith("/api/auth"):
            return "auth", settings.RATE_LIMIT_AUTH_PER_MINUTE
        if "/invitations" in path and (method in ("POST", "DELETE") or "/preview" in path):
            return "invite", settings.RATE_LIMIT_INVITE_PER_MINUTE
        if path.startswith("/api/integrations/email") and (method == "POST" or "/connect" in path):
            return "email_integration", settings.RATE_LIMIT_EXEC_PER_MINUTE
        if "/run" in path or "/debug-sessions" in path:
            return "exec", settings.RATE_LIMIT_EXEC_PER_MINUTE
        return "api", settings.RATE_LIMIT_PER_MINUTE

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not settings.RATE_LIMIT_ENABLED:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in ("/health", "/", "/docs", "/openapi.json") or not path.startswith("/api"):
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        if method == "OPTIONS":
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        client_ip = client[0] if client else "unknown"
        bucket_name, limit = self._classify_limit(path, method)
        if limit <= 0:
            await self.app(scope, receive, send)
            return

        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._buckets[(client_ip, bucket_name)]
        while q and q[0] <= cutoff:
            q.popleft()

        if len(q) >= limit:
            retry_after = max(1, int(self.window_seconds - (now - q[0])) + 1)
            body = json.dumps(
                {
                    "detail": "Rate limit exceeded. Please wait before retrying.",
                    "error_code": "rate_limit_exceeded",
                    "status_code": 429,
                }
            ).encode("utf-8")
            await send(
                {
                    "type": "http.response.start",
                    "status": 429,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"retry-after", str(retry_after).encode("ascii")),
                        (b"x-ratelimit-limit", str(limit).encode("ascii")),
                        (b"x-ratelimit-remaining", b"0"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        q.append(now)
        remaining = max(0, limit - len(q))

        async def send_with_ratelimit(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-ratelimit-limit", str(limit).encode("ascii")))
                headers.append((b"x-ratelimit-remaining", str(remaining).encode("ascii")))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_ratelimit)
