"""Independent voice assistant FastAPI server.

Runs on port 8001 by default, separate from the existing VaaniMarg API
(port 8000). Does not import or modify any existing VaaniMarg code.
"""

from __future__ import annotations

import base64
import uuid
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator

from ..config.settings import settings
from ..core.pipeline import VoicePipeline
from ..core.conversation import ConversationManager
from ..speech.asr import transcribe_audio, get_provider_status as asr_status
from ..speech.tts import synthesize_text, get_tts_status as tts_status
from ..speech.language_registry import registry
from ..speech.audio_utils import validate_audio, MAX_AUDIO_BYTES, MAX_AUDIO_SECONDS


app = FastAPI(title="VaaniMarg Voice Assistant", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _ensure_utf8_json_charset(request: Request, call_next: Any) -> Any:
    response = await call_next(request)
    ct = response.headers.get("content-type", "")
    if ct.lower().startswith("application/json") and "charset=" not in ct.lower():
        response.headers["content-type"] = "application/json; charset=utf-8"
    return response

_pipeline = VoicePipeline(conversation_manager=ConversationManager(
    default_language=settings.default_language
))


class TextRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Recognised user utterance.")
    session_id: str | None = Field(None, description="Conversation session id.")
    language: str | None = Field(None, description="Preferred language code (te/hi/en).")
    origin: str | None = Field(None, description="Optional explicit origin place name.")
    origin_lat: float | None = Field(None, ge=-90, le=90, description="Origin latitude.")
    origin_lon: float | None = Field(None, ge=-180, le=180, description="Origin longitude.")
    route_mode: str = Field("transit", pattern="^(transit|driving)$", description="transit or driving.")

    @model_validator(mode="after")
    def _validate_coord_pair(self) -> "TextRequest":
        if (self.origin_lat is None) != (self.origin_lon is None):
            raise ValueError("origin_lat and origin_lon must both be provided together.")
        return self


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language: str = Field("en")
    session_id: str | None = None


class SessionRequest(BaseModel):
    session_id: str | None = None
    language: str | None = Field("en")


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "vaani-voice-assistant",
        "port": settings.port,
        "asr_provider": settings.asr_provider,
        "tts_provider": settings.tts_provider,
        "nav_adapter_mode": settings.nav_adapter_mode,
        "supported_languages": settings.supported_languages,
        "asr_available": asr_status()["asr_available"],
        "tts_available": tts_status()["tts_available"],
    }


@app.get("/api/voice/config/public")
def public_config() -> dict[str, Any]:
    """Safe public capability flags (never exposes secret keys)."""
    return {
        "asr_provider": settings.asr_provider,
        "tts_provider": settings.tts_provider,
        "supported_languages": settings.supported_languages,
        "default_language": settings.default_language,
        "nav_adapter_mode": settings.nav_adapter_mode,
        "asr_client_side": settings.asr_provider == "webspeech",
        "tts_client_side": settings.tts_provider == "webspeech",
        "asr_available": asr_status()["asr_available"],
        "tts_available": tts_status()["tts_available"],
        "verified_languages": registry.verified_languages(),
        "asr_languages": registry.asr_languages(),
        "tts_languages": registry.tts_languages(),
    }


@app.get("/api/voice/languages")
def languages() -> dict[str, Any]:
    """Public language capability registry.

    Returns per-language ASR/TTS/LID availability, verification status,
    and script information. Never exposes internal paths or credentials.
    """
    return registry.to_public_dict()


@app.post("/api/voice/text")
async def handle_text(req: TextRequest) -> dict[str, Any]:
    session_id = req.session_id or str(uuid.uuid4())
    try:
        return await _pipeline.handle_text(
            text=req.text,
            session_id=session_id,
            language=req.language,
            origin=req.origin,
            origin_lat=req.origin_lat,
            origin_lon=req.origin_lon,
            route_mode=req.route_mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/voice/audio")
async def handle_audio(
    session_id: str | None = Form(None),
    language: str | None = Form(None),
    content_type: str = Form("audio/webm"),
    origin: str | None = Form(None),
    origin_lat: float | None = Form(None, ge=-90, le=90),
    origin_lon: float | None = Form(None, ge=-180, le=180),
    route_mode: str = Form("transit"),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    session_id = session_id or str(uuid.uuid4())
    if (origin_lat is None) != (origin_lon is None):
        raise HTTPException(status_code=422, detail="origin_lat and origin_lon must both be provided together.")
    if route_mode not in ("transit", "driving"):
        raise HTTPException(status_code=422, detail="route_mode must be 'transit' or 'driving'.")

    # Validate file size before reading
    if file.size is not None and file.size > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Audio file too large: {file.size} bytes (max {MAX_AUDIO_BYTES}).",
        )

    audio_bytes = await file.read()

    # Validate audio format and size
    validation = validate_audio(audio_bytes, content_type)
    if not validation.ok:
        raise HTTPException(status_code=400, detail=validation.error)

    try:
        return await _pipeline.handle_audio(
            audio_bytes=audio_bytes,
            session_id=session_id,
            language=language,
            content_type=content_type or "audio/webm",
            origin=origin,
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            route_mode=route_mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/voice/tts")
async def tts(req: TTSRequest) -> dict[str, Any]:
    result = await synthesize_text(req.text, req.language)
    if not result["ok"]:
        raise HTTPException(status_code=502, detail=result.get("error", "TTS failed"))
    return {
        "ok": True,
        "audio_base64": base64.b64encode(result["audio"]).decode("ascii") if result["audio"] else "",
        "format": result["format"],
        "mime_type": result.get("mime_type"),
        "provider": result["provider"],
        "client_side": result["client_side"],
        "language": req.language,
        "script": result.get("script"),
        "processing_seconds": result.get("processing_seconds"),
    }


@app.post("/api/voice/session")
def create_session(req: SessionRequest) -> dict[str, Any]:
    sid = req.session_id or str(uuid.uuid4())
    state = _pipeline.conversation.get_or_create(sid)
    if req.language:
        state.language = req.language
    return {"session_id": sid, "language": state.language}


@app.get("/api/voice/session/{session_id}")
def get_session(session_id: str) -> dict[str, Any]:
    state = _pipeline.conversation.get_or_create(session_id)
    return {
        "session_id": state.session_id,
        "language": state.language,
        "last_intent": state.last_intent,
        "last_action": state.last_action,
        "has_destination": state.last_destination is not None,
        "turn_count": len(state.turns),
    }
