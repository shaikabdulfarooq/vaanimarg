"""Modular client for the VaaniMarg Geographical API (`POST /api/navigate`, `GET /api/stops`).

IMPORTANT:
- Reads `GEO_API_BASE_URL`, `GEO_API_KEY`, `USE_MOCK_GEO_DATA`, and endpoint paths
  from `.env` via `Settings` (never hardcoded or logged).
- When `USE_MOCK_GEO_DATA=false`, ONLY the live Geographical API is used (mock data
  is never used as a silent fallback).
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Optional

import httpx

from app.config import Settings, get_settings
from app.models.transport import GeoLocation, RouteOption, TransportLeg


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


class MockGeographicalDataSource:
    """DEVELOPMENT-ONLY mock geographical & transit dataset.

    Active ONLY when `USE_MOCK_GEO_DATA=true` in non-production environments.
    """

    def __init__(self) -> None:
        self.locations: list[GeoLocation] = [
            GeoLocation(
                location_id="mock_samalkot_bus",
                name="Samalkot Bus Stand",
                location_type="bus_stop",
                mandal="Samalkot",
                district="Kakinada",
                latitude=17.0531,
                longitude=82.1766,
                aliases=["samalkot bus", "samarlakota bus stand", "samalkot rtc", "సామర్లకోట బస్టాండ్"],
                is_mock_data=True,
            ),
            GeoLocation(
                location_id="mock_samalkot_rail",
                name="Samalkot Railway Station",
                location_type="railway_station",
                mandal="Samalkot",
                district="Kakinada",
                latitude=17.0568,
                longitude=82.1695,
                aliases=["samalkot station", "railway station samalkot"],
                is_mock_data=True,
            ),
            GeoLocation(
                location_id="mock_surampalem_junc",
                name="Surampalem Transfer Point",
                location_type="transfer_junction",
                mandal="Gandepalli",
                district="Kakinada",
                latitude=17.0894,
                longitude=82.0672,
                aliases=["surampalem", "surampalem junction", "transfer point"],
                is_mock_data=True,
            ),
            GeoLocation(
                location_id="mock_aditya_univ",
                name="Aditya University",
                location_type="landmark",
                mandal="Gandepalli",
                district="Kakinada",
                latitude=17.0897,
                longitude=82.0669,
                aliases=["aditya college", "aditya university", "aditya engineering college", "ఆదిత్య కాలేజీ"],
                is_mock_data=True,
            ),
            GeoLocation(
                location_id="mock_peddapuram",
                name="Peddapuram Bus Stand",
                location_type="bus_stop",
                mandal="Peddapuram",
                district="Kakinada",
                latitude=17.0772,
                longitude=82.1383,
                aliases=["peddapuram", "peddapuram center"],
                is_mock_data=True,
            ),
            GeoLocation(
                location_id="mock_kakinada_rtc",
                name="Kakinada RTC Complex",
                location_type="bus_stop",
                mandal="Kakinada",
                district="Kakinada",
                latitude=16.9604,
                longitude=82.2381,
                aliases=["kakinada", "kakinada bus stand", "kkd"],
                is_mock_data=True,
            ),
            GeoLocation(
                location_id="mock_unconnected_hamlet",
                name="Maredumilli Forest Hamlet",
                location_type="village",
                mandal="Maredumilli",
                district="Alluri Sitharama Raju",
                latitude=17.5992,
                longitude=81.7131,
                aliases=["maredumilli hamlet"],
                is_mock_data=True,
            ),
        ]

        self.edges: list[dict[str, Any]] = [
            {
                "from_id": "mock_samalkot_bus",
                "to_id": "mock_samalkot_rail",
                "mode": "shared_auto",
                "route_name": "Samalkot Town Shared Auto",
                "duration_minutes": 6,
                "distance_km": 1.2,
                "fare_inr": 10.0,
                "fare_available": True,
                "timing_note": "Every 5-10 mins",
            },
            {
                "from_id": "mock_samalkot_rail",
                "to_id": "mock_samalkot_bus",
                "mode": "shared_auto",
                "route_name": "Samalkot Town Shared Auto",
                "duration_minutes": 6,
                "distance_km": 1.2,
                "fare_inr": 10.0,
                "fare_available": True,
                "timing_note": "Every 5-10 mins",
            },
            {
                "from_id": "mock_samalkot_bus",
                "to_id": "mock_peddapuram",
                "mode": "bus",
                "route_name": "APSRTC Pallevelugu 42",
                "duration_minutes": 14,
                "distance_km": 5.5,
                "fare_inr": 15.0,
                "fare_available": True,
                "timing_note": "Every 15 mins",
            },
            {
                "from_id": "mock_peddapuram",
                "to_id": "mock_surampalem_junc",
                "mode": "bus",
                "route_name": "APSRTC Express / Pallevelugu",
                "duration_minutes": 18,
                "distance_km": 8.4,
                "fare_inr": 20.0,
                "fare_available": True,
                "timing_note": "Every 20 mins",
            },
            {
                "from_id": "mock_samalkot_bus",
                "to_id": "mock_surampalem_junc",
                "mode": "bus",
                "route_name": "Samalkot-Rajahmundry Bus",
                "duration_minutes": 25,
                "distance_km": 13.0,
                "fare_inr": 25.0,
                "fare_available": True,
                "timing_note": "Every 20 mins",
            },
            {
                "from_id": "mock_surampalem_junc",
                "to_id": "mock_aditya_univ",
                "mode": "shared_auto",
                "route_name": "Surampalem-Aditya Shared Auto",
                "duration_minutes": 5,
                "distance_km": 1.1,
                "fare_inr": 10.0,
                "fare_available": True,
                "timing_note": "Frequent shared autos",
            },
            {
                "from_id": "mock_kakinada_rtc",
                "to_id": "mock_samalkot_bus",
                "mode": "bus",
                "route_name": "Kakinada-Samalkot City Bus",
                "duration_minutes": 30,
                "distance_km": 14.5,
                "fare_inr": 20.0,
                "fare_available": True,
                "timing_note": "Every 10 mins",
            },
            {
                "from_id": "mock_kakinada_rtc",
                "to_id": "mock_peddapuram",
                "mode": "shared_auto",
                "route_name": "Kakinada-Peddapuram Shared Auto",
                "duration_minutes": 35,
                "distance_km": 18.0,
                "fare_inr": None,
                "fare_available": False,
                "timing_note": "Morning & evening trips",
            },
        ]


class GeographicalAPIService:
    """Service layer connecting VaaniMarg to the deployed Geographical API."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._http_client = http_client
        self._mock_source = MockGeographicalDataSource()

    @property
    def is_live_configured(self) -> bool:
        """True when live Geographical API should be used (USE_MOCK_GEO_DATA=false + URL set)."""
        if self._settings.use_mock_geo_data and self._settings.app_env.lower() != "production":
            return False
        return bool(self._settings.geo_api_base_url.strip())

    def _allow_mock(self) -> bool:
        if self._settings.app_env.lower() == "production":
            return False
        return self._settings.use_mock_geo_data

    def _build_headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._settings.geo_api_key:
            prefix = self._settings.geo_api_auth_prefix
            value = (
                f"{prefix} {self._settings.geo_api_key.strip()}".strip()
                if prefix
                else self._settings.geo_api_key.strip()
            )
            headers[self._settings.geo_api_auth_header] = value
        return headers

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        timeout: float = 30.0,
        max_retries: int = 1,
    ) -> Any:
        import time

        base = self._settings.geo_api_base_url.rstrip("/")
        url = f"{base}/{path.lstrip('/')}"
        headers = self._build_headers()
        if json_body is not None:
            headers["Content-Type"] = "application/json"

        last_exc: Optional[Exception] = None
        for attempt in range(max_retries + 1):
            try:
                if self._http_client is not None:
                    resp = self._http_client.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=headers,
                        timeout=timeout,
                    )
                else:
                    with httpx.Client(timeout=timeout) as client:
                        resp = client.request(
                            method,
                            url,
                            params=params,
                            json=json_body,
                            headers=headers,
                        )

                if resp.status_code in {502, 503, 504} and attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue

                if resp.status_code == 422:
                    detail = "Origin or destination could not be resolved."
                    try:
                        err_json = resp.json()
                        if isinstance(err_json.get("detail"), str):
                            detail = err_json["detail"]
                    except Exception:
                        pass
                    raise ValueError(detail)

                resp.raise_for_status()
                return resp.json()
            except (httpx.TimeoutException, httpx.RequestError) as exc:
                last_exc = exc
                if attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Geographical API request failed.")

    def _get_json(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        return self._request_json("GET", path, params=params, timeout=20.0, max_retries=1)

    def _post_json(self, path: str, body: dict[str, Any]) -> Any:
        return self._request_json("POST", path, json_body=body, timeout=30.0, max_retries=1)

    @staticmethod
    def _normalize_stop(item: dict[str, Any]) -> GeoLocation:
        """Normalize stop records from `/api/stops` or generic geo endpoints."""
        loc_id = str(
            item.get("location_id")
            or item.get("stop_id")
            or item.get("place_id")
            or item.get("id")
            or item.get("name", "unknown")
        )
        return GeoLocation(
            location_id=loc_id,
            name=str(item.get("name") or item.get("place_name") or loc_id),
            location_type=str(item.get("location_type") or item.get("type") or "landmark"),
            mandal=item.get("mandal"),
            district=item.get("district"),
            latitude=item.get("latitude") if item.get("latitude") is not None else item.get("lat"),
            longitude=item.get("longitude") if item.get("longitude") is not None else item.get("lon"),
            aliases=list(item.get("aliases") or []),
            distance_km=item.get("distance_km"),
            is_mock_data=False,
        )

    def search_locations(self, query: str) -> list[GeoLocation]:
        """Search locations/landmarks from live `/api/stops` or dev mock source."""
        if self.is_live_configured:
            params = {"q": query} if query.strip() else None
            data = self._get_json(self._settings.geo_search_path, params=params)
            if isinstance(data, list):
                raw_items = data
            elif isinstance(data, dict):
                raw_items = (
                    list(data.get("curated_matches") or [])
                    + list(data.get("db_matches") or [])
                    + list(data.get("stops") or [])
                    + list(data.get("locations") or [])
                )
            else:
                raw_items = []
            return [self._normalize_stop(item) for item in raw_items]

        if not self._allow_mock():
            raise RuntimeError(
                "VaaniMarg Geographical API base URL is not configured and USE_MOCK_GEO_DATA is false."
            )

        q = query.strip().lower()
        results: list[GeoLocation] = []
        for loc in self._mock_source.locations:
            haystack = " ".join(
                [loc.name, loc.mandal or "", loc.district or "", *loc.aliases]
            ).lower()
            if not q or q in haystack or any(word in haystack for word in q.split() if len(word) >= 3):
                results.append(loc)
        return results or list(self._mock_source.locations)

    def get_nearby_stops(
        self, latitude: float, longitude: float, radius_km: float = 5.0
    ) -> list[GeoLocation]:
        """Find nearby bus stops or shared-auto stands for GPS coordinates."""
        if self.is_live_configured:
            stops = self.search_locations("")
            nearby: list[GeoLocation] = []
            for loc in stops:
                if loc.latitude is None or loc.longitude is None:
                    continue
                dist = _haversine_km(latitude, longitude, loc.latitude, loc.longitude)
                if dist <= radius_km:
                    nearby.append(loc.model_copy(update={"distance_km": dist}))
            nearby.sort(key=lambda item: item.distance_km if item.distance_km is not None else 9999.0)
            return nearby

        if not self._allow_mock():
            raise RuntimeError(
                "VaaniMarg Geographical API base URL is not configured and USE_MOCK_GEO_DATA is false."
            )

        nearby = []
        for loc in self._mock_source.locations:
            if loc.latitude is None or loc.longitude is None:
                continue
            dist = _haversine_km(latitude, longitude, loc.latitude, loc.longitude)
            if dist <= radius_km:
                nearby.append(loc.model_copy(update={"distance_km": dist}))
        nearby.sort(key=lambda item: item.distance_km if item.distance_km is not None else 9999.0)
        return nearby

    def navigate(self, utterance: str, language: str = "te") -> dict[str, Any]:
        """Call the authenticated `POST /api/navigate` endpoint with `X-API-Key`."""
        if not self.is_live_configured:
            raise RuntimeError(
                "Live Geographical API is not active (check GEO_API_BASE_URL and USE_MOCK_GEO_DATA=false)."
            )
        return self._post_json(
            self._settings.geo_routes_path,
            {"utterance": utterance, "language": language},
        )

    @staticmethod
    def _parse_navigate_response(data: Any) -> list[RouteOption]:
        """Normalize responses from `POST /api/navigate` into `RouteOption` objects."""
        if not isinstance(data, dict):
            return []

        if "routes" in data and isinstance(data["routes"], list):
            return [
                RouteOption.model_validate({**r, "is_mock_data": False})
                for r in data["routes"]
            ]

        legs_raw = data.get("legs") or data.get("steps") or []
        legs: list[TransportLeg] = []
        for leg in legs_raw:
            if not isinstance(leg, dict):
                continue
            fare_val = leg.get("fare_inr") if leg.get("fare_inr") is not None else leg.get("fare")
            from_raw = leg.get("from_stop") or leg.get("from") or ""
            to_raw = leg.get("to_stop") or leg.get("to") or ""
            from_name = str(from_raw.get("name") or "") if isinstance(from_raw, dict) else str(from_raw)
            to_name = str(to_raw.get("name") or "") if isinstance(to_raw, dict) else str(to_raw)
            dur_raw = leg.get("duration_minutes") if leg.get("duration_minutes") is not None else leg.get("duration_mins")
            timing_parts = [p for p in [leg.get("timing_note"), leg.get("notes"), (f"Cutoff {leg['cutoff_time']}" if leg.get("cutoff_time") else None)] if p]
            legs.append(
                TransportLeg(
                    mode=str(leg.get("mode") or "bus"),
                    from_stop=from_name,
                    to_stop=to_name,
                    route_name=leg.get("route_name"),
                    duration_minutes=int(round(float(dur_raw))) if dur_raw is not None else None,
                    distance_km=leg.get("distance_km"),
                    fare_inr=float(fare_val) if fare_val is not None else None,
                    fare_available=(fare_val is not None),
                    timing_note=" | ".join(timing_parts) if timing_parts else None,
                )
            )

        summary = (
            data.get("guidance")
            or data.get("spoken_response")
            or data.get("summary")
            or data.get("message")
            or ""
        )
        if not summary and not legs:
            return []

        if not summary and legs:
            summary = ". ".join(
                f"Take {l.mode.replace('_', ' ')} from {l.from_stop} to {l.to_stop}"
                for l in legs
            ) + "."

        total_fare = data.get("total_fare_inr") if data.get("total_fare_inr") is not None else data.get("fare_inr")
        total_dur_raw = data.get("total_duration_minutes") if data.get("total_duration_minutes") is not None else data.get("total_duration_mins")
        transfers = list(data.get("transfer_points") or [])
        if not transfers and len(legs) > 1:
            transfers = [l.from_stop for l in legs[1:] if l.from_stop]

        return [
            RouteOption(
                option_id=str(data.get("route_id") or "api_navigate_1"),
                summary=str(summary),
                legs=legs,
                total_duration_minutes=int(round(float(total_dur_raw))) if total_dur_raw is not None else None,
                total_fare_inr=float(total_fare) if total_fare is not None else None,
                fare_status="available" if total_fare is not None else "unavailable",
                transfer_points=transfers,
                source="geographical_api",
                is_mock_data=False,
            )
        ]

    def get_direct_routes(
        self,
        origin_id: str,
        destination_id: str,
        preferred_transport: str = "easiest",
        origin_name: str = "",
        destination_name: str = "",
        language: str = "te",
    ) -> list[RouteOption]:
        """Fetch routes from live `POST /api/navigate` using `X-API-Key`."""
        if self.is_live_configured:
            start_label = origin_name or origin_id
            end_label = destination_name or destination_id
            utterance = (
                f"From {start_label} to {end_label} by {preferred_transport.replace('_', ' ')}"
            )
            data = self.navigate(utterance=utterance, language=language)
            return self._parse_navigate_response(data)
        return []

    def get_transit_edges(self) -> list[dict[str, Any]]:
        """Return verified stop-to-stop edges for NetworkX graph routing (dev mock only)."""
        if self.is_live_configured or not self._allow_mock():
            return []
        return list(self._mock_source.edges)

    def get_location_by_id(self, location_id: str) -> Optional[GeoLocation]:
        if self.is_live_configured:
            items = self.search_locations(location_id)
            for item in items:
                if item.location_id == location_id:
                    return item
            return None
        for loc in self._mock_source.locations:
            if loc.location_id == location_id:
                return loc
        return None


@lru_cache
def get_geographical_api_service() -> GeographicalAPIService:
    """Return a cached GeographicalAPIService singleton."""
    return GeographicalAPIService()
