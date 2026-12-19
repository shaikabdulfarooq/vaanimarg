"""AI modules for VaaniMarg (language detection, Sarvam ASR/TTS, Gemini conversation)."""

from app.ai.conversation import ConversationEngine
from app.ai.gemini_assistant import GeminiAssistant, get_gemini_assistant
from app.ai.language_detection import LanguageDetectionResult, LanguageDetector
from app.ai.speech_to_text import (
    CompositeSTTProvider,
    MockSTTProvider,
    PrototypeWebSTTProvider,
    STTResult,
    SarvamSTTProvider,
    SpeechToTextProvider,
    get_stt_provider,
)
from app.ai.text_to_speech import (
    CompositeTTSProvider,
    MockTTSProvider,
    PrototypeTTSProvider,
    SarvamTTSProvider,
    TTSResult,
    TextToSpeechProvider,
    get_tts_provider,
)

__all__ = [
    "CompositeSTTProvider",
    "CompositeTTSProvider",
    "ConversationEngine",
    "GeminiAssistant",
    "LanguageDetectionResult",
    "LanguageDetector",
    "MockSTTProvider",
    "MockTTSProvider",
    "PrototypeTTSProvider",
    "PrototypeWebSTTProvider",
    "STTResult",
    "SarvamSTTProvider",
    "SarvamTTSProvider",
    "SpeechToTextProvider",
    "TTSResult",
    "TextToSpeechProvider",
    "get_gemini_assistant",
    "get_stt_provider",
    "get_tts_provider",
]
