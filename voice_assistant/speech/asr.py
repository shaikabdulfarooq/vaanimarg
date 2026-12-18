"""Automatic speech recognition provider interface and implementations.

Providers:
- WebSpeechASR: client-side browser Web Speech API (default, zero-credential).
- IndicConformerASR: local neural ASR via AI4Bharat IndicConformer (lazy-loaded).

Provider selection is based on VAANI_ASR_PROVIDER environment variable
and per-language capability. Falls back to browser recognition if neural
ASR fails. Never silently changes the selected language.

The ASRResult returned carries transcript, language, confidence, provider,
and processing duration so the pipeline can make informed fallback
decisions.
"""

from __future__ import annotations

import time
from typing import Any

from .audio_utils import validate_audio
from ..config.settings import settings
from ..core.types import ASRResult as CoreASRResult
from .language_registry import registry
from .providers.browser_fallback import WebSpeechASR
from .providers.indicconformer import IndicConformerASR
from .providers.base import ASRResult as ProviderASRResult, ASRProvider

_PROVIDER: ASRProvider | None = None
_PROVIDER_NAME: str = "webspeech"


def _build_provider() -> ASRProvider:
    provider = settings.asr_provider.lower()
    if provider == "indicconformer":
        return IndicConformerASR(
            model_dir=settings.indicconformer_model_dir,
            device="cpu",
        )
    # bhashini / ai4bharat hosted providers are kept for future use;
    # they require credentials and URLs that are not set by default.
    return WebSpeechASR()


def get_asr_provider() -> ASRProvider:
    global _PROVIDER, _PROVIDER_NAME
    if _PROVIDER is None:
        _PROVIDER = _build_provider()
        _PROVIDER_NAME = settings.asr_provider.lower()
    return _PROVIDER


def reset_provider() -> None:
    """Reset the cached provider (useful in tests)."""
    global _PROVIDER, _PROVIDER_NAME
    _PROVIDER = None
    _PROVIDER_NAME = "webspeech"


async def transcribe_audio(
    audio_bytes: bytes,
    content_type: str = "audio/webm",
    language: str | None = None,
) -> CoreASRResult:
    """Transcribe audio bytes using the configured ASR provider.

    Falls back to WebSpeech (client-side) if the neural provider fails,
    unless WebSpeech is the only configured provider. Never silently
    changes the selected language.
    """
    start = time.perf_counter()
    provider = get_asr_provider()

    # Validate audio first
    validation = validate_audio(audio_bytes, content_type)
    if not validation.ok:
        return CoreASRResult(
            text="",
            language=language,
            provider=_PROVIDER_NAME,
            raw={
                "error": validation.error,
                "configured": bool(getattr(provider, "url", None)),
                "validation": validation.error,
            },
        )

    try:
        result: ProviderASRResult = await provider.transcribe(
            audio_bytes, content_type, language=language
        )
    except RuntimeError as exc:
        # Neural provider not configured - fall back to client-side WebSpeech
        return CoreASRResult(
            text="",
            language=language,
            provider=_PROVIDER_NAME,
            processing_seconds=time.perf_counter() - start,
            raw={
                "error": str(exc),
                "configured": False,
                "fallback": "webspeech",
            },
        )
    except Exception as exc:
        # Neural provider error - try browser fallback unless already browser
        fallback_text = ""
        fallback_provider = _PROVIDER_NAME
        if _PROVIDER_NAME != "webspeech":
            try:
                browser = WebSpeechASR()
                fb = await browser.transcribe(
                    audio_bytes, content_type, language=language
                )
                fallback_text = fb.text
                fallback_provider = "webspeech"
            except Exception:  # noqa: BLE001
                pass
        return CoreASRResult(
            text=fallback_text,
            language=language,
            provider=fallback_provider,
            processing_seconds=time.perf_counter() - start,
            raw={
                "error": f"ASR provider unavailable: {exc}",
                "configured": bool(getattr(provider, "url", None)),
                "fallback": fallback_provider,
            },
        )

    return CoreASRResult(
        text=result.text,
        language=result.language or language,
        confidence=result.confidence,
        provider=result.provider or _PROVIDER_NAME,
        processing_seconds=result.processing_seconds,
        raw=result.raw or {},
    )


def get_provider_status() -> dict[str, Any]:
    """Public provider status for /api/voice/config/public and /api/voice/languages."""
    provider = get_asr_provider()
    return {
        "asr_provider": _PROVIDER_NAME,
        "asr_available": provider.is_available(),
        "asr_languages": registry.asr_languages(),
        "tts_provider": settings.tts_provider,
        "supported_languages": settings.supported_languages,
        "default_language": settings.default_language,
        "verified_languages": registry.verified_languages(),
    }
