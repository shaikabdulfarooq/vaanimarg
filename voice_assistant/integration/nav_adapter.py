"""Navigation adapter interface.

Two implementations:
- MockNavigationAdapter: fully independent, testable without the VaaniMarg
  backend. Returns plausible but clearly-marked mock data.
- RealNavigationAdapter: calls the existing VaaniMarg /api/navigate,
  /api/places/search endpoints. Activated only via
  VAANI_NAV_ADAPTER_MODE=real and VAANIMARG_BASE_URL.

No large datasets are copied here. The adapter never invents coordinates;
unresolved destinations return ok=False so the pipeline can ask for
clarification.
"""

from __future__ import annotations

from typing import Any


class NavigationAdapter:
    async def resolve_and_route(
        self,
        destination: str,
        origin: str | None = None,
        origin_lat: float | None = None,
        origin_lon: float | None = None,
        language: str = "en",
        route_mode: str = "transit",
        utterance: str | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    async def search_nearby(
        self,
        lat: float,
        lon: float,
        category: str = "hospital",
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError


class MockNavigationAdapter(NavigationAdapter):
    PLACES: dict[str, dict[str, Any]] = {
        "kakinada": {
            "name": "Kakinada",
            "lat": 16.9891,
            "lon": 82.2475,
            "category": "city",
            "district": "Kakinada",
            "state": "Andhra Pradesh",
            "source": "mock",
        },
        "samalkot": {
            "name": "Samalkot Railway Station",
            "lat": 17.0535,
            "lon": 82.1695,
            "category": "railway_station",
            "district": "Kakinada",
            "state": "Andhra Pradesh",
            "source": "mock",
        },
        "peddapuram": {
            "name": "Peddapuram Main Junction",
            "lat": 17.0758,
            "lon": 82.1382,
            "category": "bus_stop",
            "district": "Kakinada",
            "state": "Andhra Pradesh",
            "source": "mock",
        },
        "rajahmundry": {
            "name": "Rajahmundry RTC Complex",
            "lat": 17.0052,
            "lon": 81.7833,
            "category": "bus_station",
            "district": "East Godavari",
            "state": "Andhra Pradesh",
            "source": "mock",
        },
        "hospital": {
            "name": "GGH Kakinada",
            "lat": 16.9772,
            "lon": 82.2420,
            "category": "hospital",
            "district": "Kakinada",
            "state": "Andhra Pradesh",
            "source": "mock",
        },
        "palasa": {
            "name": "Palasa",
            "lat": 18.7726,
            "lon": 84.4101,
            "category": "city",
            "district": "Srikakulam",
            "state": "Andhra Pradesh",
            "source": "mock",
        },
        "palasa_odisha": {
            "name": "Palasa",
            "lat": 20.273,
            "lon": 86.1116,
            "category": "city",
            "district": "Jagatsinghapur",
            "state": "Odisha",
            "source": "mock",
        },
        "పలాస": {            "name": "Palasa",
            "lat": 18.7726,
            "lon": 84.4101,
            "category": "city",
            "district": "Srikakulam",
            "state": "Andhra Pradesh",
            "source": "mock",
            "alias": "palasa",
        },
    }

    async def resolve_and_route(
        self,
        destination: str,
        origin: str | None = None,
        origin_lat: float | None = None,
        origin_lon: float | None = None,
        language: str = "en",
        route_mode: str = "transit",
        utterance: str | None = None,
    ) -> dict[str, Any]:
        key = destination.strip().lower()
        place = self.PLACES.get(key)
        if not place:
            for k, v in self.PLACES.items():
                if key in v["name"].lower() or v["name"].lower() in key:
                    place = v
                    break
        if not place:
            return {
                "ok": False,
                "destination": None,
                "error_type": "not_found",
                "message": f"Could not resolve '{destination}' (mock).",
            }
        o_lat, o_lon = (origin_lat, origin_lon) if origin_lat is not None and origin_lon is not None else (17.02, 82.12)
        dist = round(((place["lat"] - o_lat) ** 2 + (place["lon"] - o_lon) ** 2) ** 0.5 * 111, 2)
        dur = round(dist / 30 * 60, 1)
        mode_label = "mock_driving" if route_mode == "driving" else "mock_transit"
        te = f"{place['name']} ku margam siddham. Dooram {dist} ki.me, samayam {dur} nimishalu."
        hi = f"{place['name']} taka marg. Doori {dist} km, samay {dur} minute."
        en = f"Route to {place['name']}. Distance {dist} km, about {dur} minutes."
        return {
            "ok": True,
            "destination": place,
            "origin": {
                "name": origin or "Current location",
                "lat": o_lat,
                "lon": o_lon,
                "source": "mock",
            },
            "route": {
                "distance_km": dist,
                "duration_mins": dur,
                "mode": mode_label,
                "route_mode": route_mode,
                "note": "MOCK DATA - not a real route",
            },
            "spoken_instruction_te": te,
            "spoken_instruction_hi": hi,
            "spoken_instruction_en": en,
            "distance_km": dist,
            "duration_mins": dur,
            "intermediate_stops": [],
            "data_source": "mock",
        }

    async def search_nearby(
        self,
        lat: float,
        lon: float,
        category: str = "hospital",
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        results = [
            {
                "name": f"Mock {category.title()} 1",
                "lat": round(lat + 0.01, 6),
                "lon": round(lon + 0.01, 6),
                "category": category,
                "distance_km": 1.2,
                "source": "mock",
            },
            {
                "name": f"Mock {category.title()} 2",
                "lat": round(lat - 0.008, 6),
                "lon": round(lon + 0.006, 6),
                "category": category,
                "distance_km": 1.8,
                "source": "mock",
            },
        ]
        return results[:limit]


def _extract_error_detail(resp: Any) -> str | None:
    try:
        body = resp.json()
    except ValueError:
        return None
    if isinstance(body, dict):
        detail = body.get("detail")
        if isinstance(detail, str) and detail.strip():
            return detail.strip()
        if isinstance(detail, list):
            msgs = [str(item.get("msg", "")).strip() for item in detail if isinstance(item, dict) and item.get("msg")]
            if msgs:
                return "; ".join(msgs)
    return None


class RealNavigationAdapter(NavigationAdapter):
    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        timeout: float = 20.0,
        transport: Any = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout
        self._transport = transport
        self._http_client: Any = None
        self._client_loop: Any = None

    async def _client(self) -> Any:
        import asyncio
        import httpx

        loop = asyncio.get_running_loop()
        is_closed = getattr(self._http_client, "is_closed", False) is True
        loop_changed = self._client_loop is not None and self._client_loop is not loop
        if self._http_client is None or is_closed or loop_changed:
            headers: dict[str, str] = {}
            if self._api_key:
                headers["X-API-Key"] = self._api_key
            client_kwargs: dict[str, Any] = {
                "timeout": self._timeout,
                "headers": headers,
            }
            if self._transport is not None:
                client_kwargs["transport"] = self._transport
            self._http_client = httpx.AsyncClient(**client_kwargs)
            self._client_loop = loop
        return self._http_client

    async def aclose(self) -> None:
        if self._http_client is not None and getattr(self._http_client, "is_closed", False) is not True:
            await self._http_client.aclose()
        self._http_client = None
        self._client_loop = None

    async def resolve_and_route(
        self,
        destination: str,
        origin: str | None = None,
        origin_lat: float | None = None,
        origin_lon: float | None = None,
        language: str = "en",
        route_mode: str = "transit",
        utterance: str | None = None,
    ) -> dict[str, Any]:
        import httpx

        dest = (destination or "").strip()
        orig = (origin or "").strip() if origin else ""
        if not dest:
            return {
                "ok": False,
                "destination": None,
                "error_type": "validation_error",
                "message": "Destination is required.",
            }

        normalized_mode = (route_mode or "transit").strip().lower()
        if normalized_mode not in ("transit", "driving"):
            normalized_mode = "transit"

        constructed_utterance = f"{orig} to {dest}" if orig else dest
        payload: dict[str, Any] = {
            "utterance": constructed_utterance,
            "language": language,
            "route_mode": normalized_mode,
        }
        if origin_lat is not None and origin_lon is not None:
            payload["origin_lat"] = origin_lat
            payload["origin_lon"] = origin_lon

        try:
            client = await self._client()
            resp = await client.post(f"{self._base}/api/navigate", json=payload)
        except httpx.TimeoutException as exc:
            return {
                "ok": False,
                "destination": None,
                "error_type": "timeout",
                "message": f"VaaniMarg backend request timed out: {exc}",
            }
        except httpx.RequestError as exc:
            return {
                "ok": False,
                "destination": None,
                "error_type": "network_error",
                "message": f"VaaniMarg backend unreachable: {exc}",
            }
        except Exception as exc:
            return {
                "ok": False,
                "destination": None,
                "error_type": "network_error",
                "message": f"VaaniMarg backend error: {exc}",
            }

        if resp.status_code == 422:
            detail = _extract_error_detail(resp)
            is_origin = detail is None or "origin" in detail.lower()
            result: dict[str, Any] = {
                "ok": False,
                "destination": None,
                "error_type": "needs_origin" if is_origin else "validation_error",
                "message": detail or "Origin could not be resolved. Please specify a clearer starting point.",
            }
            if is_origin:
                result["needs_origin"] = True
            return result
        if resp.status_code == 404:
            detail = _extract_error_detail(resp)
            return {
                "ok": False,
                "destination": None,
                "error_type": "not_found",
                "message": detail or f"Could not resolve '{dest}'.",
            }
        if resp.status_code != 200:
            detail = _extract_error_detail(resp)
            msg = f"Backend error {resp.status_code}: {detail}" if detail else f"Backend error {resp.status_code}"
            err_type = "backend_unavailable" if resp.status_code in (502, 503, 504) else "http_error"
            return {"ok": False, "destination": None, "error_type": err_type, "message": msg}

        try:
            data = resp.json()
        except ValueError as exc:
            return {
                "ok": False,
                "destination": None,
                "error_type": "invalid_response",
                "message": f"Invalid response from VaaniMarg backend: {exc}",
            }
        if not isinstance(data, dict):
            return {
                "ok": False,
                "destination": None,
                "error_type": "invalid_response",
                "message": "Invalid response format from VaaniMarg backend.",
            }

        resolved_block = data.get("resolved") if isinstance(data.get("resolved"), dict) else {}

        dest_obj = data.get("destination")
        if not isinstance(dest_obj, dict) or not dest_obj.get("name"):
            resolved_dest = resolved_block.get("destination")
            if isinstance(resolved_dest, dict) and resolved_dest.get("name"):
                dest_obj = resolved_dest
        if not isinstance(dest_obj, dict) or not dest_obj.get("name"):
            return {
                "ok": False,
                "destination": None,
                "error_type": "not_found",
                "message": f"Could not resolve '{dest}'.",
            }

        origin_obj = data.get("origin")
        if not isinstance(origin_obj, dict) or not origin_obj.get("name"):
            resolved_origin = resolved_block.get("origin")
            if isinstance(resolved_origin, dict) and resolved_origin.get("name"):
                origin_obj = resolved_origin
            else:
                origin_obj = None

        legs = data.get("legs")
        if not isinstance(legs, list):
            legs = []
        geometry = data.get("geometry")
        if not isinstance(geometry, dict):
            geometry = {}
        is_single_point = origin_obj is None and (
            data.get("geometry_source") == "point"
            or geometry.get("type") == "Point"
            or not legs
        )

        dest_name = dest_obj["name"]
        spoken_en = data.get("spoken_instruction_en") or ""
        spoken_te = data.get("spoken_instruction_te") or ""
        spoken_hi = data.get("spoken_instruction_hi") or ""

        if is_single_point:
            if not spoken_en:
                spoken_en = f"Located {dest_name}."
            if not spoken_te:
                spoken_te = f"{dest_name} స్థానం గుర్తించబడింది."
        if not spoken_hi:
            spoken_hi = spoken_en

        duration_mins = data.get("total_duration_mins")
        if duration_mins is None:
            duration_mins = data.get("duration_mins")

        return {
            "ok": True,
            "destination": dest_obj,
            "origin": origin_obj,
            "route": data,
            "spoken_instruction_te": spoken_te,
            "spoken_instruction_hi": spoken_hi,
            "spoken_instruction_en": spoken_en,
            "distance_km": data.get("distance_km"),
            "duration_mins": duration_mins,
            "total_duration_text": data.get("total_duration_text"),
            "route_mode": data.get("route_mode") or normalized_mode,
            "geometry_source": data.get("geometry_source"),
            "boarding_point": data.get("boarding_point"),
            "transfer_hub": data.get("transfer_hub"),
            "dropping_point": data.get("dropping_point"),
            "total_fare_inr": data.get("total_fare_inr"),
            "fare_breakdown": data.get("fare_breakdown"),
            "alternatives": data.get("alternatives") if isinstance(data.get("alternatives"), list) else [],
            "intermediate_stops": data.get("intermediate_stops") or [],
            "data_source": data.get("data_source") or "vaanimarg",
            "is_single_point": is_single_point,
            "geometry": geometry or None,
            "legs": legs,
        }

    async def search_nearby(
        self,
        lat: float,
        lon: float,
        category: str = "hospital",
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        import httpx

        if limit <= 0:
            return []
        try:
            client = await self._client()
            resp = await client.get(
                f"{self._base}/api/pois",
                params={
                    "min_lat": lat - 0.02,
                    "max_lat": lat + 0.02,
                    "min_lon": lon - 0.02,
                    "max_lon": lon + 0.02,
                    "zoom": 14,
                    "category": category,
                    "limit": limit,
                },
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
            if not isinstance(data, dict):
                return []
            pois = data.get("pois")
            if not isinstance(pois, list):
                return []
            return pois[:limit]
        except (httpx.TimeoutException, httpx.RequestError, ValueError, Exception):
            return []


_adapter: NavigationAdapter | None = None


def get_adapter() -> NavigationAdapter:
    global _adapter
    if _adapter is None:
        from ..config.settings import settings

        if settings.nav_adapter_mode.strip().lower() == "real":
            _adapter = RealNavigationAdapter(
                base_url=settings.vaanimarg_base_url,
                api_key=settings.vaanimarg_api_key,
                timeout=settings.nav_timeout_seconds,
            )
        else:
            _adapter = MockNavigationAdapter()
    return _adapter


def set_adapter(adapter: NavigationAdapter | None) -> None:
    global _adapter
    _adapter = adapter
