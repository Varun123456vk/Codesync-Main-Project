"""
Symmetric token encryption and OAuth cryptographic helpers for CodeSync Email Integrations.
Never stores or logs plaintext OAuth access or refresh tokens.
"""
import base64
import hashlib
import secrets
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status

from app.core.config import settings


def _build_fernet(raw_key: str) -> Fernet:
    cleaned = raw_key.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "EMAIL_TOKEN_ENCRYPTION_KEY is not configured on the backend. "
                "Configure a Fernet key in environment variables before connecting email accounts."
            ),
        )
    # Accept valid 44-char URL-safe base64 Fernet keys directly, or deterministically
    # derive a 32-byte Fernet key from a configured secret >= 32 characters.
    try:
        return Fernet(cleaned.encode("utf-8"))
    except Exception:
        if len(cleaned) < 32:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="EMAIL_TOKEN_ENCRYPTION_KEY must be a valid Fernet key or at least 32 characters long.",
            )
        digest = hashlib.sha256(cleaned.encode("utf-8")).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


@lru_cache(maxsize=4)
def _cached_fernet(raw_key: str) -> Fernet:
    return _build_fernet(raw_key)


def get_fernet() -> Fernet:
    return _cached_fernet(settings.EMAIL_TOKEN_ENCRYPTION_KEY or "")


def encrypt_token(plaintext: str) -> str:
    """Encrypt an OAuth token or PKCE verifier using backend Fernet key."""
    if not plaintext:
        raise ValueError("Cannot encrypt empty secret value")
    return get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_token(ciphertext: str) -> str:
    """Decrypt an OAuth token previously encrypted by encrypt_token."""
    try:
        return get_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Stored email credentials could not be decrypted. Please reconnect your email account.",
        ) from exc


def hash_oauth_state(raw_state: str) -> str:
    return hashlib.sha256(raw_state.encode("utf-8")).hexdigest()


def generate_pkce_pair() -> tuple[str, str]:
    """Return `(code_verifier, code_challenge)` using RFC 7636 S256."""
    verifier = secrets.token_urlsafe(48)
    challenge_bytes = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(challenge_bytes).decode("ascii").rstrip("=")
    return verifier, challenge
