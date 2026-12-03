"""
CodeSync Backend Main Application
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.db.database import engine, Base
import app.models  # noqa: F401
from app.api.routes.auth import router as auth_router
from app.api.routes.projects import router as projects_router
from app.api.routes.files import router as files_router
from app.api.routes.invitations import router as invitations_router
from app.api.routes.debug import router as debug_router
from app.api.routes.runs import router as runs_router, ws_router as runs_ws_router
from app.api.routes.github import router as github_router
from app.api.routes.ws import router as ws_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("codesync")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Successfully connected to PostgreSQL database.")
    except Exception as e:
        logger.error(f"Failed to connect to database: {e}")
    yield
    await engine.dispose()
    logger.info("Database connection closed.")


app = FastAPI(
    title="CodeSync API",
    description="Real-Time Collaborative Cloud IDE Backend with Synchronized Debugging",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api")
app.include_router(projects_router, prefix="/api")
app.include_router(files_router, prefix="/api")
app.include_router(invitations_router, prefix="/api")
app.include_router(debug_router, prefix="/api")
app.include_router(runs_router, prefix="/api")
app.include_router(github_router, prefix="/api")
app.include_router(runs_ws_router)
app.include_router(ws_router)


@app.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint to verify backend status."""
    return {
        "status": "ok",
        "app": "CodeSync",
        "version": "1.0.0",
        "environment": settings.EXECUTION_MODE,
    }


@app.get("/", tags=["System"])
async def root():
    return {
        "message": "Welcome to CodeSync API. Visit /docs for Swagger documentation.",
        "docs_url": "/docs",
    }
