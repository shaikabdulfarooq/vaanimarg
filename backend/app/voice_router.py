"""Voice Assistant FastAPI router wrapping voice_assistant/ modules with safe lazy loading."""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .resolver import resolve_utterance
from .router_engine import find_best_route

voice_router = APIRouter(prefix="/api/voice", tags=["voice"])

# Ensure repo root (containing voice_assistant/) is importable both locally and in Docker.
_CANDIDATE_ROOTS = [
    Path(__file__).resolve().parents[1],  # /code inside Docker
    Path(__file__).resolve().parents[2],  # repo root locally
]
for _root in _CANDIDATE_ROOTS:
    if (_root / "voice_assistant").is_dir() and str(_root) not in sys.path:
        sys.path.insert(0, str(_root))
        break

_VOICE_READY = False
_VOICE_IMPORT_ERROR: str | None = None
_va_identify_language = None
_va_classify_intent = None
_va_registry = None
_va_asr_status = None
_va_tts_status = None
_va_synthesize_text = None
_va_settings = None

# Core 11 Indian languages + English supported by the voice assistant registry
_ELEVEN_LANGUAGES = ["en", "te", "hi", "ta", "kn", "ml", "mr", "bn", "gu", "pa", "or", "ur"]


def _ensure_voice_loaded() -> bool:
    """Lazily import voice_assistant modules without blocking server startup."""
    global _VOICE_READY, _VOICE_IMPORT_ERROR
    global _va_identify_language, _va_classify_intent, _va_registry
    global _va_asr_status, _va_tts_status, _va_synthesize_text, _va_settings

    if _VOICE_READY:
        return True
    if _VOICE_IMPORT_ERROR is not None:
        return False

    try:
        from voice_assistant.config.settings import settings as va_settings
        from voice_assistant.intelligence.intent import classify_intent
        from voice_assistant.language.identification import identify_language
        from voice_assistant.speech.asr import get_provider_status as asr_status
        from voice_assistant.speech.language_registry import registry
        from voice_assistant.speech.tts import get_tts_status as tts_status
        from voice_assistant.speech.tts import synthesize_text

        _va_settings = va_settings
        _va_identify_language = identify_language
        _va_classify_intent = classify_intent
        _va_registry = registry
        _va_asr_status = asr_status
        _va_tts_status = tts_status
        _va_synthesize_text = synthesize_text
        _VOICE_READY = True
        return True
    except Exception as exc:  # pragma: no cover
        _VOICE_IMPORT_ERROR = str(exc)
        return False


class VoiceProcessRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Recognized voice transcript.")
    language: str | None = Field(default=None, description="Preferred language code (e.g. en, te, hi, en-IN, te-IN).")
    origin_lat: float | None = Field(default=None, ge=-90, le=90)
    origin_lon: float | None = Field(default=None, ge=-180, le=180)
    dest_lat: float | None = Field(default=None, ge=-90, le=90)
    dest_lon: float | None = Field(default=None, ge=-180, le=180)
    route_mode: str = Field(default="transit", description="transit, private_auto, or driving")


def _short_lang(lang: str | None) -> str:
    if not lang:
        return "en"
    return lang.strip().lower().split("-")[0]


@voice_router.get("/health")
def voice_health() -> dict[str, Any]:
    """Return available ASR/TTS providers and supported 11+ languages."""
    loaded = _ensure_voice_loaded()
    if not loaded:
        return {
            "status": "degraded",
            "voice_assistant_loaded": False,
            "error": _VOICE_IMPORT_ERROR,
            "providers": {
                "indicconformer": {"available": False},
                "indic_tts": {"available": False},
                "browser_fallback": {"available": True},
            },
            "supported_languages": _ELEVEN_LANGUAGES,
        }

    asr_info = _va_asr_status()
    tts_info = _va_tts_status()
    langs_obj = _va_registry.to_public_dict().get("languages", []) if hasattr(_va_registry, "to_public_dict") else _ELEVEN_LANGUAGES
    all_langs = (
        list(langs_obj.keys())
        if isinstance(langs_obj, dict)
        else [item["code"] if isinstance(item, dict) and "code" in item else str(item) for item in langs_obj]
    )
    return {
        "status": "ok",
        "voice_assistant_loaded": True,
        "asr_provider": _va_settings.asr_provider,
        "tts_provider": _va_settings.tts_provider,
        "providers": {
            "indicconformer": {
                "available": bool(asr_info.get("provider") == "indicconformer" and asr_info.get("asr_available")),
                "active": asr_info.get("provider") == "indicconformer",
            },
            "indic_tts": {
                "available": bool(tts_info.get("provider") == "indic_tts" and tts_info.get("tts_available")),
                "active": tts_info.get("provider") == "indic_tts",
            },
            "browser_fallback": {
                "available": True,
                "active": _va_settings.asr_provider == "webspeech" or _va_settings.tts_provider == "webspeech",
            },
        },
        "supported_languages": _ELEVEN_LANGUAGES,
        "all_registered_languages": all_langs,
    }


@voice_router.get("/languages")
def voice_languages() -> dict[str, Any]:
    if not _ensure_voice_loaded():
        return {"languages": {c: {"code": c} for c in _ELEVEN_LANGUAGES}}
    return _va_registry.to_public_dict()


@voice_router.post("/process")
async def voice_process(req: VoiceProcessRequest) -> dict[str, Any]:
    """Run voice LID + intent extraction + VaaniMarg place resolution & routing."""
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text must not be empty.")

    pref_lang = _short_lang(req.language)
    detected_lang = pref_lang
    intent_action = "navigate_to_destination"
    intent_confidence = 0.7
    entities: dict[str, Any] = {}

    if _ensure_voice_loaded():
        try:
            det = _va_identify_language(text, preferred=pref_lang)
            if det and getattr(det, "code", None):
                detected_lang = det.code
        except Exception:
            pass
        try:
            intent = _va_classify_intent(text, detected_lang)
            if intent:
                intent_action = intent.action
                intent_confidence = float(intent.confidence)
                entities = dict(intent.entities or {})
        except Exception:
            pass

    # Prefer structured entities if intent extracted both, otherwise pass full utterance
    # to resolver.py (which uses _is_command_phrase() and filler-word stripping).
    utterance_for_resolver = text
    if entities.get("origin") and entities.get("destination"):
        utterance_for_resolver = f"{entities['origin']} to {entities['destination']}"
    elif entities.get("destination") and not entities.get("origin"):
        utterance_for_resolver = str(entities["destination"])

    resolved = resolve_utterance(
        utterance_for_resolver,
        origin_lat=req.origin_lat,
        origin_lon=req.origin_lon,
        dest_lat=req.dest_lat,
        dest_lon=req.dest_lon,
    )
    # Fallback to raw utterance if entity-condensed string didn't resolve
    if not resolved.get("destination") and utterance_for_resolver != text:
        resolved = resolve_utterance(
            text,
            origin_lat=req.origin_lat,
            origin_lon=req.origin_lon,
            dest_lat=req.dest_lat,
            dest_lon=req.dest_lon,
        )

    origin = resolved.get("origin")
    destination = resolved.get("destination")

    route_result: dict[str, Any] | None = None
    spoken_en = ""
    spoken_te = ""

    if origin and destination:
        mode = req.route_mode if req.route_mode in ("transit", "private_auto", "driving") else "transit"
        plan = find_best_route(origin, destination, route_mode=mode)
        plan["query"] = text
        plan["language"] = detected_lang
        plan["resolved"] = resolved
        plan["route_mode"] = mode
        route_result = plan
        spoken_en = plan.get("spoken_instruction_en") or f"Route to {destination['name']}."
        spoken_te = plan.get("spoken_instruction_te") or spoken_en
    elif destination:
        spoken_en = f"Located {destination['name']}."
        spoken_te = f"{destination['name']} స్థానం గుర్తించబడింది."
    else:
        spoken_en = "Sorry, I could not find that place. Please try another landmark or bus stand."
        spoken_te = "క్షమించండి, ఆ స్థలం కనుగొనబడలేదు. దయచేసి మరొక బస్సు స్టాండ్ లేదా ప్రాంతాన్ని చెప్పండి."

    spoken_response = spoken_te if detected_lang == "te" else spoken_en

    # Optional server-side TTS synthesis if a non-webspeech provider is configured
    tts_audio_b64: str | None = None
    tts_mime: str | None = None
    if _ensure_voice_loaded() and _va_settings.tts_provider != "webspeech":
        try:
            tts_res = await _va_synthesize_text(spoken_response, detected_lang)
            if tts_res.get("ok") and tts_res.get("audio"):
                tts_audio_b64 = base64.b64encode(tts_res["audio"]).decode("ascii")
                tts_mime = tts_res.get("mime_type") or "audio/wav"
        except Exception:
            pass

    return {
        "status": "ok",
        "query": text,
        "detected_language": detected_lang,
        "intent": intent_action,
        "confidence": intent_confidence,
        "entities": entities,
        "origin": origin,
        "destination": destination,
        "resolved": resolved,
        "route": route_result,
        "spoken_response": spoken_response,
        "spoken_instruction_en": spoken_en,
        "spoken_instruction_te": spoken_te,
        "tts_audio_base64": tts_audio_b64,
        "tts_mime_type": tts_mime,
    }
