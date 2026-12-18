"""Speech package: ASR, TTS, language registry, and audio utilities."""

from ..core.types import ASRResult
from .asr import get_asr_provider, transcribe_audio
from .language_registry import registry, LanguageCapability, LanguageRegistry
from .tts import get_tts_provider, synthesize_text

__all__ = [
    "ASRResult",
    "get_asr_provider",
    "transcribe_audio",
    "get_tts_provider",
    "synthesize_text",
    "registry",
    "LanguageCapability",
    "LanguageRegistry",
]
