"""API router package for VaaniMarg."""

from app.api.android import router as android_router
from app.api.dashboard import router as dashboard_router
from app.api.health import router as health_router
from app.api.languages import router as languages_router
from app.api.routes import router as routes_router
from app.api.sessions import router as sessions_router
from app.api.telephony import router as telephony_router

__all__ = [
    "android_router",
    "dashboard_router",
    "health_router",
    "languages_router",
    "routes_router",
    "sessions_router",
    "telephony_router",
]
