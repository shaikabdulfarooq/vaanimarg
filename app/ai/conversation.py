"""Unified conversation orchestrator combining language selection and Gemini NLU."""

from __future__ import annotations

import re
from typing import Optional

from app.ai.gemini_assistant import GeminiAssistant, get_gemini_assistant
from app.ai.language_detection import LanguageDetector
from app.models.conversation import ConversationIntent, TravelSlots
from app.services.language_registry import LanguageRegistry, get_language_registry

_SWITCH_PATTERNS = re.compile(
    r"\b(?:change|switch|speak|talk)\s+(?:the\s+)?(?:language\s+)?(?:to|in)\b",
    re.IGNORECASE,
)


class ConversationEngine:
    """Coordinates voice-based language selection and Gemini travel conversation."""

    def __init__(
        self,
        registry: Optional[LanguageRegistry] = None,
        detector: Optional[LanguageDetector] = None,
        assistant: Optional[GeminiAssistant] = None,
    ) -> None:
        self._registry = registry or get_language_registry()
        self._detector = detector or LanguageDetector(self._registry)
        self._assistant = assistant or get_gemini_assistant()

    @property
    def registry(self) -> LanguageRegistry:
        return self._registry

    @property
    def detector(self) -> LanguageDetector:
        return self._detector

    @property
    def assistant(self) -> GeminiAssistant:
        return self._assistant

    @staticmethod
    def is_explicit_language_switch_request(utterance: str) -> bool:
        return bool(_SWITCH_PATTERNS.search(utterance or ""))

    def handle_travel_utterance(
        self,
        utterance: str,
        current_slots: TravelSlots,
        history: list[dict[str, str]],
        active_language_code: str,
    ):
        """Delegate post-language-selection utterances to GeminiAssistant."""
        result = self._assistant.process_travel_turn(
            utterance=utterance,
            current_slots=current_slots,
            history=history,
            language_code=active_language_code,
        )
        return result

    @staticmethod
    def should_handoff_to_human(intent: ConversationIntent, wants_human: bool) -> bool:
        return wants_human or intent == ConversationIntent.REQUEST_HUMAN_AGENT
