"""Session and voice-based language selection API endpoints."""

from __future__ import annotations

import base64
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.ai.speech_to_text import SpeechToTextProvider, get_stt_provider
from app.ai.text_to_speech import TextToSpeechProvider, get_tts_provider
from app.telephony.call_session import (
    OPENING_GREETING,
    CallSession,
    SessionManager,
    SessionTurnResponse,
    get_session_manager,
)

router = APIRouter(prefix="/api/v1/sessions", tags=["Sessions & Voice"])


class CreateSessionRequest(BaseModel):
    channel: str = Field(
        default="simulated",
        description="Channel name: simulated | laptop_mic | android | exotel",
    )


class CreateSessionResponse(BaseModel):
    session_id: str
    channel: str
    greeting: str
    stage: str


class TextTurnRequest(BaseModel):
    utterance: str = Field(..., min_length=1, max_length=500)


class AudioTurnResponse(SessionTurnResponse):
    stt_provider: str
    stt_error: Optional[str] = None
    tts_provider: Optional[str] = None
    tts_audio_format: Optional[str] = None
    tts_audio_base64: Optional[str] = None


@router.post(
    "",
    response_model=CreateSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new VaaniMarg voice call session",
)
def create_session(
    payload: Optional[CreateSessionRequest] = None,
    manager: SessionManager = Depends(get_session_manager),
) -> CreateSessionResponse:
    """Create a session and return the opening voice-based language prompt."""
    channel = payload.channel if payload else "simulated"
    session = manager.create_session(channel=channel)
    return CreateSessionResponse(
        session_id=session.session_id,
        channel=session.channel,
        greeting=OPENING_GREETING,
        stage=session.stage.value,
    )


@router.get(
    "/{session_id}",
    response_model=CallSession,
    summary="Inspect remembered language and conversation history for a session",
)
def get_session(
    session_id: str,
    manager: SessionManager = Depends(get_session_manager),
) -> CallSession:
    session = manager.get_session(session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found.",
        )
    return session


@router.post(
    "/{session_id}/turn",
    response_model=SessionTurnResponse,
    summary="Process a text/transcribed caller turn (language selection or follow-up)",
)
def process_text_turn(
    session_id: str,
    payload: TextTurnRequest,
    manager: SessionManager = Depends(get_session_manager),
) -> SessionTurnResponse:
    try:
        return manager.process_turn(session_id=session_id, utterance=payload.utterance)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/{session_id}/audio-turn",
    response_model=AudioTurnResponse,
    summary="Process a WAV audio turn through STT -> language selection -> TTS",
)
async def process_audio_turn(
    session_id: str,
    audio_file: UploadFile = File(...),
    include_tts_audio: bool = Form(default=True),
    manager: SessionManager = Depends(get_session_manager),
    stt: SpeechToTextProvider = Depends(get_stt_provider),
    tts: TextToSpeechProvider = Depends(get_tts_provider),
) -> AudioTurnResponse:
    """Accept a WAV audio clip, transcribe it in the session's language, and reply."""
    session = manager.get_session(session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found.",
        )

    audio_bytes = await audio_file.read()
    language_hint = session.effective_voice_language
    stt_result = stt.transcribe(audio_bytes, language_hint=language_hint)

    turn_response = manager.process_turn(
        session_id=session_id,
        utterance=stt_result.text,
    )

    tts_provider_name: Optional[str] = None
    tts_format: Optional[str] = None
    tts_b64: Optional[str] = None

    if include_tts_audio:
        tts_result = tts.synthesize(
            text=turn_response.ai_reply,
            language_code=turn_response.tts_language_code,
        )
        tts_provider_name = tts_result.provider
        tts_format = tts_result.audio_format
        if tts_result.audio_bytes:
            tts_b64 = base64.b64encode(tts_result.audio_bytes).decode("ascii")

    return AudioTurnResponse(
        **turn_response.model_dump(),
        stt_provider=stt_result.provider,
        stt_error=stt_result.error,
        tts_provider=tts_provider_name,
        tts_audio_format=tts_format,
        tts_audio_base64=tts_b64,
    )
