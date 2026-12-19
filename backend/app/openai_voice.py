"""OpenAI voiceover helpers (gpt-transcribe STT + fast LLM intent extraction).

All API keys are read strictly from environment variables (backend/.env) and
never logged or exposed. Every function returns None on missing configuration or
upstream failure so local fallbacks remain seamless.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

OPENAI_TRANSCRIBE_URL = "https://api.openai.com/v1/audio/transcriptions"
OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"

INDIAN_TRANSIT_PROMPT = (
    "Bangalore, Mumbai, Hyderabad, Vijayawada, Visakhapatnam, Chennai, Delhi, "
    "Rajahmundry, Kakinada, Samalkot, Surampalem, Peddapuram, Polavaram, "
    "Aditya College, Aditya University, bus stand, auto stand, railway station, "
    "shared auto, RTC bus, nenu, vellali, nundi, ki, se, tak, jaana hai."
)

_SUPPORTED_ISO_LANGS = {
    "en", "te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa", "or", "as", "ur",
}


def _guess_mime(filename: str) -> str:
    lower = (filename or "").lower()
    if lower.endswith(".mp4") or lower.endswith(".m4a"):
        return "audio/mp4"
    if lower.endswith(".wav"):
        return "audio/wav"
    if lower.endswith(".ogg"):
        return "audio/ogg"
    return "audio/webm"


async def transcribe_audio_openai(
    audio_bytes: bytes,
    filename: str = "audio.webm",
    language_hint: str | None = None,
) -> str | None:
    """Transcribe recorded audio via OpenAI gpt-transcribe."""
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key or not audio_bytes:
        return None

    stt_model = (os.getenv("OPENAI_STT_MODEL") or "gpt-transcribe").strip()
    data: dict[str, str] = {
        "model": stt_model,
        "prompt": INDIAN_TRANSIT_PROMPT,
    }
    lang_code = (language_hint or "").split("-")[0].strip().lower()
    if lang_code in _SUPPORTED_ISO_LANGS:
        data["language"] = lang_code

    files = {
        "file": (filename or "audio.webm", audio_bytes, _guess_mime(filename)),
    }
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(
                OPENAI_TRANSCRIBE_URL,
                headers=headers,
                data=data,
                files=files,
            )
        if resp.status_code != 200:
            return None
        text = (resp.json().get("text") or "").strip()
        return text or None
    except Exception:
        return None


async def extract_transit_intent_openai(
    transcript: str,
    user_lat: float | None = None,
    user_lon: float | None = None,
    language: str = "en",
) -> dict[str, Any] | None:
    """Extract structured transit intent and clean origin/destination via gpt-4o-mini."""
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    cleaned = (transcript or "").strip()
    if not api_key or not cleaned:
        return None

    intent_model = (os.getenv("OPENAI_INTENT_MODEL") or "gpt-4o-mini").strip()
    sys_prompt = (
        "You are VaaniMarg's Indian transit intent extractor. "
        "Understand casual, code-mixed Indian speech in Telugu, Hindi, Tamil, Kannada, "
        "Malayalam, Bengali, Marathi, Gujarati, Punjabi, Odia, Assamese, Urdu, and Indian English. "
        "Strictly ignore conversational fillers ('yeah', 'uh', 'um', 'actually', 'I mean', "
        "'nenu', 'mujhe', 'please', 'tell me', 'okay', 'yaar', 'bhai', 'anna') and extract "
        "the true origin and destination anywhere in the sentence, including major Indian cities "
        "(Bangalore, Mumbai, Hyderabad, Delhi, Chennai, Vijayawada, etc.) and local stops "
        "(Samalkot, Surampalem, Aditya College, Kakinada, Rajahmundry). "
        "Return ONLY valid JSON with keys: "
        '{"intent": "navigate|search_nearby|toggle_layer|repeat|feedback|chat", '
        '"origin": string|null, "destination": string|null, '
        '"mode": "transit|auto|bus|cab|any", "language": string, "friendly_reply": string}. '
        "Keep friendly_reply to 1-2 short, warm spoken-friendly sentences in the target language."
    )
    user_ctx = (
        f"Target language: {language}. "
        f"User GPS: ({user_lat}, {user_lon}). "
        f"Utterance: {cleaned}"
    )

    payload = {
        "model": intent_model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_ctx},
        ],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(OPENAI_CHAT_URL, headers=headers, json=payload)
        if resp.status_code != 200:
            return None
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            return None
        return {
            "intent": str(parsed.get("intent") or "navigate"),
            "origin": parsed.get("origin") or None,
            "destination": parsed.get("destination") or None,
            "mode": str(parsed.get("mode") or "transit"),
            "language": str(parsed.get("language") or language),
            "friendly_reply": str(parsed.get("friendly_reply") or "").strip(),
        }
    except Exception:
        return None


async def generate_natural_reply_openai(
    user_text: str,
    route_summary: dict[str, Any] | None,
    language: str = "en",
    session_history: list[dict[str, Any]] | None = None,
) -> str | None:
    """Generate a warm 2-3 sentence transit reply grounded in verified route data via OpenAI."""
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    intent_model = (os.getenv("OPENAI_INTENT_MODEL") or "gpt-4o-mini").strip()
    sys_prompt = (
        "You are VaaniMarg, a warm, natural Indian transit assistant. "
        "Handle typos, casual speech, and code-mixing. Reply in 2-3 short, warm, spoken-friendly "
        "sentences in the requested target language. Mention ONLY the exact boarding point, ₹ fare, "
        "drop-off point, cutoff warning, and better option from the verified route JSON (never invent fares/timings). "
        "If route JSON is null, answer naturally as VaaniMarg's transit assistant."
    )
    route_json = json.dumps(route_summary, ensure_ascii=False) if route_summary else "null"
    hist_txt = " | ".join(
        f"U:{t.get('user', '')} A:{t.get('bot', '')}" for t in (session_history or [])[-4:] if t.get("user")
    )
    user_msg = (
        f"Target language: {language}\n"
        f"Recent turns: {hist_txt or '(none)'}\n"
        f"Verified route JSON: {route_json}\n"
        f"User message: {user_text}"
    )
    payload = {
        "model": intent_model,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_msg},
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(OPENAI_CHAT_URL, headers=headers, json=payload)
        if resp.status_code != 200:
            return None
        out = (resp.json()["choices"][0]["message"]["content"] or "").strip()
        return out or None
    except Exception:
        return None
