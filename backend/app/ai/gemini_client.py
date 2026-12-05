"""
Official Google Gen AI SDK (`google-genai`) client wrapper for CodeSync.

Security & Reliability:
- Reads GEMINI_API_KEY and GEMINI_MODEL strictly on the FastAPI backend.
- Never exposes API keys in logs, errors, or API responses.
- Enforces configurable timeouts, bounded retries (only on transient 429/503),
  token usage tracking, cancellation, and explicit error classification.
- Never silently switches provider or model.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, List, Optional

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.core.config import settings

logger = logging.getLogger("codesync.ai.gemini")


class GeminiIntegrationError(Exception):
    def __init__(self, message: str, *, status_code: int = 502, code: str = "gemini_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class GeminiConfigError(GeminiIntegrationError):
    def __init__(self, message: str = "Gemini API is not configured. Set GEMINI_API_KEY in backend .env.") -> None:
        super().__init__(message, status_code=503, code="gemini_not_configured")


class GeminiAuthError(GeminiIntegrationError):
    def __init__(self, message: str = "Invalid GEMINI_API_KEY or unauthorized Gemini API access.") -> None:
        super().__init__(message, status_code=401, code="gemini_invalid_api_key")


class GeminiRateLimitError(GeminiIntegrationError):
    def __init__(self, message: str = "Gemini API rate limit or quota exceeded. Please retry shortly.") -> None:
        super().__init__(message, status_code=429, code="gemini_rate_limited")


class GeminiCancelledError(GeminiIntegrationError):
    def __init__(self, message: str = "Gemini generation was stopped by the user.") -> None:
        super().__init__(message, status_code=499, code="gemini_cancelled")


@dataclass
class TokenUsageStats:
    prompt_tokens: int = 0
    candidates_tokens: int = 0
    total_tokens: int = 0
    requests_count: int = 0

    def add(self, prompt: int, candidates: int, total: int) -> None:
        self.prompt_tokens += max(0, int(prompt or 0))
        self.candidates_tokens += max(0, int(candidates or 0))
        self.total_tokens += max(0, int(total or 0))
        self.requests_count += 1


# Per-user usage tracker (never mixes usage across users)
_usage_by_user: Dict[str, TokenUsageStats] = {}


def get_user_usage(user_id: str) -> TokenUsageStats:
    return _usage_by_user.setdefault(str(user_id), TokenUsageStats())


def _redact_key(text: str) -> str:
    key = (settings.GEMINI_API_KEY or "").strip()
    if key and key in text:
        text = text.replace(key, "[REDACTED]")
    return text[:400]


def _classify_api_error(exc: Exception) -> GeminiIntegrationError:
    if isinstance(exc, GeminiIntegrationError):
        return exc
    if isinstance(exc, asyncio.TimeoutError):
        return GeminiIntegrationError(
            f"Gemini request timed out after {settings.GEMINI_TIMEOUT_SECONDS}s.",
            status_code=504,
            code="gemini_timeout",
        )
    if isinstance(exc, genai_errors.APIError):
        code_num = getattr(exc, "code", None)
        msg = _redact_key(str(exc))
        lower = msg.lower()
        if code_num in (401, 403) or "api_key_invalid" in lower or "api key not valid" in lower:
            return GeminiAuthError("Invalid GEMINI_API_KEY. Verify your Google Gemini API key in backend .env.")
        if code_num == 429 or "resource_exhausted" in lower or "quota" in lower:
            return GeminiRateLimitError("Gemini API quota or rate limit exceeded (429). Retry after a brief pause.")
        if code_num == 400 and ("api key" in lower or ("invalid" in lower and "key" in lower)):
            return GeminiAuthError("Invalid GEMINI_API_KEY. Verify your Google Gemini API key in backend .env.")
        return GeminiIntegrationError(f"Gemini API error ({code_num}): {msg}", status_code=502, code="gemini_api_error")
    msg = _redact_key(f"Gemini request failed: {type(exc).__name__}: {exc}")
    lower = msg.lower()
    if "api_key_invalid" in lower or "api key not valid" in lower or "401" in lower:
        return GeminiAuthError("Invalid GEMINI_API_KEY. Verify your Google Gemini API key in backend .env.")
    if "429" in lower or "resource_exhausted" in lower or "quota" in lower:
        return GeminiRateLimitError("Gemini API quota or rate limit exceeded (429). Retry after a brief pause.")
    return GeminiIntegrationError(msg)


def build_gemini_client() -> genai.Client:
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise GeminiConfigError()
    return genai.Client(api_key=api_key)


def _record_usage(user_id: str, response: Any) -> Dict[str, int]:
    meta = getattr(response, "usage_metadata", None)
    p = getattr(meta, "prompt_token_count", 0) or 0
    c = getattr(meta, "candidates_token_count", 0) or 0
    t = getattr(meta, "total_token_count", 0) or (p + c)
    get_user_usage(user_id).add(p, c, t)
    return {"prompt_tokens": int(p), "candidates_tokens": int(c), "total_tokens": int(t)}


async def generate_with_gemini(
    *,
    user_id: str,
    contents: Any,
    system_instruction: Optional[str] = None,
    tools: Optional[List[Any]] = None,
    response_mime_type: Optional[str] = None,
    cancel_event: Optional[asyncio.Event] = None,
    max_retries: int = 2,
) -> tuple[Any, Dict[str, int]]:
    """
    Execute a non-streaming Gemini request with bounded transient backoff (429/503 only),
    timeout enforcement, cancellation check, and token usage tracking.
    """
    client = build_gemini_client()
    model_name = settings.effective_gemini_model
    config = genai_types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=tools,
        response_mime_type=response_mime_type,
        temperature=0.2,
    )

    last_err: Optional[GeminiIntegrationError] = None
    for attempt in range(max_retries + 1):
        if cancel_event and cancel_event.is_set():
            raise GeminiCancelledError()
        try:
            resp = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=model_name,
                    contents=contents,
                    config=config,
                ),
                timeout=float(settings.GEMINI_TIMEOUT_SECONDS),
            )
            usage = _record_usage(user_id, resp)
            return resp, usage
        except Exception as exc:
            classified = _classify_api_error(exc)
            last_err = classified
            # Only retry transient 429/503 up to max_retries; never retry auth errors
            if classified.code == "gemini_rate_limited" and attempt < max_retries:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            raise classified from exc
    assert last_err is not None
    raise last_err


async def stream_with_gemini(
    *,
    user_id: str,
    contents: Any,
    system_instruction: Optional[str] = None,
    cancel_event: Optional[asyncio.Event] = None,
) -> AsyncIterator[Dict[str, Any]]:
    """
    Stream text chunks progressively from Gemini Developer API using `generate_content_stream`.
    Yields {"type": "delta", "text": ...} and final {"type": "usage", "usage": ...}.
    """
    client = build_gemini_client()
    model_name = settings.effective_gemini_model
    config = genai_types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=0.2,
    )

    queue: asyncio.Queue[Any] = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def _worker() -> None:
        last_resp = None
        try:
            for chunk in client.models.generate_content_stream(
                model=model_name,
                contents=contents,
                config=config,
            ):
                if cancel_event and cancel_event.is_set():
                    loop.call_soon_threadsafe(queue.put_nowait, ("cancelled", None))
                    return
                last_resp = chunk
                txt = getattr(chunk, "text", None)
                if txt:
                    loop.call_soon_threadsafe(queue.put_nowait, ("delta", txt))
            usage = _record_usage(user_id, last_resp) if last_resp is not None else {"prompt_tokens": 0, "candidates_tokens": 0, "total_tokens": 0}
            loop.call_soon_threadsafe(queue.put_nowait, ("done", usage))
        except Exception as exc:
            loop.call_soon_threadsafe(queue.put_nowait, ("error", _classify_api_error(exc)))

    worker_task = asyncio.create_task(asyncio.to_thread(_worker))
    try:
        while True:
            if cancel_event and cancel_event.is_set():
                raise GeminiCancelledError()
            kind, payload = await asyncio.wait_for(queue.get(), timeout=float(settings.GEMINI_TIMEOUT_SECONDS))
            if kind == "delta":
                yield {"type": "delta", "text": payload}
            elif kind == "done":
                yield {"type": "usage", "usage": payload}
                break
            elif kind == "cancelled":
                raise GeminiCancelledError()
            elif kind == "error":
                raise payload
    finally:
        if not worker_task.done():
            worker_task.cancel()
