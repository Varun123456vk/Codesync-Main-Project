"""
CodeSync Backend Configuration
Loads settings from environment variables / .env file.
"""
from pathlib import Path
from pydantic_settings import BaseSettings


_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_PROJECT_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from .env file."""

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:codesync123@localhost:5432/codesync"

    # Supabase Auth Verification
    SUPABASE_URL: str = ""
    SUPABASE_ISSUER: str = ""
    SUPABASE_JWKS_URL: str = ""
    SUPABASE_AUDIENCE: str = "authenticated"
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    # Server
    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000

    # Frontend & Backend Public URLs
    FRONTEND_ORIGIN: str = "http://localhost:5173"
    FRONTEND_URL: str = ""
    BACKEND_URL: str = ""

    # Personal Email Integrations (Google Gmail OAuth 2.0 & Microsoft Outlook Graph OAuth 2.0)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""
    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    MICROSOFT_TENANT_ID: str = "common"
    MICROSOFT_REDIRECT_URI: str = ""
    EMAIL_TOKEN_ENCRYPTION_KEY: str = ""

    # GitHub OAuth 2.0 Integration (Backend Only)
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = ""

    # Execution
    EXECUTION_TIMEOUT_SECONDS: int = 10
    EXECUTION_MODE: str = "development"

    # Rate Limiting (per client IP per 60s window)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_PER_MINUTE: int = 240
    RATE_LIMIT_AUTH_PER_MINUTE: int = 90
    RATE_LIMIT_EXEC_PER_MINUTE: int = 60
    RATE_LIMIT_INVITE_PER_MINUTE: int = 30

    # Official Gmail SMTP Delivery (FastAPI Backend Only)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "codesync.workspace@gmail.com"
    SMTP_FROM_NAME: str = "CodeSync Team"
    SMTP_USE_TLS: bool = True
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = ""
    RESEND_WEBHOOK_SECRET: str = ""
    ONLINE_PRESENCE_TTL_SECONDS: int = 90

    # Google Gemini API (FastAPI Backend Only)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: int = 90
    GEMINI_MAX_CONTEXT_CHARS: int = 120000

    @property
    def effective_frontend_url(self) -> str:
        return (self.FRONTEND_URL or self.FRONTEND_ORIGIN or "http://localhost:5173").rstrip("/")

    @property
    def effective_backend_url(self) -> str:
        if self.BACKEND_URL:
            return self.BACKEND_URL.rstrip("/")
        return f"http://{self.BACKEND_HOST}:{self.BACKEND_PORT}"

    @property
    def effective_google_redirect_uri(self) -> str:
        return self.GOOGLE_REDIRECT_URI or f"{self.effective_backend_url}/api/integrations/email/gmail/callback"

    @property
    def effective_microsoft_redirect_uri(self) -> str:
        return self.MICROSOFT_REDIRECT_URI or f"{self.effective_backend_url}/api/integrations/email/outlook/callback"

    @property
    def effective_github_redirect_uri(self) -> str:
        return self.GITHUB_REDIRECT_URI or f"{self.effective_backend_url}/api/integrations/github/oauth/callback"

    @property
    def effective_smtp_username(self) -> str:
        return (self.SMTP_USERNAME or self.SMTP_USER or "").strip()

    @property
    def effective_smtp_from_email(self) -> str:
        return (
            self.SMTP_FROM_EMAIL
            or self.effective_smtp_username
            or "codesync.workspace@gmail.com"
        ).strip()

    def smtp_env_presence(self) -> dict[str, bool]:
        """Return safe boolean presence flags for required SMTP settings (never exposes values)."""
        return {
            "SMTP_HOST": bool((self.SMTP_HOST or "").strip()),
            "SMTP_PORT": bool(self.SMTP_PORT),
            "SMTP_USERNAME": bool(self.effective_smtp_username),
            "SMTP_PASSWORD": bool((self.SMTP_PASSWORD or "").strip()),
            "SMTP_FROM_EMAIL": bool(self.effective_smtp_from_email),
            "SMTP_USE_TLS": self.SMTP_USE_TLS is not None,
        }

    @property
    def is_smtp_configured(self) -> bool:
        return bool(
            (self.SMTP_HOST or "").strip()
            and self.effective_smtp_username
            and (self.SMTP_PASSWORD or "").strip()
            and self.effective_smtp_from_email
        )

    @property
    def is_gemini_configured(self) -> bool:
        return bool((self.GEMINI_API_KEY or "").strip())

    @property
    def effective_gemini_model(self) -> str:
        return (self.GEMINI_MODEL or "gemini-2.5-flash").strip()

    @property
    def effective_issuer(self) -> str:
        if self.SUPABASE_ISSUER:
            return self.SUPABASE_ISSUER.rstrip("/")
        if self.SUPABASE_URL:
            return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1"
        return ""

    @property
    def effective_jwks_url(self) -> str:
        if self.SUPABASE_JWKS_URL:
            return self.SUPABASE_JWKS_URL
        if self.SUPABASE_URL:
            return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""

    model_config = {
        "env_file": (
            str(_PROJECT_ROOT / ".env"),
            str(_BACKEND_DIR / ".env"),
        ),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
