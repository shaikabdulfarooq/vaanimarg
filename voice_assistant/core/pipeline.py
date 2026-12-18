"""Pipeline orchestration: ASR -> LID -> intent -> action -> nav -> TTS text."""

from __future__ import annotations

from typing import Any

from ..config.settings import settings
from ..language.identification import identify_language
from ..intelligence.actions import ACTION_REGISTRY, ActionContext, run_action
from ..intelligence.intent import classify_intent
from ..intelligence.intent import _clarification_prompt as _lang_clarification_prompt
from ..speech.asr import transcribe_audio
from ..speech.tts import synthesize_text
from ..core.conversation import ConversationManager
from ..core.types import ASRResult, ActionResult, ConversationState, Intent


_NAV_FOLLOWUP_INTENTS = {
    "navigate_to_destination",
    "route_preference",
    "avoid_tolls",
    "request_shortest_route",
    "request_fastest_route",
    "request_alternative_route",
}

_NEW_INTENT_ACTIONS = {
    "navigate_to_destination",
    "search_nearby_place",
    "search_place_along_route",
    "avoid_tolls",
    "stop_navigation",
}


def _validate_coordinates_and_mode(
    origin_lat: float | None,
    origin_lon: float | None,
    route_mode: str,
) -> str:
    if (origin_lat is None) != (origin_lon is None):
        raise ValueError("origin_lat and origin_lon must both be provided together.")
    if origin_lat is not None and not (-90.0 <= float(origin_lat) <= 90.0):
        raise ValueError("origin_lat must be between -90 and 90.")
    if origin_lon is not None and not (-180.0 <= float(origin_lon) <= 180.0):
        raise ValueError("origin_lon must be between -180 and 180.")
    mode = (route_mode or "transit").strip().lower()
    if mode not in ("transit", "driving"):
        raise ValueError("route_mode must be 'transit' or 'driving'.")
    return mode


class VoicePipeline:
    def __init__(self, conversation_manager: ConversationManager | None = None) -> None:
        self.conversation = conversation_manager or ConversationManager(
            default_language=settings.default_language
        )

    async def handle_text(
        self,
        text: str,
        session_id: str,
        language: str | None = None,
        origin: str | None = None,
        origin_lat: float | None = None,
        origin_lon: float | None = None,
        route_mode: str = "transit",
    ) -> dict[str, Any]:
        normalized_mode = _validate_coordinates_and_mode(origin_lat, origin_lon, route_mode)
        state = self.conversation.get_or_create(session_id)

        if origin_lat is not None and origin_lon is not None:
            state.last_origin_lat = float(origin_lat)
            state.last_origin_lon = float(origin_lon)
        state.last_route_mode = normalized_mode

        detected = identify_language(text, preferred=language or state.language)
        if detected and detected.confidence > 0:
            state.language = detected.code

        intent = classify_intent(text, state.language, context=state)

        # If awaiting an origin clarification and user supplies a standalone place name,
        # pair it with the pending destination.
        if (
            state.pending_clarification
            and state.pending_action == "awaiting_origin"
            and state.last_destination
            and state.last_destination.get("name")
            and intent.action == "ask_for_clarification"
        ):
            supplied_origin = text.strip(" .,?!।")
            if len(supplied_origin) >= 2:
                intent = Intent(
                    action="navigate_to_destination",
                    confidence=0.85,
                    entities={
                        "origin": supplied_origin,
                        "destination": state.last_destination["name"],
                    },
                    needs_clarification=False,
                    clarification_prompt=None,
                )

        # Only resolve follow-up when the current utterance is not already a fresh
        # navigation, nearby search, or explicit stop/avoid-tolls intent.
        if state.last_intent in _NAV_FOLLOWUP_INTENTS and intent.action not in _NEW_INTENT_ACTIONS:
            followup = self.conversation.resolve_followup(session_id, text)
            if not followup["needs_clarification"]:
                intent = Intent(
                    action=followup["action"],
                    confidence=followup["confidence"],
                    entities=followup.get("entities", {}),
                    needs_clarification=False,
                    clarification_prompt=None,
                )

        if origin and origin.strip() and intent.action == "navigate_to_destination":
            intent.entities["origin"] = origin.strip()

        self.conversation.record_intent(session_id, intent)

        if intent.needs_clarification:
            prompt = self._clarification_prompt(state, text)
            result = ActionResult(
                action="ask_for_clarification",
                ok=True,
                message=prompt,
                language=state.language,
                tts_text=prompt,
                tts_text_en=prompt,
            )
        else:
            ctx = ActionContext(
                session_id=session_id,
                language=state.language,
                text=text,
                intent_action=intent.action,
                conversation=state,
                origin_lat=float(origin_lat) if origin_lat is not None else None,
                origin_lon=float(origin_lon) if origin_lon is not None else None,
                route_mode=normalized_mode,
                clarification_prompt=intent.clarification_prompt,
            )
            result = await run_action(intent.action, ctx, entities=intent.entities)

        if result.action == "navigate_to_destination":
            if result.ok:
                self.conversation.set_pending(session_id, False, None)
                self.conversation.set_last_route(session_id, result.data.get("route") or {})
                if result.data.get("destination"):
                    self.conversation.set_last_destination(session_id, result.data["destination"])
                if result.data.get("origin"):
                    self.conversation.set_last_origin(session_id, result.data["origin"])
            elif result.data.get("needs_origin"):
                self.conversation.set_pending(session_id, True, "awaiting_origin")
                dest_q = result.data.get("destination_query")
                if dest_q:
                    self.conversation.set_last_destination(session_id, {"name": dest_q})
            else:
                self.conversation.set_pending(session_id, False, None)
        elif result.ok and result.action == "route_preference":
            self.conversation.set_last_route(session_id, result.data.get("route") or {})
        elif result.ok and result.action == "stop_navigation":
            self.conversation.set_pending(session_id, False, None)
            state.last_intent = None

        if result.action == "change_response_language" and result.data.get("language"):
            self.conversation.set_language(session_id, result.data["language"])

        state.last_action = result.action
        state.add_turn("user", text, state.language, intent=intent.action, action=result.action)
        state.add_turn(
            "assistant",
            result.tts_text or result.message,
            result.language,
            intent=result.action,
            action=result.action,
        )

        return {
            "session_id": session_id,
            "language": result.language,
            "detected_language": detected.code if detected else None,
            "intent": intent.action,
            "confidence": intent.confidence,
            "action": result.action,
            "ok": result.ok,
            "message": result.message,
            "tts_text": result.tts_text,
            "tts_text_en": result.tts_text_en,
            "data": result.data,
            "needs_clarification": result.action == "ask_for_clarification" or bool(result.data.get("needs_origin")),
        }

    async def handle_audio(
        self,
        audio_bytes: bytes,
        session_id: str,
        language: str | None = None,
        content_type: str = "audio/webm",
        origin: str | None = None,
        origin_lat: float | None = None,
        origin_lon: float | None = None,
        route_mode: str = "transit",
    ) -> dict[str, Any]:
        _validate_coordinates_and_mode(origin_lat, origin_lon, route_mode)
        asr_result: ASRResult = await transcribe_audio(
            audio_bytes, content_type=content_type, language=language
        )
        if not asr_result.text or not asr_result.text.strip():
            return {
                "session_id": session_id,
                "language": language or "en",
                "detected_language": None,
                "intent": None,
                "confidence": 0.0,
                "action": None,
                "ok": False,
                "message": "I could not hear anything clearly. Please repeat.",
                "tts_text": "Please repeat your request.",
                "tts_text_en": "Please repeat your request.",
                "data": {},
                "needs_clarification": True,
                "asr": None,
            }

        return await self.handle_text(
            text=asr_result.text,
            session_id=session_id,
            language=asr_result.language or language,
            origin=origin,
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            route_mode=route_mode,
        )

    async def speak(
        self,
        text: str,
        language: str,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        return await synthesize_text(text, language)

    def _clarification_prompt(self, state: ConversationState, text: str) -> str:
        lang = state.language
        if lang == "te":
            return f"'{text}' gurthu teliyadu. Dayachesi maro sari cheppandi."
        if lang == "hi":
            return f"'{text}' samajh nahi aaya. Kripaya phir se kahan."
        if lang in ("mr", "ta", "kn", "ml", "bn", "gu", "pa", "or"):
            return _lang_clarification_prompt(lang)
        return f"I did not understand '{text}'. Please say that again."
