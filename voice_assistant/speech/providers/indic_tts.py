"""Indic-TTS provider (local, zero-credential).

Wraps AI4Bharat Indic-TTS for local CPU inference.
Models are lazy-loaded only when first used, and only if the required
dependencies are installed. Falls back gracefully otherwise.

Repository: https://github.com/AI4Bharat/Indic-TTS
Licence: Check the repository before downloading any checkpoint.

On this development machine (8 GB RAM, no GPU, Windows 11, Python 3.14),
ML dependencies are heavy and NOT installed by default. This provider
degrades to "unavailable" until they are installed and a checkpoint is
downloaded.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ..language_registry import registry
from .base import TTSProvider, TTSResult

# Indic-TTS supported languages (from AI4Bharat Indic-TTS repository).
# Verify against the actual release before downloading checkpoints.
_SUPPORTED_LANGUAGES: frozenset[str] = frozenset(
    {
        "en", "as", "bn", "brx", "doi", "gu", "hi", "kn", "kok", "ks",
        "mai", "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd",
        "ta", "te", "ur",
    }
)

_MODEL_DIR_ENV = "VAANI_INDIC_TTS_MODEL_DIR"


class IndicTTS(TTSProvider):
    """Local Indic-TTS provider.

    Lazy-loads the model on first ``synthesize`` call. Reports itself as
    unavailable if dependencies or checkpoints are missing.
    """

    name = "indic_tts"
    supports_languages = _SUPPORTED_LANGUAGES

    def __init__(self, model_dir: str | None = None, device: str = "cpu") -> None:
        self._model_dir = Path(model_dir) if model_dir else None
        self._device = device
        self._model: Any = None
        self._load_error: str | None = None
        self._loaded: bool = False

    def _load(self) -> None:
        if self._loaded or self._load_error is not None:
            return
        self._loaded = True
        try:
            import torch  # noqa: F401
        except ImportError as exc:
            self._load_error = (
                "Indic-TTS requires torch. Install it (e.g. pip install torch) "
                f"to enable. ({exc})"
            )
            return
        try:
            # Indic-TTS loading pattern depends on the release. Placeholder
            # for the actual model class; adjust when a checkpoint is obtained.
            from transformers import AutoProcessor, AutoModelForTextToSpectrogram  # type: ignore

            model_path = str(self._model_dir) if self._model_dir else "ai4bharat/indic-tts"
            self._processor = AutoProcessor.from_pretrained(model_path)
            self._model = AutoModelForTextToSpectrogram.from_pretrained(model_path)
            self._model.to(self._device)
            self._model.eval()
        except Exception as exc:  # noqa: BLE001
            self._load_error = f"Failed to load Indic-TTS model: {exc}"

    def is_available(self) -> bool:
        self._load()
        return self._load_error is None and self._model is not None

    def supported_language(self, code: str) -> bool:
        return code in _SUPPORTED_LANGUAGES

    async def synthesize(
        self,
        text: str,
        language: str,
    ) -> TTSResult:
        start = time.perf_counter()
        self._load()

        if self._load_error is not None or self._model is None:
            return TTSResult(
                audio=b"",
                format="client",
                provider=self.name,
                processing_seconds=time.perf_counter() - start,
                ok=False,
                client_side=True,
                error=self._load_error or "Indic-TTS model not loaded",
                raw={"available": False},
            )

        if not text or not text.strip():
            return TTSResult(
                audio=b"",
                format="client",
                provider=self.name,
                processing_seconds=time.perf_counter() - start,
                ok=False,
                client_side=True,
                error="Empty text.",
                raw={"available": True},
            )

        import asyncio

        try:
            audio_bytes, mime = await asyncio.to_thread(
                self._infer, text.strip(), language
            )
        except Exception as exc:  # noqa: BLE001
            return TTSResult(
                audio=b"",
                format="client",
                provider=self.name,
                processing_seconds=time.perf_counter() - start,
                ok=False,
                client_side=True,
                error=f"TTS inference failed: {exc}",
                raw={"available": True},
            )

        cap = registry.get(language)
        return TTSResult(
            audio=audio_bytes,
            format="wav",
            mime_type=mime or "audio/wav",
            provider=self.name,
            processing_seconds=time.perf_counter() - start,
            ok=True,
            client_side=False,
            raw={
                "available": True,
                "language": language,
                "script": cap.script if cap else "unknown",
            },
        )

    def _infer(self, text: str, language: str) -> tuple[bytes, str | None]:
        """Synchronous TTS inference (runs in a thread pool).

        Placeholder implementation: the actual Indic-TTS inference code
        goes here once a checkpoint and the required dependencies are
        available. Currently raises to signal unavailability.
        """
        raise RuntimeError(
            "Indic-TTS model checkpoint not configured. "
            "Set VAANI_INDIC_TTS_MODEL_DIR and install torch/transformers."
        )
