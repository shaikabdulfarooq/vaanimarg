"""Base classes for ASR and TTS providers.

Every provider exposes a common interface so the pipeline can switch
between browser Web Speech API, local neural models, and hosted services
without knowing implementation details.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ASRResult:
    """Structured result from an ASR provider."""

    text: str = ""
    language: str | None = None
    detected_language: str | None = None
    confidence: float | None = None
    provider: str = ""
    processing_seconds: float | None = None
    ok: bool = True
    error: str | None = None
    raw: dict[str, Any] | None = field(default_factory=dict)


@dataclass
class TTSResult:
    """Structured result from a TTS provider."""

    audio: bytes = b""
    format: str = "client"  # "client" means browser SpeechSynthesis
    mime_type: str | None = None
    provider: str = ""
    processing_seconds: float | None = None
    ok: bool = True
    error: str | None = None
    client_side: bool = False
    raw: dict[str, Any] | None = field(default_factory=dict)


class ASRProvider:
    """Base class for ASR providers.

    Implementations must be safe to call concurrently and must not block
    the event loop for long periods (use asyncio.to_thread for CPU-bound
    inference).
    """

    name: str = "base"
    supports_languages: frozenset[str] = frozenset()

    async def transcribe(
        self,
        audio_bytes: bytes,
        content_type: str,
        language: str | None = None,
    ) -> ASRResult:
        raise NotImplementedError

    def is_available(self) -> bool:
        """Whether this provider can currently transcribe audio."""
        return True

    def supported_language(self, code: str) -> bool:
        """Whether this provider supports a given language code."""
        if not self.supports_languages:
            return True  # provider claims universal support
        return code in self.supports_languages


class TTSProvider:
    """Base class for TTS providers."""

    name: str = "base"
    supports_languages: frozenset[str] = frozenset()

    async def synthesize(
        self,
        text: str,
        language: str,
    ) -> TTSResult:
        raise NotImplementedError

    def is_available(self) -> bool:
        return True

    def supported_language(self, code: str) -> bool:
        if not self.supports_languages:
            return True
        return code in self.supports_languages
