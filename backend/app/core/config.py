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

    # Server
    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000

    # Frontend
    FRONTEND_ORIGIN: str = "http://localhost:5173"

    # Execution
    EXECUTION_TIMEOUT_SECONDS: int = 10
    EXECUTION_MODE: str = "development"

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
