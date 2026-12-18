"""Text-to-speech provider interface and implementations.

Providers:
- WebSpeechTTS: client-side browser SpeechSynthesis (default, zero-credential).
- IndicTTS: local neural TTS via AI4Bharat Indic-TTS (lazy-loaded).

Provider selection is based on VAANI_TTS_PROVIDER environment variable
and per-language capability. Falls back to browser SpeechSynthesis if
neural TTS fails. Never fabricates native-language TTS when the fallback
voice is unavailable.

The synthesize_text() result carries audio bytes, MIME type, provider,
and client_side flag so the frontend can play audio or use browser
speechSynthesis appropriately.
"""

from __future__ import annotations

import time
from typing import Any

from ..config.settings import settings
from .language_registry import registry
from .providers.browser_fallback import WebSpeechTTS
from .providers.indic_tts import IndicTTS
from .providers.base import TTSResult as ProviderTTSResult, TTSProvider

_PROVIDER: TTSProvider | None = None
_PROVIDER_NAME: str = "webspeech"


def _build_provider() -> TTSProvider:
    provider = settings.tts_provider.lower()
    if provider == "indic_tts":
        return IndicTTS(
            model_dir=settings.indic_tts_model_dir,
            device="cpu",
        )
    return WebSpeechTTS()


def get_tts_provider() -> TTSProvider:
    global _PROVIDER, _PROVIDER_NAME
    if _PROVIDER is None:
        _PROVIDER = _build_provider()
        _PROVIDER_NAME = settings.tts_provider.lower()
    return _PROVIDER


def reset_provider() -> None:
    """Reset the cached provider (useful in tests)."""
    global _PROVIDER, _PROVIDER_NAME
    _PROVIDER = None
    _PROVIDER_NAME = "webspeech"


async def synthesize_text(text: str, language: str) -> dict[str, Any]:
    """Synthesize text to speech using the configured TTS provider.

    Falls back to WebSpeech (client-side) if the neural provider fails,
    unless WebSpeech is the only configured provider.
    """
    start = time.perf_counter()
    provider = get_tts_provider()

    if not text or not text.strip():
        return {
            "ok": False,
            "audio": b"",
            "format": "client",
            "provider": _PROVIDER_NAME,
            "client_side": True,
            "error": "Empty text.",
            "processing_seconds": time.perf_counter() - start,
        }

    try:
        result: ProviderTTSResult = await provider.synthesize(text.strip(), language)
    except RuntimeError as exc:
        # Neural provider not configured - fall back to client-side WebSpeech
        return {
            "ok": True,
            "audio": b"",
            "format": "client",
            "provider": "webspeech",
            "client_side": True,
            "processing_seconds": time.perf_counter() - start,
            "language": language,
            "error": str(exc),
            "raw": {"fallback": "webspeech"},
        }
    except Exception as exc:
        # Neural provider error - try browser fallback
        fallback_provider = _PROVIDER_NAME
        result = None
        if _PROVIDER_NAME != "webspeech":
            try:
                browser = WebSpeechTTS()
                fb = await browser.synthesize(text.strip(), language)
                fallback_provider = "webspeech"
                result = fb
            except Exception:  # noqa: BLE001
                pass
        if result is None:
            return {
                "ok": False,
                "audio": b"",
                "format": "client",
                "provider": fallback_provider,
                "client_side": True,
                "processing_seconds": time.perf_counter() - start,
                "language": language,
                "error": f"TTS unavailable: {exc}",
                "raw": {"fallback": "webspeech"},
            }
        return {
            "ok": result.ok,
            "audio": result.audio,
            "format": result.format,
            "provider": fallback_provider,
            "client_side": result.client_side,
            "processing_seconds": time.perf_counter() - start,
            "language": language,
            "error": result.error,
            "raw": result.raw or {},
        }

    cap = registry.get(language)
    return {
        "ok": result.ok,
        "audio": result.audio,
        "format": result.format,
        "mime_type": result.mime_type,
        "provider": result.provider or _PROVIDER_NAME,
        "client_side": result.client_side,
        "processing_seconds": result.processing_seconds,
        "language": language,
        "script": cap.script if cap else "unknown",
        "error": result.error,
        "raw": result.raw or {},
    }


def get_tts_status() -> dict[str, Any]:
    """Public TTS provider status."""
    provider = get_tts_provider()
    return {
        "tts_provider": _PROVIDER_NAME,
        "tts_available": provider.is_available(),
        "tts_languages": registry.tts_languages(),
        "verified_languages": registry.verified_languages(),
    }
