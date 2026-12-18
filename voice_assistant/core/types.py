"""Shared data types for the voice assistant pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ASRResult:
    text: str
    language: str | None = None
    confidence: float | None = None
    provider: str = ""
    processing_seconds: float | None = None
    raw: dict[str, Any] | None = None


@dataclass
class LanguageHint:
    code: str
    confidence: float
    method: str = "script"
    note: str = ""


@dataclass
class Intent:
    action: str
    confidence: float
    entities: dict[str, Any] = field(default_factory=dict)
    needs_clarification: bool = False
    clarification_prompt: str | None = None


@dataclass
class ActionResult:
    action: str
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    message: str = ""
    language: str = "en"
    tts_text: str = ""
    tts_text_en: str = ""


@dataclass
class Turn:
    role: str
    text: str
    language: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    intent: str | None = None
    action: str | None = None
    audio_url: str | None = None


@dataclass
class ConversationState:
    session_id: str
    language: str = "en"
    turns: list[Turn] = field(default_factory=list)
    last_intent: str | None = None
    last_action: str | None = None
    last_destination: dict[str, Any] | None = None
    last_origin: dict[str, Any] | None = None
    last_route: dict[str, Any] | None = None
    last_origin_lat: float | None = None
    last_origin_lon: float | None = None
    last_route_mode: str = "transit"
    pending_clarification: bool = False
    pending_action: str | None = None

    def add_turn(self, role: str, text: str, language: str, **kwargs: Any) -> None:
        self.turns.append(Turn(role=role, text=text, language=language, **kwargs))

    def recent(self, n: int = 6) -> list[Turn]:
        return self.turns[-n:]

