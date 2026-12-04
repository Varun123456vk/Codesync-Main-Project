"""
CodeSync Backend Configuration
Loads settings from environment variables / .env file.
"""
from pathlib import Path
from pydantic_settings import BaseSettings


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

    # Execution
    EXECUTION_TIMEOUT_SECONDS: int = 10
    EXECUTION_MODE: str = "development"

    # Rate Limiting (per client IP per 60s window)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_PER_MINUTE: int = 240
    RATE_LIMIT_AUTH_PER_MINUTE: int = 90
    RATE_LIMIT_EXEC_PER_MINUTE: int = 60
    RATE_LIMIT_INVITE_PER_MINUTE: int = 30

    # Optional Email delivery providers (Resend HTTPS API and/or SMTP)
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = ""
    RESEND_WEBHOOK_SECRET: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@codesync.io"
    ONLINE_PRESENCE_TTL_SECONDS: int = 90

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
        "env_file": str(Path(__file__).resolve().parent.parent.parent.parent / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
