"""Health and readiness endpoints for VaaniMarg."""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.services.language_registry import LanguageRegistry, get_language_registry

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Check backend health and configuration status")
def health_check(
    settings: Settings = Depends(get_settings),
    registry: LanguageRegistry = Depends(get_language_registry),
) -> dict:
    """Return service status, language counts, and integration readiness."""
    voice_ready_count = len(registry.list_all(voice_ready_only=True))
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "languages": {
            "total_registered": registry.count(),
            "fully_voice_supported": voice_ready_count,
        },
        "integrations_configured": {
            "sarvam": settings.sarvam_configured,
            "gemini": settings.gemini_configured,
            "geo_api": settings.geo_api_configured,
            "exotel": settings.exotel_configured,
            "use_mock_geo_data": settings.use_mock_geo_data,
        },
    }
