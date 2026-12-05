"""
CodeSync Backend Main Application
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.core.security_middleware import RateLimitMiddleware, SecurityHeadersMiddleware
from app.db.database import engine, Base
import app.models  # noqa: F401
from app.api.routes.auth import router as auth_router
from app.api.routes.projects import router as projects_router
from app.api.routes.files import router as files_router
from app.api.routes.invitations import router as invitations_router
from app.api.routes.debug import router as debug_router
from app.api.routes.runs import router as runs_router, ws_router as runs_ws_router
from app.api.routes.github import router as github_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.admin_email import router as admin_email_router
from app.api.routes.ws import router as ws_router
from app.api.routes.ai_routes import router as ai_router, ws_router as ai_ws_router
from app.integrations.email import email_integrations_router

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
    logger.info(
        "SMTP env presence: %s | configured=%s",
        settings.smtp_env_presence(),
        settings.is_smtp_configured,
    )
    logger.info(
        "Gemini AI configured=%s | model=%s",
        settings.is_gemini_configured,
        settings.effective_gemini_model,
    )
    yield
    await engine.dispose()
    logger.info("Database connection closed.")


app = FastAPI(
    title="CodeSync API",
    description="Real-Time Collaborative Cloud IDE Backend with Synchronized Debugging",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys([settings.effective_frontend_url, settings.FRONTEND_ORIGIN, "http://localhost:5173", "http://127.0.0.1:5173"])),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-GitHub-Token"],
)
app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "error_code": f"http_{exc.status_code}",
            "status_code": exc.status_code,
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(p) for p in first.get("loc", []))
    msg = first.get("msg", "Invalid request input.")
    detail = f"{loc}: {msg}" if loc else msg
    safe_errors = jsonable_encoder(
        exc.errors(),
        custom_encoder={Exception: lambda e: str(e)},
    )
    return JSONResponse(
        status_code=422,
        content={
            "detail": detail,
            "error_code": "validation_error",
            "status_code": 422,
            "errors": safe_errors,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error. Please try again later.",
            "error_code": "internal_server_error",
            "status_code": 500,
        },
    )

app.include_router(auth_router, prefix="/api")
app.include_router(projects_router, prefix="/api")
app.include_router(files_router, prefix="/api")
app.include_router(invitations_router, prefix="/api")
app.include_router(debug_router, prefix="/api")
app.include_router(runs_router, prefix="/api")
app.include_router(github_router, prefix="/api")
app.include_router(notifications_router, prefix="/api")
app.include_router(admin_email_router, prefix="/api")
app.include_router(email_integrations_router, prefix="/api")
app.include_router(ai_router, prefix="/api")
app.include_router(runs_ws_router)
app.include_router(ws_router)
app.include_router(ai_ws_router)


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
