"""FastAPI entry point for the VaaniMarg AI Public Transportation Assistant."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.android import router as android_router
from app.api.dashboard import router as dashboard_router
from app.api.health import router as health_router
from app.api.languages import router as languages_router
from app.api.routes import router as routes_router
from app.api.sessions import router as sessions_router
from app.api.telephony import router as telephony_router
from app.config import get_settings
from app.database.db import init_db
from app.telephony.websocket_handler import prewarm_opening_greeting

logger = logging.getLogger("vaanimarg")


def _configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    _configure_logging(settings.log_level)
    init_db()
    logger.info("VaaniMarg backend started (env=%s)", settings.app_env)
    prewarm_task = None
    if settings.sarvam_configured:
        prewarm_task = asyncio.create_task(prewarm_opening_greeting(sample_rate=8000))
    yield
    if prewarm_task and not prewarm_task.done():
        prewarm_task.cancel()
    logger.info("VaaniMarg backend shutting down cleanly")


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Multilingual AI voice-first public transportation assistant for India "
            "(Language Registry, Voice Selection, Sarvam AI ASR/TTS, Gemini NLU, "
            "Geographical Routing, Exotel Telephony, Agent Dashboard, and Android Client)."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error. Please try again later."},
        )

    application.include_router(health_router)
    application.include_router(languages_router)
    application.include_router(sessions_router)
    application.include_router(routes_router)
    application.include_router(telephony_router)
    application.include_router(dashboard_router)
    application.include_router(android_router)

    @application.get("/", tags=["Root"], summary="Welcome endpoint")
    def root() -> dict:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "greeting": (
                "Welcome to VaaniMarg! Which language would you like to speak? "
                "Please tell me your language."
            ),
            "docs": "/docs",
            "health": "/health",
            "dashboard": "/dashboard",
            "languages": "/api/v1/languages",
            "sessions": "/api/v1/sessions",
            "routes": "/api/v1/routes/plan",
        }

    return application


app = create_app()
