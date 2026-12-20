from __future__ import annotations

import json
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
from .fare_engine import build_fare_breakdown, estimate_road_distance_km
from .router_engine import DATA_DIR, load_routes, load_stops, plan_route
from .contributor_router import contributor_router
from .voice_router import voice_router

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
    allow_origins=[
        "https://vaanimarg.amplifyapp.com",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "http://localhost:5501",
        "http://0.0.0.0:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(voice_router)
app.include_router(contributor_router)

PLACES_DB = DATA_DIR / "india_master" / "india_places.db"
OSRM_BASE = os.getenv("OSRM_BASE_URL", "http://router.project-osrm.org").rstrip("/")
USER_AGENT = "VaaniMarg-App/1.0"
PHOTON_URL = "https://photon.komoot.io/api/"
POI_CATEGORIES = (
    "shop", "marketplace", "hospital", "temple", "atm",
    "college", "bus_stop", "bus_station", "railway_station", "auto_stand",
)


def _places_db_connect() -> sqlite3.Connection | None:
    if not PLACES_DB.exists():
        return None
    conn = sqlite3.connect(str(PLACES_DB))
    conn.row_factory = sqlite3.Row
    return conn


def _signals_doc() -> dict[str, Any]:
    path = DATA_DIR / "signals.json"
    if not path.exists():
        return {"signals": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"signals": []}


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
    origin_lat: float | None = Field(None, ge=-90, le=90)
    origin_lon: float | None = Field(None, ge=-180, le=180)
    dest_lat: float | None = Field(None, ge=-90, le=90)
    dest_lon: float | None = Field(None, ge=-180, le=180)
    destination_stop_id: str | None = Field(None)
    route_mode: str = Field("transit", description="transit, private_auto, or driving.")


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


def _attach_fare_and_alternatives(
    doc: dict[str, Any],
    origin_name: str,
    dest_name: str,
    distance_km: float,
    duration_mins: float,
) -> dict[str, Any]:
    legs = doc.get("legs") or []
    if legs:
        fb = build_fare_breakdown(legs)
        doc["fare_breakdown"] = fb
        doc["total_fare_inr"] = fb["total_estimated_fare_inr"]
    else:
        mode_map = {
            "driving": "cab_taxi",
            "cab": "cab_taxi",
            "cab_taxi": "cab_taxi",
            "private_auto": "private_auto",
            "auto": "private_auto",
            "transit": "rtc_bus",
            "walking": "walk",
            "walk": "walk",
        }
        mapped = mode_map.get(str(doc.get("mode") or "cab_taxi"), "cab_taxi")
        synth_legs = [{
            "mode": mapped,
            "from": {"name": origin_name},
            "to": {"name": dest_name},
            "distance_km": round(float(distance_km), 2),
            "duration_mins": round(float(duration_mins), 1),
        }]
        fb = build_fare_breakdown(synth_legs)
        doc["fare_breakdown"] = fb
        doc["total_fare_inr"] = fb["total_estimated_fare_inr"]

    eff_km = round(sum(float(l.get("distance_km") or 0) for l in legs) or float(distance_km), 2)
    eff_mins = round(float(doc.get("total_duration_mins") or duration_mins or max(8.0, eff_km * 1.8)), 1)

    if not doc.get("alternatives"):
        bus_legs = [{
            "mode": "rtc_bus",
            "from": {"name": origin_name},
            "to": {"name": dest_name},
            "distance_km": eff_km,
            "duration_mins": eff_mins,
        }]
        bus_fb = fb if (legs and fb.get("fare_type") == "operator_verified") else build_fare_breakdown(bus_legs)
        auto_legs = [{
            "mode": "private_auto",
            "from": {"name": origin_name},
            "to": {"name": dest_name},
            "distance_km": eff_km,
            "duration_mins": round(max(6.0, eff_km * 1.9), 1),
        }]
        auto_fb = build_fare_breakdown(auto_legs)
        cab_legs = [{
            "mode": "cab_taxi",
            "from": {"name": origin_name},
            "to": {"name": dest_name},
            "distance_km": eff_km,
            "duration_mins": round(max(5.0, eff_km * 1.4), 1),
        }]
        cab_fb = build_fare_breakdown(cab_legs)

        doc["alternatives"] = [
            {
                "label": "Bus + Shared Auto",
                "icon": "🚌",
                "mode": "transit",
                "distance_km": eff_km,
                "total_duration_mins": round(eff_mins),
                "total_fare_inr": bus_fb["total_estimated_fare_inr"],
                "fare_breakdown": bus_fb,
                "legs": legs or bus_legs,
                "geometry": doc.get("geometry"),
            },
            {
                "label": "Private Auto",
                "icon": "🛺",
                "mode": "private_auto",
                "distance_km": eff_km,
                "total_duration_mins": round(max(6.0, eff_km * 1.9)),
                "total_fare_inr": auto_fb["total_estimated_fare_inr"],
                "fare_breakdown": auto_fb,
                "legs": auto_legs,
                "geometry": doc.get("geometry"),
            },
            {
                "label": "Cab / Direct Road",
                "icon": "🚕",
                "mode": "driving",
                "distance_km": eff_km,
                "total_duration_mins": round(max(5.0, eff_km * 1.4)),
                "total_fare_inr": cab_fb["total_estimated_fare_inr"],
                "fare_breakdown": cab_fb,
                "legs": cab_legs,
                "geometry": doc.get("geometry"),
            },
        ]
    return doc


@app.post("/api/navigate")
def navigate(req: NavigateRequest) -> dict[str, Any]:
    resolved = resolve_utterance(req.utterance)
    origin = resolved.get("origin")
    destination = resolved.get("destination")
    if req.origin_lat is not None and req.origin_lon is not None and not origin:
        origin = {"name": "Start", "lat": req.origin_lat, "lon": req.origin_lon, "kind": "coords", "source": "coords"}
    if req.dest_lat is not None and req.dest_lon is not None and not destination:
        destination = {"name": "Destination", "lat": req.dest_lat, "lon": req.dest_lon, "kind": "coords", "source": "coords"}
    if req.destination_stop_id:
        locked = next((s for s in load_stops() if s.get("stop_id") == req.destination_stop_id), None)
        if locked:
            destination = {
                "name": locked.get("name", ""),
                "lat": float(locked["lat"]),
                "lon": float(locked["lon"]),
                "kind": "curated_stop",
                "source": "stops.json",
                "place_id": locked.get("stop_id", ""),
                "stop_id": locked.get("stop_id", ""),
                "district": locked.get("district", ""),
                "state": locked.get("state", ""),
                "category": locked.get("type", "bus_stop"),
                "score": 100.0,
            }

    if not destination and not origin:
        raise HTTPException(status_code=404, detail="Could not resolve any place from the utterance.")
    if destination and not origin:
        if resolved.get("origin_query"):
            raise HTTPException(status_code=422, detail="Origin could not be resolved. Please specify a clearer starting point.")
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
        raise HTTPException(status_code=404, detail="Could not resolve both origin and destination.")

    mode = req.route_mode if req.route_mode in ("transit", "private_auto", "driving") else "transit"
    plan = plan_route(origin, destination)
    plan["query"] = req.utterance
    plan["language"] = req.language
    plan["resolved"] = resolved
    plan["route_mode"] = mode
    est_km = estimate_road_distance_km(
        float(origin["lat"]), float(origin["lon"]),
        float(destination["lat"]), float(destination["lon"]),
    )
    _attach_fare_and_alternatives(
        plan,
        origin.get("name", "Origin"),
        destination.get("name", "Destination"),
        est_km,
        float(plan.get("total_duration_mins") or 0),
    )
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
def crowdsource(req: CrowdsourceRequest) -> dict[str, Any]:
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


@app.get("/api/places/search")
def places_search(
    q: str,
    limit: int = Query(10, ge=1, le=25),
    scope: str = Query("india"),
) -> dict[str, Any]:
    query = q.strip()
    if len(query) < 2:
        return {"query": q, "places": []}

    results: list[dict[str, Any]] = []
    q_norm = query.lower()
    for stop in load_stops():
        hay = " ".join([stop.get("name", ""), *(stop.get("aliases") or []), *(stop.get("local_aliases") or [])]).lower()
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
                    "stop_id": stop.get("stop_id", ""),
                }
            )

    for place in search_places_db(query, limit=limit):
        d = place.to_dict()
        if scope == "corridor":
            lat_v, lon_v = float(d["lat"]), float(d["lon"])
            if not (16.5 <= lat_v <= 17.6 and 81.2 <= lon_v <= 82.6):
                continue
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
    for p in results:
        k = (p["name"].lower(), round(p["lat"], 3), round(p["lon"], 3))
        if k not in seen:
            seen.add(k)
            deduped.append(p)

    if len(deduped) < 5 and scope != "corridor":
        try:
            with httpx.Client(timeout=4.0) as client:
                r = client.get(PHOTON_URL, params={"q": query, "limit": 6}, headers={"User-Agent": USER_AGENT})
                if r.is_success:
                    for idx, feat in enumerate((r.json().get("features") or [])):
                        props = feat.get("properties") or {}
                        coords = (feat.get("geometry") or {}).get("coordinates") or []
                        if len(coords) < 2:
                            continue
                        name = props.get("name") or props.get("street") or query
                        lat, lon = float(coords[1]), float(coords[0])
                        k = (name.lower(), round(lat, 3), round(lon, 3))
                        if k in seen:
                            continue
                        seen.add(k)
                        deduped.append({
                            "name": name,
                            "category": (props.get("osm_value") or "place").lower(),
                            "district": props.get("district") or props.get("city") or "",
                            "state": props.get("state") or props.get("country") or "",
                            "lat": lat,
                            "lon": lon,
                            "source": "photon",
                            "place_id": f"photon-{props.get('osm_id', idx)}",
                        })
        except (httpx.HTTPError, ValueError):
            pass

    return {"query": q, "places": deduped[:limit]}


_POI_CAT_MAP: dict[str, tuple[str, ...]] = {
    "all": POI_CATEGORIES,
    "bus_stop": ("bus_stop", "bus_station", "railway_station"),
    "bus_stands": ("bus_stop", "bus_station"),
    "bus stands": ("bus_stop", "bus_station"),
    "auto_stand": ("auto_stand",),
    "auto_stands": ("auto_stand",),
    "auto stands": ("auto_stand",),
    "transportation": ("bus_stop", "bus_station", "railway_station", "auto_stand", "ferry_terminal"),
    "transit": ("bus_stop", "bus_station", "railway_station", "auto_stand", "ferry_terminal"),
    "traffic_signals": ("traffic_signal", "traffic_signals"),
    "traffic signals": ("traffic_signal", "traffic_signals"),
    "hospitals": ("hospital", "clinic"),
    "educational": ("college", "university", "school"),
    "colleges": ("college", "university", "school"),
    "educational institutions": ("college", "university", "school"),
    "temples": ("temple",),
    "shopping_malls": ("marketplace", "shop"),
}


@app.get("/api/pois")
def get_pois(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    category: str = Query("all"),
    limit: int = Query(200, ge=1, le=500),
) -> dict[str, Any]:
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="Invalid bounding box.")

    requested_cats: list[str] = []
    for c in category.split(","):
        c = c.strip().lower()
        requested_cats.extend(_POI_CAT_MAP.get(c, (c,)))
    if not requested_cats:
        requested_cats = list(POI_CATEGORIES)
    cat_set = tuple(dict.fromkeys(requested_cats))

    pois: list[dict[str, Any]] = []
    seen: set[str] = set()
    for s in load_stops():
        lat, lon = float(s.get("lat", 0)), float(s.get("lon", 0))
        stype = s.get("type", "bus_stop")
        if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon and stype in cat_set:
            sid = s.get("stop_id", "")
            seen.add(sid)
            pois.append({
                "place_id": sid, "name": s.get("name", ""), "local_name": "",
                "category": stype, "district": s.get("district", ""), "state": s.get("state", ""),
                "lat": lat, "lon": lon, "source": "stops.json",
            })

    conn = _places_db_connect()
    if conn is not None:
        try:
            ph = ",".join("?" for _ in cat_set)
            rows = conn.execute(
                f"SELECT place_id, name, local_name, category, district, state, latitude, longitude, source "
                f"FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                f"AND category IN ({ph}) LIMIT ?",
                (min_lat, max_lat, min_lon, max_lon, *cat_set, limit),
            ).fetchall()
            for r in rows:
                if len(pois) >= limit:
                    break
                if r["place_id"] in seen:
                    continue
                seen.add(r["place_id"])
                pois.append({
                    "place_id": r["place_id"], "name": r["name"], "local_name": r["local_name"] or "",
                    "category": r["category"], "district": r["district"] or "", "state": r["state"] or "",
                    "lat": float(r["latitude"]), "lon": float(r["longitude"]), "source": r["source"] or "india_places.db",
                })
        finally:
            conn.close()

    return {"pois": pois[:limit], "count": len(pois[:limit])}


@app.get("/api/map-features")
def map_features(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    zoom: int = Query(14, ge=1, le=20),
) -> dict[str, Any]:
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="Invalid bounding box.")

    bus_stands: list[dict[str, Any]] = []
    auto_stands: list[dict[str, Any]] = []
    traffic_signals: list[dict[str, Any]] = []
    landmarks: list[dict[str, Any]] = []

    for s in load_stops():
        lat, lon = float(s.get("lat", 0)), float(s.get("lon", 0))
        if not (min_lat <= lat <= max_lat and min_lon <= lon <= max_lon):
            continue
        item = {
            "id": s.get("stop_id", ""), "name": s.get("name", ""), "category": s.get("type", "bus_stop"),
            "lat": lat, "lon": lon, "district": s.get("district", ""), "state": s.get("state", ""), "source": "stops.json",
        }
        if item["category"] == "auto_stand":
            auto_stands.append(item)
        else:
            bus_stands.append(item)

    for sig in _signals_doc().get("signals", []):
        lat, lon = float(sig.get("lat", 0)), float(sig.get("lon", 0))
        if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
            traffic_signals.append({
                "id": sig.get("signal_id", ""), "name": sig.get("name", "Traffic Signal"),
                "category": "traffic_signal", "lat": lat, "lon": lon, "status_type": "static", "source": "signals.json",
            })

    conn = _places_db_connect()
    if conn is not None:
        try:
            cols = "place_id, name, local_name, category, district, state, latitude, longitude, source"
            for r in conn.execute(
                f"SELECT {cols} FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                "AND category IN ('bus_stop','bus_station','railway_station') LIMIT 100",
                (min_lat, max_lat, min_lon, max_lon),
            ).fetchall():
                bus_stands.append({
                    "id": r["place_id"], "name": r["name"], "local_name": r["local_name"] or "",
                    "category": r["category"], "lat": float(r["latitude"]), "lon": float(r["longitude"]),
                    "district": r["district"] or "", "state": r["state"] or "", "source": r["source"] or "india_places.db",
                })
            for r in conn.execute(
                f"SELECT {cols} FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                "AND category = 'auto_stand' LIMIT 100",
                (min_lat, max_lat, min_lon, max_lon),
            ).fetchall():
                auto_stands.append({
                    "id": r["place_id"], "name": r["name"], "local_name": r["local_name"] or "",
                    "category": "auto_stand", "lat": float(r["latitude"]), "lon": float(r["longitude"]),
                    "district": r["district"] or "", "state": r["state"] or "", "source": r["source"] or "india_places.db",
                })
            if zoom >= 13:
                for r in conn.execute(
                    f"SELECT {cols} FROM places WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                    "AND category IN ('shop','marketplace','hospital','temple','atm','college') LIMIT 120",
                    (min_lat, max_lat, min_lon, max_lon),
                ).fetchall():
                    landmarks.append({
                        "id": r["place_id"], "name": r["name"], "local_name": r["local_name"] or "",
                        "category": r["category"], "lat": float(r["latitude"]), "lon": float(r["longitude"]),
                        "district": r["district"] or "", "state": r["state"] or "", "source": r["source"] or "india_places.db",
                    })
        finally:
            conn.close()

    return {
        "bus_stands": bus_stands[:120],
        "auto_stands": auto_stands[:120],
        "traffic_signals": traffic_signals[:80],
        "landmarks": landmarks[:120],
    }


@app.get("/api/infrastructure")
def get_infrastructure(
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lon: float | None = None,
    max_lon: float | None = None,
    zoom: int = Query(14, ge=1, le=20),
) -> dict[str, Any]:
    sig_data = get_signals(min_lat=min_lat, max_lat=max_lat, min_lon=min_lon, max_lon=max_lon)
    return {
        "signals": sig_data.get("signals", []),
        "crossings": [],
        "roundabouts": [],
        "zoom": zoom,
    }


@app.get("/api/stop-details")
def get_stop_details(
    lat: float,
    lon: float,
    name: str = "",
    place_id: str = "",
) -> dict[str, Any]:
    """Return stop metadata, nearby places (~2.5 km) from india_places.db, and connecting routes."""
    from app.router_engine import _haversine_km
    stops = load_stops()
    matched_stop: dict[str, Any] | None = None
    best_dist = 999.0
    for s in stops:
        d_km = _haversine_km(lat, lon, float(s.get("lat", 0)), float(s.get("lon", 0)))
        if place_id and s.get("stop_id") == place_id:
            matched_stop = s
            best_dist = d_km
            break
        if name and s.get("name", "").lower() == name.strip().lower():
            matched_stop = s
            best_dist = d_km
            break
        if d_km < best_dist and d_km <= 0.6:
            matched_stop = s
            best_dist = d_km

    stop_id_val = (matched_stop or {}).get("stop_id") or place_id or ""
    stop_meta = {
        "stop_id": stop_id_val,
        "name": (matched_stop or {}).get("name") or name or "Selected Location",
        "lat": lat,
        "lon": lon,
        "type": (matched_stop or {}).get("type", "stop"),
        "district": (matched_stop or {}).get("district", ""),
        "state": (matched_stop or {}).get("state", ""),
        "nearby_landmarks": (matched_stop or {}).get("nearby_landmarks", []),
        "verified": bool(matched_stop),
    }

    nearby_places: list[dict[str, Any]] = []
    conn = _places_db_connect()
    if conn is not None:
        try:
            dlat, dlon = 0.025, 0.028
            rows = conn.execute(
                """
                SELECT place_id, name, local_name, category, district, state, latitude, longitude, source
                FROM places
                WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?
                LIMIT 160
                """,
                (lat - dlat, lat + dlat, lon - dlon, lon + dlon),
            ).fetchall()
            for r in rows:
                rlat, rlon = float(r["latitude"]), float(r["longitude"])
                dist_km = _haversine_km(lat, lon, rlat, rlon)
                if dist_km <= 2.5:
                    nearby_places.append({
                        "place_id": r["place_id"],
                        "name": r["name"],
                        "local_name": r["local_name"] or "",
                        "category": r["category"] or "landmark",
                        "distance_km": round(dist_km, 2),
                        "lat": rlat,
                        "lon": rlon,
                        "source": r["source"] or "india_places.db",
                    })
            nearby_places.sort(key=lambda x: x["distance_km"])
        finally:
            conn.close()

    connecting_routes: list[dict[str, Any]] = []
    if stop_id_val:
        stop_names = {s.get("stop_id"): s.get("name") for s in stops}
        for edge in load_routes():
            if edge.get("from_stop_id") == stop_id_val or edge.get("to_stop_id") == stop_id_val:
                connecting_routes.append({
                    "route_id": edge.get("route_id", ""),
                    "mode": edge.get("mode", "rtc_bus"),
                    "from": stop_names.get(edge.get("from_stop_id"), edge.get("from_stop_id", "")),
                    "to": stop_names.get(edge.get("to_stop_id"), edge.get("to_stop_id", "")),
                    "fare_inr": edge.get("fare_inr", 0),
                    "duration_mins": edge.get("duration_mins", 0),
                    "cutoff_time": edge.get("cutoff_time"),
                })

    return {
        "status": "ok",
        "stop": stop_meta,
        "nearby_places": nearby_places[:15],
        "connecting_routes": connecting_routes[:12],
        "data_source": "stops.json+routes.json+india_places.db" if matched_stop else "india_places.db+routes.json",
        "live_realtime_available": False,
    }


_OVERPASS_SIGNAL_CACHE: dict[tuple[float, float, float, float], tuple[float, list[dict[str, Any]]]] = {}
_OVERPASS_TTL_SECONDS = 900.0


def _grid_snap(val: float, step: float = 0.05) -> float:
    return round(round(val / step) * step, 2)


@app.get("/api/signals")
def get_signals(
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lon: float | None = None,
    max_lon: float | None = None,
) -> dict[str, Any]:
    import time
    signals: list[dict[str, Any]] = []
    seen_coords: set[tuple[float, float]] = set()
    for sig in _signals_doc().get("signals", []):
        lat, lon = float(sig.get("lat", 0)), float(sig.get("lon", 0))
        if min_lat is not None and max_lat is not None and min_lon is not None and max_lon is not None:
            if not (min_lat <= lat <= max_lat and min_lon <= lon <= max_lon):
                continue
        seen_coords.add((round(lat, 4), round(lon, 4)))
        signals.append({
            "id": sig.get("signal_id", ""), "signal_id": sig.get("signal_id", ""),
            "name": sig.get("name", "Traffic Signal"), "category": "traffic_signal",
            "lat": lat, "lon": lon, "status_type": "static", "source": "signals.json",
        })
    conn = _places_db_connect()
    if conn is not None and min_lat is not None and max_lat is not None and min_lon is not None and max_lon is not None:
        try:
            rows = conn.execute(
                "SELECT place_id, name, latitude, longitude, source FROM places "
                "WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                "AND category IN ('traffic_signal', 'traffic_signals') LIMIT 120",
                (min_lat, max_lat, min_lon, max_lon),
            ).fetchall()
            for r in rows:
                lat_r, lon_r = float(r["latitude"]), float(r["longitude"])
                ck = (round(lat_r, 4), round(lon_r, 4))
                if ck in seen_coords:
                    continue
                seen_coords.add(ck)
                signals.append({
                    "id": r["place_id"], "name": r["name"] or "Traffic Signal",
                    "category": "traffic_signal", "lat": lat_r, "lon": lon_r,
                    "status_type": "static_osm", "source": r["source"] or "india_places.db",
                })
        finally:
            conn.close()

    if len(signals) < 2 and min_lat is not None and max_lat is not None and min_lon is not None and max_lon is not None:
        gkey = (_grid_snap(min_lat), _grid_snap(max_lat), _grid_snap(min_lon), _grid_snap(max_lon))
        now_ts = time.time()
        cached_entry = _OVERPASS_SIGNAL_CACHE.get(gkey)
        overpass_rows: list[dict[str, Any]] = []
        if cached_entry and (now_ts - cached_entry[0]) < _OVERPASS_TTL_SECONDS:
            overpass_rows = cached_entry[1]
        else:
            q_overpass = (
                f'[out:json][timeout:6];node["highway"="traffic_signals"]'
                f'({min_lat},{min_lon},{max_lat},{max_lon});out body 80;'
            )
            try:
                with httpx.Client(timeout=7.0) as client:
                    ores = client.post(
                        "https://overpass-api.de/api/interpreter",
                        data={"data": q_overpass},
                        headers={"User-Agent": USER_AGENT},
                    )
                if ores.status_code == 200:
                    elems = (ores.json() or {}).get("elements") or []
                    for el in elems:
                        elat, elon = el.get("lat"), el.get("lon")
                        if elat is None or elon is None:
                            continue
                        tags = el.get("tags") or {}
                        overpass_rows.append({
                            "id": f"osm_sig_{el.get('id')}",
                            "name": tags.get("name") or tags.get("ref") or "Traffic Signal",
                            "category": "traffic_signal",
                            "lat": float(elat),
                            "lon": float(elon),
                            "status_type": "static_osm",
                            "source": "overpass_osm",
                        })
                    _OVERPASS_SIGNAL_CACHE[gkey] = (now_ts, overpass_rows)
            except Exception:
                pass
        for item in overpass_rows:
            if min_lat <= item["lat"] <= max_lat and min_lon <= item["lon"] <= max_lon:
                ck = (round(item["lat"], 4), round(item["lon"], 4))
                if ck not in seen_coords:
                    seen_coords.add(ck)
                    signals.append(item)
    return {"count": len(signals), "signals": signals}


class DirectionsRequest(BaseModel):
    origin_lat: float = Field(..., ge=-90, le=90)
    origin_lon: float = Field(..., ge=-180, le=180)
    dest_lat: float = Field(..., ge=-90, le=90)
    dest_lon: float = Field(..., ge=-180, le=180)
    mode: str = Field("driving")


@app.post("/api/directions")
def directions(req: DirectionsRequest) -> dict[str, Any]:
    coords = f"{req.origin_lon},{req.origin_lat};{req.dest_lon},{req.dest_lat}"
    url = f"{OSRM_BASE}/route/v1/driving/{coords}"
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, params={"overview": "full", "geometries": "geojson", "steps": "true"}, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"OSRM routing failed: {exc}") from exc
    if data.get("code") != "Ok" or not data.get("routes"):
        raise HTTPException(status_code=502, detail="OSRM could not find a route.")
    route = data["routes"][0]
    raw_coords = (route.get("geometry") or {}).get("coordinates") or []
    geometry = [[round(lat, 6), round(lon, 6)] for lon, lat in raw_coords]
    steps = []
    for leg in route.get("legs", []):
        for s in leg.get("steps", []):
            man = s.get("maneuver") or {}
            loc = man.get("location") or [0.0, 0.0]
            steps.append({
                "instruction": f"{man.get('type', 'continue').replace('_', ' ').title()} {s.get('name', '')}".strip(),
                "distance_m": round(float(s.get("distance", 0.0)), 1),
                "duration_s": round(float(s.get("duration", 0.0)), 1),
                "maneuver_location": [round(float(loc[1]), 6), round(float(loc[0]), 6)],
                "road_name": s.get("name", ""),
            })
    dir_doc: dict[str, Any] = {
        "mode": req.mode, "profile": "driving", "geometry": geometry,
        "distance_km": round(float(route.get("distance", 0.0)) / 1000.0, 2),
        "duration_mins": round(float(route.get("duration", 0.0)) / 60.0, 1),
        "steps": steps,
    }
    return _attach_fare_and_alternatives(
        dir_doc,
        "Origin",
        "Destination",
        dir_doc["distance_km"],
        dir_doc["duration_mins"],
    )


LABEL_CACHE_PATH = DATA_DIR / "label_translations_cache.json"
_LABEL_CACHE: dict[str, dict[str, str]] | None = None
_LANG_SCRIPT_NAMES: dict[str, str] = {
    "te": "Telugu", "hi": "Hindi", "ta": "Tamil", "kn": "Kannada", "ml": "Malayalam",
    "mr": "Marathi", "bn": "Bengali", "gu": "Gujarati", "pa": "Punjabi", "or": "Odia",
    "ur": "Urdu", "as": "Assamese", "ne": "Nepali", "sa": "Sanskrit", "sd": "Sindhi",
    "kok": "Konkani", "mai": "Maithili", "doi": "Dogri", "brx": "Bodo", "ks": "Kashmiri",
    "mni": "Manipuri", "sat": "Santali",
}


class TranslateLabelsRequest(BaseModel):
    texts: list[str] = Field(default_factory=list, max_length=120)
    target_lang: str = Field(..., min_length=2, max_length=12)


@app.post("/api/translate-labels")
def translate_labels(req: TranslateLabelsRequest) -> dict[str, Any]:
    global _LABEL_CACHE
    lang = (req.target_lang or "en").split("-")[0].strip().lower()
    unique_texts = [t.strip() for t in req.texts if t and t.strip()]
    if lang == "en" or lang not in _LANG_SCRIPT_NAMES or not unique_texts:
        return {"target_lang": lang, "translations": {t: t for t in unique_texts}}
    if _LABEL_CACHE is None:
        try:
            _LABEL_CACHE = json.loads(LABEL_CACHE_PATH.read_text(encoding="utf-8")) if LABEL_CACHE_PATH.exists() else {}
        except (OSError, ValueError):
            _LABEL_CACHE = {}
    lang_cache = _LABEL_CACHE.setdefault(lang, {})
    result = {t: lang_cache[t] for t in unique_texts if t in lang_cache}
    missing = [t for t in unique_texts if t not in result]
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if missing and api_key:
        prompt = (
            f"Transliterate these Indian place names into {_LANG_SCRIPT_NAMES[lang]}. "
            "Return ONLY a JSON object mapping each input string to its translated string.\n"
            + json.dumps(missing[:60], ensure_ascii=False)
        )
        try:
            with httpx.Client(timeout=12.0) as client:
                r = client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                if r.is_success:
                    raw = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S).strip()
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        for k, v in parsed.items():
                            if isinstance(k, str) and isinstance(v, str) and v.strip():
                                result[k] = v.strip()
                                lang_cache[k] = v.strip()
        except (httpx.HTTPError, ValueError, KeyError, IndexError):
            pass
    for t in unique_texts:
        result.setdefault(t, t)
    try:
        LABEL_CACHE_PATH.write_text(json.dumps(_LABEL_CACHE, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return {"target_lang": lang, "translations": result}


def _users_file() -> Path:
    return DATA_DIR / "users.json"


def _load_users() -> dict[str, Any]:
    path = _users_file()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_users(data: dict[str, Any]) -> None:
    _users_file().write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


GOOGLE_CLIENT_ID = "150450948042-5sd8jpq6ndcp7bsmm18os8orqerqtc3k.apps.googleusercontent.com"


@app.post("/api/auth/google")
def google_auth(req: dict[str, Any]) -> dict[str, Any]:
    cred = str((req or {}).get("credential") or "").strip()
    if cred:
        try:
            from google.auth.transport import requests as google_requests
            from google.oauth2 import id_token
            idinfo = id_token.verify_oauth2_token(cred, google_requests.Request(), GOOGLE_CLIENT_ID)
            email = str(idinfo.get("email") or "").strip().lower()
            name = str(idinfo.get("name") or "")
            picture = idinfo.get("picture")
        except Exception as exc:
            raise HTTPException(status_code=401, detail=f"Invalid Google ID token: {exc}")
    else:
        email = (req or {}).get("email", "").strip().lower()
        name = (req or {}).get("name", "")
        picture = (req or {}).get("picture")
    if not email:
        raise HTTPException(status_code=422, detail="credential or email is required")
    users = _load_users()
    profile = users.setdefault(email, {
        "email": email,
        "name": name,
        "picture": picture,
        "saved_routes": [],
        "recents": [],
        "contributions": [],
        "location_history": [],
        "timeline": [],
    })
    profile["name"] = name or profile.get("name", "")
    profile["picture"] = picture or profile.get("picture")
    _save_users(users)
    return {
        "status": "ok",
        "email": email,
        "name": profile.get("name", ""),
        "picture": profile.get("picture"),
        "saved_routes": profile.get("saved_routes", []),
        "recents": profile.get("recents", []),
        "contributions": profile.get("contributions", []),
        "location_history": profile.get("location_history", []),
        "timeline": profile.get("timeline", []),
    }


@app.post("/api/users/save-route")
def save_user_route(req: dict[str, Any]) -> dict[str, Any]:
    email = (req or {}).get("email", "").strip().lower()
    summary = (req or {}).get("route_summary")
    if not email or not isinstance(summary, dict):
        raise HTTPException(status_code=422, detail="email and route_summary required")
    users = _load_users()
    profile = users.setdefault(email, {"email": email, "saved_routes": []})
    saved = [r for r in profile.get("saved_routes", []) if r.get("route_name") != summary.get("route_name")]
    saved.insert(0, summary)
    profile["saved_routes"] = saved[:25]
    _save_users(users)
    return {"status": "ok", "saved_routes": profile["saved_routes"]}


@app.post("/api/users/sync")
def sync_user_data(req: dict[str, Any]) -> dict[str, Any]:
    email = (req or {}).get("email", "").strip().lower()
    if not email:
        raise HTTPException(status_code=422, detail="email is required")
    users = _load_users()
    profile = users.setdefault(email, {
        "email": email, "saved_routes": [], "recents": [],
        "contributions": [], "location_history": [], "timeline": [],
    })
    for key in ("saved_routes", "recents", "contributions", "location_history", "timeline"):
        incoming = (req or {}).get(key)
        if isinstance(incoming, list):
            existing = profile.get(key) or []
            seen: set[str] = set()
            merged: list[Any] = []
            for item in [*incoming, *existing]:
                sig = json.dumps(item, sort_keys=True, ensure_ascii=False)
                if sig not in seen:
                    seen.add(sig)
                    merged.append(item)
            profile[key] = merged[:40]
    _save_users(users)
    return {
        "status": "ok",
        "email": email,
        "saved_routes": profile.get("saved_routes", []),
        "recents": profile.get("recents", []),
        "contributions": profile.get("contributions", []),
        "location_history": profile.get("location_history", []),
        "timeline": profile.get("timeline", []),
    }


class MapEditRequest(BaseModel):
    stop_id: str | None = None
    name: str = Field(..., min_length=2)
    aliases: list[str] = Field(default_factory=list)
    type: str = Field(default="place")
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    fare_inr: int = Field(default=15, ge=0)
    cutoff_time: str = Field(default="19:30")
    notes: str = Field(default="")


@app.post("/api/map/edit")
def edit_map_place(req: MapEditRequest) -> dict[str, Any]:
    stops_path = _stops_file()
    stops = json.loads(stops_path.read_text(encoding="utf-8")) if stops_path.exists() else []
    target = None
    if req.stop_id:
        for s in stops:
            if s.get("stop_id") == req.stop_id:
                target = s
                break
    if target is None:
        slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in req.name).strip("-") or "edited-place"
        target = {
            "stop_id": req.stop_id or f"edited-{slug}",
            "name": req.name,
            "lat": req.lat,
            "lon": req.lon,
            "aliases": req.aliases,
            "type": req.type,
            "cutoff_time": req.cutoff_time,
            "notes": req.notes,
            "source": "community_edit",
        }
        stops.append(target)
    else:
        target["name"] = req.name
        target["lat"] = req.lat
        target["lon"] = req.lon
        target["type"] = req.type
        if req.aliases:
            target["aliases"] = req.aliases
        target["cutoff_time"] = req.cutoff_time
        if req.notes:
            target["notes"] = req.notes
    stops_path.write_text(json.dumps(stops, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"status": "ok", "message": "Map place updated.", "stop": target}


class FeedbackRequest(BaseModel):
    text: str = Field(default="", max_length=2000)
    rating: int | None = Field(default=None, ge=1, le=5)
    route_summary: dict[str, Any] | str | None = None
    language: str = Field(default="en")
    timestamp: str | None = None
    user_email: str | None = None


@app.post("/api/feedback")
def submit_feedback(req: FeedbackRequest) -> dict[str, Any]:
    fb_path = DATA_DIR / "feedback.json"
    items: list[dict[str, Any]] = []
    if fb_path.exists():
        try:
            loaded = json.loads(fb_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
        except (OSError, ValueError):
            items = []
    entry = {
        "text": req.text.strip(),
        "rating": req.rating,
        "route_summary": req.route_summary,
        "language": req.language,
        "timestamp": req.timestamp,
        "user_email": req.user_email,
    }
    items.insert(0, entry)
    fb_path.write_text(json.dumps(items[:500], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"status": "ok", "message": "Thank you for your feedback!", "count": len(items)}
