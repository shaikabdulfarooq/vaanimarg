"""Pydantic models for Gemini conversational intelligence and travel slot extraction."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class TransportPreference(str, Enum):
    """Caller's preferred public transportation mode."""

    BUS = "bus"
    SHARED_AUTO = "shared_auto"
    EASIEST = "easiest"
    ANY = "any"
    UNKNOWN = "unknown"


class ConversationIntent(str, Enum):
    """High-level intent detected for a caller turn."""

    PROVIDE_TRAVEL_INFO = "provide_travel_info"
    CHANGE_LANGUAGE = "change_language"
    REQUEST_HUMAN_AGENT = "request_human_agent"
    ASK_CLARIFICATION = "ask_clarification"
    CONFIRM = "confirm"
    UNCLEAR = "unclear"


class TravelSlots(BaseModel):
    """Structured travel information extracted from caller conversation."""

    starting_location: Optional[str] = Field(
        default=None,
        description="Origin village, town, bus stand, landmark, or area",
    )
    destination: Optional[str] = Field(
        default=None,
        description="Destination college, town, station, landmark, or area",
    )
    preferred_transport: TransportPreference = Field(
        default=TransportPreference.UNKNOWN,
        description="bus, shared_auto, easiest, any, or unknown",
    )
    language_code: str = Field(
        default="en",
        description="Active caller language code",
    )
    additional_requirements: list[str] = Field(
        default_factory=list,
        description="Extra constraints like luggage, low fare, accessibility, time",
    )


class GeminiTurnOutput(BaseModel):
    """Structured JSON schema returned by Gemini for every conversational turn."""

    intent: ConversationIntent = Field(
        default=ConversationIntent.PROVIDE_TRAVEL_INFO
    )
    starting_location: Optional[str] = None
    destination: Optional[str] = None
    preferred_transport: TransportPreference = TransportPreference.UNKNOWN
    additional_requirements: list[str] = Field(default_factory=list)
    requested_language_change: Optional[str] = Field(
        default=None,
        description="Language name or code if caller asked to switch languages",
    )
    wants_human_agent: bool = False
    needs_clarification: bool = False
    reply_in_caller_language: str = Field(
        ...,
        description="Short, natural voice-friendly reply strictly in caller's language",
    )


class AssistantTurnResult(BaseModel):
    """Normalized conversational output passed back to session and voice handlers."""

    intent: ConversationIntent
    travel_slots: TravelSlots
    reply_text: str
    ready_for_route_lookup: bool = False
    requested_language_change: Optional[str] = None
    wants_human_agent: bool = False
    needs_clarification: bool = False
    ai_provider: str = Field(
        ..., description="'gemini' or 'rule_based_fallback'"
    )
    error: Optional[str] = None
