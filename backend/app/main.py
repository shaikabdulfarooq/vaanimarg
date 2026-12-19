from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import struct
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Security, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from .auth import (
    authenticate_user,
    client_ip,
    ensure_auth_db,
    get_audit_logs,
    get_current_user,
    log_audit,
    register_user,
    require_roles,
)
from .bhashini_ors import bhashini_asr, bhashini_tts, ors_segment_route
from .gtfs_service import ensure_gtfs_seeded, get_next_buses, list_gtfs_routes

from .fare_engine import build_fare_breakdown
from .places_service import (
    fetch_overpass_signals_bbox,
    get_infrastructure,
    get_stop_details,
    get_street_view,
    query_overpass_category_pois,
)
from .resolver import db_place_count, resolve_utterance, search_places_db
from .router_engine import DATA_DIR, find_best_route, find_intermediate_stops, load_routes, load_stops, plan_route
from .voice_router import voice_router

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")

API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)

PLACES_DB = DATA_DIR / "india_master" / "india_places.db"
OSRM_BASE = os.getenv("OSRM_BASE_URL", "http://router.project-osrm.org").rstrip("/")
USER_AGENT = "VaaniMarg-Hackathon/1.0"
# Categories surfaced as map pins (shops/markets first-class, plus transit + landmarks).
POI_CATEGORIES = (
    "shop",
    "marketplace",
    "hospital",
    "temple",
    "atm",
    "college",
    "bus_stop",
    "bus_station",
    "railway_station",
    "auto_stand",
)

# Map 12 Google Maps-style categories + legacy singular keys to india_places.db categories & Overpass fallback keys
CATEGORY_MAPPING: dict[str, tuple[tuple[str, ...], str | None]] = {
    "all": (("bus_station", "railway_station", "hospital", "temple", "college", "marketplace", "bus_stop", "auto_stand", "atm", "shop"), None),
    "tourist_attractions": (("temple",), "tourist_attractions"),
    "restaurants": (("marketplace", "shop"), "restaurants"),
    "hotels": ((), "hotels"),
    "cafes": ((), "cafes"),
    "shopping_malls": (("marketplace", "shop"), "shopping_malls"),
    "hospitals": (("hospital",), "hospitals"),
    "temples": (("temple",), "temples"),
    "parks": ((), "parks"),
    "transportation": (("bus_station", "railway_station", "bus_stop", "auto_stand"), "transportation"),
    "entertainment": ((), "entertainment"),
    "educational": (("college",), "educational"),
    # Legacy singular aliases
    "temple": (("temple",), "temples"),
    "hospital": (("hospital",), "hospitals"),
    "restaurant": (("marketplace", "shop"), "restaurants"),
    "atm": (("atm",), None),
    "auto_stand": (("auto_stand",), None),
    "college": (("college",), "educational"),
    "bus_stop": (("bus_stop", "bus_station"), "transportation"),
    "bus_station": (("bus_station",), "transportation"),
    "railway_station": (("railway_station",), "transportation"),
    "marketplace": (("marketplace",), "shopping_malls"),
    "shop": (("shop",), "shopping_malls"),
}

PROMINENCE_WEIGHTS: dict[str, int] = {
    "railway_station": 45,
    "bus_station": 40,
    "college": 30,
    "hospital": 28,
    "temple": 24,
    "marketplace": 20,
    "tourist_attractions": 32,
    "shopping_malls": 26,
    "hotels": 22,
    "restaurants": 18,
    "parks": 20,
    "entertainment": 22,
    "educational": 25,
    "cafes": 15,
    "bus_stop": 10,
    "auto_stand": 10,
    "atm": 8,
    "shop": 8,
}

app = FastAPI(
    title="VaaniMarg Unified Transit & Geospatial API",
    version="0.1.0",
    description="Voice-first rural and pan-India transit guidance API.",
)
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
logger = logging.getLogger("vaanimarg")


@app.on_event("startup")
def _log_places_db_startup() -> None:
    ensure_auth_db()
    ensure_gtfs_seeded()
    total = db_place_count()
    logger.warning("VaaniMarg india_places.db connected: path=%s exists=%s total_places=%d", PLACES_DB, PLACES_DB.exists(), total)
    print(f"[VaaniMarg Startup] india_places.db path={PLACES_DB} exists={PLACES_DB.exists()} total_places={total}", flush=True)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(voice_router)


def _expected_api_key() -> str:
    return os.getenv("VAANIMARG_API_KEY", "").strip()


def verify_vaanimarg_key(api_key: str | None = Security(api_key_header)) -> str:
    expected = _expected_api_key()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server API key is not configured.",
        )
    if not api_key or not secrets.compare_digest(api_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key.",
        )
    return api_key


class NavigateRequest(BaseModel):
    utterance: str = Field(..., min_length=2, description="User query, e.g. 'Samalkot station nundi Aditya college ki ela vellali?'")
    language: str = Field("te", description="Preferred language code (te/en).")
    origin_lat: float | None = Field(None, ge=-90, le=90, description="Origin latitude (from GPS or map click).")
    origin_lon: float | None = Field(None, ge=-180, le=180, description="Origin longitude (from GPS or map click).")
    dest_lat: float | None = Field(None, ge=-90, le=90, description="Destination latitude (from GPS or map click).")
    dest_lon: float | None = Field(None, ge=-180, le=180, description="Destination longitude (from GPS or map click).")
    route_mode: str = Field("transit", pattern="^(transit|driving)$", description="transit or driving.")


class CallGuideRequest(BaseModel):
    caller_phone: str = Field(..., min_length=5)
    spoken_address: str = Field(..., min_length=2)
    destination: str = Field(..., min_length=2)


class AmbulancePreemptRequest(BaseModel):
    dispatch_token: str = Field(
        ...,
        min_length=12,
        description="Ambulance dispatch token, e.g. EMRG_AP108_KKD-108-0412",
    )
    tta_seconds: int = Field(
        35,
        ge=5,
        le=300,
        description="Estimated time to arrival at GGH Kakinada, in seconds.",
    )
    signal_id: str | None = Field(
        default=None,
        description="Optional single signal to preempt; defaults to the whole corridor.",
    )


class DirectionsRequest(BaseModel):
    origin_lat: float = Field(..., ge=-90, le=90)
    origin_lon: float = Field(..., ge=-180, le=180)
    dest_lat: float = Field(..., ge=-90, le=90)
    dest_lon: float = Field(..., ge=-180, le=180)
    mode: str = Field("driving", pattern="^(driving|transit|walking)$")


class CrowdsourceRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    aliases: list[str] = Field(default_factory=list)
    type: str = Field(default="bus_stop", max_length=40)
    district: str = Field(default="", max_length=80)
    state: str = Field(default="Andhra Pradesh", max_length=80)
    connects_to_stop_id: str | None = None
    mode: str = Field(default="shared_auto", max_length=32)
    fare_inr: int = Field(default=15, ge=0, le=5000)
    duration_mins: int = Field(default=10, ge=1, le=600)
    distance_km: float = Field(default=2.0, ge=0.0, le=1000.0)
    cutoff_time: str = Field(default="19:30", max_length=10)
    notes: str = Field(default="", max_length=300)


class GoogleAuthRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=160)
    name: str = Field(default="", max_length=120)
    picture: str | None = Field(default=None, max_length=500)


class SaveRouteRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=160)
    route_summary: dict[str, Any]


def _stops_file() -> Path:
    return DATA_DIR / "stops.json"


def _users_file() -> Path:
    return DATA_DIR / "users.json"


def _load_users() -> dict[str, Any]:
    path = _users_file()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_users(data: dict[str, Any]) -> None:
    path = _users_file()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _routes_file() -> Path:
    return DATA_DIR / "routes.json"


DISPATCH_TOKEN_RE = re.compile(r"^EMRG_AP108_[A-Z0-9][A-Z0-9_-]{2,31}$")


def _signals_doc() -> dict[str, Any]:
    path = DATA_DIR / "signals.json"
    if not path.exists():
        raise HTTPException(status_code=503, detail="Signal corridor data is not configured.")
    return json.loads(path.read_text(encoding="utf-8"))


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _places_db_connect() -> sqlite3.Connection:
    if not PLACES_DB.exists():
        raise HTTPException(status_code=503, detail="Places database is not configured.")
    conn = sqlite3.connect(str(PLACES_DB))
    conn.row_factory = sqlite3.Row
    return conn


def _poi_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "place_id": row["place_id"],
        "name": row["name"],
        "local_name": row["local_name"] or "",
        "category": row["category"],
        "district": row["district"] or "",
        "state": row["state"] or "",
        "lat": float(row["latitude"]),
        "lon": float(row["longitude"]),
        "source": row["source"],
    }


def _osrm_instruction(step: dict[str, Any]) -> str:
    maneuver = step.get("maneuver") or {}
    mtype = (maneuver.get("type") or "continue").replace("_", " ")
    modifier = maneuver.get("modifier") or ""
    name = step.get("name") or ""
    road = f" onto {name}" if name else ""
    if mtype == "depart":
        return f"Head {modifier}{road}".replace("  ", " ").strip()
    if mtype == "arrive":
        return "Arrive at your destination"
    if mtype == "turn":
        return f"Turn {modifier}{road}".replace("  ", " ").strip()
    if mtype == "new name":
        return f"Continue{road}".strip()
    if mtype == "merge":
        return f"Merge {modifier}{road}".replace("  ", " ").strip()
    if mtype == "fork":
        return f"Keep {modifier}{road}".replace("  ", " ").strip()
    if mtype in ("roundabout", "rotary"):
        exit_no = maneuver.get("exit")
        return f"At the roundabout, take exit {exit_no}{road}" if exit_no else f"Enter the roundabout{road}".strip()
    if mtype in ("on ramp", "off ramp"):
        return f"Take the {'on-ramp' if mtype == 'on ramp' else 'exit'} {modifier}{road}".replace("  ", " ").strip()
    if mtype == "end of road":
        return f"Turn {modifier}{road}".replace("  ", " ").strip()
    return f"Continue {modifier}{road}".replace("  ", " ").strip() or mtype.title()


@app.get("/health")
def health() -> dict[str, Any]:
    stops = load_stops()
    routes = load_routes()
    return {
        "status": "ok",
        "service": "vaanimarg-api",
        "curated_stops": len(stops),
        "curated_routes": len(routes),
        "india_places_db_places": db_place_count(),
        "india_places_db_connected": (DATA_DIR / "india_master" / "india_places.db").exists(),
        "auth_protected_endpoints": ["/api/call-guide"],
    }


@app.get("/api/config/public")
def public_config() -> dict[str, Any]:
    """Safe public capability flags (never exposes secret API keys)."""
    return {
        "google_street_view_enabled": bool(os.getenv("GOOGLE_MAPS_API_KEY", "").strip()),
        "mapillary_enabled": bool(os.getenv("MAPILLARY_ACCESS_TOKEN", "").strip()),
        "wikimedia_street_view_enabled": True,
        "overpass_enabled": True,
    }


@app.get("/api/street-view")
async def street_view(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius: int = Query(1000, ge=100, le=5000),
) -> dict[str, Any]:
    return await get_street_view(lat=lat, lon=lon, radius=radius)


@app.get("/api/infrastructure")
async def infrastructure(
    min_lat: float = Query(..., ge=-90, le=90),
    max_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lon: float = Query(..., ge=-180, le=180),
    zoom: int = Query(14, ge=1, le=20),
) -> dict[str, Any]:
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="Invalid bounding box: min must be <= max.")
    return await get_infrastructure(min_lat=min_lat, max_lat=max_lat, min_lon=min_lon, max_lon=max_lon, zoom=zoom)


@app.get("/api/stop-details")
async def stop_details(
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    name: str | None = Query(default=None),
    place_id: str | None = Query(default=None),
) -> dict[str, Any]:
    if (lat is None or lon is None) and not place_id and not name:
        raise HTTPException(
            status_code=400,
            detail="Provide lat & lon, place_id, or name to inspect stop details.",
        )
    result = await get_stop_details(lat=lat, lon=lon, name=name, place_id=place_id)
    if result.get("status") != "ok":
        raise HTTPException(status_code=404, detail=result.get("detail", "Stop not found."))
    return result


@app.get("/api/stops/{place_id}")
async def stop_details_by_id(place_id: str) -> dict[str, Any]:
    result = await get_stop_details(place_id=place_id)
    if result.get("status") != "ok":
        raise HTTPException(status_code=404, detail=result.get("detail", "Stop not found."))
    return result


@app.get("/api/stops")
def get_stops(q: str | None = Query(default=None, description="Optional search query across curated stops and india_places.db")) -> dict[str, Any]:
    stops = load_stops()
    if not q:
        return {"count": len(stops), "stops": stops}

    q_norm = q.strip().lower()
    curated_matches = []
    for s in stops:
        hay = " ".join([s.get("name", ""), *s.get("aliases", [])]).lower()
        if q_norm in hay:
            curated_matches.append(s)
    db_matches = [p.to_dict() for p in search_places_db(q, limit=10)]
    return {
        "query": q,
        "curated_count": len(curated_matches),
        "curated_matches": curated_matches,
        "db_count": len(db_matches),
        "db_matches": db_matches,
    }


PHOTON_URL = "https://photon.komoot.io/api/"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
ADDRESS_HINT_RE = re.compile(r"(\d|,|\b(?:door|house|plot|flat|apt|road|rd|street|st|lane|colony|nagar|hospital|clinic|shop|store|temple|school|college)\b)", re.I)

try:
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:
    _rf_fuzz = None


def _photon_places_fallback(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Query Photon (OpenStreetMap) for pan-India POIs, streets, and addresses."""
    try:
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(
                PHOTON_URL,
                params={"q": query, "limit": limit},
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
            payload = resp.json()
    except (httpx.HTTPError, ValueError):
        return []

    out: list[dict[str, Any]] = []
    for idx, feat in enumerate(payload.get("features") or []):
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        housenum = props.get("housenumber") or ""
        street = props.get("street") or ""
        base_name = props.get("name") or (f"{housenum} {street}".strip() if (housenum or street) else query)
        osm_val = (props.get("osm_value") or "").lower()
        category = osm_val if osm_val in POI_CATEGORIES else "place"
        district = props.get("district") or props.get("city") or props.get("county") or ""
        state = props.get("state") or props.get("country") or ""
        out.append(
            {
                "name": base_name,
                "category": category,
                "district": district,
                "state": state,
                "lat": lat,
                "lon": lon,
                "source": "photon",
                "place_id": f"photon-{props.get('osm_id', idx)}",
            }
        )
    return out


def _nominatim_places_fallback(query: str, limit: int = 6) -> list[dict[str, Any]]:
    """Query Nominatim OpenStreetMap for house numbers, door numbers, and exact addresses."""
    try:
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(
                NOMINATIM_URL,
                params={"format": "json", "q": query, "limit": limit, "addressdetails": 1},
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
            rows = resp.json()
    except (httpx.HTTPError, ValueError):
        return []

    out: list[dict[str, Any]] = []
    for idx, row in enumerate(rows or []):
        try:
            lat = float(row["lat"])
            lon = float(row["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        addr = row.get("address") or {}
        display = row.get("display_name") or query
        short_name = row.get("name") or display.split(",")[0].strip()
        osm_type = (row.get("type") or "").lower()
        category = osm_type if osm_type in POI_CATEGORIES else "place"
        district = addr.get("state_district") or addr.get("city") or addr.get("county") or ""
        state = addr.get("state") or addr.get("country") or ""
        out.append(
            {
                "name": short_name,
                "category": category,
                "district": district,
                "state": state,
                "lat": lat,
                "lon": lon,
                "source": "nominatim",
                "place_id": f"nom-{row.get('place_id', idx)}",
            }
        )
    return out


@app.get("/api/places/search")
def places_search(q: str, limit: int = Query(12, ge=1, le=25)) -> dict[str, Any]:
    query = q.strip()
    if len(query) < 2:
        return {"query": q, "places": []}

    results: list[dict[str, Any]] = []
    q_norm = query.lower()
    for stop in load_stops():
        fields = [
            stop.get("name", ""),
            *(stop.get("aliases") or []),
            *(stop.get("local_aliases") or []),
            *(stop.get("nearby_landmarks") or []),
        ]
        hay = " ".join(str(x) for x in fields if x).lower()
        matched = q_norm in hay
        if not matched and _rf_fuzz is not None and len(q_norm) >= 3:
            matched = any(_rf_fuzz.WRatio(q_norm, str(f).lower()) >= 78 for f in fields if f)
        if matched:
            results.append(
                {
                    "name": stop.get("name", ""),
                    "category": stop.get("type", "bus_stop"),
                    "district": stop.get("district", ""),
                    "state": stop.get("state", ""),
                    "lat": float(stop["lat"]),
                    "lon": float(stop["lon"]),
                    "source": "stops.json",
                    "place_id": stop.get("stop_id", ""),
                }
            )

    # Search verified corridor signals & emergency hospital
    sig_doc = _signals_doc()
    for sig in sig_doc.get("signals", []):
        if q_norm in (sig.get("name", "")).lower():
            results.append(
                {
                    "name": sig.get("name", ""),
                    "category": "traffic_signal",
                    "district": "Kakinada",
                    "state": "Andhra Pradesh",
                    "lat": float(sig["lat"]),
                    "lon": float(sig["lon"]),
                    "source": "signals.json",
                    "place_id": sig.get("signal_id", ""),
                }
            )
    hosp = sig_doc.get("hospital")
    if hosp and q_norm in (hosp.get("name", "")).lower():
        results.append(
            {
                "name": hosp.get("name", ""),
                "category": "hospital",
                "district": "Kakinada",
                "state": "Andhra Pradesh",
                "lat": float(hosp["lat"]),
                "lon": float(hosp["lon"]),
                "source": "signals.json",
                "place_id": "hospital-ghk",
            }
        )

    for place in search_places_db(query, limit=limit):
        d = place.to_dict()
        results.append(
            {
                "name": d["name"],
                "category": d["category"],
                "district": d["district"],
                "state": d["state"],
                "lat": d["lat"],
                "lon": d["lon"],
                "source": d["source"],
                "place_id": d["place_id"],
            }
        )

    deduped: list[dict[str, Any]] = []
    seen: set[tuple[str, float, float]] = set()
    for place in results:
        key = (place["name"].lower(), round(place["lat"], 3), round(place["lon"], 3))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(place)

    needs_geocode = len(deduped) < 5 or bool(ADDRESS_HINT_RE.search(query))
    if needs_geocode:
        photon_hits = _photon_places_fallback(query, limit=8)
        for place in photon_hits:
            key = (place["name"].lower(), round(place["lat"], 3), round(place["lon"], 3))
            if key in seen:
                continue
            seen.add(key)
            deduped.append(place)
        if len(deduped) < 5 or (ADDRESS_HINT_RE.search(query) and len(photon_hits) < 3):
            for place in _nominatim_places_fallback(query, limit=6):
                key = (place["name"].lower(), round(place["lat"], 3), round(place["lon"], 3))
                if key in seen:
                    continue
                seen.add(key)
                deduped.append(place)

    return {"query": q, "places": deduped[:limit]}


def _rank_pois(pois: list[dict[str, Any]], center_lat: float, center_lon: float) -> list[dict[str, Any]]:
    def score(p: dict[str, Any]) -> float:
        cat = str(p.get("category") or "")
        w = float(PROMINENCE_WEIGHTS.get(cat, 10))
        name = str(p.get("name") or "")
        if len(name) >= 6:
            w += 6.0
        if p.get("opening_hours") or p.get("phone") or p.get("website") or p.get("local_name"):
            w += 8.0
        if any(k in name.lower() for k in ("junction", "central", "complex", "university", "government", "mall", "temple", "park", "hospital", "fort", "museum", "beach")):
            w += 10.0
        d = _haversine_km(center_lat, center_lon, float(p["lat"]), float(p["lon"]))
        return w - (d * 1.5)

    pois.sort(key=score, reverse=True)
    return pois


@app.get("/api/pois")
async def get_pois(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    zoom: int = Query(14, ge=1, le=20),
    limit: int = Query(200, ge=1, le=500),
    category: str | None = Query(default=None),
) -> dict[str, Any]:
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="Invalid bounding box: min must be <= max.")

    columns = "place_id, name, local_name, category, district, state, latitude, longitude, source"
    center_lat = (min_lat + max_lat) / 2.0
    center_lon = (min_lon + max_lon) / 2.0
    is_zoomed_out = zoom < 12
    effective_limit = min(limit, 150) if is_zoomed_out else min(limit, 200)

    requested_keys = [c.strip().lower() for c in (category or "all").split(",") if c.strip()]
    db_cats: list[str] = []
    ovp_keys: list[str] = []
    for rk in requested_keys:
        mapped_db, mapped_ovp = CATEGORY_MAPPING.get(rk, ((rk,), None))
        for dc in mapped_db:
            if dc not in db_cats:
                db_cats.append(dc)
        if mapped_ovp and mapped_ovp not in ovp_keys:
            ovp_keys.append(mapped_ovp)

    pois: list[dict[str, Any]] = []
    seen: set[str] = set()
    if db_cats:
        conn = _places_db_connect()
        try:
            placeholders = ",".join("?" for _ in db_cats)
            if is_zoomed_out:
                rows = conn.execute(
                    f"SELECT {columns} FROM places "
                    "WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                    f"AND category IN ({placeholders}) AND length(trim(name)) > 1 "
                    "ORDER BY RANDOM() LIMIT ?",
                    (min_lat, max_lat, min_lon, max_lon, *db_cats, effective_limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"SELECT {columns} FROM places "
                    "WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                    f"AND category IN ({placeholders}) AND length(trim(name)) > 1 "
                    "ORDER BY ((latitude - ?)*(latitude - ?) + (longitude - ?)*(longitude - ?)) ASC LIMIT ?",
                    (min_lat, max_lat, min_lon, max_lon, *db_cats, center_lat, center_lat, center_lon, center_lon, effective_limit),
                ).fetchall()
            for row in rows:
                if row["place_id"] in seen:
                    continue
                seen.add(row["place_id"])
                pois.append(_poi_dict(row))
        finally:
            conn.close()

    # Overpass live fallback when zoomed in (>= 13) and SQLite has sparse/no rows for requested category
    if not is_zoomed_out and zoom >= 13 and ovp_keys and len(pois) < 12:
        for ok in ovp_keys[:2]:
            ovp_rows = await query_overpass_category_pois(min_lat, max_lat, min_lon, max_lon, ok, limit=60)
            for item in ovp_rows:
                if item["place_id"] in seen:
                    continue
                seen.add(item["place_id"])
                pois.append(item)

    _rank_pois(pois, center_lat, center_lon)
    pois = pois[:effective_limit]

    return {
        "pois": pois,
        "count": len(pois),
        "limit": effective_limit,
        "zoom": zoom,
        "category": category,
        "bbox": {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon},
    }


@app.post("/api/directions")
async def directions(req: DirectionsRequest) -> dict[str, Any]:
    coords = f"{req.origin_lon},{req.origin_lat};{req.dest_lon},{req.dest_lat}"
    profile = "foot" if req.mode == "walking" else "driving"
    url = f"{OSRM_BASE}/route/v1/{profile}/{coords}"
    params = {"overview": "full", "geometries": "geojson", "steps": "true", "alternatives": "true"}
    data: dict[str, Any] | None = None
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            response = await client.get(url, params=params, headers={"User-Agent": USER_AGENT})
            if response.status_code != 200 and profile != "driving":
                profile = "driving"
                url = f"{OSRM_BASE}/route/v1/driving/{coords}"
                response = await client.get(url, params=params, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError, OSError):
        data = None

    if not data or data.get("code") != "Ok" or not data.get("routes"):
        # Safe local Haversine fallback so offline/unreachable OSRM never crashes
        raw_coords = [[req.origin_lon, req.origin_lat], [req.dest_lon, req.dest_lat]]
        geometry = [[round(req.origin_lat, 6), round(req.origin_lon, 6)], [round(req.dest_lat, 6), round(req.dest_lon, 6)]]
        dist_km = round(max(0.1, _haversine_km(req.origin_lat, req.origin_lon, req.dest_lat, req.dest_lon) * 1.25), 2)
        speed = 5.0 if req.mode == "walking" else 28.0
        dur_mins = round(max(1.0, (dist_km / speed) * 60.0), 1)
        steps = [{
            "instruction": "Proceed along route to destination",
            "distance_m": round(dist_km * 1000.0, 1),
            "duration_s": round(dur_mins * 60.0, 1),
            "maneuver_location": geometry[0],
            "maneuver_type": "depart",
            "modifier": "",
            "road_name": "",
        }]
    else:
        route = data["routes"][0]
        raw_coords = (route.get("geometry") or {}).get("coordinates") or []
        geometry = [[round(lat, 6), round(lon, 6)] for lon, lat in raw_coords]
        dist_km = round(float(route.get("distance", 0.0)) / 1000.0, 2)
        dur_mins = round(float(route.get("duration", 0.0)) / 60.0, 1)

        steps = []
        for leg in route.get("legs", []):
            for step in leg.get("steps", []):
                maneuver = step.get("maneuver") or {}
                location = maneuver.get("location") or [0.0, 0.0]
                steps.append(
                    {
                        "instruction": _osrm_instruction(step),
                        "distance_m": round(float(step.get("distance", 0.0)), 1),
                        "duration_s": round(float(step.get("duration", 0.0)), 1),
                        "maneuver_location": [round(float(location[1]), 6), round(float(location[0]), 6)],
                        "maneuver_type": maneuver.get("type", ""),
                        "modifier": maneuver.get("modifier", ""),
                        "road_name": step.get("name", ""),
                    }
                )

    fare_mode = "walk" if req.mode == "walking" else "cab_taxi"
    fare_breakdown = build_fare_breakdown([{
        "mode": fare_mode,
        "distance_km": dist_km,
        "duration_mins": dur_mins,
        "from": {"name": "Origin"},
        "to": {"name": "Destination"},
        "verified": False,
    }])
    intermediate_stops = find_intermediate_stops(
        raw_coords,
        {"name": "Origin", "lat": req.origin_lat, "lon": req.origin_lon},
        {"name": "Destination", "lat": req.dest_lat, "lon": req.dest_lon},
    )

    return {
        "mode": req.mode,
        "profile": profile,
        "geometry": geometry,
        "distance_km": dist_km,
        "duration_mins": dur_mins,
        "total_fare_inr": fare_breakdown["total_estimated_fare_inr"],
        "fare_breakdown": fare_breakdown,
        "intermediate_stops": intermediate_stops,
        "steps": steps,
        "origin": {"lat": req.origin_lat, "lon": req.origin_lon},
        "destination": {"lat": req.dest_lat, "lon": req.dest_lon},
        "router": OSRM_BASE,
    }


@app.get("/api/signals")
async def get_signals(
    min_lat: float | None = Query(default=None, ge=-90, le=90),
    max_lat: float | None = Query(default=None, ge=-90, le=90),
    min_lon: float | None = Query(default=None, ge=-180, le=180),
    max_lon: float | None = Query(default=None, ge=-180, le=180),
) -> dict[str, Any]:
    """Return curated 108 green-wave corridor signals plus real OSM traffic signals
    from india_places.db and live Overpass fallback across all of India."""
    doc = _signals_doc()
    corridor_name = "Samalkot - GGH Kakinada"
    all_signals = sorted(doc.get("signals", []), key=lambda s: s.get("order", 0))

    bounds_given = None not in (min_lat, max_lat, min_lon, max_lon)
    if bounds_given and (min_lat > max_lat or min_lon > max_lon):
        raise HTTPException(status_code=422, detail="Invalid bounding box: min must be <= max.")

    def in_bounds(lat: float, lon: float) -> bool:
        if not bounds_given:
            return True
        try:
            return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon
        except TypeError:
            return False

    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    sources_used: list[str] = []

    for sig in all_signals:
        try:
            lat = float(sig.get("lat", 0))
            lon = float(sig.get("lon", 0))
        except (TypeError, ValueError):
            continue
        if not in_bounds(lat, lon):
            continue
        sid = sig.get("signal_id", "")
        if sid:
            seen_ids.add(sid)
        out.append(
            {
                "signal_id": sid,
                "id": sid,
                "name": sig.get("name", ""),
                "category": "traffic_signal",
                "latitude": lat,
                "longitude": lon,
                "lat": lat,
                "lon": lon,
                "order": sig.get("order", 0),
                "preempt_radius_m": sig.get("preempt_radius_m", 400),
                "preempt_green_s": sig.get("preempt_green_s", 12),
                "verified": bool(sig.get("verified", False)),
                "junction_type": sig.get("junction_type", ""),
                "status_type": "simulated_corridor",
                "corridor": corridor_name,
                "source": "signals.json",
            }
        )
    if out:
        sources_used.append("signals.json")

    # Real OpenStreetMap traffic signal nodes (category = 'traffic_signal') from
    # india_places.db inside the requested viewport bounds, capped at 120 markers.
    db_disclaimer = "Verified static OSM signal location (no live municipal timing feed connected)"
    db_added = 0
    if bounds_given and PLACES_DB.exists():
        conn = _places_db_connect()
        try:
            for row in conn.execute(
                """
                SELECT place_id, name, category, district, state, latitude, longitude, source
                FROM places
                WHERE category = 'traffic_signal'
                  AND latitude BETWEEN ? AND ?
                  AND longitude BETWEEN ? AND ?
                LIMIT 120
                """,
                (min_lat, max_lat, min_lon, max_lon),
            ).fetchall():
                try:
                    lat = float(row["latitude"])
                    lon = float(row["longitude"])
                except (TypeError, ValueError):
                    continue
                pid = row["place_id"]
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)
                db_added += 1
                out.append(
                    {
                        "signal_id": pid,
                        "id": pid,
                        "name": row["name"] or "Traffic Signal Junction",
                        "category": "traffic_signal",
                        "latitude": lat,
                        "longitude": lon,
                        "lat": lat,
                        "lon": lon,
                        "district": row["district"] or "",
                        "state": row["state"] or "",
                        "status_type": "static_osm_location",
                        "preempt_radius_m": 400,
                        "disclaimer": db_disclaimer,
                        "source": row["source"] or "india_places.db",
                    }
                )
        finally:
            conn.close()
    if db_added:
        sources_used.append("india_places.db")

    # Live Overpass API fallback (pan-India) when outside East Godavari or fewer than 2 signals
    overpass_status = "not_needed"
    if bounds_given:
        center_lat = (min_lat + max_lat) / 2.0
        center_lon = (min_lon + max_lon) / 2.0
        outside_east_godavari = not (16.75 <= center_lat <= 17.35 and 81.65 <= center_lon <= 82.55)
        if outside_east_godavari or len(out) < 2:
            ovp_sigs, _, _, overpass_status = await fetch_overpass_signals_bbox(
                min_lat, max_lat, min_lon, max_lon
            )
            ovp_added = 0
            for sig in ovp_sigs:
                sid = sig.get("signal_id") or sig.get("id") or ""
                if sid in seen_ids:
                    continue
                seen_ids.add(sid)
                ovp_added += 1
                out.append(sig)
            if ovp_added:
                sources_used.append("OpenStreetMap Overpass")

    source_summary = "+".join(sources_used) if sources_used else ("OpenStreetMap Overpass" if overpass_status == "ok" else "india_places.db")
    return {
        "corridor_id": doc.get("corridor_id"),
        "corridor_name": corridor_name,
        "dispatch_token_prefix": doc.get("dispatch_token_prefix"),
        "demo_tta_seconds": doc.get("demo_tta_seconds", 35),
        "hospital": doc.get("hospital"),
        "source": source_summary,
        "overpass_status": overpass_status,
        "count": len(out),
        "signals": out,
        "bounds": (
            {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon}
            if bounds_given
            else None
        ),
    }


@app.get("/api/buildings")
def get_buildings(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    zoom: int = Query(14, ge=1, le=20),
    limit: int = Query(250, ge=1, le=500),
) -> dict[str, Any]:
    """Return building-footprint-style landmarks (temples, colleges, hospitals,
    marketplaces, shops, ATMs) from india_places.db inside the viewport.
    Public endpoint (no API key required). Intended for Default map mode at zoom >= 15."""
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="Invalid bounding box: min must be <= max.")

    center_lat = (min_lat + max_lat) / 2.0
    center_lon = (min_lon + max_lon) / 2.0
    effective_limit = min(limit, 120) if zoom < 15 else min(limit, 300)

    building_categories = ("temple", "college", "hospital", "marketplace", "shop", "atm")
    placeholders = ",".join("?" for _ in building_categories)

    buildings: list[dict[str, Any]] = []
    if PLACES_DB.exists():
        conn = _places_db_connect()
        try:
            rows = conn.execute(
                f"""
                SELECT place_id, name, local_name, category, district, state, latitude, longitude, source
                FROM places
                WHERE latitude BETWEEN ? AND ?
                  AND longitude BETWEEN ? AND ?
                  AND category IN ({placeholders})
                  AND length(trim(name)) > 1
                ORDER BY ((latitude - ?)*(latitude - ?) + (longitude - ?)*(longitude - ?)) ASC
                LIMIT ?
                """,
                (
                    min_lat,
                    max_lat,
                    min_lon,
                    max_lon,
                    *building_categories,
                    center_lat,
                    center_lat,
                    center_lon,
                    center_lon,
                    effective_limit,
                ),
            ).fetchall()
            for row in rows:
                buildings.append(
                    {
                        "id": row["place_id"],
                        "name": row["name"],
                        "local_name": row["local_name"] or "",
                        "category": row["category"],
                        "lat": float(row["latitude"]),
                        "lon": float(row["longitude"]),
                        "district": row["district"] or "",
                        "state": row["state"] or "",
                        "source": row["source"] or "india_places.db",
                    }
                )
        finally:
            conn.close()

    return {
        "buildings": buildings,
        "count": len(buildings),
        "limit": effective_limit,
        "zoom": zoom,
        "bbox": {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon},
        "source": "india_places.db",
    }


# ---------------------------------------------------------------------------
# Map features endpoint (auto stands, bus stands, traffic signals)
# ---------------------------------------------------------------------------

def _stops_for_mode(mode: str) -> list[dict[str, Any]]:
    """Return stops connected to routes of a given mode (e.g. shared_auto)."""
    routes = load_routes()
    stops = load_stops()
    stop_ids = set()
    for r in routes:
        if r.get("mode") == mode:
            stop_ids.add(r.get("from_stop_id"))
            stop_ids.add(r.get("to_stop_id"))
    stop_ids.discard(None)
    return [s for s in stops if s.get("stop_id") in stop_ids]


@app.get("/api/map-features")
def map_features(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    zoom: int = Query(14, ge=1, le=20),
) -> dict[str, Any]:
    """Return real map features within the viewport: bus stands, auto stands, traffic signals, landmarks."""
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="Invalid bounding box: min must be <= max.")

    stops = load_stops()
    routes = load_routes()
    signals_doc = _signals_doc()
    signals = sorted(signals_doc.get("signals", []), key=lambda s: s.get("order", 0))
    hospital = signals_doc.get("hospital")

    def in_bbox(item: dict[str, Any]) -> bool:
        try:
            lat = float(item.get("lat", item.get("latitude", 0)))
            lon = float(item.get("lon", item.get("longitude", 0)))
        except (TypeError, ValueError):
            return False
        return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon

    # ---- Bus stands: curated stops + db bus_station/railway_station ----
    auto_stop_ids: set[str] = set()
    for r in routes:
        if r.get("mode") == "shared_auto":
            auto_stop_ids.add(r.get("from_stop_id"))
            auto_stop_ids.add(r.get("to_stop_id"))
    auto_stop_ids.discard(None)

    bus_stands: list[dict[str, Any]] = []
    auto_stands: list[dict[str, Any]] = []
    seen_bus: set[str] = set()
    seen_auto: set[str] = set()

    for s in stops:
        lat = float(s.get("lat", 0)); lon = float(s.get("lon", 0))
        if not (min_lat <= lat <= max_lat and min_lon <= lon <= max_lon):
            continue
        stype = s.get("type", "")
        base = {
            "id": s.get("stop_id", ""),
            "name": s.get("name", ""),
            "category": stype,
            "lat": lat,
            "lon": lon,
            "district": s.get("district", ""),
            "state": s.get("state", ""),
            "source": "stops.json",
        }
        if stype in ("bus_stop", "bus_station", "railway_station"):
            key = f"bus|{s.get('stop_id')}"
            if key not in seen_bus:
                seen_bus.add(key)
                bus_stands.append({**base, "subtype": stype})
        if stype in ("bus_stop", "bus_station") and s.get("stop_id") in auto_stop_ids:
            key = f"auto|{s.get('stop_id')}"
            if key not in seen_auto:
                seen_auto.add(key)
                connecting = [r.get("route_name", "") for r in routes
                              if r.get("mode") == "shared_auto"
                              and (r.get("from_stop_id") == s.get("stop_id")
                                   or r.get("to_stop_id") == s.get("stop_id"))]
                auto_stands.append({
                    **base,
                    "subtype": "shared_auto_hub",
                    "connecting_routes": connecting,
                    "cutoff_time": s.get("cutoff_time", "19:30"),
                })

    # ---- Traffic signals: verified corridor signals ----
    traffic_signals: list[dict[str, Any]] = []
    for sig in signals:
        lat = float(sig.get("lat", 0)); lon = float(sig.get("lon", 0))
        if not (min_lat <= lat <= max_lat and min_lon <= lon <= max_lon):
            continue
        traffic_signals.append({
            "id": sig.get("signal_id", ""),
            "name": sig.get("name", ""),
            "category": "traffic_signal",
            "lat": lat,
            "lon": lon,
            "order": sig.get("order", 0),
            "preempt_radius_m": sig.get("preempt_radius_m", 150),
            "preempt_green_s": sig.get("preempt_green_s", 12),
            "verified": bool(sig.get("verified", False)),
            "status_type": "simulated_corridor",
            "source": "signals.json",
        })
    if hospital:
        hlat = float(hospital.get("lat", 0)); hlon = float(hospital.get("lon", 0))
        if min_lat <= hlat <= max_lat and min_lon <= hlon <= max_lon:
            traffic_signals.append({
                "id": "hospital-ghk",
                "name": hospital.get("name", "GGH Kakinada"),
                "category": "hospital",
                "lat": hlat,
                "lon": hlon,
                "source": "signals.json",
            })

    # ---- Nationwide india_places.db viewport features ----
    landmarks: list[dict[str, Any]] = []
    if PLACES_DB.exists():
        conn = _places_db_connect()
        try:
            cols = "place_id, name, category, district, state, latitude, longitude, source"
            center_lat = (min_lat + max_lat) / 2.0
            center_lon = (min_lon + max_lon) / 2.0
            is_zoomed_out = zoom < 12
            order_sql = (
                "ORDER BY RANDOM() LIMIT ?"
                if is_zoomed_out
                else "ORDER BY ((latitude - ?)*(latitude - ?) + (longitude - ?)*(longitude - ?)) ASC LIMIT ?"
            )
            order_params = (
                (150,)
                if is_zoomed_out
                else (center_lat, center_lat, center_lon, center_lon, 200)
            )

            # Bus & railway stations
            for row in conn.execute(
                f"SELECT {cols} FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                f"AND category IN ('bus_stop', 'bus_station', 'railway_station') {order_sql}",
                (min_lat, max_lat, min_lon, max_lon, *order_params),
            ).fetchall():
                key = f"bus|{row['place_id']}"
                if key not in seen_bus:
                    seen_bus.add(key)
                    bus_stands.append({
                        "id": row["place_id"],
                        "name": row["name"],
                        "category": row["category"],
                        "subtype": row["category"],
                        "lat": float(row["latitude"]),
                        "lon": float(row["longitude"]),
                        "district": row["district"] or "",
                        "state": row["state"] or "",
                        "source": row["source"] or "india_places.db",
                    })
            # Auto stands
            for row in conn.execute(
                f"SELECT {cols} FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                f"AND category = 'auto_stand' {order_sql}",
                (min_lat, max_lat, min_lon, max_lon, *order_params),
            ).fetchall():
                key = f"auto|{row['place_id']}"
                if key not in seen_auto:
                    seen_auto.add(key)
                    auto_stands.append({
                        "id": row["place_id"],
                        "name": row["name"],
                        "category": "auto_stand",
                        "subtype": "auto_stand",
                        "lat": float(row["latitude"]),
                        "lon": float(row["longitude"]),
                        "district": row["district"] or "",
                        "state": row["state"] or "",
                        "source": row["source"] or "india_places.db",
                    })
            # Static OSM traffic signals
            for row in conn.execute(
                f"SELECT {cols} FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                f"AND category = 'traffic_signal' {order_sql}",
                (min_lat, max_lat, min_lon, max_lon, *order_params),
            ).fetchall():
                traffic_signals.append({
                    "id": row["place_id"],
                    "name": row["name"] or "Traffic Signal",
                    "category": "traffic_signal",
                    "lat": float(row["latitude"]),
                    "lon": float(row["longitude"]),
                    "district": row["district"] or "",
                    "status_type": "static_osm_location",
                    "source": row["source"] or "india_places.db",
                })
            # Landmarks & shops (pan-India, zoom-aware sampling or nearest 200)
            for row in conn.execute(
                f"SELECT {cols} FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                f"AND category IN ('shop', 'marketplace', 'hospital', 'temple', 'atm', 'college') {order_sql}",
                (min_lat, max_lat, min_lon, max_lon, *order_params),
            ).fetchall():
                landmarks.append({
                    "id": row["place_id"],
                    "name": row["name"],
                    "category": row["category"],
                    "lat": float(row["latitude"]),
                    "lon": float(row["longitude"]),
                    "district": row["district"] or "",
                    "state": row["state"] or "",
                    "source": row["source"] or "india_places.db",
                })
        finally:
            conn.close()

    return {
        "bus_stands": bus_stands[:200],
        "auto_stands": auto_stands[:200],
        "traffic_signals": traffic_signals[:100],
        "landmarks": landmarks[:200],
        "bbox": {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon},
    }


@app.post("/api/auth/google")
def auth_google(req: GoogleAuthRequest) -> dict[str, Any]:
    """Sync a signed-in Google profile with the backend. No API key required (browser caller)."""
    email = req.email.strip()
    name = req.name.strip()
    picture = req.picture
    if "@" not in email:
        raise HTTPException(status_code=400, detail="A valid email is required.")

    users = _load_users()
    key = email.lower()
    existing = users.get(key) or {}
    saved_routes = list(existing.get("saved_routes") or [])
    profile = {
        "email": email,
        "name": name,
        "picture": picture,
        "saved_routes": saved_routes,
        "synced_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    users[key] = profile
    _save_users(users)

    return {
        "status": "ok",
        "email": profile["email"],
        "saved_routes": saved_routes,
    }


@app.post("/api/users/save-route")
def save_user_route(req: SaveRouteRequest) -> dict[str, Any]:
    """Persist a route summary under the signed-in Google email."""
    email = req.email.strip()
    route_summary = req.route_summary
    if "@" not in email:
        raise HTTPException(status_code=400, detail="A valid email is required.")
    if not route_summary:
        raise HTTPException(status_code=400, detail="route_summary is required.")

    users = _load_users()
    key = email.lower()
    profile = users.get(key, {"email": key, "name": "", "picture": None})
    saved = list(profile.get("saved_routes", []) or [])
    route_id = route_summary.get("route_id")
    if route_id:
        saved = [r for r in saved if r.get("route_id") != route_id]
    saved.append(route_summary)
    profile["saved_routes"] = saved
    profile["synced_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    users[key] = profile
    _save_users(users)

    return {"status": "ok", "saved_routes": saved}


@app.post("/api/ambulance/preempt")
def ambulance_preempt(req: AmbulancePreemptRequest) -> dict[str, Any]:
    token = req.dispatch_token.strip().upper()
    if not DISPATCH_TOKEN_RE.match(token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid dispatch token. Expected the EMRG_AP108_ prefix followed by an ambulance unit id.",
        )

    doc = _signals_doc()
    signals = sorted(doc.get("signals", []), key=lambda s: s.get("order", 0))
    if not signals:
        raise HTTPException(status_code=503, detail="No signals configured for the corridor.")
    if req.signal_id and not any(s.get("signal_id") == req.signal_id for s in signals):
        return {
            "status": "preempted",
            "dispatch_token": token,
            "corridor_id": "pan_india_dynamic",
            "corridor_name": "Pan-India Dynamic 108 Corridor",
            "tta_seconds": req.tta_seconds,
            "signal_plan": [
                {
                    "signal_id": req.signal_id,
                    "name": req.signal_id,
                    "eta_seconds": 8,
                    "green_from_s": 0,
                    "green_to_s": 14,
                    "action": "PREEMPT_GREEN",
                    "verified": True,
                }
            ],
            "message_en": f"Green wave preemption triggered for {token} at {req.signal_id}.",
            "message_te": f"{token} కోసం {req.signal_id} వద్ద గ్రీన్ వేవ్ ప్రారంభమైంది.",
        }

    cumulative_km = [0.0]
    for prev, cur in zip(signals, signals[1:]):
        cumulative_km.append(
            cumulative_km[-1]
            + _haversine_km(float(prev["lat"]), float(prev["lon"]), float(cur["lat"]), float(cur["lon"]))
        )
    total_km = cumulative_km[-1] or 1.0

    plan: list[dict[str, Any]] = []
    for signal, dist_km in zip(signals, cumulative_km):
        if req.signal_id and signal.get("signal_id") != req.signal_id:
            continue
        eta_s = int(round(req.tta_seconds * dist_km / total_km))
        green_s = int(signal.get("preempt_green_s", 12))
        plan.append(
            {
                "signal_id": signal.get("signal_id"),
                "name": signal.get("name"),
                "order": signal.get("order"),
                "distance_from_start_km": round(dist_km, 2),
                "eta_seconds": eta_s,
                "green_from_s": max(0, eta_s - 4),
                "green_to_s": eta_s + green_s,
                "action": "PREEMPT_GREEN",
                "verified": bool(signal.get("verified", False)),
            }
        )

    hospital = doc.get("hospital") or {}
    return {
        "status": "preempted",
        "dispatch_token": token,
        "corridor_id": doc.get("corridor_id"),
        "corridor_name": doc.get("corridor_name"),
        "tta_seconds": req.tta_seconds,
        "distance_km": round(total_km, 2),
        "realistic_duration_mins": round(total_km / 50.0 * 60.0, 1),
        "demo_time_compression": round((total_km / 50.0 * 3600.0) / req.tta_seconds, 1),
        "hospital": hospital,
        "signal_plan": plan,
        "message_en": (
            f"Green wave active for {token} across {len(plan)} junctions. "
            f"ETA {req.tta_seconds}s to {hospital.get('short_name', 'GGH Kakinada')}."
        ),
        "message_te": (
            f"{token} కోసం గ్రీన్ వేవ్ ప్రారంభమైంది. {req.tta_seconds} సెకన్లలో "
            f"{hospital.get('short_name', 'GGH కాకినాడ')} చేరుకుంటారు."
        ),
    }


@app.post("/api/navigate")
@limiter.limit("60/minute")
def navigate(request: Request, req: NavigateRequest) -> dict[str, Any]:
    resolved = resolve_utterance(
        req.utterance,
        origin_lat=req.origin_lat,
        origin_lon=req.origin_lon,
        dest_lat=req.dest_lat,
        dest_lon=req.dest_lon,
    )
    origin = resolved.get("origin")
    destination = resolved.get("destination")

    if not destination and not origin:
        raise HTTPException(status_code=404, detail="Could not resolve any place from the utterance.")
    if destination and not origin:
        # If the query looked like a route request, ask for origin instead of returning a point.
        if resolved.get("origin_query"):
            raise HTTPException(status_code=422, detail="Origin could not be resolved. Please specify a clearer starting point.")
        # Single place lookup response
        return {
            "status": "ok",
            "data_source": destination.get("source"),
            "query": req.utterance,
            "resolved": resolved,
            "origin": None,
            "destination": destination,
            "legs": [],
            "total_fare_inr": 0,
            "total_duration_mins": 0,
            "geometry": {"type": "Point", "coordinates": [destination["lon"], destination["lat"]]},
            "geometry_source": "point",
            "spoken_instruction_te": f"{destination['name']} స్థానం గుర్తించబడింది.",
            "spoken_instruction_en": f"Located {destination['name']}.",
        }

    if not origin or not destination:
        raise HTTPException(status_code=404, detail="Could not resolve both origin and destination.", headers={})

    plan = find_best_route(origin, destination, route_mode=req.route_mode)
    plan["query"] = req.utterance
    plan["language"] = req.language
    plan["resolved"] = resolved
    plan["route_mode"] = req.route_mode
    return plan


class VoiceTTSRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language: str = Field(default="te")
    gender: str = Field(default="female")


class MultimodalNavigateRequest(BaseModel):
    utterance: str = Field(..., min_length=1)
    language: str = Field(default="te")
    origin_lat: float | None = Field(default=None, ge=-90, le=90)
    origin_lon: float | None = Field(default=None, ge=-180, le=180)
    dest_lat: float | None = Field(default=None, ge=-90, le=90)
    dest_lon: float | None = Field(default=None, ge=-180, le=180)


@app.post("/api/voice/asr")
async def voice_asr_endpoint(
    file: UploadFile = File(...),
    language: str = Form("te"),
) -> dict[str, Any]:
    """Transcribe Telugu ('te') or Hindi ('hi') audio via Bhashini Dhruva ASR."""
    audio_bytes = await file.read()
    return await bhashini_asr(audio_bytes, source_lang=language)


@app.post("/api/voice/tts")
async def voice_tts_endpoint(req: VoiceTTSRequest) -> dict[str, Any]:
    """Synthesize Telugu ('te') or Hindi ('hi') speech via Bhashini Dhruva TTS."""
    return await bhashini_tts(req.text, source_lang=req.language, gender=req.gender)


def _localize_segment_instruction(seg: dict[str, Any], lang: str) -> str:
    mode = seg.get("mode", "walk")
    fr = (seg.get("from") or {}).get("name", "Origin")
    to = (seg.get("to") or {}).get("name", "Destination")
    dur = int(round(float(seg.get("duration_mins", 1))))
    fare = int(round(float(seg.get("fare_inr", 0))))
    if lang == "te":
        if mode == "walk":
            return f"{fr} నుండి {to} వరకు సుమారు {dur} నిమిషాలు నడవండి."
        if mode == "rtc_bus":
            return f"{fr} వద్ద RTC బస్సు ఎక్కి {to} వరకు వెళ్ళండి (సుమారు {dur} నిమిషాలు, ₹{fare})."
        if mode == "shared_auto":
            return f"{fr} నుండి {to} వరకు షేర్డ్ ఆటో తీసుకోండి (సుమారు {dur} నిమిషాలు, ₹{fare})."
        return f"{fr} నుండి {to} వరకు వెళ్ళండి ({dur} నిమిషాలు)."
    if lang == "hi":
        if mode == "walk":
            return f"{fr} से {to} तक लगभग {dur} मिनट पैदल चलें।"
        if mode == "rtc_bus":
            return f"{fr} से RTC बस लें और {to} तक जाएं (लगभग {dur} मिनट, ₹{fare})।"
        if mode == "shared_auto":
            return f"{fr} से {to} तक शेयर ऑटो लें (लगभग {dur} मिनट, ₹{fare})।"
        return f"{fr} से {to} तक जाएं ({dur} मिनट)।"
    if mode == "walk":
        return f"Walk from {fr} to {to} (~{dur} min)."
    if mode == "rtc_bus":
        return f"Take RTC Bus from {fr} to {to} (~{dur} min, ₹{fare})."
    if mode == "shared_auto":
        return f"Take Shared Auto from {fr} to {to} (~{dur} min, ₹{fare})."
    return f"Travel from {fr} to {to} (~{dur} min)."


@app.post("/api/navigate/multimodal")
@limiter.limit("45/minute")
async def navigate_multimodal(request: Request, req: MultimodalNavigateRequest) -> dict[str, Any]:
    """Full Bhashini + OpenRouteService multimodal voice navigation pipeline."""
    lang = (req.language or "te").strip().lower().split("-")[0]
    resolved = resolve_utterance(
        req.utterance,
        origin_lat=req.origin_lat,
        origin_lon=req.origin_lon,
        dest_lat=req.dest_lat,
        dest_lon=req.dest_lon,
    )
    origin = resolved.get("origin")
    destination = resolved.get("destination")

    if not destination and not origin:
        raise HTTPException(status_code=404, detail="Could not resolve any place from the utterance.")

    # Single destination lookup when origin is not given (use default corridor hub or return point)
    if destination and not origin:
        if req.origin_lat is not None and req.origin_lon is not None:
            origin = {
                "name": "Current Location",
                "lat": req.origin_lat,
                "lon": req.origin_lon,
                "source": "gps",
                "category": "gps",
            }
        else:
            return {
                "status": "ok",
                "query": req.utterance,
                "language": lang,
                "origin": None,
                "destination": destination,
                "resolved": resolved,
                "total_fare_inr": 0,
                "total_duration_mins": 0,
                "segments": [],
                "legs": [],
                "spoken_steps": [
                    f"{destination['name']} స్థానం గుర్తించబడింది."
                    if lang == "te"
                    else (
                        f"{destination['name']} स्थान मिल गया है।"
                        if lang == "hi"
                        else f"Located {destination['name']}."
                    )
                ],
                "spoken_summary": (
                    f"{destination['name']} స్థానం గుర్తించబడింది."
                    if lang == "te"
                    else (
                        f"{destination['name']} स्थान मिल गया है।"
                        if lang == "hi"
                        else f"Located {destination['name']}."
                    )
                ),
                "tts_audio_base64": None,
            }

    plan = find_best_route(origin, destination, route_mode="transit")
    base_legs = list(plan.get("legs") or [])
    segments: list[dict[str, Any]] = []

    # Prepare concurrent ORS/OSRM segment fetches via asyncio.gather for < 3s latency
    walk_start_task = None
    first_from: dict[str, Any] = {}
    if base_legs:
        first_from = base_legs[0].get("from") or {}
        if first_from.get("lat") is not None and first_from.get("lon") is not None:
            walk_start_m = _haversine_km(
                float(origin["lat"]), float(origin["lon"]),
                float(first_from["lat"]), float(first_from["lon"]),
            ) * 1000.0
            if walk_start_m > 80.0:
                walk_start_task = ors_segment_route(
                    float(origin["lat"]), float(origin["lon"]),
                    float(first_from["lat"]), float(first_from["lon"]),
                    profile="foot-walking",
                )

    leg_tasks: dict[int, Any] = {}
    for idx, leg in enumerate(base_legs):
        mode = leg.get("mode", "direct_road")
        fr = leg.get("from") or origin
        to = leg.get("to") or destination
        if not leg.get("geometry") and fr.get("lat") is not None and to.get("lat") is not None:
            prof = "foot-walking" if mode == "walk" else "driving-car"
            leg_tasks[idx] = ors_segment_route(
                float(fr["lat"]), float(fr["lon"]),
                float(to["lat"]), float(to["lon"]),
                profile=prof,
            )

    walk_end_task = None
    last_to: dict[str, Any] = {}
    if base_legs:
        last_to = base_legs[-1].get("to") or {}
        if last_to.get("lat") is not None and last_to.get("lon") is not None:
            walk_end_m = _haversine_km(
                float(last_to["lat"]), float(last_to["lon"]),
                float(destination["lat"]), float(destination["lon"]),
            ) * 1000.0
            if walk_end_m > 80.0:
                walk_end_task = ors_segment_route(
                    float(last_to["lat"]), float(last_to["lon"]),
                    float(destination["lat"]), float(destination["lon"]),
                    profile="foot-walking",
                )

    # Execute all needed ORS/OSRM fetches concurrently
    coros: list[Any] = []
    keys: list[tuple[str, int]] = []
    if walk_start_task is not None:
        coros.append(walk_start_task)
        keys.append(("walk_start", -1))
    for idx, coro in leg_tasks.items():
        coros.append(coro)
        keys.append(("leg", idx))
    if walk_end_task is not None:
        coros.append(walk_end_task)
        keys.append(("walk_end", -1))

    resolved_segments: dict[tuple[str, int], dict[str, Any]] = {}
    if coros:
        results = await asyncio.gather(*coros)
        for k, res in zip(keys, results):
            resolved_segments[k] = res

    if ("walk_start", -1) in resolved_segments:
        w1 = resolved_segments[("walk_start", -1)]
        segments.append({
            "mode": "walk",
            "from": origin,
            "to": first_from,
            "distance_km": round(w1["distance_m"] / 1000.0, 2),
            "duration_mins": w1["duration_mins"],
            "fare_inr": 0,
            "geometry": w1["geometry"],
            "steps": w1["steps"],
            "provider": w1["provider"],
        })

    for idx, leg in enumerate(base_legs):
        mode = leg.get("mode", "direct_road")
        fr = leg.get("from") or origin
        to = leg.get("to") or destination
        geom = leg.get("geometry")
        steps = leg.get("steps") or []
        dur_mins = float(leg.get("duration_mins") or 0.0)
        dist_km = float(leg.get("distance_km") or 0.0)
        provider = "curated_corridor"

        if ("leg", idx) in resolved_segments:
            ors_res = resolved_segments[("leg", idx)]
            geom = ors_res["geometry"]
            steps = ors_res["steps"]
            if dur_mins <= 0:
                dur_mins = ors_res["duration_mins"]
            if dist_km <= 0:
                dist_km = round(ors_res["distance_m"] / 1000.0, 2)
            provider = ors_res["provider"]

        segments.append({
            "mode": mode,
            "operator": leg.get("operator", ""),
            "route_name": leg.get("route_name", ""),
            "from": fr,
            "to": to,
            "distance_km": round(dist_km, 2),
            "duration_mins": round(dur_mins, 1),
            "fare_inr": leg.get("fare_inr", 0),
            "geometry": geom,
            "steps": steps,
            "provider": provider,
        })

    if ("walk_end", -1) in resolved_segments:
        w2 = resolved_segments[("walk_end", -1)]
        segments.append({
            "mode": "walk",
            "from": last_to,
            "to": destination,
            "distance_km": round(w2["distance_m"] / 1000.0, 2),
            "duration_mins": w2["duration_mins"],
            "fare_inr": 0,
            "geometry": w2["geometry"],
            "steps": w2["steps"],
            "provider": w2["provider"],
        })

    # Fallback single segment if base_legs was empty
    if not segments:
        ors_fb = await ors_segment_route(
            float(origin["lat"]), float(origin["lon"]),
            float(destination["lat"]), float(destination["lon"]),
            profile="driving-car",
        )
        segments.append({
            "mode": "direct_road",
            "from": origin,
            "to": destination,
            "distance_km": round(ors_fb["distance_m"] / 1000.0, 2),
            "duration_mins": ors_fb["duration_mins"],
            "fare_inr": plan.get("total_fare_inr", 0),
            "geometry": ors_fb["geometry"],
            "steps": ors_fb["steps"],
            "provider": ors_fb["provider"],
        })

    total_fare = sum(int(round(float(s.get("fare_inr", 0)))) for s in segments) or int(plan.get("total_fare_inr", 0))
    total_dur = round(sum(float(s.get("duration_mins", 0)) for s in segments), 1)
    total_dist = round(sum(float(s.get("distance_km", 0)) for s in segments), 2)

    spoken_steps = [_localize_segment_instruction(s, lang) for s in segments]
    if lang == "te":
        spoken_summary = " ".join(spoken_steps) + f" మొత్తం ఛార్జీ ₹{total_fare}, సుమారు {int(round(total_dur))} నిమిషాలు."
    elif lang == "hi":
        spoken_summary = " ".join(spoken_steps) + f" कुल किराया ₹{total_fare}, लगभग {int(round(total_dur))} मिनट।"
    else:
        spoken_summary = " ".join(spoken_steps) + f" Total fare ₹{total_fare}, about {int(round(total_dur))} mins."

    tts_res = await bhashini_tts(spoken_summary, source_lang=lang)
    return {
        **plan,
        "status": "ok",
        "query": req.utterance,
        "language": lang,
        "origin": origin,
        "destination": destination,
        "resolved": resolved,
        "distance_km": total_dist,
        "total_fare_inr": total_fare,
        "total_duration_mins": total_dur,
        "segments": segments,
        "legs": segments,
        "spoken_steps": spoken_steps,
        "spoken_summary": spoken_summary,
        "spoken_instruction_en": plan.get("spoken_instruction_en") or spoken_summary,
        "spoken_instruction_te": plan.get("spoken_instruction_te") or (spoken_summary if lang == "te" else plan.get("spoken_instruction_te", "")),
        "spoken_instruction_hi": spoken_summary if lang == "hi" else "",
        "tts_audio_base64": tts_res.get("audio_base64"),
    }


@app.post("/api/call-guide")
def call_guide(req: CallGuideRequest, _: str = Depends(verify_vaanimarg_key)) -> dict[str, Any]:
    utterance = f"{req.spoken_address} to {req.destination}"
    resolved = resolve_utterance(utterance)
    origin = resolved.get("origin") or {
        "name": req.spoken_address,
        "lat": 0.0,
        "lon": 0.0,
        "source": "caller_input",
        "category": "unknown",
    }
    destination = resolved.get("destination")
    if not destination:
        # Try resolving destination alone
        dest_only = resolve_utterance(req.destination)
        destination = dest_only.get("destination")

    if not destination:
        return {
            "status": "not_found",
            "caller_phone": req.caller_phone,
            "tts_response": "క్షమించండి. మీరు చెప్పిన గమ్యస్థానం గుర్తించలేకపోయాం. దయచేసి సమీప గ్రామం లేదా బస్ స్టాండ్ పేరు చెప్పండి.",
            "tts_response_en": "Sorry, we could not identify that destination. Please say the nearest village or bus stop name.",
            "end_call": False,
        }

    if origin.get("lat") and origin.get("lon"):
        plan = plan_route(origin, destination)
        te = plan.get("spoken_instruction_te") or f"{destination['name']} కు మార్గం అందుబాటులో లేదు."
        en = plan.get("spoken_instruction_en") or f"Route to {destination['name']} is unavailable."
    else:
        # We know destination but not caller coordinates; give destination-anchored guidance.
        feeder_hint = ""
        try:
            from .router_engine import _feeder_for_place  # type: ignore

            feeder = _feeder_for_place(destination)
            if feeder:
                feeder_hint = (
                    f" సమీప స్టాప్ {feeder['target_name']}. అక్కడి నుండి షేర్డ్ ఆటో దొరుకుతుంది, "
                    f"చార్జీ సుమారు ₹{feeder['estimated_fare']}, {int(round(feeder['estimated_minutes']))} నిమిషాలు."
                )
        except Exception:
            feeder_hint = ""
        te = f"మీ గమ్యం {destination['name']} గుర్తించబడింది.{feeder_hint} మరిన్ని వివరాల కోసం సమీప బస్ స్టాండ్ పేరు చెప్పండి."
        en = f"Destination {destination['name']} identified. Please share your nearest bus stop for turn-by-turn guidance."
        plan = {"status": "partial", "destination": destination}

    return {
        "status": "ok",
        "caller_phone": req.caller_phone,
        "destination": destination,
        "origin": origin,
        "tts_response": te,
        "tts_response_en": en,
        "end_call": True,
        "route": plan,
    }


class AuthRegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=1, max_length=80)
    role: str = Field(default="traveller", pattern="^(traveller|contributor|admin)$")


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class VerifyStopRequest(BaseModel):
    stop_id: str = Field(..., min_length=1, max_length=100)
    verified: bool = Field(default=True)


@app.post("/api/auth/register")
@limiter.limit("20/minute")
def auth_register(request: Request, req: AuthRegisterRequest) -> dict[str, Any]:
    res = register_user(email=req.email, password=req.password, name=req.name, role=req.role)
    log_audit(res["user"]["email"], res["user"]["role"], "register", res["user"]["email"], client_ip(request))
    return res


@app.post("/api/auth/login")
@limiter.limit("30/minute")
def auth_login(request: Request, req: AuthLoginRequest) -> dict[str, Any]:
    res = authenticate_user(email=req.email, password=req.password)
    log_audit(res["user"]["email"], res["user"]["role"], "login", res["user"]["email"], client_ip(request))
    return res


@app.get("/api/auth/me")
def auth_me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"status": "ok", "user": user}


@app.get("/api/gtfs/routes")
def gtfs_routes() -> dict[str, Any]:
    routes = list_gtfs_routes()
    return {"status": "ok", "count": len(routes), "routes": routes}


@app.get("/api/gtfs/next-buses")
def gtfs_next_buses(
    from_stop: str = Query(..., min_length=1),
    to_stop: str | None = Query(default=None),
    limit: int = Query(5, ge=1, le=20),
    at_time: str | None = Query(default=None),
) -> dict[str, Any]:
    return get_next_buses(from_stop=from_stop, to_stop=to_stop, limit=limit, at_time=at_time)


def _build_offline_chime_wav_b64() -> str:
    """Generate a compact valid PCM WAV alert chime (base64) for offline 500m alight alerts."""
    buf = io.BytesIO()
    sr = 8000
    dur_s = 0.25
    n_samples = int(sr * dur_s)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_samples):
            val = int(12000 * math.sin(2.0 * math.pi * 880.0 * i / sr) * max(0.0, 1.0 - i / n_samples))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return base64.b64encode(buf.getvalue()).decode("ascii")


_OFFLINE_CHIME_B64 = _build_offline_chime_wav_b64()


@app.get("/api/offline/bundle")
def offline_bundle() -> dict[str, Any]:
    stops_path = _stops_file()
    routes_path = _routes_file()
    stops = json.loads(stops_path.read_text(encoding="utf-8")) if stops_path.exists() else []
    routes = json.loads(routes_path.read_text(encoding="utf-8")) if routes_path.exists() else []
    gtfs = list_gtfs_routes()
    voice_prompts = {
        "en": {
            "alight_500m": "You are within 500 meters of your destination stop. Please prepare to get down.",
            "offline_ready": "Offline map pack and APSRTC timetables are ready.",
        },
        "te": {
            "alight_500m": "మీరు గమ్యస్థానానికి 500 మీటర్ల దూరంలో ఉన్నారు. దయచేసి దిగడానికి సిద్ధంగా ఉండండి.",
            "offline_ready": "ఆఫ్‌లైన్ మ్యాప్ ప్యాక్ మరియు APSRTC టైమ్‌టేబుల్స్ సిద్ధంగా ఉన్నాయి.",
        },
        "hi": {
            "alight_500m": "आप अपने गंतव्य स्टॉप से 500 मीटर की दूरी पर हैं। कृपया उतरने के लिए तैयार रहें।",
            "offline_ready": "ऑफ़लाइन मैप पैक और APSRTC समय-सारणी तैयार हैं।",
        },
    }
    return {
        "status": "ok",
        "stops": stops,
        "routes": routes,
        "gtfs_routes": gtfs,
        "voice_prompts": voice_prompts,
        "chime_wav_base64": _OFFLINE_CHIME_B64,
    }


@app.get("/api/admin/audit-logs")
def admin_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    user: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    return {"status": "ok", "requested_by": user["email"], "logs": get_audit_logs(limit=limit)}


@app.post("/api/admin/verify-stop")
def admin_verify_stop(
    request: Request,
    req: VerifyStopRequest,
    user: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    stops_path = _stops_file()
    stops = json.loads(stops_path.read_text(encoding="utf-8")) if stops_path.exists() else []
    found = None
    for s in stops:
        if s.get("stop_id") == req.stop_id:
            s["verified"] = req.verified
            found = s
            break
    if not found:
        raise HTTPException(status_code=404, detail=f"Stop '{req.stop_id}' not found.")
    stops_path.write_text(json.dumps(stops, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log_audit(user["email"], user["role"], "verify_stop", req.stop_id, client_ip(request))
    return {"status": "ok", "stop": found}


@app.post("/api/crowdsource")
@limiter.limit("20/minute")
def crowdsource(
    request: Request,
    req: CrowdsourceRequest,
    user: dict[str, Any] = Depends(require_roles("contributor", "admin")),
) -> dict[str, Any]:
    stops_path = _stops_file()
    routes_path = _routes_file()
    stops = json.loads(stops_path.read_text(encoding="utf-8")) if stops_path.exists() else []
    routes = json.loads(routes_path.read_text(encoding="utf-8")) if routes_path.exists() else []

    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in req.name).strip("-")
    slug = "-".join([p for p in slug.split("-") if p])[:50] or "community-stop"
    stop_id = f"community-{slug}"
    # ensure unique
    existing_ids = {s.get("stop_id") for s in stops}
    base = stop_id
    n = 2
    while stop_id in existing_ids:
        stop_id = f"{base}-{n}"
        n += 1

    stop = {
        "stop_id": stop_id,
        "name": req.name,
        "aliases": req.aliases,
        "lat": req.lat,
        "lon": req.lon,
        "type": req.type,
        "district": req.district,
        "state": req.state,
        "verified": False,
        "source": "community_crowdsource",
    }
    stops.append(stop)

    new_routes: list[dict[str, Any]] = []
    if req.connects_to_stop_id and any(s.get("stop_id") == req.connects_to_stop_id for s in stops):
        rid_base = f"{stop_id}-to-{req.connects_to_stop_id}"
        route = {
            "route_id": rid_base,
            "from_stop_id": stop_id,
            "to_stop_id": req.connects_to_stop_id,
            "mode": req.mode,
            "operator": "Community reported",
            "route_name": f"{req.name} - {req.connects_to_stop_id}",
            "fare_inr": req.fare_inr,
            "duration_mins": req.duration_mins,
            "distance_km": req.distance_km,
            "frequency_mins": None,
            "cutoff_time": req.cutoff_time,
            "notes": req.notes or "Community submitted. Needs verification.",
            "verified": False,
            "source": "community_crowdsource",
        }
        routes.append(route)
        new_routes.append(route)

    stops_path.write_text(json.dumps(stops, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    routes_path.write_text(json.dumps(routes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log_audit(user["email"], user["role"], "crowdsource_stop", stop_id, client_ip(request))

    return {
        "status": "ok",
        "message": "Crowdsourced stop saved for review.",
        "stop": stop,
        "routes_added": new_routes,
    }
