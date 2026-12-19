"""Pydantic models for geographical locations, landmarks, routes, and fares."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class GeoLocation(BaseModel):
    """A verified place, village, bus stop, transfer junction, or landmark."""

    location_id: str
    name: str
    location_type: str = Field(
        default="landmark",
        description="village | town | bus_stop | transfer_junction | shared_auto_stand | landmark | railway_station",
    )
    mandal: Optional[str] = None
    district: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    aliases: list[str] = Field(default_factory=list)
    distance_km: Optional[float] = None
    is_mock_data: bool = Field(
        default=False,
        description="True ONLY for local development mock fixtures; False for live API data",
    )


class LocationMatchResult(BaseModel):
    """Outcome of resolving a caller's spoken origin or destination."""

    matched: bool
    ambiguous: bool = False
    needs_confirmation: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    selected_location: Optional[GeoLocation] = None
    candidates: list[GeoLocation] = Field(default_factory=list)
    message: str
    is_mock_data: bool = False


class TransportLeg(BaseModel):
    """A single segment of a public transport journey."""

    mode: str = Field(..., description="bus | shared_auto | walk")
    from_stop: str
    to_stop: str
    route_name: Optional[str] = None
    duration_minutes: Optional[int] = None
    distance_km: Optional[float] = None
    fare_inr: Optional[float] = None
    fare_available: bool = True
    timing_note: Optional[str] = None


class RouteOption(BaseModel):
    """A complete public transport route option between origin and destination."""

    option_id: str
    summary: str
    legs: list[TransportLeg] = Field(default_factory=list)
    total_duration_minutes: Optional[int] = None
    total_fare_inr: Optional[float] = None
    fare_status: str = Field(
        default="available",
        description="available | partial | unavailable",
    )
    transfer_points: list[str] = Field(default_factory=list)
    source: str = Field(
        default="geographical_api",
        description="geographical_api | networkx_verified_graph | mock_dev_dataset",
    )
    is_mock_data: bool = False


class RoutePlanResponse(BaseModel):
    """Final verified route & fare calculation result."""

    found: bool
    origin: Optional[GeoLocation] = None
    destination: Optional[GeoLocation] = None
    preferred_transport: str = "easiest"
    options: list[RouteOption] = Field(default_factory=list)
    best_option: Optional[RouteOption] = None
    explanation_text: str = ""
    is_mock_data: bool = False
    error: Optional[str] = None
