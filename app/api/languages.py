"""Language registry, Sarvam capability verification, and voice-selection endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.models.language import (
    LanguageConfig,
    LanguageResolutionRequest,
    LanguageResolutionResponse,
    LanguageSummary,
)
from app.services.language_registry import LanguageRegistry, get_language_registry
from app.services.sarvam_service import SarvamService, get_sarvam_service

router = APIRouter(prefix="/api/v1/languages", tags=["Languages"])


@router.get(
    "",
    response_model=list[LanguageSummary],
    summary="List all configured Indian languages and Sarvam speech capabilities",
)
def list_languages(
    voice_ready_only: bool = Query(
        default=False,
        description="If true, return only languages with both ASR and TTS available.",
    ),
    registry: LanguageRegistry = Depends(get_language_registry),
) -> list[LanguageSummary]:
    """Return summaries of all registered languages and their ASR/TTS status."""
    return registry.list_summaries(voice_ready_only=voice_ready_only)


@router.get(
    "/{code}",
    response_model=LanguageConfig,
    summary="Get full capability details for one language",
)
def get_language(
    code: str,
    registry: LanguageRegistry = Depends(get_language_registry),
) -> LanguageConfig:
    """Look up a single language by ISO code (e.g., 'te') or Sarvam BCP-47 code."""
    language = registry.get(code)
    if language is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Language '{code}' is not registered in VaaniMarg.",
        )
    return language


@router.post(
    "/resolve",
    response_model=LanguageResolutionResponse,
    summary="Resolve a caller's spoken language preference",
)
def resolve_language(
    payload: LanguageResolutionRequest,
    registry: LanguageRegistry = Depends(get_language_registry),
) -> LanguageResolutionResponse:
    """Identify the requested language from natural speech without random guessing."""
    return registry.resolve_spoken_language(payload.utterance)


@router.post(
    "/verify-sarvam",
    summary="Verify Sarvam AI connectivity and supported ASR/TTS language capabilities",
)
def verify_sarvam_capabilities(
    registry: LanguageRegistry = Depends(get_language_registry),
    sarvam: SarvamService = Depends(get_sarvam_service),
) -> dict:
    """Verify SARVAM_API_KEY via a live TTS test and sync registry verified flags."""
    report = sarvam.verify_connection()
    if report.get("verified"):
        for lang in registry.list_all():
            lang.asr.verified_live = True
            lang.tts.verified_live = sarvam.is_tts_supported(lang.code)
            registry.upsert(lang)
    return report


@router.post(
    "/reload",
    summary="Reload the language registry from disk",
)
def reload_languages(
    registry: LanguageRegistry = Depends(get_language_registry),
) -> dict:
    """Reload `app/data/languages.json` without restarting the server."""
    registry.reload()
    return {
        "status": "reloaded",
        "total_registered": registry.count(),
    }
