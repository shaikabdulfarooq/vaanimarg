"""Location resolution for keypad-phone callers and GPS-enabled smartphone users."""

from __future__ import annotations

from typing import Optional

from app.automation.landmark_matcher import LandmarkMatcher
from app.models.transport import GeoLocation, LocationMatchResult
from app.services.geographical_api import GeographicalAPIService, get_geographical_api_service


class LocationFinder:
    """Resolves spoken village/landmark queries and optional GPS coordinates."""

    def __init__(
        self,
        geo_service: Optional[GeographicalAPIService] = None,
        matcher: Optional[LandmarkMatcher] = None,
    ) -> None:
        self._geo = geo_service or get_geographical_api_service()
        self._matcher = matcher or LandmarkMatcher()

    def resolve_spoken_location(self, spoken_query: str) -> LocationMatchResult:
        """Resolve a keypad or voice caller's village/landmark against the geo API."""
        cleaned = (spoken_query or "").strip()
        if not cleaned:
            return LocationMatchResult(
                matched=False,
                message="Please tell me your village, town, bus stand, or nearby landmark.",
            )

        candidates = self._geo.search_locations(cleaned)
        ranked = self._matcher.rank_matches(cleaned, candidates, min_score=68.0)

        if not ranked:
            return LocationMatchResult(
                matched=False,
                ambiguous=False,
                confidence=0.0,
                message=(
                    f"I could not find '{cleaned}' in the transport network. "
                    "Please say a nearby town, mandal, or main bus stand."
                ),
                is_mock_data=any(c.is_mock_data for c in candidates),
            )

        top_score, top_loc = ranked[0]

        # Check for multiple close matches (e.g. "Samalkot" -> Bus Stand vs Railway Station)
        exact_name_match = top_loc.name.strip().lower() == cleaned.lower()
        close_candidates = [
            loc
            for score, loc in ranked[:3]
            if (top_score - score) <= 6.0 and score >= 75.0
        ]
        if len(close_candidates) > 1 and not exact_name_match:
            names = " or ".join(c.name for c in close_candidates[:2])
            return LocationMatchResult(
                matched=False,
                ambiguous=True,
                needs_confirmation=True,
                confidence=round(top_score / 100.0, 2),
                candidates=close_candidates,
                message=f"I found multiple places matching '{cleaned}': {names}. Which one do you mean?",
                is_mock_data=any(c.is_mock_data for c in close_candidates),
            )

        area_parts = [p.strip() for p in (top_loc.mandal, top_loc.district) if p and p.strip()]
        area_suffix = f" ({', '.join(area_parts)})" if area_parts else ""
        return LocationMatchResult(
            matched=True,
            ambiguous=False,
            needs_confirmation=True,
            confidence=round(top_score / 100.0, 2),
            selected_location=top_loc,
            candidates=[top_loc],
            message=f"Matched {top_loc.name}{area_suffix}.",
            is_mock_data=top_loc.is_mock_data,
        )

    def resolve_gps_stops(
        self, latitude: float, longitude: float, radius_km: float = 5.0
    ) -> list[GeoLocation]:
        """Return nearby verified bus stops / auto stands when smartphone GPS is permitted."""
        return self._geo.get_nearby_stops(latitude, longitude, radius_km=radius_km)
