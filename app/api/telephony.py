"""Exotel telephony webhooks, dynamic Voicebot URL, Passthru transfer, and WebSocket."""

from __future__ import annotations

import logging
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, status
from fastapi.responses import JSONResponse

from app.ai.speech_to_text import SpeechToTextProvider, get_stt_provider
from app.ai.text_to_speech import TextToSpeechProvider, get_tts_provider
from app.telephony.call_session import SessionManager, get_session_manager
from app.telephony.exotel_webhook import (
    build_exotel_urls,
    check_exotel_account_capabilities,
    decide_exotel_passthru_transfer,
    handle_incoming_exotel_call,
    verify_exotel_webhook_secret,
)
from app.telephony.websocket_handler import handle_exotel_websocket

logger = logging.getLogger("vaanimarg.exotel.http")
router = APIRouter(tags=["Telephony (Exotel)"])


def _enforce_webhook_secret(request: Request, secret: Optional[str]) -> None:
    provided = request.headers.get("X-Exotel-Webhook-Secret") or secret
    if not verify_exotel_webhook_secret(provided):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Exotel webhook secret.",
        )


async def _handle_incoming(
    request: Request,
    CallSid: str,
    CallFrom: str,
    CallTo: str,
    secret: Optional[str],
    manager: SessionManager,
) -> dict:
    _enforce_webhook_secret(request, secret)
    call_sid = CallSid
    caller_from = CallFrom
    call_to = CallTo

    if request.method == "POST":
        form = await request.form()
        call_sid = str(form.get("CallSid") or call_sid)
        caller_from = str(form.get("CallFrom") or form.get("From") or caller_from)
        call_to = str(form.get("CallTo") or form.get("To") or call_to)

    return handle_incoming_exotel_call(
        call_sid=call_sid or "unknown_call",
        caller_from=caller_from,
        call_to=call_to,
        manager=manager,
    )


@router.get(
    "/api/v1/telephony/exotel/incoming",
    summary="Handle incoming Exotel call metadata (GET)",
)
async def exotel_incoming_get(
    request: Request,
    CallSid: str = Query(default=""),
    CallFrom: str = Query(default=""),
    CallTo: str = Query(default=""),
    secret: Optional[str] = Query(default=None),
    manager: SessionManager = Depends(get_session_manager),
) -> dict:
    return await _handle_incoming(request, CallSid, CallFrom, CallTo, secret, manager)


@router.post(
    "/api/v1/telephony/exotel/incoming",
    summary="Handle incoming Exotel call metadata (POST)",
)
async def exotel_incoming_post(
    request: Request,
    CallSid: str = Query(default=""),
    CallFrom: str = Query(default=""),
    CallTo: str = Query(default=""),
    secret: Optional[str] = Query(default=None),
    manager: SessionManager = Depends(get_session_manager),
) -> dict:
    return await _handle_incoming(request, CallSid, CallFrom, CallTo, secret, manager)


@router.get(
    "/api/v1/telephony/exotel/voicebot-url",
    summary="Return dynamic WSS WebSocket URL for Exotel Voicebot applet",
)
def exotel_voicebot_url(
    request: Request,
    CallSid: str = Query(default=""),
    CallFrom: str = Query(default=""),
    CallTo: str = Query(default=""),
    secret: Optional[str] = Query(default=None),
    manager: SessionManager = Depends(get_session_manager),
) -> dict:
    t0 = time.perf_counter()
    _enforce_webhook_secret(request, secret)
    if CallSid:
        handle_incoming_exotel_call(
            call_sid=CallSid,
            caller_from=CallFrom,
            call_to=CallTo,
            manager=manager,
        )
    host_header = request.headers.get("host") or "127.0.0.1:8000"
    urls = build_exotel_urls(fallback_host=host_header)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    logger.info(
        "Voicebot URL returned call_sid=%s url=%s elapsed=%.1fms",
        CallSid or None,
        urls["voicebot_websocket"],
        elapsed_ms,
    )
    return {
        "url": urls["voicebot_websocket"],
        "call_sid": CallSid or None,
    }


@router.get(
    "/api/v1/telephony/exotel/passthru",
    summary="Exotel Passthru Applet routing check (200 = transfer to human agent, 302 = end)",
)
def exotel_passthru(
    request: Request,
    CallSid: str = Query(..., description="Exotel CallSid"),
    secret: Optional[str] = Query(default=None),
    manager: SessionManager = Depends(get_session_manager),
) -> JSONResponse:
    _enforce_webhook_secret(request, secret)
    status_code, body = decide_exotel_passthru_transfer(
        call_sid=CallSid, manager=manager
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post(
    "/api/v1/telephony/exotel/status",
    summary="Exotel call termination / status callback",
)
async def exotel_status_callback(
    request: Request,
    secret: Optional[str] = Query(default=None),
    manager: SessionManager = Depends(get_session_manager),
) -> dict:
    _enforce_webhook_secret(request, secret)
    form = await request.form()
    call_sid = str(form.get("CallSid") or "")
    call_status = str(form.get("Status") or form.get("CallStatus") or "completed")
    session = manager.get_session_by_call_sid(call_sid) if call_sid else None
    if session is not None:
        manager._persist_session(session)
    return {
        "received": True,
        "call_sid": call_sid,
        "call_status": call_status,
        "session_id": session.session_id if session else None,
    }


@router.get(
    "/api/v1/telephony/exotel/account-check",
    summary="Check Exotel credentials, ExoPhones, and webhook configuration",
)
def exotel_account_check() -> dict:
    return check_exotel_account_capabilities()


@router.websocket("/ws/exotel/stream")
async def exotel_voicebot_stream(
    websocket: WebSocket,
    manager: SessionManager = Depends(get_session_manager),
    stt: SpeechToTextProvider = Depends(get_stt_provider),
    tts: TextToSpeechProvider = Depends(get_tts_provider),
) -> None:
    """Bidirectional Exotel AgentStream WebSocket endpoint."""
    await handle_exotel_websocket(
        websocket=websocket,
        manager=manager,
        stt=stt,
        tts=tts,
    )
