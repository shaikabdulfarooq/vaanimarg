"""Conversation context management with follow-up awareness."""

from __future__ import annotations

import re
from typing import Any

from .types import ActionResult, ConversationState, Intent

_NAV_FOLLOWUP_INTENTS = {
    "navigate_to_destination",
    "route_preference",
    "avoid_tolls",
    "request_shortest_route",
    "request_fastest_route",
    "request_alternative_route",
}

_STOP_CMD_RE = re.compile(
    r"(?:^\s*(?:please\s+)?(?:stop|end|cancel)(?:\s+(?:the\s+)?(?:navigation|route|trip|guidance))?\s*[.!?]*$|"
    r"\b(?:stop navigation|end navigation|cancel navigation|cancel route|stop route|navigation band|band karo)\b|"
    r"^\s*(?:nillu|band|ఆపు|నిలుపు)\s*[.!?]*$)",
    re.IGNORECASE,
)


class ConversationManager:
    def __init__(self, default_language: str = "en") -> None:
        self.default_language = default_language
        self._sessions: dict[str, ConversationState] = {}

    def get_or_create(self, session_id: str) -> ConversationState:
        state = self._sessions.get(session_id)
        if state is None:
            state = ConversationState(session_id=session_id, language=self.default_language)
            self._sessions[session_id] = state
        return state

    def clear(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def set_language(self, session_id: str, code: str) -> None:
        state = self.get_or_create(session_id)
        state.language = code

    def record_intent(self, session_id: str, intent: Intent) -> None:
        state = self.get_or_create(session_id)
        state.last_intent = intent.action

    def set_last_destination(self, session_id: str, place: dict[str, Any] | None) -> None:
        state = self.get_or_create(session_id)
        state.last_destination = place

    def set_last_origin(self, session_id: str, place: dict[str, Any] | None) -> None:
        state = self.get_or_create(session_id)
        state.last_origin = place

    def set_last_route(self, session_id: str, route: dict[str, Any] | None) -> None:
        state = self.get_or_create(session_id)
        state.last_route = route

    def set_pending(
        self,
        session_id: str,
        pending: bool,
        action: str | None = None,
    ) -> None:
        state = self.get_or_create(session_id)
        state.pending_clarification = pending
        state.pending_action = action

    def resolve_followup(self, session_id: str, text: str) -> dict[str, Any]:
        state = self.get_or_create(session_id)
        lowered = text.strip().lower()
        last_intent = state.last_intent or ""

        if last_intent in _NAV_FOLLOWUP_INTENTS and re.search(
            r"\b(avoid tolls?|no toll|toll free|toll ledha|toll mat jao)\b",
            lowered,
        ):
            return {
                "action": "avoid_tolls",
                "entities": {"route_preference": "avoid_tolls", "avoid_tolls": True},
                "confidence": 0.9,
                "needs_clarification": False,
                "context": {"destination": state.last_destination, "origin": state.last_origin},
            }

        if last_intent in _NAV_FOLLOWUP_INTENTS and re.search(
            r"\b(shortest|shorter|fastest|quickest|alternative|another route)\b",
            lowered,
        ):
            entities: dict[str, Any] = {}
            if re.search(r"\b(shortest|shorter)\b", lowered):
                entities["route_preference"] = "shortest"
            if re.search(r"\b(fastest|quickest)\b", lowered):
                entities["route_preference"] = "fastest"
            if re.search(r"\b(alternative|another route)\b", lowered):
                entities["route_preference"] = "alternative"
            return {
                "action": "route_preference",
                "entities": entities,
                "confidence": 0.9,
                "needs_clarification": False,
                "context": {"destination": state.last_destination, "origin": state.last_origin},
            }

        if last_intent and re.search(r"\b(repeat|again|say that|malli|punaravartana)\b", lowered):
            return {
                "action": "repeat_last_instruction",
                "entities": {},
                "confidence": 0.85,
                "needs_clarification": False,
                "context": {"last_route": state.last_route},
            }

        if re.search(r"\b(in telugu|in hindi|in english|telugu|hindi|english)\b", lowered):
            return {
                "action": "change_response_language",
                "entities": {"target_language": self._detect_target_language(lowered)},
                "confidence": 0.9,
                "needs_clarification": False,
            }

        if _STOP_CMD_RE.search(lowered):
            return {
                "action": "stop_navigation",
                "entities": {},
                "confidence": 0.9,
                "needs_clarification": False,
            }

        return {
            "action": "ask_for_clarification",
            "entities": {},
            "confidence": 0.4,
            "needs_clarification": True,
        }

    @staticmethod
    def _detect_target_language(text: str) -> str:
        if "telugu" in text:
            return "te"
        if "hindi" in text:
            return "hi"
        return "en"
