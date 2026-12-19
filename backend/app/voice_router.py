"""Voice Assistant FastAPI router wrapping voice_assistant/ modules with safe lazy loading."""

from __future__ import annotations

import base64
import json
import math
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .resolver import resolve_utterance
from .router_engine import DATA_DIR, load_stops, plan_route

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
    session_id: str | None = Field(default="default", description="Conversation session ID for multi-turn memory.")
    user_lat: float | None = Field(default=None, ge=-90, le=90)
    user_lon: float | None = Field(default=None, ge=-180, le=180)
    origin_lat: float | None = Field(default=None, ge=-90, le=90)
    origin_lon: float | None = Field(default=None, ge=-180, le=180)
    dest_lat: float | None = Field(default=None, ge=-90, le=90)
    dest_lon: float | None = Field(default=None, ge=-180, le=180)
    destination_stop_id: str | None = Field(default=None)
    route_mode: str = Field(default="transit", description="transit, private_auto, or driving")


_VOICE_SESSIONS: dict[str, dict[str, Any]] = {}

_GENERIC_CAT_PATTERNS: list[tuple[re.Pattern[str], tuple[str, ...], str]] = [
    (re.compile(r"\b(railway\s*station|train\s*station|station)\b", re.I), ("railway_station", "bus_station"), "railway station"),
    (re.compile(r"\b(bus\s*stand|bus\s*stop|bus\s*station|rtc)\b", re.I), ("bus_station", "bus_stop"), "bus stand"),
    (re.compile(r"\b(auto\s*stand|auto\s*rickshaw|auto)\b", re.I), ("auto_stand", "bus_stop"), "auto stand"),
    (re.compile(r"\b(hospital|clinic|doctor|medical)\b", re.I), ("hospital",), "hospital"),
    (re.compile(r"\b(market|bazaar|shop|store)\b", re.I), ("marketplace", "shop"), "market"),
    (re.compile(r"\b(college|university|school)\b", re.I), ("college",), "college"),
    (re.compile(r"\b(temple|gudi|mandir)\b", re.I), ("temple",), "temple"),
]

_LAYER_TOGGLE_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\b(bus\s*stand|bus\s*stop)s?\b", re.I), "bus_stop", "Bus Stands"),
    (re.compile(r"\b(auto\s*stand)s?\b", re.I), "auto_stand", "Auto Stands"),
    (re.compile(r"\b(traffic\s*signal|signal)s?\b", re.I), "traffic_signals", "Traffic Signals"),
    (re.compile(r"\b(hospital)s?\b", re.I), "hospitals", "Hospitals"),
    (re.compile(r"\b(college|school)s?\b", re.I), "educational", "Colleges"),
    (re.compile(r"\b(market|shop)s?\b", re.I), "all", "All Places"),
]


def _dist_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _find_nearest_place_by_cats(lat: float, lon: float, cats: tuple[str, ...]) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_d = 1e9
    for s in load_stops():
        if s.get("type") in cats:
            d = _dist_km(lat, lon, float(s["lat"]), float(s["lon"]))
            if d < best_d:
                best_d = d
                best = {
                    "name": s.get("name", ""), "lat": float(s["lat"]), "lon": float(s["lon"]),
                    "kind": "curated_stop", "source": "stops.json",
                    "place_id": s.get("stop_id", ""), "stop_id": s.get("stop_id", ""),
                    "district": s.get("district", ""), "state": s.get("state", ""),
                    "category": s.get("type", "bus_stop"), "distance_km": round(d, 2),
                }
    db_path = DATA_DIR / "india_master" / "india_places.db"
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            ph = ",".join("?" for _ in cats)
            rows = conn.execute(
                f"SELECT place_id, name, category, district, state, latitude, longitude, source "
                f"FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? AND category IN ({ph}) LIMIT 80",
                (lat - 0.35, lat + 0.35, lon - 0.35, lon + 0.35, *cats),
            ).fetchall()
            for r in rows:
                d = _dist_km(lat, lon, float(r["latitude"]), float(r["longitude"]))
                if d < best_d:
                    best_d = d
                    best = {
                        "name": r["name"], "lat": float(r["latitude"]), "lon": float(r["longitude"]),
                        "kind": "db_place", "source": r["source"] or "india_places.db",
                        "place_id": r["place_id"], "district": r["district"] or "",
                        "state": r["state"] or "", "category": r["category"], "distance_km": round(d, 2),
                    }
        finally:
            conn.close()
    return best


def _extract_mode_override(text: str) -> str | None:
    tl = text.lower()
    if any(w in tl for w in ("by auto", "in auto", "shared auto", "take auto", "auto lo", "ऑटो")):
        return "private_auto"
    if any(w in tl for w in ("by bus", "rtc bus", "bus lo", "बस")):
        return "transit"
    if any(w in tl for w in ("by car", "cab", "taxi", "drive", "car lo", "कैब", "कार")):
        return "driving"
    if any(w in tl for w in ("walk", "walking", "on foot")):
        return "walking"
    return None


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


from app.gemini_voice import generate_natural_reply_gemini, process_voice_message
from app.openai_voice import (
    extract_transit_intent_openai,
    generate_natural_reply_openai,
    transcribe_audio_openai,
)


@voice_router.post("/asr")
async def voice_asr(request: Request, language: str = "en") -> dict[str, Any]:
    """Accept optional MediaRecorder audio upload and transcribe via OpenAI gpt-transcribe or fallback."""
    raw_bytes = b""
    filename = "audio.webm"
    eff_lang = language
    ctype = (request.headers.get("content-type") or "").lower()
    if "multipart/form-data" in ctype:
        try:
            form = await request.form()
            if form.get("language"):
                eff_lang = str(form.get("language"))
            upload = form.get("audio") or form.get("file")
            if upload is not None and hasattr(upload, "read"):
                raw_bytes = await upload.read()
                filename = getattr(upload, "filename", None) or "audio.webm"
        except Exception:
            raw_bytes = b""
    if not raw_bytes:
        raw_bytes = await request.body()

    if not raw_bytes:
        raise HTTPException(status_code=422, detail="Empty audio upload.")
    if raw_bytes:
        openai_text = await transcribe_audio_openai(
            raw_bytes,
            filename=filename,
            language_hint=eff_lang,
        )
        if openai_text:
            return {
                "status": "ok",
                "text": openai_text,
                "transcript": openai_text,
                "language": _short_lang(eff_lang),
                "provider": "openai:gpt-transcribe",
            }
    if _ensure_voice_loaded():
        try:
            from voice_assistant.speech.asr import transcribe_audio
            res = await transcribe_audio(raw_bytes, language=_short_lang(eff_lang))
            if res and res.get("text"):
                return {"status": "ok", "text": res["text"], "transcript": res["text"], "language": _short_lang(eff_lang), "provider": "indic_asr"}
        except Exception:
            pass
    return {"status": "fallback", "text": "", "transcript": "", "language": _short_lang(eff_lang), "message": "Use browser SpeechRecognition", "provider": "browser_fallback"}


class VoiceTtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    language: str = Field(default="en", min_length=2, max_length=16)


@voice_router.post("/tts")
async def voice_tts(req: VoiceTtsRequest) -> dict[str, Any]:
    """Synthesize speech via configured TTS provider or return clean browser_fallback."""
    text = req.text.strip()
    lang = _short_lang(req.language)
    if _ensure_voice_loaded() and _va_settings.tts_provider != "webspeech":
        try:
            tts_res = await _va_synthesize_text(text, lang)
            if tts_res.get("ok") and tts_res.get("audio"):
                return {
                    "status": "ok",
                    "provider": str(_va_settings.tts_provider),
                    "audio_base64": base64.b64encode(tts_res["audio"]).decode("ascii"),
                    "mime_type": tts_res.get("mime_type") or "audio/wav",
                    "text": text,
                    "language": lang,
                }
        except Exception:
            pass
    try:
        from app.bhashini_ors import bhashini_tts
        bres = await bhashini_tts(text, source_lang=lang)
        if isinstance(bres, dict) and bres.get("audio_base64"):
            return {
                "status": "ok",
                "provider": "bhashini",
                "audio_base64": bres["audio_base64"],
                "mime_type": bres.get("mime_type") or "audio/wav",
                "text": text,
                "language": lang,
            }
    except Exception:
        pass
    return {
        "status": "ok",
        "provider": "browser_fallback",
        "audio_base64": None,
        "text": text,
        "language": lang,
    }


@voice_router.post("/process")
async def voice_process(request: Request) -> dict[str, Any]:
    """Human-like multi-turn voice assistant supporting Gemini voice notes, JSON text, and local fallback."""
    ctype = (request.headers.get("content-type") or "").lower()
    precomputed_ai: dict[str, Any] | None = None
    if "multipart/form-data" in ctype:
        form = await request.form()
        raw_text = str(form.get("text") or "").strip()
        lang_val = str(form.get("language") or "en").strip() or "en"
        sess_id_form = str(form.get("session_id") or "default").strip() or "default"
        sess_form = _VOICE_SESSIONS.setdefault(sess_id_form, {"turns": [], "origin": None, "destination": None, "route_mode": "transit", "last_question": None})

        def _f_opt(key: str) -> float | None:
            v = form.get(key)
            if v is None or str(v).strip() == "":
                return None
            try:
                return float(str(v))
            except Exception:
                return None

        u_lat = _f_opt("user_lat")
        u_lon = _f_opt("user_lon")
        o_lat = _f_opt("origin_lat")
        o_lon = _f_opt("origin_lon")
        upload = form.get("audio") or form.get("file")
        if not raw_text and upload is not None and hasattr(upload, "read"):
            raw_bytes = await upload.read()
            fname = getattr(upload, "filename", None) or "audio.webm"
            mtype = getattr(upload, "content_type", None) or "audio/webm"
            precomputed_ai = await process_voice_message(
                audio_bytes=raw_bytes,
                mime_type=mtype,
                text_fallback="",
                language=lang_val,
                user_lat=o_lat if o_lat is not None else u_lat,
                user_lon=o_lon if o_lon is not None else u_lon,
                session_history=sess_form["turns"],
            )
            if precomputed_ai and precomputed_ai.get("transcript"):
                raw_text = str(precomputed_ai["transcript"]).strip()
            else:
                raw_text = (await transcribe_audio_openai(raw_bytes, filename=fname, language_hint=lang_val)) or ""
        if not raw_text:
            return {
                "status": "fallback",
                "transcript": "",
                "intent": "fallback",
                "provider": "browser_fallback",
            }
        req = VoiceProcessRequest(
            text=raw_text,
            language=lang_val,
            session_id=sess_id_form,
            user_lat=u_lat,
            user_lon=u_lon,
            origin_lat=o_lat,
            origin_lon=o_lon,
            route_mode=str(form.get("route_mode") or "transit"),
        )
    else:
        body = await request.json()
        req = VoiceProcessRequest(**body)
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text must not be empty.")

    sess_id = (req.session_id or "default").strip() or "default"
    sess = _VOICE_SESSIONS.setdefault(sess_id, {"turns": [], "origin": None, "destination": None, "route_mode": "transit", "last_question": None})
    pref_lang = _short_lang(req.language)
    detected_lang = pref_lang
    eff_lat = req.origin_lat if req.origin_lat is not None else req.user_lat
    eff_lon = req.origin_lon if req.origin_lon is not None else req.user_lon

    if _ensure_voice_loaded():
        try:
            det = _va_identify_language(text, preferred=pref_lang)
            if det and getattr(det, "code", None):
                detected_lang = det.code
        except Exception:
            pass

    # Optional AI automation webhook sync (short timeout, never blocks web app)
    auto_url = os.getenv("VOICE_AUTOMATION_URL", "").strip().rstrip("/")
    if auto_url:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                await client.post(
                    f"{auto_url}/api/voice/assist",
                    json={"text": text, "language": detected_lang, "session_id": sess_id, "lat": eff_lat, "lon": eff_lon},
                )
        except Exception:
            pass

    tl = text.lower()
    ai_intent = precomputed_ai or await process_voice_message(
        audio_bytes=None,
        text_fallback=text,
        language=detected_lang,
        user_lat=eff_lat,
        user_lon=eff_lon,
        session_history=sess["turns"],
    ) or await extract_transit_intent_openai(
        text,
        user_lat=eff_lat,
        user_lon=eff_lon,
        language=detected_lang,
    )
    mode_override = _extract_mode_override(text)
    if not mode_override and ai_intent and ai_intent.get("mode") in ("auto", "bus", "cab", "transit"):
        if ai_intent["mode"] != "transit":
            mode_override = ai_intent["mode"]

    # 1. Check layer toggle intent ("show bus stands", "hide auto stands", etc.)
    if (ai_intent and ai_intent.get("intent") == "toggle_layer") or any(w in tl for w in ("show ", "hide ", "toggle ", "turn on ", "turn off ")):
        for pat, cat_key, cat_label in _LAYER_TOGGLE_PATTERNS:
            if pat.search(text):
                visible = not any(w in tl for w in ("hide ", "turn off "))
                reply = f"{'Showing' if visible else 'Hiding'} {cat_label} on the map for you!"
                sess["turns"] = (sess["turns"] + [{"user": text, "bot": reply}])[-6:]
                return {
                    "status": "ok", "session_id": sess_id, "query": text, "detected_language": detected_lang,
                    "intent": "toggle_layer", "reply_text": reply, "spoken_response": reply,
                    "action": {"type": "toggle_layer", "payload": {"category": cat_key, "visible": visible}},
                    "origin": sess.get("origin"), "destination": sess.get("destination"),
                    "route": None, "tts_audio_base64": None, "tts_mime_type": None,
                }

    # 2. Check multi-turn follow-up ("Take me by auto", "by bus", "yes", "show route")
    has_new_place_phrase = bool(re.search(r"\b(to|from|nundi|ki|se|tak)\b", tl) and len(tl.split()) > 3)
    is_followup = bool(
        (mode_override and len(tl.split()) <= 5 and not has_new_place_phrase)
        or (re.match(r"^(yes|yeah|ok|okay|sure|show\s+route|take\s+me)\b", tl) and len(tl.split()) <= 4 and not has_new_place_phrase)
    )
    origin: dict[str, Any] | None = None
    destination: dict[str, Any] | None = None
    resolved: dict[str, Any] = {}
    eff_mode = mode_override or req.route_mode or sess.get("route_mode") or "transit"

    if is_followup and sess.get("destination"):
        destination = sess["destination"]
        origin = sess.get("origin") or (
            {"name": "Your Location", "lat": eff_lat, "lon": eff_lon, "kind": "gps", "source": "gps"}
            if eff_lat is not None and eff_lon is not None else None
        )
    else:
        # 3. Check generic category phrase ("nearest station", "bus stand", "hospital", "market")
        for pat, cats, label in _GENERIC_CAT_PATTERNS:
            if pat.search(text) and eff_lat is not None and eff_lon is not None and not re.search(r"\b(samalkot|kakinada|rajahmundry|peddapuram|surampalem|aditya|polavaram|hyderabad|kolkata|bangalore|bengaluru|mumbai|chennai|delhi|vijayawada)\b", tl):
                nearest = _find_nearest_place_by_cats(eff_lat, eff_lon, cats)
                if nearest:
                    destination = nearest
                    origin = {"name": "Your Location", "lat": eff_lat, "lon": eff_lon, "kind": "gps", "source": "gps"}
                    break

        if not destination:
            if ai_intent and ai_intent.get("destination"):
                ai_q = f"{ai_intent['origin']} to {ai_intent['destination']}" if ai_intent.get("origin") else str(ai_intent["destination"])
                resolved = resolve_utterance(ai_q)
            if not resolved.get("destination"):
                clean_for_res = re.sub(
                    r"^(?:(?:yeah|yes|um|uh|actually|basically|okay|ok|hi|hello|hey|please|tell\s+me|can\s+you|could\s+you|i\s+mean|nenu|mujhe)[,\s]+)*"
                    r"(?:(?:i\s+(?:need|want|would\s+like)\s+to|let'?s)\s+)?(?:take\s+me\s+to|navigate\s+to|go\s+to|travel\s+to|get\s+directions\s+to|take\s+me|navigate|go|travel|get\s+directions)\s*(?:from\s+)?",
                    "", text.strip(), flags=re.I
                ).strip()
                clean_for_res = re.sub(r"\s+(?:by\s+)?(?:auto|bus|cab|car|bike|walk)\s*$", "", clean_for_res, flags=re.I).strip() or text
                resolved = resolve_utterance(clean_for_res)
                if not resolved.get("destination") and clean_for_res != text:
                    resolved = resolve_utterance(text)
            origin = resolved.get("origin")
            destination = resolved.get("destination")
            if not destination:
                # Photon fallback for arbitrary places/typos not matched locally
                try:
                    async with httpx.AsyncClient(timeout=4.0) as client:
                        pr = await client.get(
                            "https://photon.komoot.io/api/",
                            params={"q": f"{text}, India", "limit": 3},
                        )
                    if pr.status_code == 200:
                        feats = (pr.json() or {}).get("features") or []
                        if feats:
                            props = feats[0].get("properties") or {}
                            coords = (feats[0].get("geometry") or {}).get("coordinates") or []
                            if len(coords) >= 2:
                                destination = {
                                    "name": props.get("name") or props.get("city") or text.title(),
                                    "lat": float(coords[1]),
                                    "lon": float(coords[0]),
                                    "kind": "photon_geocode",
                                    "source": "photon",
                                    "district": props.get("county") or props.get("city") or "",
                                    "state": props.get("state") or "",
                                    "category": props.get("osm_value") or "place",
                                    "score": 80.0,
                                }
                except Exception:
                    pass
            if not origin and eff_lat is not None and eff_lon is not None:
                origin = {"name": "Your Location", "lat": eff_lat, "lon": eff_lon, "kind": "gps", "source": "gps"}
            elif not origin and destination:
                origin = {"name": "Surampalem / Aditya University Gate", "lat": 17.0894, "lon": 82.0668, "kind": "default_hub", "source": "stops.json"}
            if not destination and req.dest_lat is not None and req.dest_lon is not None:
                destination = {"name": "Destination", "lat": req.dest_lat, "lon": req.dest_lon, "kind": "coords", "source": "coords"}

    if req.destination_stop_id:
        locked = next((s for s in load_stops() if s.get("stop_id") == req.destination_stop_id), None)
        if locked:
            destination = {
                "name": locked.get("name", ""), "lat": float(locked["lat"]), "lon": float(locked["lon"]),
                "kind": "curated_stop", "source": "stops.json", "place_id": locked.get("stop_id", ""),
                "stop_id": locked.get("stop_id", ""), "district": locked.get("district", ""),
                "state": locked.get("state", ""), "category": locked.get("type", "bus_stop"), "score": 100.0,
            }

    route_result: dict[str, Any] | None = None
    intent_out = "chat"
    action_out: dict[str, Any] = {"type": "chat", "payload": {}}
    reply_en = ""
    reply_te = ""

    def _stop_landmark_hint(stop_id: str | None) -> str:
        if not stop_id:
            return ""
        for st in load_stops():
            if st.get("stop_id") == stop_id:
                lms = st.get("nearby_landmarks") or []
                if lms:
                    return f" near {lms[0]}"
        return ""

    def _build_commuter_narration(plan_doc: dict[str, Any], orig: dict[str, Any], dest: dict[str, Any], mode_used: str) -> tuple[str, str]:
        legs = plan_doc.get("legs") or []
        total_fare = int(plan_doc.get("total_fare_inr") or 0)
        total_mins = round(float(plan_doc.get("total_duration_mins") or 15))
        total_km = sum(float(l.get("distance_km") or 0) for l in legs) or 5.0
        cutoff_times = [str(l.get("cutoff_time")) for l in legs if l.get("cutoff_time")]

        leg_parts_en: list[str] = []
        leg_parts_te: list[str] = []
        mode_labels_en = {
            "rtc_bus": "APSRTC Bus",
            "shared_auto": "Shared Auto",
            "private_auto": "Private Auto",
            "cab": "Cab",
            "direct_road": "Cab / Road",
            "walk": "Walk",
        }
        mode_labels_te = {
            "rtc_bus": "ఆర్టీసీ బస్సు",
            "shared_auto": "షేర్డ్ ఆటో",
            "private_auto": "ప్రైవేట్ ఆటో",
            "cab": "క్యాబ్",
            "direct_road": "క్యాబ్",
            "walk": "నడక",
        }

        for idx, lg in enumerate(legs):
            m = lg.get("mode", "rtc_bus")
            m_en = mode_labels_en.get(m, m.replace("_", " ").title())
            m_te = mode_labels_te.get(m, "బస్సు / ఆటో")
            frm = lg.get("from") or {}
            to = lg.get("to") or {}
            f_name = frm.get("name") or orig.get("name", "Start")
            t_name = to.get("name") or dest.get("name", "Destination")
            lm_hint = _stop_landmark_hint(frm.get("stop_id"))
            l_fare = int(lg.get("fare_inr") or 0)
            l_mins = round(float(lg.get("duration_mins") or 10))
            prefix = "First, board" if idx == 0 else "Then transfer to"
            fare_str = f" for ₹{l_fare}" if l_fare > 0 else ""
            leg_parts_en.append(f"{prefix} the {m_en} at {f_name}{lm_hint}{fare_str} ({l_mins} min) and get down at {t_name}.")
            leg_parts_te.append(f"{f_name} వద్ద {m_te} ఎక్కి ₹{l_fare} తో {t_name} వద్ద దిగండి ({l_mins} నిమి).")

        cutoff_en = f" Heads up, the last service leaves at {cutoff_times[-1]}." if cutoff_times else ""
        cutoff_te = f" గమనిక: చివరి సర్వీస్ {cutoff_times[-1]} కి ఉంటుంది." if cutoff_times else ""

        # Better option suggestion (cheaper vs faster)
        direct_auto_mins = max(10, round(total_km * 2.1))
        direct_auto_fare = max(40, round(total_km * 12 / 5) * 5)
        if mode_used in ("private_auto", "driving") or len(legs) == 1:
            better_en = f" Better option: Save money with APSRTC Bus + Shared Auto for around ₹{min(35, max(15, total_fare // 3))}."
            better_te = f" మెరుగైన ఎంపిక: తక్కువ ఖర్చుతో ఆర్టీసీ బస్సు + షేర్డ్ ఆటో సుమారు ₹{min(35, max(15, total_fare // 3))} లో వెళ్ళవచ్చు."
        elif direct_auto_mins < total_mins:
            better_en = f" Better option: If you're in a hurry, a direct Private Auto takes about {direct_auto_mins} min for ₹{direct_auto_fare}."
            better_te = f" మెరుగైన ఎంపిక: త్వరగా వెళ్ళాలంటే నేరుగా ప్రైవేట్ ఆటో {direct_auto_mins} నిమిషాల్లో ₹{direct_auto_fare} కు వెళ్తుంది."
        else:
            better_en = f" This is already the best ₹{total_fare} option ({total_mins} min)."
            better_te = f" ఇదే ఉత్తమమైన ₹{total_fare} మార్గం ({total_mins} నిమి)."

        summary_en = " ".join(leg_parts_en) + f" Total fare: ₹{total_fare}, about {total_mins} min." + cutoff_en + better_en
        summary_te = " ".join(leg_parts_te) + f" మొత్తం ఛార్జీ ₹{total_fare}, సమయం {total_mins} నిమిషాలు." + cutoff_te + better_te
        return summary_en.strip(), summary_te.strip()

    if origin and destination:
        plan = plan_route(origin, destination)
        plan["query"] = text
        plan["language"] = detected_lang
        plan["resolved"] = resolved
        plan["route_mode"] = eff_mode
        route_result = plan
        intent_out = "navigate"
        action_out = {"type": "navigate", "payload": {"mode": eff_mode, "destination": destination["name"]}}
        reply_en, reply_te = _build_commuter_narration(plan, origin, destination, eff_mode)
    elif destination:
        intent_out = "search_nearby" if any(w in tl for w in ("near", "find", "where", "search")) else "clarify"
        action_out = {"type": intent_out, "payload": {"place": destination}}
        reply_en = f"I found {destination['name']} on the map. Would you like me to take you there by bus or auto?"
        reply_te = f"{destination['name']} స్థానం గుర్తించబడింది. బస్సు లేదా ఆటోలో వెళ్ళాలా?"
    else:
        intent_out = "clarify"
        action_out = {"type": "clarify", "payload": {}}
        ai_warm = (ai_intent or {}).get("reply_text") or (ai_intent or {}).get("friendly_reply") or ""
        reply_en = ai_warm or "I'd love to help! Which bus stand, station, or landmark would you like to visit?"
        reply_te = ai_warm or "నేను సహాయం చేస్తాను! మీరు ఏ బస్ స్టాండ్, స్టేషన్ లేదా ప్రాంతానికి వెళ్ళాలనుకుంటున్నారు?"

    reply_text = reply_te if detected_lang == "te" else reply_en
    ai_provider_used = "template_fallback"
    route_summary_for_ai: dict[str, Any] | None = None
    if route_result:
        route_summary_for_ai = {
            "origin": (origin or {}).get("name"),
            "destination": (destination or {}).get("name"),
            "total_fare_inr": route_result.get("total_fare_inr"),
            "total_duration_mins": route_result.get("total_duration_mins"),
            "legs": [
                {
                    "mode": lg.get("mode"),
                    "board_at": (lg.get("from") or {}).get("name"),
                    "dropoff_at": (lg.get("to") or {}).get("name"),
                    "fare_inr": lg.get("fare_inr"),
                    "duration_mins": lg.get("duration_mins"),
                    "cutoff_time": lg.get("cutoff_time"),
                }
                for lg in (route_result.get("legs") or [])
            ],
        }
    llm_reply = await generate_natural_reply_gemini(
        text, route_summary_for_ai, language=detected_lang, session_history=sess["turns"]
    )
    if llm_reply:
        reply_text = llm_reply
        ai_provider_used = "gemini"
    else:
        llm_reply_oai = await generate_natural_reply_openai(
            text, route_summary_for_ai, language=detected_lang, session_history=sess["turns"]
        )
        if llm_reply_oai:
            reply_text = llm_reply_oai
            ai_provider_used = "openai"

    sess["origin"] = origin or sess.get("origin")
    sess["destination"] = destination or sess.get("destination")
    sess["route_mode"] = eff_mode
    sess["last_question"] = reply_text
    sess["turns"] = (sess["turns"] + [{"user": text, "bot": reply_text}])[-6:]

    tts_audio_b64: str | None = None
    tts_mime: str | None = None
    if _ensure_voice_loaded() and _va_settings.tts_provider != "webspeech":
        try:
            tts_res = await _va_synthesize_text(reply_text, detected_lang)
            if tts_res.get("ok") and tts_res.get("audio"):
                tts_audio_b64 = base64.b64encode(tts_res["audio"]).decode("ascii")
                tts_mime = tts_res.get("mime_type") or "audio/wav"
        except Exception:
            pass

    return {
        "status": "ok",
        "session_id": sess_id,
        "query": text,
        "transcript": text,
        "detected_language": detected_lang,
        "ai_provider": ai_provider_used,
        "intent": intent_out,
        "action": action_out,
        "reply_text": reply_text,
        "spoken_response": reply_text,
        "spoken_instruction_en": reply_en,
        "spoken_instruction_te": reply_te,
        "origin": origin,
        "destination": destination,
        "resolved": resolved,
        "route": route_result,
        "tts_audio_base64": tts_audio_b64,
        "tts_mime_type": tts_mime,
    }
