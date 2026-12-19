"""Gemini conversational AI & structured travel-slot extractor for VaaniMarg."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Optional

from app.config import Settings, get_settings
from app.models.conversation import (
    AssistantTurnResult,
    ConversationIntent,
    GeminiTurnOutput,
    TransportPreference,
    TravelSlots,
)
from app.models.transport import RoutePlanResponse
from app.services.language_registry import LanguageRegistry, get_language_registry

# Localized prompts for the 3 core travel questions and summary confirmation
_LOCALIZED_QUESTIONS: dict[str, dict[str, str]] = {
    "te": {
        "ask_start": "మీరు ప్రస్తుతం ఎక్కడి నుంచి ప్రయాణం ప్రారంభించాలనుకుంటున్నారు?",
        "ask_dest": "మీరు ఎక్కడికి వెళ్లాలనుకుంటున్నారు?",
        "ask_mode": "మీరు బస్సులో వెళ్లాలనుకుంటున్నారా, షేర్ ఆటోలోనా, లేక సులభమైన మార్గం కావాలా?",
        "unclear": "క్షమించండి, నాకు స్పష్టంగా అర్థం కాలేదు. మీరు ఎక్కడి నుంచి ఎక్కడికి వెళ్లాలనుకుంటున్నారో దయచేసి మళ్ళీ చెప్పండి.",
        "ready": "సరే! {start} నుంచి {dest} కు ({mode}) వెళ్లే సరైన రవాణా మార్గాలు మరియు ఛార్జీల వివరాలు ఇప్పుడు తనిఖీ చేస్తున్నాను.",
    },
    "hi": {
        "ask_start": "आप अभी कहाँ से यात्रा शुरू करना चाहते हैं?",
        "ask_dest": "आप कहाँ जाना चाहते हैं?",
        "ask_mode": "क्या आप बस से जाना पसंद करेंगे, शेयर ऑटो से, या सबसे आसान रास्ता चाहते हैं?",
        "unclear": "माफ कीजिए, मैं ठीक से समझ नहीं पाया। कृपया दोबारा बताएं कि आप कहाँ से कहाँ जाना चाहते हैं।",
        "ready": "ठीक है! मैं {start} से {dest} ({mode}) तक के उपलब्ध बस या शेयर ऑटो मार्ग और किराए की जानकारी जांच रहा हूँ।",
    },
    "ta": {
        "ask_start": "நீங்கள் இப்போது எங்கிருந்து பயணத்தைத் தொடங்க விரும்புகிறீர்கள்?",
        "ask_dest": "நீங்கள் எங்கே செல்ல விரும்புகிறீர்கள்?",
        "ask_mode": "நீங்கள் பேருந்தில் செல்ல விரும்புகிறீர்களா, ஷேர் ஆட்டோவில் செல்ல விரும்புகிறீர்களா, அல்லது எளிதான வழியை விரும்புகிறீர்களா?",
        "unclear": "மன்னிக்கவும், எனக்குத் தெளிவாகப் புரியவில்லை. தயவுசெய்து எங்கிருந்து எங்கே செல்ல வேண்டும் என்று மீண்டும் சொல்லுங்கள்.",
        "ready": "சரி! {start} இலிருந்து {dest} செல்ல ({mode}) கிடைக்கும் வழிகள் மற்றும் கட்டண விவரங்களைச் சரிபார்க்கிறேன்.",
    },
    "kn": {
        "ask_start": "ನೀವು ಈಗ ಎಲ್ಲಿಂದ ಪ್ರಯಾಣ ಆರಂಭಿಸಲು ಬಯಸುತ್ತೀರಿ?",
        "ask_dest": "ನೀವು ಎಲ್ಲಿಗೆ ಹೋಗಲು ಬಯಸುತ್ತೀರಿ?",
        "ask_mode": "ನೀವು ಬಸ್ಸಿನಲ್ಲಿ ಹೋಗಲು ಬಯಸುತ್ತೀರಾ, ಶೇರ್ ಆಟೋದಲ್ಲಾ, ಅಥವಾ ಸುಲಭವಾದ ಮಾರ್ಗ ಬೇಕೇ?",
        "unclear": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಸ್ಪಷ್ಟವಾಗಿ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಎಲ್ಲಿಂದ ಎಲ್ಲಿಗೆ ಹೋಗಬೇಕು ಎಂದು ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.",
        "ready": "ಸರಿ! {start} ಇಂದ {dest} ಗೆ ({mode}) ಲಭ್ಯವಿರುವ ಮಾರ್ಗಗಳು ಮತ್ತು ದರದ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸುತ್ತಿದ್ದೇನೆ.",
    },
    "en": {
        "ask_start": "Where are you currently located?",
        "ask_dest": "Where would you like to go?",
        "ask_mode": "Would you prefer a bus, a shared auto, or the easiest available route?",
        "unclear": "Sorry, I did not catch that clearly. Please tell me your starting location or destination.",
        "ready": "Got it! I will check verified public transport routes and fares from {start} to {dest} preferring {mode}.",
    },
}

_MODE_LABELS: dict[str, dict[TransportPreference, str]] = {
    "te": {
        TransportPreference.BUS: "బస్సు",
        TransportPreference.SHARED_AUTO: "షేర్ ఆటో",
        TransportPreference.EASIEST: "సులభమైన మార్గం",
        TransportPreference.ANY: "ఏదైనా సరే",
        TransportPreference.UNKNOWN: "సులభమైన మార్గం",
    },
    "hi": {
        TransportPreference.BUS: "बस",
        TransportPreference.SHARED_AUTO: "शेयर ऑटो",
        TransportPreference.EASIEST: "सबसे आसान रास्ता",
        TransportPreference.ANY: "कोई भी उपलब्ध साधन",
        TransportPreference.UNKNOWN: "सबसे आसान रास्ता",
    },
    "en": {
        TransportPreference.BUS: "bus",
        TransportPreference.SHARED_AUTO: "shared auto",
        TransportPreference.EASIEST: "easiest route",
        TransportPreference.ANY: "any available option",
        TransportPreference.UNKNOWN: "easiest route",
    },
}


class GeminiAssistant:
    """Conversational NLU & structured slot extractor backed by Gemini."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        registry: Optional[LanguageRegistry] = None,
        genai_client: Optional[object] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._registry = registry or get_language_registry()
        self._genai_client = genai_client

    @property
    def is_configured(self) -> bool:
        return self._settings.gemini_configured

    def _get_client(self):
        if self._genai_client is not None:
            return self._genai_client
        from google import genai

        self._genai_client = genai.Client(api_key=self._settings.gemini_api_key)
        return self._genai_client

    def _build_system_prompt(
        self, language_code: str, language_name: str, native_name: str
    ) -> str:
        return (
            f"You are VaaniMarg, a helpful, patient public-transportation voice assistant for callers in India.\n"
            f"Active caller language: {language_name} ({native_name}, code='{language_code}').\n\n"
            "STRICT RULES:\n"
            "1. ALWAYS write `reply_in_caller_language` strictly in the active caller language (using natural spoken phrasing, no markdown, no bullet points, no emojis).\n"
            "2. Understand natural speech, rural/semi-urban accents, and code-mixed Indian speech "
            "(examples: 'Naku Samalkot nunchi Aditya college vellali', 'Mujhe railway station se college jaana hai').\n"
            "3. Extract structured slots cleanly: `starting_location`, `destination`, `preferred_transport`, and `additional_requirements`. Always transliterate/normalize place names in `starting_location` and `destination` to standard English/Latin spelling (for example 'సామర్లకోట స్టేషన్' -> 'Samalkot Railway Station', 'ఆదిత్య కాలేజీ' -> 'Aditya College', 'रेलवे स्टेशन' -> 'railway station') while keeping `reply_in_caller_language` strictly in the active caller language.\n"
            "4. Preserve existing known slots unless the caller explicitly changes their mind or corrects a place.\n"
            "5. Ask for only ONE missing item at a time in this order:\n"
            "   (a) Starting location (Where are you currently located?)\n"
            "   (b) Destination (Where would you like to go?)\n"
            "   (c) Transport preference (bus, shared_auto, or easiest available route)\n"
            "6. NEVER invent, guess, or mention bus numbers, route steps, transfer points, fares, timings, or fake places.\n"
            "7. Once starting_location, destination, and preferred_transport are known, acknowledge them clearly and say you are checking verified routes.\n"
            "8. If the caller asks to speak another language, set `intent='change_language'` and `requested_language_change`.\n"
            "9. If the caller asks for a human/operator/customer care, set `intent='request_human_agent'` and `wants_human_agent=True`."
        )

    def _merge_slots(
        self,
        existing: TravelSlots,
        new_start: Optional[str],
        new_dest: Optional[str],
        new_mode: TransportPreference,
        new_reqs: list[str],
        language_code: str,
    ) -> TravelSlots:
        merged_reqs = list(existing.additional_requirements)
        for req in new_reqs:
            cleaned_req = req.strip()
            if cleaned_req and cleaned_req not in merged_reqs:
                merged_reqs.append(cleaned_req)

        return TravelSlots(
            starting_location=(new_start.strip() if new_start and new_start.strip() else existing.starting_location),
            destination=(new_dest.strip() if new_dest and new_dest.strip() else existing.destination),
            preferred_transport=(
                new_mode
                if new_mode != TransportPreference.UNKNOWN
                else existing.preferred_transport
            ),
            language_code=language_code,
            additional_requirements=merged_reqs,
        )

    @staticmethod
    def _is_ready_for_lookup(slots: TravelSlots) -> bool:
        return bool(
            slots.starting_location
            and slots.destination
            and slots.preferred_transport != TransportPreference.UNKNOWN
        )

    def _localized_text(self, language_code: str, key: str, **kwargs: str) -> str:
        lang_pack = _LOCALIZED_QUESTIONS.get(language_code) or _LOCALIZED_QUESTIONS["en"]
        template = lang_pack.get(key) or _LOCALIZED_QUESTIONS["en"][key]
        return template.format(**kwargs)

    def _rule_based_turn(
        self,
        utterance: str,
        current_slots: TravelSlots,
        language_code: str,
        error_note: Optional[str] = None,
    ) -> AssistantTurnResult:
        """Deterministic offline/fallback extractor used when Gemini is not configured."""
        text = (utterance or "").strip()
        lower = text.lower()

        if any(
            w in lower
            for w in (
                "human",
                "agent",
                "operator",
                "customer care",
                "help desk",
                "representative",
                "support",
                "sahayam",
                "సహాయం",
                "madad",
                "मदद",
            )
        ):
            return AssistantTurnResult(
                intent=ConversationIntent.REQUEST_HUMAN_AGENT,
                travel_slots=current_slots,
                reply_text="Connecting you to a human support agent who can assist you further.",
                ready_for_route_lookup=False,
                wants_human_agent=True,
                ai_provider="rule_based_fallback",
                error=error_note,
            )

        extracted_start: Optional[str] = None
        extracted_dest: Optional[str] = None
        extracted_mode = TransportPreference.UNKNOWN
        extra_reqs: list[str] = []

        # Transport preference detection (avoid matching 'bus' inside 'bus stand/stop')
        cleaned_for_mode = re.sub(r"\bbus\s+(?:stand|stop|station|complex|depot)\b", "", lower)
        if any(k in cleaned_for_mode for k in ("shared auto", "share auto", "auto", "ఆటో", "ऑटो")):
            extracted_mode = TransportPreference.SHARED_AUTO
        elif re.search(r"\b(?:bus)\b", cleaned_for_mode) or any(k in cleaned_for_mode for k in ("బస్సు", "बस")):
            extracted_mode = TransportPreference.BUS
        elif any(k in cleaned_for_mode for k in ("easiest", "fastest", "any", "సులభ", "आसान")):
            extracted_mode = TransportPreference.EASIEST

        # Additional requirements detection
        if any(k in lower for k in ("luggage", "bag", "bags", "సామాను", "सामान")):
            extra_reqs.append("has_luggage")
        if any(k in lower for k in ("cheap", "low fare", "budget", "తక్కువ", "सस्ता")):
            extra_reqs.append("low_fare")
        if any(k in lower for k in ("morning", "early", "evening", "night")):
            extra_reqs.append("time_sensitive")

        # Code-mixed & English origin->destination patterns
        # 1) "from X to Y" or "X to Y" (when not "go to Y")
        m_en = re.search(r"\bfrom\s+([a-zA-Z0-9\s]+?)\s+to\s+([a-zA-Z0-9\s]+?)(?:\s+by\b|$|[,.])", text, re.I)
        m_bare_to = None
        if not m_en and not re.search(r"\b(?:go|going|want|like|need|travel)\s+to\b", text, re.I):
            m_bare_to = re.search(r"^\s*([a-zA-Z0-9\s]{2,}?)\s+to\s+([a-zA-Z0-9\s]{2,}?)(?:\s+by\b|$|[,.])", text, re.I)
        # 2) "X nunchi Y vellali" / "X nundi Y" (Telugu code-mixed)
        m_te = re.search(r"(?:naku|naaku)?\s*([a-zA-Z0-9\s]+?)\s+(?:nunchi|nundi|నుంచి|నుండి)\s+([a-zA-Z0-9\s]+?)(?:\s+(?:vellali|velali|velladaniki|వెళ్ళాలి|వెళ్లాలి)|$|[,.])", text, re.I)
        # 3) "X se Y jaana hai" (Hindi code-mixed)
        m_hi = re.search(r"(?:mujhe|mujhko)?\s*([a-zA-Z0-9\s]+?)\s+(?:se|से)\s+([a-zA-Z0-9\s]+?)(?:\s+(?:jaana|jana|जाना)|$|[,.])", text, re.I)
        # 4) Destination-only "I want to go to Y" / "to Y"
        m_dest_only = re.search(r"(?:go\s+to|going\s+to|reach|visit)\s+([a-zA-Z0-9\s]+?)(?:$|[,.])", text, re.I)

        if m_en:
            extracted_start, extracted_dest = m_en.group(1).strip(), m_en.group(2).strip()
        elif m_bare_to:
            extracted_start, extracted_dest = m_bare_to.group(1).strip(), m_bare_to.group(2).strip()
        elif m_te:
            extracted_start, extracted_dest = m_te.group(1).strip(), m_te.group(2).strip()
        elif m_hi:
            extracted_start, extracted_dest = m_hi.group(1).strip(), m_hi.group(2).strip()
        elif m_dest_only:
            extracted_dest = m_dest_only.group(1).strip()
        elif text and extracted_mode == TransportPreference.UNKNOWN:
            # Assign single location utterance to whichever slot is currently missing
            cleaned_loc = re.sub(r"^(?:i am at|i'm at|currently at|at|from)\s+", "", text, flags=re.I).strip(" .,")
            if cleaned_loc:
                if not current_slots.starting_location:
                    extracted_start = cleaned_loc
                elif not current_slots.destination:
                    extracted_dest = cleaned_loc

        merged = self._merge_slots(
            existing=current_slots,
            new_start=extracted_start,
            new_dest=extracted_dest,
            new_mode=extracted_mode,
            new_reqs=extra_reqs,
            language_code=language_code,
        )

        if not merged.starting_location:
            reply = self._localized_text(language_code, "ask_start")
            ready = False
        elif not merged.destination:
            reply = self._localized_text(language_code, "ask_dest")
            ready = False
        elif merged.preferred_transport == TransportPreference.UNKNOWN:
            reply = self._localized_text(language_code, "ask_mode")
            ready = False
        else:
            mode_map = _MODE_LABELS.get(language_code) or _MODE_LABELS["en"]
            mode_label = mode_map.get(merged.preferred_transport, merged.preferred_transport.value)
            reply = self._localized_text(
                language_code,
                "ready",
                start=merged.starting_location,
                dest=merged.destination,
                mode=mode_label,
            )
            ready = True

        return AssistantTurnResult(
            intent=ConversationIntent.PROVIDE_TRAVEL_INFO,
            travel_slots=merged,
            reply_text=reply,
            ready_for_route_lookup=ready,
            ai_provider="rule_based_fallback",
            error=error_note,
        )

    def process_travel_turn(
        self,
        utterance: str,
        current_slots: TravelSlots,
        history: list[dict[str, str]],
        language_code: str,
    ) -> AssistantTurnResult:
        """Process a caller's conversational turn using Gemini (or honest fallback)."""
        if not self.is_configured and self._genai_client is None:
            return self._rule_based_turn(utterance, current_slots, language_code)

        lang_cfg = self._registry.get(language_code)
        lang_name = lang_cfg.name if lang_cfg else language_code
        native_name = lang_cfg.native_name if lang_cfg else language_code

        system_prompt = self._build_system_prompt(language_code, lang_name, native_name)
        recent_history = history[-8:]
        context_payload = {
            "current_slots": current_slots.model_dump(),
            "recent_conversation": recent_history,
            "latest_caller_utterance": utterance,
        }

        import time

        last_exc: Optional[Exception] = None
        for attempt in range(2):
            try:
                client = self._get_client()
                response = client.models.generate_content(
                    model=self._settings.gemini_model,
                    contents=(
                        f"{system_prompt}\n\n"
                        f"Context JSON:\n{json.dumps(context_payload, ensure_ascii=False)}"
                    ),
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": GeminiTurnOutput,
                        "temperature": 0.2,
                    },
                )

                parsed: Optional[GeminiTurnOutput] = getattr(response, "parsed", None)
                if parsed is None and getattr(response, "text", None):
                    parsed = GeminiTurnOutput.model_validate_json(response.text)

                if parsed is None:
                    return self._rule_based_turn(
                        utterance,
                        current_slots,
                        language_code,
                        error_note="Gemini returned an empty structured response.",
                    )

                merged = self._merge_slots(
                    existing=current_slots,
                    new_start=parsed.starting_location,
                    new_dest=parsed.destination,
                    new_mode=parsed.preferred_transport,
                    new_reqs=parsed.additional_requirements,
                    language_code=language_code,
                )

                return AssistantTurnResult(
                    intent=parsed.intent,
                    travel_slots=merged,
                    reply_text=parsed.reply_in_caller_language.strip(),
                    ready_for_route_lookup=self._is_ready_for_lookup(merged),
                    requested_language_change=parsed.requested_language_change,
                    wants_human_agent=parsed.wants_human_agent,
                    needs_clarification=parsed.needs_clarification,
                    ai_provider="gemini",
                )
            except Exception as exc:
                last_exc = exc
                err_str = str(exc)
                if attempt == 0 and any(tok in err_str for tok in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    time.sleep(0.6)
                    continue
                break

        return self._rule_based_turn(
            utterance,
            current_slots,
            language_code,
            error_note=f"Gemini call failed ({last_exc}); used fallback extractor.",
        )

    def explain_verified_routes(
        self, route_plan: RoutePlanResponse, language_code: str
    ) -> str:
        """Explain ONLY verified Geographical API / NetworkX route results in caller's language."""
        if not route_plan.found or route_plan.best_option is None:
            return route_plan.explanation_text

        option = route_plan.best_option
        if self.is_configured or self._genai_client is not None:
            lang_cfg = self._registry.get(language_code)
            lang_name = lang_cfg.name if lang_cfg else language_code
            prompt = (
                f"You are VaaniMarg. Explain this VERIFIED public transport route in {lang_name} "
                f"(code='{language_code}') using short, clear spoken sentences.\n"
                "STRICT RULES:\n"
                "1. Mention ONLY the exact stop names, transport modes, route names, durations, and fares in the JSON.\n"
                "2. NEVER invent any stop, bus number, fare, or timing.\n"
                "3. If `fare_status` is 'unavailable', explicitly say fare information is unavailable.\n"
                "4. If `fare_status` is 'partial', mention the known leg fares and state the remaining fare is unavailable.\n"
                f"Verified Route JSON:\n{option.model_dump_json()}"
            )
            try:
                client = self._get_client()
                resp = client.models.generate_content(
                    model=self._settings.gemini_model,
                    contents=prompt,
                    config={"temperature": 0.1},
                )
                if getattr(resp, "text", None) and resp.text.strip():
                    return resp.text.strip()
            except Exception:
                pass

        # Deterministic verified template formatter (used when Gemini is unconfigured/offline)
        legs_text_en = []
        for idx, leg in enumerate(option.legs):
            mode_word = "shared auto" if leg.mode == "shared_auto" else leg.mode
            prefix = "First, " if idx == 0 else "From there, "
            legs_text_en.append(
                f"{prefix}take the {mode_word} from {leg.from_stop} towards {leg.to_stop}"
            )
        base_summary = ". ".join(legs_text_en) + "."

        if option.fare_status == "available" and option.total_fare_inr is not None:
            fare_note = f" Estimated total fare is Rs. {option.total_fare_inr:.0f}."
        elif option.fare_status == "partial" and option.total_fare_inr is not None:
            fare_note = (
                f" Partial verified fare is Rs. {option.total_fare_inr:.0f}; "
                "fare for one or more legs is unavailable."
            )
        else:
            fare_note = " Fare information is currently unavailable."

        if language_code == "te":
            te_steps = []
            for idx, leg in enumerate(option.legs):
                mode_te = "షేర్ ఆటో" if leg.mode == "shared_auto" else "బస్సు"
                prefix = "మొదట " if idx == 0 else "అక్కడి నుంచి "
                te_steps.append(
                    f"{prefix}{leg.from_stop} నుంచి {leg.to_stop} కు {mode_te} లో వెళ్లండి"
                )
            te_fare = (
                f" మొత్తం అంచనా ఛార్జీ సుమారు ₹{option.total_fare_inr:.0f}."
                if option.fare_status == "available" and option.total_fare_inr is not None
                else " ఛార్జీ వివరాలు ప్రస్తుతం అందుబాటులో లేవు."
            )
            return ". ".join(te_steps) + "." + te_fare

        if language_code == "hi":
            hi_steps = []
            for idx, leg in enumerate(option.legs):
                mode_hi = "शेयर ऑटो" if leg.mode == "shared_auto" else "बस"
                prefix = "सबसे पहले " if idx == 0 else "वहाँ से "
                hi_steps.append(
                    f"{prefix}{leg.from_stop} से {leg.to_stop} के लिए {mode_hi} लें"
                )
            hi_fare = (
                f" कुल अनुमानित किराया ₹{option.total_fare_inr:.0f} है।"
                if option.fare_status == "available" and option.total_fare_inr is not None
                else " किराए की जानकारी अभी उपलब्ध नहीं है।"
            )
            return "। ".join(hi_steps) + "।" + hi_fare

        return base_summary + fare_note


@lru_cache
def get_gemini_assistant() -> GeminiAssistant:
    """Return a cached GeminiAssistant singleton."""
    return GeminiAssistant()
