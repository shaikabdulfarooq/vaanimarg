"""Android smartphone client endpoints sharing the same backend & GIS logic (Phase 8)."""

from __future__ import annotations

import base64
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.ai.text_to_speech import TextToSpeechProvider, get_tts_provider
from app.automation.location_finder import LocationFinder
from app.models.transport import GeoLocation, RoutePlanResponse
from app.services.geographical_api import (
    GeographicalAPIService,
    get_geographical_api_service,
)
from app.telephony.call_session import (
    SessionManager,
    SessionStage,
    get_session_manager,
)

router = APIRouter(prefix="/api/v1/android", tags=["Android Client"])


class AndroidGPSRequest(BaseModel):
    latitude: float
    longitude: float
    gps_permission_granted: bool = Field(
        default=False,
        description="Must be explicitly True from runtime Android permission check",
    )
    radius_km: float = Field(default=5.0, ge=0.5, le=50.0)


class AndroidVoiceQueryRequest(BaseModel):
    session_id: Optional[str] = None
    utterance: str = Field(..., min_length=1, max_length=500)
    gps_permission_granted: bool = False
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    include_tts_audio: bool = True


class AndroidVoiceQueryResponse(BaseModel):
    session_id: str
    stage: SessionStage
    selected_language_code: Optional[str] = None
    spoken_reply: str
    tts_language_code: str
    tts_audio_base64: Optional[str] = None
    tts_audio_format: Optional[str] = None
    route_plan: Optional[RoutePlanResponse] = None
    nearby_stops: list[GeoLocation] = Field(default_factory=list)


@router.post(
    "/gps-stops",
    response_model=list[GeoLocation],
    summary="Find nearby bus/auto stops only when user granted Android GPS permission",
)
def android_gps_stops(
    payload: AndroidGPSRequest,
    geo: GeographicalAPIService = Depends(get_geographical_api_service),
) -> list[GeoLocation]:
    if not payload.gps_permission_granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GPS location permission was not granted by the Android user.",
        )
    finder = LocationFinder(geo_service=geo)
    return finder.resolve_gps_stops(
        latitude=payload.latitude,
        longitude=payload.longitude,
        radius_km=payload.radius_km,
    )


@router.post(
    "/voice-query",
    response_model=AndroidVoiceQueryResponse,
    summary="Unified Android voice-query endpoint using the same AI & GIS backend",
)
def android_voice_query(
    payload: AndroidVoiceQueryRequest,
    manager: SessionManager = Depends(get_session_manager),
    tts: TextToSpeechProvider = Depends(get_tts_provider),
    geo: GeographicalAPIService = Depends(get_geographical_api_service),
) -> AndroidVoiceQueryResponse:
    if payload.session_id and manager.get_session(payload.session_id):
        session = manager.get_session(payload.session_id)
    else:
        session = manager.create_session(channel="android")

    gps_coords: Optional[tuple[float, float]] = None
    nearby: list[GeoLocation] = []
    if (
        payload.gps_permission_granted
        and payload.latitude is not None
        and payload.longitude is not None
    ):
        gps_coords = (payload.latitude, payload.longitude)
        nearby = LocationFinder(geo_service=geo).resolve_gps_stops(
            payload.latitude, payload.longitude
        )

    turn = manager.process_turn(
        session_id=session.session_id,
        utterance=payload.utterance,
        origin_gps=gps_coords,
    )

    tts_b64: Optional[str] = None
    tts_fmt: Optional[str] = None
    if payload.include_tts_audio:
        tts_res = tts.synthesize(
            text=turn.ai_reply, language_code=turn.tts_language_code
        )
        if tts_res.audio_bytes:
            tts_b64 = base64.b64encode(tts_res.audio_bytes).decode("ascii")
            tts_fmt = tts_res.audio_format

    return AndroidVoiceQueryResponse(
        session_id=session.session_id,
        stage=turn.stage,
        selected_language_code=turn.selected_language_code,
        spoken_reply=turn.ai_reply,
        tts_language_code=turn.tts_language_code,
        tts_audio_base64=tts_b64,
        tts_audio_format=tts_fmt,
        route_plan=turn.route_plan,
        nearby_stops=nearby,
    )
