from __future__ import annotations

import json
import math
import os
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Security, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from .resolver import db_place_count, resolve_utterance, search_places_db
from .router_engine import DATA_DIR, load_routes, load_stops, plan_route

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
PILOT_BBOX = {"min_lat": 16.93, "min_lon": 81.75, "max_lat": 17.12, "max_lon": 82.28}

app = FastAPI(
    title="VaaniMarg Unified Transit & Geospatial API",
    version="0.1.0",
    description="Voice-first rural and pan-India transit guidance API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
    mode: str = Field("driving", pattern="^(driving|transit)$")


class CrowdsourceRequest(BaseModel):
    name: str = Field(..., min_length=2)
    lat: float
    lon: float
    aliases: list[str] = Field(default_factory=list)
    type: str = "bus_stop"
    district: str = ""
    state: str = "Andhra Pradesh"
    connects_to_stop_id: str | None = None
    mode: str = "shared_auto"
    fare_inr: int = 15
    duration_mins: int = 10
    distance_km: float = 2.0
    cutoff_time: str = "19:30"
    notes: str = ""


def _stops_file() -> Path:
    return DATA_DIR / "stops.json"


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
        "auth_protected_endpoints": ["/api/call-guide", "/api/crowdsource"],
    }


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


@app.get("/api/places/search")
def places_search(q: str, limit: int = Query(10, ge=1, le=25)) -> dict[str, Any]:
    query = q.strip()
    if len(query) < 2:
        return {"query": q, "places": []}

    results: list[dict[str, Any]] = []
    q_norm = query.lower()
    for stop in load_stops():
        hay = " ".join([stop.get("name", ""), *stop.get("aliases", [])]).lower()
        if q_norm in hay:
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
    return {"query": q, "places": deduped[:limit]}


@app.get("/api/pois")
def get_pois(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    limit: int = Query(180, ge=1, le=500),
) -> dict[str, Any]:
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="Invalid bounding box: min must be <= max.")

    columns = "place_id, name, local_name, category, district, state, latitude, longitude, source"
    pois: list[dict[str, Any]] = []
    seen: set[str] = set()
    conn = _places_db_connect()
    try:
        # Round-robin quota per category so no single type floods the viewport.
        per_category = max(3, limit // len(POI_CATEGORIES))
        for category in POI_CATEGORIES:
            if len(pois) >= limit:
                break
            take = min(per_category, limit - len(pois))
            rows = conn.execute(
                f"SELECT {columns} FROM places "
                "WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                "AND category = ? ORDER BY name LIMIT ?",
                (min_lat, max_lat, min_lon, max_lon, category, take),
            ).fetchall()
            for row in rows:
                if row["place_id"] in seen:
                    continue
                seen.add(row["place_id"])
                pois.append(_poi_dict(row))

        if len(pois) < limit:
            placeholders = ",".join("?" for _ in POI_CATEGORIES)
            rows = conn.execute(
                f"SELECT {columns} FROM places "
                "WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                f"AND category IN ({placeholders}) ORDER BY name LIMIT ?",
                (min_lat, max_lat, min_lon, max_lon, *POI_CATEGORIES, limit),
            ).fetchall()
            for row in rows:
                if len(pois) >= limit:
                    break
                if row["place_id"] in seen:
                    continue
                seen.add(row["place_id"])
                pois.append(_poi_dict(row))
    finally:
        conn.close()

    return {
        "pois": pois,
        "count": len(pois),
        "limit": limit,
        "bbox": {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon},
    }


@app.post("/api/directions")
def directions(req: DirectionsRequest) -> dict[str, Any]:
    coords = f"{req.origin_lon},{req.origin_lat};{req.dest_lon},{req.dest_lat}"
    url = f"{OSRM_BASE}/route/v1/driving/{coords}"
    params = {"overview": "full", "geometries": "geojson", "steps": "true"}
    try:
        with httpx.Client(timeout=20.0) as client:
            response = client.get(url, params=params, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"OSRM routing failed: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="OSRM returned an invalid response.") from exc

    if data.get("code") != "Ok" or not data.get("routes"):
        raise HTTPException(
            status_code=502,
            detail=f"OSRM could not find a route: {data.get('code', 'unknown error')}",
        )

    route = data["routes"][0]
    raw_coords = (route.get("geometry") or {}).get("coordinates") or []
    geometry = [[round(lat, 6), round(lon, 6)] for lon, lat in raw_coords]

    steps: list[dict[str, Any]] = []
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

    return {
        "mode": req.mode,
        "profile": "driving",
        "geometry": geometry,
        "distance_km": round(float(route.get("distance", 0.0)) / 1000.0, 2),
        "duration_mins": round(float(route.get("duration", 0.0)) / 60.0, 1),
        "steps": steps,
        "origin": {"lat": req.origin_lat, "lon": req.origin_lon},
        "destination": {"lat": req.dest_lat, "lon": req.dest_lon},
        "router": OSRM_BASE,
    }


@app.get("/api/signals")
def get_signals() -> dict[str, Any]:
    doc = _signals_doc()
    signals = sorted(doc.get("signals", []), key=lambda s: s.get("order", 0))
    return {
        "corridor_id": doc.get("corridor_id"),
        "corridor_name": doc.get("corridor_name"),
        "dispatch_token_prefix": doc.get("dispatch_token_prefix"),
        "demo_tta_seconds": doc.get("demo_tta_seconds", 35),
        "hospital": doc.get("hospital"),
        "count": len(signals),
        "signals": signals,
    }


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
        raise HTTPException(status_code=404, detail=f"Unknown signal_id: {req.signal_id}")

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
def navigate(req: NavigateRequest) -> dict[str, Any]:
    resolved = resolve_utterance(req.utterance)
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

    plan = plan_route(origin, destination)
    plan["query"] = req.utterance
    plan["language"] = req.language
    plan["resolved"] = resolved
    return plan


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


@app.post("/api/crowdsource")
def crowdsource(req: CrowdsourceRequest, _: str = Depends(verify_vaanimarg_key)) -> dict[str, Any]:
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

    return {
        "status": "ok",
        "message": "Crowdsourced stop saved for review.",
        "stop": stop,
        "routes_added": new_routes,
    }
