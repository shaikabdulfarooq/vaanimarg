from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any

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
        "auth_protected_endpoints": ["/api/navigate", "/api/call-guide", "/api/crowdsource"],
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


@app.post("/api/navigate")
def navigate(req: NavigateRequest, _: str = Depends(verify_vaanimarg_key)) -> dict[str, Any]:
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
