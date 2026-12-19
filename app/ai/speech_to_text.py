"""Modular Speech-to-Text (ASR) provider interfaces, Sarvam Saaras ASR, and fallback."""

from __future__ import annotations

import io
from abc import ABC, abstractmethod
from typing import Optional

from pydantic import BaseModel, Field

from app.services.language_registry import LanguageRegistry, get_language_registry
from app.services.sarvam_service import (
    SarvamService,
    SarvamServiceError,
    get_sarvam_service,
)

# Mapping from VaaniMarg language codes to Phase 2 local fallback locale tags
SPEECH_LOCALE_MAP: dict[str, str] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "te": "te-IN",
    "ta": "ta-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "bn": "bn-IN",
    "mr": "mr-IN",
    "gu": "gu-IN",
    "pa": "pa-IN",
    "or": "or-IN",
    "as": "as-IN",
    "ur": "ur-IN",
    "ne": "ne-NP",
}


class STTResult(BaseModel):
    """Normalized transcription output returned by any ASR provider."""

    text: str = Field(default="", description="Transcribed text from caller audio")
    detected_language: Optional[str] = Field(
        default=None, description="Language code used or detected by ASR"
    )
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    provider: str = Field(..., description="ASR provider identifier")
    error: Optional[str] = Field(
        default=None, description="Non-fatal recognition or network error message"
    )

    @property
    def has_speech(self) -> bool:
        return bool(self.text.strip())


class SpeechToTextProvider(ABC):
    """Abstract base class so ASR providers (Sarvam Saaras, Prototype, etc.) are swappable."""

    @abstractmethod
    def transcribe(
        self, audio_bytes: bytes, language_hint: Optional[str] = None
    ) -> STTResult:
        """Transcribe WAV audio bytes into text."""


class SarvamSTTProvider(SpeechToTextProvider):
    """Production Sarvam AI Saaras Speech-to-Text provider."""

    def __init__(
        self,
        service: Optional[SarvamService] = None,
        registry: Optional[LanguageRegistry] = None,
    ) -> None:
        self._service = service or get_sarvam_service()
        self._registry = registry or get_language_registry()
        self.provider_name = "sarvam_saaras_asr"

    def transcribe(
        self, audio_bytes: bytes, language_hint: Optional[str] = None
    ) -> STTResult:
        if not audio_bytes:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider=self.provider_name,
                error="Empty audio buffer received.",
            )

        if not self._service.is_configured:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider=self.provider_name,
                error="SARVAM_API_KEY is not configured.",
            )

        target_code = language_hint.lower() if language_hint else None
        if target_code:
            lang_cfg = self._registry.get(target_code)
            if lang_cfg and not lang_cfg.asr.available:
                return STTResult(
                    text="",
                    detected_language=target_code,
                    confidence=0.0,
                    provider=self.provider_name,
                    error=f"Sarvam ASR is unavailable for '{lang_cfg.name}'.",
                )
            sarvam_lang = lang_cfg.sarvam_asr_code if lang_cfg else target_code
        else:
            sarvam_lang = "auto"

        try:
            res = self._service.speech_to_text(
                audio_bytes=audio_bytes,
                language_code=sarvam_lang,
            )
            detected = res.normalized_language_code or target_code
            return STTResult(
                text=res.transcript,
                detected_language=detected,
                confidence=0.93 if res.transcript else 0.0,
                provider=self.provider_name,
                error=None if res.transcript else "Sarvam Saaras returned an empty transcript.",
            )
        except SarvamServiceError as exc:
            return STTResult(
                text="",
                detected_language=target_code,
                confidence=0.0,
                provider=self.provider_name,
                error=exc.message,
            )
        except Exception as exc:
            return STTResult(
                text="",
                detected_language=target_code,
                confidence=0.0,
                provider=self.provider_name,
                error=f"Sarvam ASR unexpected error: {exc}",
            )


class PrototypeWebSTTProvider(SpeechToTextProvider):
    """Local/offline development STT fallback using SpeechRecognition."""

    def __init__(self) -> None:
        self.provider_name = "prototype_speech_recognition"

    def transcribe(
        self, audio_bytes: bytes, language_hint: Optional[str] = None
    ) -> STTResult:
        if not audio_bytes:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider=self.provider_name,
                error="Empty audio buffer received.",
            )

        try:
            import speech_recognition as sr
        except ImportError as exc:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider=self.provider_name,
                error=f"SpeechRecognition package is not installed: {exc}",
            )

        recognizer = sr.Recognizer()
        locale = SPEECH_LOCALE_MAP.get((language_hint or "en").lower(), "en-IN")

        try:
            with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
                audio_data = recognizer.record(source)
        except Exception as exc:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider=self.provider_name,
                error=f"Invalid WAV audio format: {exc}",
            )

        try:
            transcript = recognizer.recognize_google(audio_data, language=locale)
            return STTResult(
                text=transcript.strip(),
                detected_language=language_hint or "en",
                confidence=0.85,
                provider=self.provider_name,
            )
        except sr.UnknownValueError:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider=self.provider_name,
                error="Could not understand speech clearly.",
            )
        except sr.RequestError as exc:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider=self.provider_name,
                error=f"Speech recognition service unreachable: {exc}",
            )


class CompositeSTTProvider(SpeechToTextProvider):
    """Uses Sarvam Saaras ASR when configured, falling back to prototype when unconfigured."""

    def __init__(
        self,
        primary: Optional[SarvamSTTProvider] = None,
        fallback: Optional[SpeechToTextProvider] = None,
    ) -> None:
        self._primary = primary or SarvamSTTProvider()
        self._fallback = fallback or PrototypeWebSTTProvider()

    def transcribe(
        self, audio_bytes: bytes, language_hint: Optional[str] = None
    ) -> STTResult:
        if self._primary._service.is_configured:
            primary_res = self._primary.transcribe(audio_bytes, language_hint=language_hint)
            if primary_res.has_speech:
                return primary_res
            # Surface Sarvam auth/network failures cleanly instead of masking them when configured
            if primary_res.error and "rejected the subscription key" in primary_res.error:
                return primary_res
        return self._fallback.transcribe(audio_bytes, language_hint=language_hint)


class MockSTTProvider(SpeechToTextProvider):
    """Deterministic STT provider for offline unit & API tests."""

    def __init__(self, canned_text: str = "Telugu", detected_language: str = "en"):
        self.canned_text = canned_text
        self.detected_language = detected_language

    def transcribe(
        self, audio_bytes: bytes, language_hint: Optional[str] = None
    ) -> STTResult:
        if not audio_bytes:
            return STTResult(
                text="",
                detected_language=language_hint,
                confidence=0.0,
                provider="mock_stt",
                error="Empty audio bytes.",
            )
        return STTResult(
            text=self.canned_text,
            detected_language=language_hint or self.detected_language,
            confidence=0.99,
            provider="mock_stt",
        )


def get_stt_provider() -> SpeechToTextProvider:
    """Return the active STT provider (prefers Sarvam Saaras when configured)."""
    return CompositeSTTProvider()
