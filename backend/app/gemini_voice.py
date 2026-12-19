"""Gemini-powered intelligent voice message processor using google-genai SDK.

Reads GEMINI_API_KEY and optional GEMINI_VOICE_MODEL strictly from backend/.env.
Never logs or exposes API keys. Returns None cleanly when unconfigured or offline
so local resolver.py + router_engine.py + browser Web Speech fallback seamlessly.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any


def _strip_json_fences(raw: str) -> str:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
        s = re.sub(r"\s*```$", "", s)
    return s.strip()


def _call_gemini_sync(
    api_key: str,
    model_name: str,
    audio_bytes: bytes | None,
    mime_type: str,
    text_fallback: str,
    language: str,
    user_lat: float | None,
    user_lon: float | None,
    session_history: list[dict[str, Any]] | None,
) -> dict[str, Any] | None:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    hist_lines: list[str] = []
    for turn in (session_history or [])[-6:]:
        u = str(turn.get("user") or "").strip()
        b = str(turn.get("bot") or "").strip()
        if u:
            hist_lines.append(f"User: {u}")
        if b:
            hist_lines.append(f"Assistant: {b}")
    hist_block = "\n".join(hist_lines) if hist_lines else "(none)"

    prompt = (
        "You are VaaniMarg, a warm, natural Indian transit voice guide.\n"
        "Understand casual, code-mixed speech in Telugu, Hindi, Tamil, Kannada, Malayalam, "
        "Bengali, Marathi, Gujarati, Punjabi, Odia, Assamese, Urdu, and Indian English.\n"
        "Strictly strip conversational fillers ('yeah', 'uh', 'um', 'actually', 'nenu', 'mujhe', 'please', 'tell me').\n"
        "Extract the user's true transit intent, origin (null if current location/omitted), destination "
        "(including major Indian cities like Bangalore, Mumbai, Hyderabad, Delhi, Chennai as well as local stops "
        "like Samalkot, Surampalem, Aditya College, Kakinada, Rajahmundry), preferred mode, language code, and "
        "a warm 1-2 sentence spoken-friendly reply in the user's language.\n\n"
        f"Preferred language: {language}\n"
        f"User GPS: ({user_lat}, {user_lon})\n"
        f"Recent conversation turns:\n{hist_block}\n"
        f"Text fallback (if no audio): {text_fallback or '(audio attached)'}\n\n"
        "Return ONLY valid JSON with exact keys:\n"
        '{\n'
        '  "transcript": "...",\n'
        '  "intent": "navigate | search_nearby | toggle_layer | repeat | feedback | chat",\n'
        '  "origin": null,\n'
        '  "destination": "...",\n'
        '  "mode": "transit | auto | bus | cab | any",\n'
        '  "language": "en | te | hi | ...",\n'
        '  "reply_text": "..."\n'
        '}'
    )

    contents: list[Any] = [prompt]
    if audio_bytes:
        contents.append(
            types.Part.from_bytes(
                data=audio_bytes,
                mime_type=(mime_type or "audio/webm").split(";")[0].strip() or "audio/webm",
            )
        )

    resp = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.15,
        ),
    )
    raw = _strip_json_fences(getattr(resp, "text", "") or "")
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        return None
    return {
        "transcript": str(parsed.get("transcript") or text_fallback or "").strip(),
        "intent": str(parsed.get("intent") or "navigate").strip(),
        "origin": parsed.get("origin") or None,
        "destination": parsed.get("destination") or None,
        "mode": str(parsed.get("mode") or "transit").strip(),
        "language": str(parsed.get("language") or language or "en").strip(),
        "reply_text": str(parsed.get("reply_text") or "").strip(),
    }


async def process_voice_message(
    audio_bytes: bytes | None = None,
    mime_type: str = "audio/webm",
    text_fallback: str = "",
    language: str = "en",
    user_lat: float | None = None,
    user_lon: float | None = None,
    session_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Process an audio voice note or text message via Gemini Flash."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    if not audio_bytes and not (text_fallback or "").strip():
        return None

    model_name = (os.getenv("GEMINI_VOICE_MODEL") or "gemini-2.5-flash").strip()
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(
                _call_gemini_sync,
                api_key,
                model_name,
                audio_bytes,
                mime_type,
                text_fallback,
                language,
                user_lat,
                user_lon,
                session_history,
            ),
            timeout=18.0,
        )
    except Exception:
        return None


def _call_gemini_reply_sync(
    api_key: str,
    model_name: str,
    user_text: str,
    route_summary: dict[str, Any] | None,
    language: str,
    session_history: list[dict[str, Any]] | None,
) -> str | None:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    hist_lines = [
        f"User: {t.get('user', '')}\nAssistant: {t.get('bot', '')}"
        for t in (session_history or [])[-4:]
        if t.get("user")
    ]
    route_json = json.dumps(route_summary, ensure_ascii=False) if route_summary else "null"
    prompt = (
        "You are VaaniMarg, a warm, natural Indian transit assistant.\n"
        "Handle typos, casual speech, and code-mixing (English, Telugu, Hindi, etc.).\n"
        "Reply in 2-3 short, warm, spoken-friendly sentences in the target language.\n"
        "CRITICAL: Use ONLY the exact boarding point, ₹ fare, drop-off point, duration, "
        "cutoff warning, and better option from the verified route JSON below. NEVER invent fares or timings.\n"
        "If route JSON is null (e.g., greeting or general question), answer warmly as VaaniMarg's transit guide.\n\n"
        f"Target language: {language}\n"
        f"Recent turns: {chr(10).join(hist_lines) if hist_lines else '(none)'}\n"
        f"Verified route JSON: {route_json}\n"
        f"User message: {user_text}"
    )
    resp = client.models.generate_content(
        model=model_name,
        contents=[prompt],
        config=types.GenerateContentConfig(temperature=0.3),
    )
    out = (getattr(resp, "text", "") or "").strip()
    return out or None


async def generate_natural_reply_gemini(
    user_text: str,
    route_summary: dict[str, Any] | None,
    language: str = "en",
    session_history: list[dict[str, Any]] | None = None,
) -> str | None:
    """Generate a warm 2-3 sentence transit reply grounded in verified route data via Gemini."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    model_name = (os.getenv("GEMINI_VOICE_MODEL") or "gemini-2.5-flash").strip()
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(
                _call_gemini_reply_sync,
                api_key,
                model_name,
                user_text,
                route_summary,
                language,
                session_history,
            ),
            timeout=12.0,
        )
    except Exception:
        return None
