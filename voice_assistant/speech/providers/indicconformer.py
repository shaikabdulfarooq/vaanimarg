"""IndicConformer ASR provider (local, zero-credential).

Wraps AI4Bharat IndicConformer ASR for local CPU inference.
Models are lazy-loaded only when first used, and only if the required
dependencies (torch, torchaudio) are installed. Falls back gracefully
otherwise.

Repository: https://github.com/AI4Bharat/IndicConformerASR
Licence: Check the repository (typically Apache-2.0 or similar; verify
before downloading any checkpoint).

On this development machine (8 GB RAM, no GPU, Windows 11, Python 3.14),
torch/torch audio are heavy dependencies. They are NOT installed by
default. This provider degrades to "unavailable" until they are
installed and a checkpoint is downloaded.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ..audio_utils import validate_audio
from ..language_registry import registry
from .base import ASRProvider, ASRResult

# Model checkpoints live under this directory relative to the project root.
# Set VAANI_INDICCONFORMER_MODEL_DIR to override.
_MODEL_DIR_ENV = "VAANI_INDICCONFORMER_MODEL_DIR"

# IndicConformer typically supports all 22 Eighth Schedule languages + English.
_SUPPORTED_LANGUAGES: frozenset[str] = frozenset(
    {
        "en", "as", "bn", "brx", "doi", "gu", "hi", "kn", "kok", "ks",
        "mai", "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd",
        "ta", "te", "ur",
    }
)


class IndicConformerASR(ASRProvider):
    """Local IndicConformer ASR provider.

    Lazy-loads the model on first ``transcribe`` call. If torch or the
    checkpoint is missing, reports itself as unavailable.
    """

    name = "indicconformer"
    supports_languages = _SUPPORTED_LANGUAGES

    def __init__(self, model_dir: str | None = None, device: str = "cpu") -> None:
        self._model_dir = Path(model_dir) if model_dir else None
        self._device = device
        self._model: Any = None
        self._processor: Any = None
        self._load_error: str | None = None
        self._loaded: bool = False

    def _load(self) -> None:
        """Lazy-load the IndicConformer model and processor.

        Imports torch/torchaudio only here so the rest of the application
        does not depend on them.
        """
        if self._loaded or self._load_error is not None:
            return
        self._loaded = True
        try:
            import torch  # noqa: F401
            import torchaudio  # noqa: F401
        except ImportError as exc:
            self._load_error = (
                "IndicConformer ASR requires torch and torchaudio. "
                f"Install them (e.g. pip install torch torchaudio) to enable. ({exc})"
            )
            return
        try:
            # Try common HuggingFace-style loading. The exact class names
            # depend on the IndicConformer release; adjust as needed.
            from transformers import AutoProcessor, AutoModelForCTC  # type: ignore

            model_path = str(self._model_dir) if self._model_dir else "ai4bharat/indicconformer-asr"
            self._processor = AutoProcessor.from_pretrained(model_path)
            self._model = AutoModelForCTC.from_pretrained(model_path)
            self._model.to(self._device)
            self._model.eval()
        except Exception as exc:  # noqa: BLE001
            self._load_error = f"Failed to load IndicConformer model: {exc}"

    def is_available(self) -> bool:
        self._load()
        return self._load_error is None and self._model is not None

    def supported_language(self, code: str) -> bool:
        return code in _SUPPORTED_LANGUAGES

    async def transcribe(
        self,
        audio_bytes: bytes,
        content_type: str,
        language: str | None = None,
    ) -> ASRResult:
        start = time.perf_counter()
        self._load()

        if self._load_error is not None or self._model is None:
            return ASRResult(
                text="",
                language=language,
                provider=self.name,
                processing_seconds=time.perf_counter() - start,
                ok=False,
                error=self._load_error or "IndicConformer model not loaded",
                raw={"available": False},
            )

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

        # Run CPU-bound inference in a thread to avoid blocking the event loop.
        import asyncio

        try:
            text, detected_lang, confidence = await asyncio.to_thread(
                self._infer, audio_bytes, content_type, language
            )
        except Exception as exc:  # noqa: BLE001
            return ASRResult(
                text="",
                language=language,
                provider=self.name,
                processing_seconds=time.perf_counter() - start,
                ok=False,
                error=f"Inference failed: {exc}",
                raw={"available": True},
            )

        cap = registry.get(language or detected_lang or "en")
        return ASRResult(
            text=text,
            language=language or detected_lang,
            detected_language=detected_lang,
            confidence=confidence,
            provider=self.name,
            processing_seconds=time.perf_counter() - start,
            ok=True,
            raw={
                "available": True,
                "script": cap.script if cap else "unknown",
                "content_type": content_type,
            },
        )

    def _infer(
        self,
        audio_bytes: bytes,
        content_type: str,
        language: str | None = None,
    ) -> tuple[str, str | None, float | None]:
        """Synchronous inference (runs in a thread pool)."""
        import io

        import torch
        import torchaudio

        # Decode audio bytes to waveform
        waveform, sample_rate = torchaudio.load(io.BytesIO(audio_bytes))

        # Resample to 16 kHz if needed (IndicConformer expects 16kHz)
        if sample_rate != 16000:
            resampler = torchaudio.transforms.Resample(sample_rate, 16000)
            waveform = resampler(waveform)

        # Convert to mono
        if waveform.shape[0] > 1:
            waveform = waveform.mean(dim=0, keepdim=True)

        input_values = self._processor(
            waveform.squeeze().numpy(),
            sampling_rate=16000,
            return_tensors="pt",
            padding=True,
        ).input_values

        input_values = input_values.to(self._device)

        with torch.no_grad():
            logits = self._model(input_values).logits

        predicted_ids = torch.argmax(logits, dim=-1)
        transcript = self._processor.batch_decode(predicted_ids)[0]

        # Language detection: if a language was requested, trust it; otherwise
        # use the pipeline's script-based LID on the transcript.
        detected_lang = language
        confidence: float | None = None

        return transcript.strip(), detected_lang, confidence
