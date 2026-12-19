"""Call session memory, language selection, Gemini NLU, and Phase 5-7 orchestration."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from enum import Enum
from functools import lru_cache
from typing import Optional

from pydantic import BaseModel, Field

from app.ai.conversation import ConversationEngine
from app.ai.language_detection import LanguageDetector
from app.automation.route_finder import RouteFinder
from app.config import get_settings
from app.models.conversation import TravelSlots
from app.models.transport import RoutePlanResponse
from app.services.language_registry import LanguageRegistry, get_language_registry
from app.telephony.call_transfer import EscalationService

OPENING_GREETING = (
    "Welcome to VaaniMarg! Which language would you like to speak? "
    "Please tell me your language."
)

_AFFIRMATIVE_WORDS = {
    "yes", "yeah", "yep", "ok", "okay", "sure", "fine",
    "ha", "haan", "ji", "theek", "thik",
    "sare", "sari", "avunu", "aam", "aama", "houdu", "athe",
}
_NEGATIVE_WORDS = {"no", "nope", "nahi", "nahin", "vaddu", "illa", "illai", "beda"}


class SessionStage(str, Enum):
    """Lifecycle stages for a VaaniMarg voice call session."""

    AWAITING_LANGUAGE = "awaiting_language"
    AWAITING_FALLBACK_CONFIRMATION = "awaiting_fallback_confirmation"
    LANGUAGE_CONFIRMED = "language_confirmed"
    READY_FOR_ROUTE_LOOKUP = "ready_for_route_lookup"
    ROUTE_PROVIDED = "route_provided"
    NEEDS_HUMAN_HELP = "needs_human_help"


class CallTurn(BaseModel):
    """Single conversational turn stored in session memory."""

    role: str = Field(..., description="'ai' or 'caller'")
    text: str
    language_code: str = Field(default="en")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CallSession(BaseModel):
    """State remembered throughout a single caller interaction."""

    session_id: str
    call_sid: str = Field(default="")
    caller_number: str = Field(default="")
    channel: str = Field(
        default="simulated",
        description="simulated | laptop_mic | exotel | android",
    )
    stage: SessionStage = Field(default=SessionStage.AWAITING_LANGUAGE)
    selected_language_code: Optional[str] = None
    selected_language_name: Optional[str] = None
    effective_voice_language: Optional[str] = None
    pending_fallback_language: Optional[str] = None
    language_attempts: int = Field(default=0)
    max_language_retries: int = Field(default=2)
    location_attempts: int = Field(default=0)
    travel_slots: TravelSlots = Field(default_factory=TravelSlots)
    ready_for_route_lookup: bool = Field(default=False)
    last_route_plan: Optional[RoutePlanResponse] = None
    handoff_reason: Optional[str] = None
    history: list[CallTurn] = Field(default_factory=list)


class SessionTurnResponse(BaseModel):
    """Structured response after processing one caller utterance."""

    session_id: str
    stage: SessionStage
    caller_transcript: str
    ai_reply: str
    selected_language_code: Optional[str] = None
    effective_voice_language: Optional[str] = None
    detection_method: Optional[str] = None
    needs_clarification: bool = False
    tts_language_code: str = Field(default="en")
    travel_slots: TravelSlots = Field(default_factory=TravelSlots)
    ready_for_route_lookup: bool = False
    route_plan: Optional[RoutePlanResponse] = None
    handoff_triggered: bool = False
    ai_provider: Optional[str] = None


class SessionManager:
    """Manages active call sessions, language memory, routes, and human escalations."""

    def __init__(
        self,
        registry: Optional[LanguageRegistry] = None,
        detector: Optional[LanguageDetector] = None,
        conversation: Optional[ConversationEngine] = None,
        route_finder: Optional[RouteFinder] = None,
        escalation_service: Optional[EscalationService] = None,
    ) -> None:
        self._registry = registry or get_language_registry()
        self._detector = detector or LanguageDetector(self._registry)
        self._conversation = conversation or ConversationEngine(
            registry=self._registry, detector=self._detector
        )
        self._route_finder = route_finder or RouteFinder()
        self._escalation = escalation_service or EscalationService()
        self._sessions: dict[str, CallSession] = {}
        self._call_sid_index: dict[str, str] = {}

    def create_session(
        self,
        channel: str = "simulated",
        call_sid: str = "",
        caller_number: str = "",
    ) -> CallSession:
        if call_sid and call_sid in self._call_sid_index:
            existing = self.get_session(self._call_sid_index[call_sid])
            if existing is not None:
                return existing

        session_id = uuid.uuid4().hex[:12]
        session = CallSession(
            session_id=session_id,
            call_sid=call_sid,
            caller_number=caller_number,
            channel=channel,
            stage=SessionStage.AWAITING_LANGUAGE,
            history=[CallTurn(role="ai", text=OPENING_GREETING, language_code="en")],
        )
        self._sessions[session_id] = session
        if call_sid:
            self._call_sid_index[call_sid] = session_id
        self._persist_session(session)
        return session

    def escalate_via_dtmf(self, session_id: str, digit: str = "0") -> Optional[SessionTurnResponse]:
        """Allow basic keypad callers to press 0 anytime for a human customer-care agent."""
        session = self.get_session(session_id)
        if session is None:
            return None
        active_lang = session.effective_voice_language or "en"
        replies = {
            "te": "మీ కాల్‌ను కస్టమర్ కేర్ ప్రతినిధికి బదిలీ చేస్తున్నాము. దయచేసి వేచి ఉండండి.",
            "hi": "आपकी कॉल ग्राहक सेवा प्रतिनिधि को ट्रांसफर की जा रही है। कृपया प्रतीक्षा करें।",
            "ta": "உங்கள் அழைப்பு வாடிக்கையாளர் சேவை முகவருக்கு மாற்றப்படுகிறது. தயவுசெய்து காத்திருக்கவும்.",
        }
        msg = replies.get(
            active_lang,
            "Transferring your call to a human customer-care agent. Please hold.",
        )
        session.history.append(
            CallTurn(role="caller", text=f"[DTMF:{digit}]", language_code=active_lang)
        )
        session.history.append(
            CallTurn(role="ai", text=msg, language_code=active_lang)
        )
        self._escalate_session(session, reason=f"Caller pressed keypad digit '{digit}' for human support")
        self._persist_session(session)
        return SessionTurnResponse(
            session_id=session.session_id,
            stage=session.stage,
            caller_transcript=f"[DTMF:{digit}]",
            ai_reply=msg,
            selected_language_code=session.selected_language_code,
            effective_voice_language=active_lang,
            detection_method="dtmf_transfer",
            tts_language_code=active_lang,
            travel_slots=session.travel_slots,
            ready_for_route_lookup=False,
            handoff_triggered=True,
        )

    def get_session(self, session_id: str) -> Optional[CallSession]:
        return self._sessions.get(session_id)

    def get_session_by_call_sid(self, call_sid: str) -> Optional[CallSession]:
        sid = self._call_sid_index.get(call_sid)
        return self._sessions.get(sid) if sid else None

    def _persist_session(self, session: CallSession) -> None:
        history_dicts = [t.model_dump(mode="json") for t in session.history]
        self._escalation.sync_call_record(
            session_id=session.session_id,
            channel=session.channel,
            stage=session.stage.value,
            selected_language=session.selected_language_code or "",
            history=history_dicts,
            travel_slots=session.travel_slots.model_dump(mode="json"),
            call_sid=session.call_sid,
            caller_number=session.caller_number,
        )

    def _escalate_session(self, session: CallSession, reason: str) -> None:
        session.stage = SessionStage.NEEDS_HUMAN_HELP
        session.handoff_reason = reason
        history_dicts = [t.model_dump(mode="json") for t in session.history]
        self._escalation.create_or_update_handoff(
            session_id=session.session_id,
            selected_language=session.selected_language_code or "unknown",
            history=history_dicts,
            unresolved_origin=session.travel_slots.starting_location or "",
            unresolved_destination=session.travel_slots.destination or "",
            reason=reason,
            call_sid=session.call_sid,
            caller_number=session.caller_number,
        )

    def _confirm_language(
        self,
        session: CallSession,
        selected_code: str,
        effective_code: str,
        reply_text: str,
        method: str,
        transcript: str,
    ) -> SessionTurnResponse:
        selected = self._registry.get(selected_code)
        effective = self._registry.get(effective_code) or selected
        session.selected_language_code = selected.code if selected else selected_code
        session.selected_language_name = selected.name if selected else selected_code
        session.effective_voice_language = effective.code if effective else effective_code
        session.pending_fallback_language = None
        session.language_attempts = 0
        session.travel_slots.language_code = session.effective_voice_language or "en"
        session.stage = (
            SessionStage.READY_FOR_ROUTE_LOOKUP
            if session.ready_for_route_lookup
            else SessionStage.LANGUAGE_CONFIRMED
        )

        session.history.append(
            CallTurn(
                role="ai",
                text=reply_text,
                language_code=session.effective_voice_language,
            )
        )
        self._persist_session(session)
        return SessionTurnResponse(
            session_id=session.session_id,
            stage=session.stage,
            caller_transcript=transcript,
            ai_reply=reply_text,
            selected_language_code=session.selected_language_code,
            effective_voice_language=session.effective_voice_language,
            detection_method=method,
            needs_clarification=False,
            tts_language_code=session.effective_voice_language or "en",
            travel_slots=session.travel_slots,
            ready_for_route_lookup=session.ready_for_route_lookup,
        )

    def _handle_fallback_confirmation(
        self, session: CallSession, utterance: str
    ) -> SessionTurnResponse:
        tokens = set(re.findall(r"[a-zA-Z]+", utterance.lower()))

        explicit = self._detector.detect(utterance)
        if explicit.matched and explicit.language_code:
            res = explicit.resolution
            if res and not res.fallback_offered:
                return self._confirm_language(
                    session=session,
                    selected_code=explicit.language_code,
                    effective_code=explicit.language_code,
                    reply_text=explicit.message,
                    method=explicit.detection_method,
                    transcript=utterance,
                )

        if tokens & _AFFIRMATIVE_WORDS:
            fallback_code = (
                session.pending_fallback_language
                or get_settings().default_fallback_language
            )
            fallback_lang = self._registry.get(fallback_code)
            prompt = (
                fallback_lang.confirmation_prompt
                if fallback_lang and fallback_lang.confirmation_prompt
                else f"Okay, continuing in {fallback_lang.name if fallback_lang else fallback_code}."
            )
            return self._confirm_language(
                session=session,
                selected_code=session.selected_language_code or fallback_code,
                effective_code=fallback_code,
                reply_text=prompt,
                method="fallback_confirmed",
                transcript=utterance,
            )

        if tokens & _NEGATIVE_WORDS:
            msg = (
                "I understand. Please say the name of another Indian language you prefer, "
                "or I am transferring your call to a human support agent."
            )
            session.history.append(CallTurn(role="ai", text=msg, language_code="en"))
            self._escalate_session(session, reason="Caller declined fallback language")
            self._persist_session(session)
            return SessionTurnResponse(
                session_id=session.session_id,
                stage=session.stage,
                caller_transcript=utterance,
                ai_reply=msg,
                selected_language_code=session.selected_language_code,
                effective_voice_language=None,
                detection_method="fallback_declined",
                needs_clarification=True,
                tts_language_code="en",
                travel_slots=session.travel_slots,
                ready_for_route_lookup=False,
                handoff_triggered=True,
            )

        fallback_name = (
            self._registry.get(session.pending_fallback_language).name
            if session.pending_fallback_language
            and self._registry.get(session.pending_fallback_language)
            else "Hindi or English"
        )
        msg = f"Please say yes to continue in {fallback_name}, or tell me another language."
        session.history.append(CallTurn(role="ai", text=msg, language_code="en"))
        self._persist_session(session)
        return SessionTurnResponse(
            session_id=session.session_id,
            stage=session.stage,
            caller_transcript=utterance,
            ai_reply=msg,
            detection_method="fallback_reprompt",
            needs_clarification=True,
            tts_language_code="en",
            travel_slots=session.travel_slots,
            ready_for_route_lookup=False,
        )

    def _switch_language_mid_call(
        self, session: CallSession, target_phrase: str, original_utterance: str
    ) -> Optional[SessionTurnResponse]:
        switch_result = self._detector.detect(target_phrase)
        if not (switch_result.matched and switch_result.language_code):
            return None

        res = switch_result.resolution
        if res and res.fallback_offered and res.effective_voice_language:
            session.selected_language_code = switch_result.language_code
            session.pending_fallback_language = res.effective_voice_language
            session.stage = SessionStage.AWAITING_FALLBACK_CONFIRMATION
            session.history.append(
                CallTurn(role="ai", text=switch_result.message, language_code="en")
            )
            self._persist_session(session)
            return SessionTurnResponse(
                session_id=session.session_id,
                stage=session.stage,
                caller_transcript=original_utterance,
                ai_reply=switch_result.message,
                selected_language_code=switch_result.language_code,
                detection_method="language_switch_fallback",
                needs_clarification=True,
                tts_language_code="en",
                travel_slots=session.travel_slots,
                ready_for_route_lookup=session.ready_for_route_lookup,
            )

        return self._confirm_language(
            session=session,
            selected_code=switch_result.language_code,
            effective_code=switch_result.language_code,
            reply_text=switch_result.message,
            method="language_switch",
            transcript=original_utterance,
        )

    def process_turn(
        self,
        session_id: str,
        utterance: str,
        auto_lookup_route: bool = True,
        origin_gps: Optional[tuple[float, float]] = None,
    ) -> SessionTurnResponse:
        """Process a caller turn: language selection, Gemini NLU, routes, or handoff."""
        session = self.get_session(session_id)
        if session is None:
            raise KeyError(f"Session '{session_id}' not found.")

        cleaned = (utterance or "").strip()
        active_lang = session.effective_voice_language or "en"
        session.history.append(
            CallTurn(role="caller", text=cleaned, language_code=active_lang)
        )

        if session.stage == SessionStage.AWAITING_FALLBACK_CONFIRMATION:
            return self._handle_fallback_confirmation(session, cleaned)

        if session.stage in {
            SessionStage.LANGUAGE_CONFIRMED,
            SessionStage.READY_FOR_ROUTE_LOOKUP,
            SessionStage.ROUTE_PROVIDED,
        }:
            if self._conversation.is_explicit_language_switch_request(cleaned):
                switched = self._switch_language_mid_call(session, cleaned, cleaned)
                if switched is not None:
                    return switched

            history_dicts = [
                {"role": turn.role, "text": turn.text, "language_code": turn.language_code}
                for turn in session.history[:-1]
            ]
            ai_result = self._conversation.handle_travel_utterance(
                utterance=cleaned,
                current_slots=session.travel_slots,
                history=history_dicts,
                active_language_code=active_lang,
            )

            if ai_result.requested_language_change:
                switched = self._switch_language_mid_call(
                    session, ai_result.requested_language_change, cleaned
                )
                if switched is not None:
                    return switched

            session.travel_slots = ai_result.travel_slots
            session.ready_for_route_lookup = ai_result.ready_for_route_lookup

            if self._conversation.should_handoff_to_human(
                ai_result.intent, ai_result.wants_human_agent
            ):
                session.history.append(
                    CallTurn(role="ai", text=ai_result.reply_text, language_code=active_lang)
                )
                self._escalate_session(session, reason="Caller requested human support")
                self._persist_session(session)
                return SessionTurnResponse(
                    session_id=session.session_id,
                    stage=session.stage,
                    caller_transcript=cleaned,
                    ai_reply=ai_result.reply_text,
                    selected_language_code=session.selected_language_code,
                    effective_voice_language=active_lang,
                    detection_method="remembered_session_language",
                    tts_language_code=active_lang,
                    travel_slots=session.travel_slots,
                    ready_for_route_lookup=False,
                    handoff_triggered=True,
                    ai_provider=ai_result.ai_provider,
                )

            route_plan: Optional[RoutePlanResponse] = None
            reply_text = ai_result.reply_text
            handoff_triggered = False

            if ai_result.ready_for_route_lookup and auto_lookup_route:
                route_plan = self._route_finder.find_routes(
                    origin_query=session.travel_slots.starting_location or "",
                    destination_query=session.travel_slots.destination or "",
                    preferred_transport=session.travel_slots.preferred_transport.value,
                    origin_gps=origin_gps,
                    language_code=active_lang,
                )
                session.last_route_plan = route_plan
                if route_plan.found:
                    session.stage = SessionStage.ROUTE_PROVIDED
                    reply_text = self._conversation.assistant.explain_verified_routes(
                        route_plan, language_code=active_lang
                    )
                else:
                    session.location_attempts += 1
                    reply_text = route_plan.explanation_text
                    if session.location_attempts >= 2:
                        self._escalate_session(
                            session,
                            reason=route_plan.error or "Unresolved location or route",
                        )
                        handoff_triggered = True
                        reply_text += " Connecting you to a human support agent for assistance."
                    else:
                        session.stage = SessionStage.LANGUAGE_CONFIRMED
            elif ai_result.ready_for_route_lookup:
                session.stage = SessionStage.READY_FOR_ROUTE_LOOKUP
            else:
                session.stage = SessionStage.LANGUAGE_CONFIRMED

            session.history.append(
                CallTurn(role="ai", text=reply_text, language_code=active_lang)
            )
            self._persist_session(session)
            return SessionTurnResponse(
                session_id=session.session_id,
                stage=session.stage,
                caller_transcript=cleaned,
                ai_reply=reply_text,
                selected_language_code=session.selected_language_code,
                effective_voice_language=active_lang,
                detection_method="remembered_session_language",
                needs_clarification=ai_result.needs_clarification,
                tts_language_code=active_lang,
                travel_slots=session.travel_slots,
                ready_for_route_lookup=session.ready_for_route_lookup,
                route_plan=route_plan,
                handoff_triggered=handoff_triggered,
                ai_provider=ai_result.ai_provider,
            )

        # Stage 0: Initial voice-based language selection
        detection = self._detector.detect(cleaned)
        if detection.matched and detection.language_code and detection.resolution:
            res = detection.resolution
            if res.fallback_offered and res.effective_voice_language:
                session.selected_language_code = detection.language_code
                session.selected_language_name = detection.language_name
                session.pending_fallback_language = res.effective_voice_language
                session.stage = SessionStage.AWAITING_FALLBACK_CONFIRMATION
                session.history.append(
                    CallTurn(role="ai", text=detection.message, language_code="en")
                )
                self._persist_session(session)
                return SessionTurnResponse(
                    session_id=session.session_id,
                    stage=session.stage,
                    caller_transcript=cleaned,
                    ai_reply=detection.message,
                    selected_language_code=detection.language_code,
                    detection_method=detection.detection_method,
                    needs_clarification=True,
                    tts_language_code="en",
                    travel_slots=session.travel_slots,
                )

            return self._confirm_language(
                session=session,
                selected_code=detection.language_code,
                effective_code=detection.language_code,
                reply_text=detection.message,
                method=detection.detection_method,
                transcript=cleaned,
            )

        # Unclear language -> ask to repeat (never guess randomly!)
        session.language_attempts += 1
        if session.language_attempts >= session.max_language_retries:
            settings = get_settings()
            fallback_code = settings.default_fallback_language
            fallback_lang = self._registry.get(fallback_code)
            fallback_name = fallback_lang.name if fallback_lang else "Hindi"
            session.pending_fallback_language = fallback_code
            session.stage = SessionStage.AWAITING_FALLBACK_CONFIRMATION
            msg = (
                f"Sorry, I still could not catch your language clearly. "
                f"Would you like to continue in {fallback_name}, or say English?"
            )
        else:
            msg = detection.message

        session.history.append(CallTurn(role="ai", text=msg, language_code="en"))
        self._persist_session(session)
        return SessionTurnResponse(
            session_id=session.session_id,
            stage=session.stage,
            caller_transcript=cleaned,
            ai_reply=msg,
            detection_method=detection.detection_method,
            needs_clarification=True,
            tts_language_code="en",
            travel_slots=session.travel_slots,
        )


@lru_cache
def get_session_manager() -> SessionManager:
    """Return a cached singleton SessionManager."""
    return SessionManager()
