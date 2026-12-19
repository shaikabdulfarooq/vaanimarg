"""Route, location search, and nearby stop API endpoints (Phase 5)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.ai.gemini_assistant import GeminiAssistant, get_gemini_assistant
from app.automation.location_finder import LocationFinder
from app.automation.route_finder import RouteFinder
from app.models.transport import GeoLocation, LocationMatchResult, RoutePlanResponse
from app.services.geographical_api import (
    GeographicalAPIService,
    get_geographical_api_service,
)

router = APIRouter(prefix="/api/v1/routes", tags=["Routes & GIS"])


class RoutePlanRequest(BaseModel):
    origin: str = Field(default="", description="Spoken village, bus stand, or landmark")
    destination: str = Field(..., min_length=1, description="Destination landmark or stop")
    preferred_transport: str = Field(
        default="easiest", description="bus | shared_auto | easiest | any"
    )
    language_code: str = Field(default="en", description="Caller language code")
    latitude: Optional[float] = Field(
        default=None, description="Optional GPS latitude (only after user permission)"
    )
    longitude: Optional[float] = Field(
        default=None, description="Optional GPS longitude (only after user permission)"
    )


@router.get(
    "/locations/search",
    response_model=LocationMatchResult,
    summary="Search and match a spoken village, stop, or landmark",
)
def search_location(
    q: str = Query(..., min_length=1, description="Location or landmark query"),
    geo: GeographicalAPIService = Depends(get_geographical_api_service),
) -> LocationMatchResult:
    finder = LocationFinder(geo_service=geo)
    return finder.resolve_spoken_location(q)


@router.get(
    "/stops/nearby",
    response_model=list[GeoLocation],
    summary="Find nearby bus stops / auto stands from GPS coordinates",
)
def nearby_stops(
    lat: float = Query(..., description="Latitude"),
    lng: float = Query(..., description="Longitude"),
    radius_km: float = Query(default=5.0, ge=0.5, le=50.0),
    geo: GeographicalAPIService = Depends(get_geographical_api_service),
) -> list[GeoLocation]:
    finder = LocationFinder(geo_service=geo)
    return finder.resolve_gps_stops(latitude=lat, longitude=lng, radius_km=radius_km)


@router.post(
    "/plan",
    response_model=RoutePlanResponse,
    summary="Find verified public transport routes and fares",
)
def plan_route(
    payload: RoutePlanRequest,
    geo: GeographicalAPIService = Depends(get_geographical_api_service),
    assistant: GeminiAssistant = Depends(get_gemini_assistant),
) -> RoutePlanResponse:
    finder = RouteFinder(geo_service=geo)
    gps = (
        (payload.latitude, payload.longitude)
        if payload.latitude is not None and payload.longitude is not None
        else None
    )
    plan = finder.find_routes(
        origin_query=payload.origin,
        destination_query=payload.destination,
        preferred_transport=payload.preferred_transport,
        origin_gps=gps,
        language_code=payload.language_code,
    )
    if plan.found:
        plan.explanation_text = assistant.explain_verified_routes(
            plan, language_code=payload.language_code
        )
    return plan
