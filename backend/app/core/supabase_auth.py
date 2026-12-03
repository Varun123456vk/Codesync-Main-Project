"""
Supabase JWT Verification via JWKS (with key-rotation caching) and HS256 fallback.
Never decodes or trusts claims without full cryptographic signature verification.
"""
import asyncio
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWK
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.models.invitation import Invitation
from app.models.project import Project
from app.models.user import MemberRole, ProjectMember, User

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class VerifiedSupabaseIdentity:
    supabase_user_id: UUID
    email: str
    full_name: str
    avatar_url: Optional[str] = None
    claims: Dict[str, Any] = None


class SupabaseJWKSCache:
    """Thread-safe async cache for Supabase JWKS keys with rotation refresh."""

    def __init__(self, ttl_seconds: int = 300) -> None:
        self.ttl_seconds = ttl_seconds
        self._keys_by_kid: Dict[str, Dict[str, Any]] = {}
        self._fetched_at: float = 0.0
        self._lock = asyncio.Lock()

    def clear(self) -> None:
        self._keys_by_kid = {}
        self._fetched_at = 0.0

    def set_keys_for_test(self, jwks_payload: Dict[str, Any]) -> None:
        self._keys_by_kid = {
            k["kid"]: k for k in jwks_payload.get("keys", []) if "kid" in k
        }
        self._fetched_at = time.monotonic()

    async def get_signing_key(self, kid: str, jwks_url: str, force_refresh: bool = False) -> Dict[str, Any]:
        now = time.monotonic()
        if not force_refresh and kid in self._keys_by_kid and (now - self._fetched_at) < self.ttl_seconds:
            return self._keys_by_kid[kid]

        async with self._lock:
            now = time.monotonic()
            if not force_refresh and kid in self._keys_by_kid and (now - self._fetched_at) < self.ttl_seconds:
                return self._keys_by_kid[kid]

            if not jwks_url:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Supabase JWKS URL is not configured on the backend.",
                )

            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(jwks_url)
                    resp.raise_for_status()
                    data = resp.json()
            except httpx.HTTPError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Unable to fetch Supabase JWKS keys: {exc}",
                )

            keys = {k["kid"]: k for k in data.get("keys", []) if "kid" in k}
            self._keys_by_kid = keys
            self._fetched_at = time.monotonic()

            if kid not in self._keys_by_kid:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token signing key ID (kid) not found in Supabase JWKS.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return self._keys_by_kid[kid]


jwks_cache = SupabaseJWKSCache()


async def verify_supabase_token(token: str) -> VerifiedSupabaseIdentity:
    """
    Verify a Supabase access token using JWKS asymmetric public keys (RS256/ES256/EdDSA)
    or configured HS256 secret. Rejects invalid, expired, malformed, or wrong-issuer tokens.
    """
    if not token or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed JWT header.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    alg = header.get("alg", "")
    kid = header.get("kid")
    if not alg or alg.lower() == "none":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported JWT signing algorithm.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    issuer = settings.effective_issuer or None
    audience = settings.SUPABASE_AUDIENCE or "authenticated"
    decode_options = {
        "verify_signature": True,
        "verify_exp": True,
        "verify_aud": bool(audience),
        "verify_iss": bool(issuer),
        "require": ["sub", "exp"],
    }

    try:
        if alg.startswith(("RS", "ES", "PS", "Ed")):
            if not kid:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Asymmetric JWT missing key ID (kid).",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            jwks_url = settings.effective_jwks_url
            jwk_dict = await jwks_cache.get_signing_key(kid, jwks_url, force_refresh=False)
            signing_key = PyJWK.from_dict(jwk_dict).key
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=[alg],
                audience=audience,
                issuer=issuer,
                options=decode_options,
            )
        elif alg == "HS256":
            if not settings.SUPABASE_JWT_SECRET:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Symmetric HS256 JWT rejected: SUPABASE_JWT_SECRET not configured.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            claims = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience=audience,
                issuer=issuer,
                options=decode_options,
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Unsupported JWT algorithm: {alg}",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Supabase session token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidIssuerError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token issuer.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidAudienceError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token audience.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Supabase JWT: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    sub_raw = claims.get("sub")
    try:
        supabase_uid = UUID(str(sub_raw))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid subject UUID in token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_meta = claims.get("user_metadata") or {}
    email = claims.get("email") or user_meta.get("email") or f"{supabase_uid}@users.codesync.io"
    full_name = (
        user_meta.get("full_name")
        or user_meta.get("name")
        or email.split("@")[0]
    )
    avatar_url = user_meta.get("avatar_url") or user_meta.get("picture")

    return VerifiedSupabaseIdentity(
        supabase_user_id=supabase_uid,
        email=email,
        full_name=full_name,
        avatar_url=avatar_url,
        claims=claims,
    )


def _derive_username(email: str, full_name: str) -> str:
    base = (full_name or email.split("@")[0]).lower()
    cleaned = re.sub(r"[^a-z0-9_]", "_", base).strip("_") or "dev"
    return cleaned[:42]


async def provision_or_sync_user(
    identity: VerifiedSupabaseIdentity,
    db: AsyncSession,
) -> User:
    """
    Look up the application profile strictly by verified `supabase_user_id`,
    creating or syncing profile attributes without ever storing password hashes
    and without automatically merging distinct Supabase accounts by email.
    """
    res = await db.execute(
        select(User).where(User.supabase_user_id == identity.supabase_user_id)
    )
    user = res.scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if not user and identity.email:
        email_res = await db.execute(
            select(User).where(func.lower(User.email) == identity.email.lower())
        )
        existing_email_user = email_res.scalar_one_or_none()
        if existing_email_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "An account with this email already exists under another authentication "
                    "identity. Please sign in with your original provider or link your account explicitly."
                ),
            )

    if user:
        if identity.full_name and user.full_name != identity.full_name:
            user.full_name = identity.full_name
        if identity.email and user.email != identity.email:
            user.email = identity.email
        if identity.avatar_url and user.avatar_url != identity.avatar_url:
            user.avatar_url = identity.avatar_url
        user.status = "Online"
        user.last_active = now
        await _claim_pending_invitations(user, db, now)
        await db.commit()
        await db.refresh(user)
        return user

    base_username = _derive_username(identity.email, identity.full_name)
    candidate = base_username
    idx = 1
    while True:
        u_res = await db.execute(select(User).where(User.username == candidate))
        if not u_res.scalar_one_or_none():
            break
        idx += 1
        candidate = f"{base_username}_{idx}"

    new_user = User(
        supabase_user_id=identity.supabase_user_id,
        full_name=identity.full_name,
        email=identity.email,
        username=candidate,
        avatar_url=identity.avatar_url,
        status="Online",
        last_active=now,
    )
    db.add(new_user)
    await db.flush()

    await _claim_pending_invitations(new_user, db, now)
    await db.commit()
    await db.refresh(new_user)
    return new_user


async def _claim_pending_invitations(
    user: User,
    db: AsyncSession,
    now: datetime,
) -> None:
    """Attach pending project invitations matching the verified user email on sign-in."""
    if not user.email or user.email.endswith("@users.codesync.io"):
        return
    inv_res = await db.execute(
        select(Invitation).where(
            func.lower(Invitation.email) == user.email.lower(),
            Invitation.status == "pending",
            Invitation.project_id.isnot(None),
        )
    )
    pending_list = inv_res.scalars().all()
    for inv in pending_list:
        if inv.expires_at and inv.expires_at <= now:
            inv.status = "expired"
            continue
        proj_res = await db.execute(select(Project).where(Project.id == inv.project_id))
        proj = proj_res.scalar_one_or_none()
        if not proj:
            continue
        existing_mem = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == inv.project_id,
                ProjectMember.user_id == user.id,
            )
        )
        if not existing_mem.scalar_one_or_none() and proj.owner_id != user.id:
            assigned_role = (
                MemberRole.EDITOR if inv.role == MemberRole.OWNER else inv.role
            )
            db.add(
                ProjectMember(
                    project_id=inv.project_id,
                    user_id=user.id,
                    role=assigned_role,
                )
            )
            proj.visibility = "shared"
        inv.status = "accepted"


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """FastAPI dependency verifying the Supabase Bearer JWT and returning the PostgreSQL User profile."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    identity = await verify_supabase_token(credentials.credentials)
    return await provision_or_sync_user(identity, db)
