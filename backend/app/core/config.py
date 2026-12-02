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

    # JWT
    JWT_SECRET: str = "change-this-to-a-long-random-secret-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_MINUTES: int = 1440  # 24 hours

    # Server
    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000

    # Frontend
    FRONTEND_ORIGIN: str = "http://localhost:5173"

    # Yjs WebSocket
    YJS_WEBSOCKET_URL: str = "ws://localhost:4444"

    # Execution
    EXECUTION_TIMEOUT_SECONDS: int = 10
    EXECUTION_MODE: str = "development"

    model_config = {
        "env_file": str(Path(__file__).resolve().parent.parent.parent.parent / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
