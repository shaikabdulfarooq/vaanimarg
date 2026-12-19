"""Modular Text-to-Speech (TTS) provider interfaces, Sarvam Bulbul TTS, and fallback."""

from __future__ import annotations

import io
import os
import tempfile
from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Optional

from pydantic import BaseModel, Field

from app.services.language_registry import LanguageRegistry, get_language_registry
from app.services.sarvam_service import (
    SarvamService,
    SarvamServiceError,
    get_sarvam_service,
)


class TTSResult(BaseModel):
    """Normalized synthesized audio output from any TTS provider."""

    audio_bytes: bytes = Field(default=b"", description="Generated audio payload")
    audio_format: str = Field(default="wav", description="'wav' or 'mp3'")
    sample_rate_hz: int = Field(default=22050)
    language_code: str = Field(..., description="Language code used to speak")
    provider: str = Field(..., description="TTS provider identifier")
    fallback_used: bool = Field(
        default=False,
        description="True if a local/fallback voice engine was used",
    )
    error: Optional[str] = Field(default=None)


class TextToSpeechProvider(ABC):
    """Abstract base class so TTS providers (Sarvam Bulbul, Prototype, etc.) are swappable."""

    @abstractmethod
    def synthesize(
        self,
        text: str,
        language_code: str = "en",
        voice_id: str = "female",
        sample_rate_hz: int = 22050,
    ) -> TTSResult:
        """Convert response text into spoken audio bytes."""


class SarvamTTSProvider(TextToSpeechProvider):
    """Production Sarvam AI Bulbul Text-to-Speech provider."""

    def __init__(
        self,
        service: Optional[SarvamService] = None,
        registry: Optional[LanguageRegistry] = None,
    ) -> None:
        self._service = service or get_sarvam_service()
        self._registry = registry or get_language_registry()
        self.provider_name = "sarvam_bulbul_tts"

    def synthesize(
        self,
        text: str,
        language_code: str = "en",
        voice_id: str = "female",
        sample_rate_hz: int = 22050,
    ) -> TTSResult:
        if not text.strip():
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                sample_rate_hz=sample_rate_hz,
                language_code=language_code,
                provider=self.provider_name,
                error="Empty text cannot be synthesized.",
            )

        if not self._service.is_configured:
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                sample_rate_hz=sample_rate_hz,
                language_code=language_code,
                provider=self.provider_name,
                error="SARVAM_API_KEY is not configured.",
            )

        lang_cfg = self._registry.get(language_code)
        if lang_cfg and not lang_cfg.tts.available:
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                sample_rate_hz=sample_rate_hz,
                language_code=language_code,
                provider=self.provider_name,
                error=f"Sarvam Bulbul TTS is unavailable for '{lang_cfg.name}'.",
            )

        if not self._service.is_tts_supported(language_code):
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                sample_rate_hz=sample_rate_hz,
                language_code=language_code,
                provider=self.provider_name,
                error=f"Sarvam Bulbul TTS does not support language '{language_code}'.",
            )

        try:
            res = self._service.text_to_speech(
                text=text,
                language_code=language_code,
                speaker=voice_id,
                sample_rate_hz=sample_rate_hz,
                output_audio_codec="wav",
                pace=self._service._settings.sarvam_tts_pace,
            )
            return TTSResult(
                audio_bytes=res.audio_bytes,
                audio_format=res.audio_format,
                sample_rate_hz=res.sample_rate_hz,
                language_code=language_code,
                provider=self.provider_name,
                fallback_used=False,
            )
        except SarvamServiceError as exc:
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                sample_rate_hz=sample_rate_hz,
                language_code=language_code,
                provider=self.provider_name,
                error=exc.message,
            )
        except Exception as exc:
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                sample_rate_hz=sample_rate_hz,
                language_code=language_code,
                provider=self.provider_name,
                error=f"Sarvam TTS unexpected error: {exc}",
            )


class PrototypeTTSProvider(TextToSpeechProvider):
    """Local/offline TTS fallback using gTTS with pyttsx3 offline fallback."""

    def __init__(self) -> None:
        self.provider_name = "prototype_gtts"

    def _synthesize_gtts(self, text: str, language_code: str) -> Optional[TTSResult]:
        try:
            from gtts import gTTS
            from gtts.lang import tts_langs
        except ImportError:
            return None

        code = language_code.lower()
        try:
            supported = tts_langs()
        except Exception:
            supported = {"en", "hi", "te", "ta", "kn", "ml", "bn", "mr", "gu", "pa", "ur", "ne"}

        if code not in supported:
            return None

        try:
            buf = io.BytesIO()
            tts = gTTS(text=text, lang=code, slow=False)
            tts.write_to_fp(buf)
            return TTSResult(
                audio_bytes=buf.getvalue(),
                audio_format="mp3",
                sample_rate_hz=24000,
                language_code=code,
                provider="prototype_gtts",
                fallback_used=False,
            )
        except Exception:
            return None

    def _synthesize_pyttsx3(self, text: str, language_code: str) -> TTSResult:
        try:
            import pyttsx3
        except ImportError as exc:
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                language_code=language_code,
                provider="prototype_none",
                fallback_used=True,
                error=f"No TTS engine available: {exc}",
            )

        tmp_path = ""
        try:
            engine = pyttsx3.init()
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name
            engine.save_to_file(text, tmp_path)
            engine.runAndWait()
            with open(tmp_path, "rb") as f:
                data = f.read()
            return TTSResult(
                audio_bytes=data,
                audio_format="wav",
                sample_rate_hz=22050,
                language_code=language_code,
                provider="prototype_pyttsx3",
                fallback_used=True,
            )
        except Exception as exc:
            return TTSResult(
                audio_bytes=b"",
                audio_format="wav",
                language_code=language_code,
                provider="prototype_pyttsx3",
                fallback_used=True,
                error=f"Offline TTS synthesis failed: {exc}",
            )
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def synthesize(
        self,
        text: str,
        language_code: str = "en",
        voice_id: str = "female",
        sample_rate_hz: int = 22050,
    ) -> TTSResult:
        if not text.strip():
            return TTSResult(
                audio_bytes=b"",
                audio_format="mp3",
                language_code=language_code,
                provider="prototype_tts",
                error="Empty text cannot be synthesized.",
            )

        gtts_result = self._synthesize_gtts(text, language_code)
        if gtts_result is not None and gtts_result.audio_bytes:
            return gtts_result

        return self._synthesize_pyttsx3(text, language_code)


class CompositeTTSProvider(TextToSpeechProvider):
    """Uses Sarvam Bulbul TTS when configured & supported, falling back cleanly."""

    def __init__(
        self,
        primary: Optional[SarvamTTSProvider] = None,
        fallback: Optional[TextToSpeechProvider] = None,
    ) -> None:
        self._primary = primary or SarvamTTSProvider()
        self._fallback = fallback or PrototypeTTSProvider()

    def synthesize(
        self,
        text: str,
        language_code: str = "en",
        voice_id: str = "female",
        sample_rate_hz: int = 22050,
    ) -> TTSResult:
        if self._primary._service.is_configured:
            primary_res = self._primary.synthesize(
                text=text,
                language_code=language_code,
                voice_id=voice_id,
                sample_rate_hz=sample_rate_hz,
            )
            if primary_res.audio_bytes:
                return primary_res
            if primary_res.error and "rejected the subscription key" in primary_res.error:
                return primary_res
        return self._fallback.synthesize(
            text=text,
            language_code=language_code,
            voice_id=voice_id,
            sample_rate_hz=sample_rate_hz,
        )


class MockTTSProvider(TextToSpeechProvider):
    """Deterministic TTS provider for offline unit & API tests."""

    def synthesize(
        self,
        text: str,
        language_code: str = "en",
        voice_id: str = "female",
        sample_rate_hz: int = 22050,
    ) -> TTSResult:
        return TTSResult(
            audio_bytes=f"MOCK_AUDIO:{language_code}:{text}".encode("utf-8"),
            audio_format="wav",
            sample_rate_hz=sample_rate_hz,
            language_code=language_code,
            provider="mock_tts",
            fallback_used=False,
        )


@lru_cache
def get_tts_provider() -> TextToSpeechProvider:
    """Return a cached TTS provider (prefers Sarvam Bulbul when configured)."""
    return CompositeTTSProvider()
