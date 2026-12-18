"""Browser-based ASR and TTS providers.

These are client-side Web Speech API providers. The backend does not
perform recognition or synthesis; it returns markers so the frontend
knows to use browser APIs. This is the default, zero-credential
configuration that works on any modern browser.
"""

from __future__ import annotations

import time

from ..audio_utils import validate_audio
from ..language_registry import registry
from .base import ASRProvider, ASRResult, TTSProvider, TTSResult


class WebSpeechASR(ASRProvider):
    """Client-side Web Speech API ASR.

    Recognition happens entirely in the browser. The backend provider
    returns an empty transcript with ``client_side=True`` semantics
    (signalled via the pipeline result), so the frontend captures audio
    via MediaRecorder or uses window.SpeechRecognition directly.

    This provider is always "available" because it delegates to the
    browser; the actual capability depends on the client.
    """

    name = "webspeech"
    supports_languages: frozenset[str] = frozenset(
        {
            "en", "te", "hi", "bn", "gu", "kn", "ml", "mr", "ta", "ur",
            "pa", "or", "as", "brx", "doi", "kok", "ks", "mai", "mni",
            "ne", "sa", "sat", "sd",
        }
    )

    async def transcribe(
        self,
        audio_bytes: bytes,
        content_type: str,
        language: str | None = None,
    ) -> ASRResult:
        start = time.perf_counter()
        # Validate the audio even though we won't process it server-side;
        # this rejects clearly-bad uploads early.
        validation = validate_audio(audio_bytes, content_type)
        if not validation.ok:
            return ASRResult(
                text="",
                language=language,
                provider=self.name,
                processing_seconds=time.perf_counter() - start,
                ok=False,
                error=validation.error,
                raw={"validation": validation.error},
            )
        return ASRResult(
            text="",
            language=language,
            provider=self.name,
            processing_seconds=time.perf_counter() - start,
            ok=True,
            error=None,
            raw={"client_side": True, "note": "Web Speech API handles recognition in browser"},
        )

    def is_available(self) -> bool:
        return True


class WebSpeechTTS(TTSProvider):
    """Client-side SpeechSynthesis TTS.

    The backend returns an empty audio payload with ``client_side=True``;
    the frontend speaks the text using window.speechSynthesis with the
    appropriate lang attribute. Voice availability depends on the OS.
    """

    name = "webspeech"
    supports_languages: frozenset[str] = frozenset(
        {
            "en", "te", "hi", "bn", "gu", "kn", "ml", "mr", "ta", "ur",
            "pa", "or", "as", "brx", "doi", "kok", "ks", "mai", "mni",
            "ne", "sa", "sat", "sd",
        }
    )

    async def synthesize(
        self,
        text: str,
        language: str,
    ) -> TTSResult:
        start = time.perf_counter()
        if not text or not text.strip():
            return TTSResult(
                audio=b"",
                format="client",
                mime_type=None,
                provider=self.name,
                processing_seconds=time.perf_counter() - start,
                ok=False,
                client_side=True,
                error="Empty text.",
                raw={"client_side": True, "language": language},
            )
        cap = registry.get(language)
        return TTSResult(
            audio=b"",
            format="client",
            mime_type=None,
            provider=self.name,
            processing_seconds=time.perf_counter() - start,
            ok=True,
            client_side=True,
            error=None,
            raw={
                "client_side": True,
                "language": language,
                "script": cap.script if cap else "unknown",
                "note": "Browser speechSynthesis handles TTS client-side",
            },
        )

    def is_available(self) -> bool:
        return True
