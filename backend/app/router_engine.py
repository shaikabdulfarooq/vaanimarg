from __future__ import annotations

import concurrent.futures
import json
import math
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import networkx as nx

from .fare_engine import build_fare_breakdown, estimate_road_distance_km

def _resolve_data_dir() -> Path:
    env = os.getenv("VAANIMARG_DATA_DIR", "").strip()
    candidates = ([Path(env)] if env else []) + [
        Path(__file__).resolve().parents[2] / "data",  # repo checkout / local dev
        Path("/code/data"),  # docker-compose volume
        Path("/data"),  # container root mount
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parents[2] / "data"


DATA_DIR = _resolve_data_dir()
DB_PATH = DATA_DIR / "india_master" / "india_places.db"
STOPS_PATH = DATA_DIR / "stops.json"
ROUTES_PATH = DATA_DIR / "routes.json"
IST = ZoneInfo("Asia/Kolkata")

TRANSFER_PENALTY_MINS = 5


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_stops() -> list[dict[str, Any]]:
    return _load_json(STOPS_PATH, [])


def load_routes() -> list[dict[str, Any]]:
    return _load_json(ROUTES_PATH, [])


def _now_hhmm() -> str:
    return datetime.now(IST).strftime("%H:%M")


def _is_after_cutoff(cutoff: str | None, now_hhmm: str | None = None) -> bool:
    if not cutoff:
        return False
    now = now_hhmm or _now_hhmm()
    try:
        return now > cutoff
    except Exception:
        return False


def build_graph(stops: list[dict[str, Any]], routes: list[dict[str, Any]]) -> nx.DiGraph:
    g = nx.DiGraph()
    for s in stops:
        g.add_node(s["stop_id"], **s)
    for r in routes:
        u, v = r["from_stop_id"], r["to_stop_id"]
        if u not in g.nodes or v not in g.nodes:
            continue
        weight = float(r.get("duration_mins", 0)) + TRANSFER_PENALTY_MINS
        g.add_edge(u, v, weight=weight, **r)
    return g


def _nearest_stop(place: dict[str, Any], stops: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float]:
    best = None
    best_d = float("inf")
    for s in stops:
        d = _haversine_km(float(place["lat"]), float(place["lon"]), float(s["lat"]), float(s["lon"]))
        if d < best_d:
            best_d = d
            best = s
    return best, best_d


def _db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _route_match_in_db(origin: dict[str, Any], destination: dict[str, Any]) -> dict[str, Any] | None:
    if not DB_PATH.exists():
        return None
    o = (origin.get("name") or "").strip()
    d = (destination.get("name") or "").strip()
    if not o or not d:
        return None

    def qterm(text: str) -> str:
        t = " ".join(text.replace('"', " ").split())
        return f'"{t}"*'

    rows: list[sqlite3.Row] = []
    try:
        with _db_connect() as conn:
            # strict: both tokens present
            rows = conn.execute(
                """
                SELECT route_id, agency_code, agency_name, state, route_short_name, route_long_name,
                       origin_stop, destination_stop, source
                FROM rtc_routes_fts
                JOIN rtc_routes r ON r.id = rtc_routes_fts.rowid
                WHERE rtc_routes_fts MATCH ?
                LIMIT 10
                """,
                (f"{qterm(o)} {qterm(d)}",),
            ).fetchall()
            if not rows:
                # looser LIKE fallback
                rows = conn.execute(
                    """
                    SELECT route_id, agency_code, agency_name, state, route_short_name, route_long_name,
                           origin_stop, destination_stop, source
                    FROM rtc_routes
                    WHERE (lower(route_long_name) LIKE ? OR lower(origin_stop) LIKE ? OR lower(destination_stop) LIKE ?)
                      AND (lower(route_long_name) LIKE ? OR lower(origin_stop) LIKE ? OR lower(destination_stop) LIKE ?)
                    LIMIT 10
                    """,
                    (f"%{o.lower()}%", f"%{o.lower()}%", f"%{o.lower()}%",
                     f"%{d.lower()}%", f"%{d.lower()}%", f"%{d.lower()}%"),
                ).fetchall()
    except Exception:
        return None

    if not rows:
        return None
    r = rows[0]
    return {
        "route_id": r["route_id"],
        "agency": r["agency_code"] or r["agency_name"],
        "agency_name": r["agency_name"],
        "state": r["state"] or "",
        "route_short_name": r["route_short_name"] or "",
        "route_long_name": r["route_long_name"] or "",
        "origin_stop": r["origin_stop"] or "",
        "destination_stop": r["destination_stop"] or "",
        "source": r["source"] or "india_gtfs",
    }


def _nearest_bus_or_rail(place: dict[str, Any], limit_km: float = 20.0) -> dict[str, Any] | None:
    if not DB_PATH.exists():
        return None
    lat, lon = float(place["lat"]), float(place["lon"])
    dlat = limit_km / 111.0
    dlon = limit_km / 111.0
    sql = """
        SELECT place_id, name, category, latitude, longitude, state, district, source
        FROM places
        WHERE category IN ('bus_station','railway_station','bus_stop')
          AND latitude BETWEEN ? AND ?
          AND longitude BETWEEN ? AND ?
        LIMIT 400
    """
    with _db_connect() as conn:
        rows = conn.execute(sql, (lat - dlat, lat + dlat, lon - dlon, lon + dlon)).fetchall()
    best = None
    best_d = float("inf")
    for row in rows:
        d = _haversine_km(lat, lon, float(row["latitude"]), float(row["longitude"]))
        if d < best_d:
            best_d = d
            best = {
                "place_id": row["place_id"],
                "name": row["name"],
                "category": row["category"],
                "lat": float(row["latitude"]),
                "lon": float(row["longitude"]),
                "state": row["state"] or "",
                "district": row["district"] or "",
                "distance_km": round(d, 2),
            }
    if best and best["distance_km"] <= limit_km:
        return best
    return None


def _feeder_for_place(place: dict[str, Any]) -> dict[str, Any] | None:
    if not DB_PATH.exists():
        return None
    pid = place.get("place_id") or ""
    name = place.get("name") or ""
    with _db_connect() as conn:
        row = None
        if pid:
            row = conn.execute(
                """SELECT * FROM feeder_links WHERE source_place_id = ? LIMIT 1""", (pid,)
            ).fetchone()
        if row is None and name:
            row = conn.execute(
                """SELECT * FROM feeder_links WHERE lower(source_name)=lower(?) ORDER BY distance_km LIMIT 1""",
                (name,),
            ).fetchone()
    if not row:
        return None
    return {
        "source_name": row["source_name"],
        "source_category": row["source_category"],
        "target_place_id": row["target_place_id"],
        "target_name": row["target_name"],
        "target_category": row["target_category"],
        "distance_km": float(row["distance_km"]),
        "estimated_fare": int(row["estimated_fare"]),
        "estimated_minutes": float(row["estimated_minutes"]),
        "service_cutoff": row["service_cutoff"] or "19:30",
        "verified": bool(row["verified"]),
        "is_estimated": bool(row["is_estimated"]),
    }


_OSRM_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_OSRM_TTL_SECONDS = 600.0


def _osrm_cache_get(key: str) -> dict[str, Any] | None:
    entry = _OSRM_CACHE.get(key)
    if not entry:
        return None
    exp, val = entry
    if time.monotonic() > exp:
        _OSRM_CACHE.pop(key, None)
        return None
    return val


def _osrm_cache_set(key: str, val: dict[str, Any]) -> None:
    if len(_OSRM_CACHE) > 256:
        oldest = sorted(_OSRM_CACHE.items(), key=lambda kv: kv[1][0])[:64]
        for k, _ in oldest:
            _OSRM_CACHE.pop(k, None)
    _OSRM_CACHE[key] = (time.monotonic() + _OSRM_TTL_SECONDS, val)


def _osrm_route(points: list[tuple[float, float]]) -> dict[str, Any]:
    # points as (lat, lon). Returns combined geometry (no steps) in OSRM [lon, lat] order.
    if len(points) < 2:
        return {"geometry": {"type": "LineString", "coordinates": []}, "source": "none"}
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    cache_key = f"route:{coords}"
    cached = _osrm_cache_get(cache_key)
    if cached is not None:
        return cached
    url = f"http://router.project-osrm.org/route/v1/driving/{coords}"
    params = {"overview": "full", "geometries": "geojson"}
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        route = data["routes"][0]
        res = {
            "geometry": route["geometry"],
            "distance_km": round(route["distance"] / 1000.0, 2),
            "duration_mins": round(route["duration"] / 60.0, 1),
            "source": "osrm",
        }
        _osrm_cache_set(cache_key, res)
        return res
    except Exception:
        res = {
            "geometry": {
                "type": "LineString",
                "coordinates": [[lon, lat] for lat, lon in points],
            },
            "distance_km": 0.0,
            "duration_mins": 0.0,
            "source": "straight_line_fallback",
        }
        _osrm_cache_set(cache_key, res)
        return res


def _osrm_leg_route(
    from_lat: float, from_lon: float, to_lat: float, to_lon: float
) -> dict[str, Any]:
    """Fetch road-snapped geometry + turn-by-turn steps for a single leg (from->to).

    Returns dict with keys: geometry (GeoJSON LineString, [lon,lat] order),
    distance_km, duration_mins, steps (list of step dicts), source.
    """
    cache_key = f"leg:{from_lat:.4f},{from_lon:.4f}->{to_lat:.4f},{to_lon:.4f}"
    cached = _osrm_cache_get(cache_key)
    if cached is not None:
        return cached
    coords = f"{from_lon},{from_lat};{to_lon},{to_lat}"
    url = f"http://router.project-osrm.org/route/v1/driving/{coords}"
    params = {"overview": "full", "geometries": "geojson", "steps": "true"}
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        if data.get("code") != "Ok" or not data.get("routes"):
            raise ValueError("OSRM returned no route")
        route = data["routes"][0]
        raw_coords = (route.get("geometry") or {}).get("coordinates") or []
        geometry = {
            "type": "LineString",
            "coordinates": [[round(lon, 6), round(lat, 6)] for lon, lat in raw_coords],
        }
        steps: list[dict[str, Any]] = []
        for leg in route.get("legs", []):
            for step in leg.get("steps", []):
                maneuver = step.get("maneuver") or {}
                mtype = maneuver.get("type", "")
                modifier = maneuver.get("modifier", "") or ""
                name = step.get("name") or ""
                instruction = _osrm_instruction(step)
                steps.append(
                    {
                        "instruction": instruction,
                        "distance_m": round(float(step.get("distance", 0.0)), 1),
                        "duration_s": round(float(step.get("duration", 0.0)), 1),
                        "maneuver_type": mtype,
                        "modifier": modifier,
                        "road_name": name,
                    }
                )
        res = {
            "geometry": geometry,
            "distance_km": round(route.get("distance", 0.0) / 1000.0, 2),
            "duration_mins": round(route.get("duration", 0.0) / 60.0, 1),
            "steps": steps,
            "source": "osrm",
        }
        _osrm_cache_set(cache_key, res)
        return res
    except Exception:
        # Straight-line * tortuosity fallback.
        dist_km = estimate_road_distance_km(from_lat, from_lon, to_lat, to_lon)
        res = {
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [round(from_lon, 6), round(from_lat, 6)],
                    [round(to_lon, 6), round(to_lat, 6)],
                ],
            },
            "distance_km": dist_km,
            "duration_mins": round(dist_km / 32.0 * 60.0, 1),
            "steps": [],
            "source": "haversine_tortuosity_fallback",
        }
        _osrm_cache_set(cache_key, res)
        return res


def find_intermediate_stops(
    geometry_coords: list[list[float]],
    origin: dict[str, Any],
    destination: dict[str, Any],
    max_corridor_km: float = 0.35,
    max_stops: int = 15,
) -> list[dict[str, Any]]:
    """Query india_places.db for real bus/rail stops within 350m of the OSRM route geometry."""
    if not DB_PATH.exists() or not geometry_coords or len(geometry_coords) < 2:
        return []

    # geometry_coords are [lon, lat]
    # Sample polyline points roughly every 0.35 km and compute cumulative distance along route.
    sampled: list[tuple[float, float, float]] = []  # (lat, lon, cum_km)
    cum_km = 0.0
    last_lat, last_lon = float(geometry_coords[0][1]), float(geometry_coords[0][0])
    sampled.append((last_lat, last_lon, 0.0))
    since_sample = 0.0
    min_lat = max_lat = last_lat
    min_lon = max_lon = last_lon

    for pt in geometry_coords[1:]:
        lon, lat = float(pt[0]), float(pt[1])
        step_km = _haversine_km(last_lat, last_lon, lat, lon)
        cum_km += step_km
        since_sample += step_km
        if lat < min_lat:
            min_lat = lat
        if lat > max_lat:
            max_lat = lat
        if lon < min_lon:
            min_lon = lon
        if lon > max_lon:
            max_lon = lon
        if since_sample >= 0.35:
            sampled.append((lat, lon, cum_km))
            since_sample = 0.0
        last_lat, last_lon = lat, lon

    if sampled[-1][0] != last_lat or sampled[-1][1] != last_lon:
        sampled.append((last_lat, last_lon, cum_km))

    pad_deg = (max_corridor_km + 0.2) / 111.32
    try:
        with _db_connect() as conn:
            rows = conn.execute(
                """
                SELECT place_id, name, category, latitude, longitude, source
                FROM places
                WHERE latitude BETWEEN ? AND ?
                  AND longitude BETWEEN ? AND ?
                  AND category IN ('bus_station', 'railway_station', 'bus_stop')
                LIMIT 1000
                """,
                (min_lat - pad_deg, max_lat + pad_deg, min_lon - pad_deg, max_lon + pad_deg),
            ).fetchall()
    except Exception:
        return []

    o_name = (origin.get("name") or "").strip().lower()
    d_name = (destination.get("name") or "").strip().lower()
    o_lat, o_lon = float(origin["lat"]), float(origin["lon"])
    d_lat, d_lon = float(destination["lat"]), float(destination["lon"])

    candidates: list[dict[str, Any]] = []
    for r in rows:
        slat, slon = float(r["latitude"]), float(r["longitude"])
        sname = (r["name"] or "").strip()
        if not sname or sname.lower() in (o_name, d_name):
            continue
        if _haversine_km(o_lat, o_lon, slat, slon) < 0.3 or _haversine_km(d_lat, d_lon, slat, slon) < 0.3:
            continue

        best_corridor_dist = float("inf")
        best_cum_km = 0.0
        for p_lat, p_lon, p_cum in sampled:
            d = _haversine_km(p_lat, p_lon, slat, slon)
            if d < best_corridor_dist:
                best_corridor_dist = d
                best_cum_km = p_cum

        if best_corridor_dist <= max_corridor_km:
            candidates.append({
                "place_id": r["place_id"],
                "stop_name": sname,
                "category": r["category"],
                "lat": round(slat, 6),
                "lon": round(slon, 6),
                "distance_from_start_km": round(best_cum_km, 2),
                "corridor_offset_m": int(round(best_corridor_dist * 1000)),
                "source": r["source"],
            })

    # Sort by distance along the route and deduplicate stops within 500m or same name
    candidates.sort(key=lambda x: (x["distance_from_start_km"], 0 if x["category"] in ("bus_station", "railway_station") else 1))
    filtered: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for c in candidates:
        nl = c["stop_name"].lower()
        if nl in seen_names:
            continue
        if filtered and abs(c["distance_from_start_km"] - filtered[-1]["distance_from_start_km"]) < 0.6:
            # Keep major station if close
            if c["category"] in ("bus_station", "railway_station") and filtered[-1]["category"] == "bus_stop":
                filtered[-1] = c
                seen_names.add(nl)
            continue
        seen_names.add(nl)
        filtered.append(c)

    if len(filtered) > max_stops:
        # Evenly sample along the corridor to preserve start-to-end coverage
        step = len(filtered) / float(max_stops)
        filtered = [filtered[int(i * step)] for i in range(max_stops)]

    prev_km = 0.0
    for item in filtered:
        item["segment_distance_km"] = round(max(0.0, item["distance_from_start_km"] - prev_km), 2)
        prev_km = item["distance_from_start_km"]

    return filtered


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


def _format_time_mins(mins: float) -> str:
    mins = int(round(mins))
    h, m = divmod(mins, 60)
    if h <= 0:
        return f"{m} mins"
    return f"{h} hr {m} mins"


def _telugu_instruction(legs: list[dict[str, Any]], destination_name: str, total_fare: int, cutoff_warning: bool) -> str:
    if not legs:
        return f"{destination_name} కు మార్గ సమాచారం అందుబాటులో లేదు."
    parts: list[str] = []
    for i, leg in enumerate(legs, 1):
        mode = leg.get("mode")
        frm = leg.get("from", {}).get("name", "")
        to = leg.get("to", {}).get("name", "")
        fare = leg.get("fare_inr", 0)
        if mode == "rtc_bus":
            parts.append(f"{i}. {frm} నుండి {to} వరకు RTC బస్సు ఎక్కండి (₹{fare}).")
        elif mode == "shared_auto":
            parts.append(f"{i}. {to} వరకు షేర్డ్ ఆటో తీసుకోండి (₹{fare}).")
        elif mode == "walk":
            parts.append(f"{i}. {to} వరకు నడవండి.")
        else:
            parts.append(f"{i}. {frm} నుండి {to} వరకు వెళ్లండి.")
    msg = " ".join(parts) + f" మొత్తం ఛార్జీ సుమారు ₹{total_fare}."
    if cutoff_warning:
        msg += " గమనిక: సాయంత్రం 19:30 తర్వాత చివరి మైలు ఆటోలు దొరకకపోవచ్చు."
    return msg


def _english_summary(legs: list[dict[str, Any]], destination_name: str, total_fare: int) -> str:
    if not legs:
        return f"No route found to {destination_name}."
    parts = []
    for leg in legs:
        mode = leg.get("mode", "travel").replace("_", " ")
        parts.append(f"{mode} to {leg.get('to',{}).get('name','')}")
    return "Then ".join(parts) + f". Total fare about Rs {total_fare}."


def _route_from_curated(origin: dict[str, Any], destination: dict[str, Any]) -> dict[str, Any] | None:
    stops = load_stops()
    routes = load_routes()
    g = build_graph(stops, routes)
    if not g.nodes:
        return None

    o_stop, o_dist = _nearest_stop(origin, stops)
    d_stop, d_dist = _nearest_stop(destination, stops)
    if not o_stop or not d_stop:
        return None
    # Only trust curated graph when both ends are reasonably close to curated corridor.
    if o_dist > 20 or d_dist > 20:
        return None
    if o_stop["stop_id"] == d_stop["stop_id"]:
        return None

    try:
        path = nx.shortest_path(g, o_stop["stop_id"], d_stop["stop_id"], weight="weight")
    except Exception:
        return None

    pairs = list(zip(path, path[1:]))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(pairs))) as pool:
        leg_geos = list(pool.map(
            lambda uv: _osrm_leg_route(
                float(g.nodes[uv[0]]["lat"]), float(g.nodes[uv[0]]["lon"]),
                float(g.nodes[uv[1]]["lat"]), float(g.nodes[uv[1]]["lon"]),
            ),
            pairs,
        ))

    legs: list[dict[str, Any]] = []
    total_fare = 0
    total_mins = 0
    cutoff_warning = False
    for (u, v), leg_geo in zip(pairs, leg_geos):
        edge = g.edges[u, v]
        cutoff = edge.get("cutoff_time")
        after = _is_after_cutoff(cutoff)
        if after:
            cutoff_warning = True
        from_node = g.nodes[u]
        to_node = g.nodes[v]
        leg = {
            "mode": edge.get("mode", "bus"),
            "operator": edge.get("operator", ""),
            "route_name": edge.get("route_name", ""),
            "from": {"name": from_node["name"], "lat": from_node["lat"], "lon": from_node["lon"], "stop_id": u},
            "to": {"name": to_node["name"], "lat": to_node["lat"], "lon": to_node["lon"], "stop_id": v},
            "fare_inr": int(edge.get("fare_inr", 0)),
            "duration_mins": float(edge.get("duration_mins", 0)),
            "distance_km": float(edge.get("distance_km", 0)),
            "cutoff_time": cutoff,
            "after_cutoff": after,
            "notes": edge.get("notes", ""),
            "verified": bool(edge.get("verified", True)),
            # Per-leg road geometry (GeoJSON LineString, [lon, lat] order) for Leaflet polylines.
            "geometry": leg_geo.get("geometry"),
            "geometry_source": leg_geo.get("source"),
            "steps": leg_geo.get("steps", []),
        }
        legs.append(leg)
        total_fare += int(edge.get("fare_inr", 0))
        total_mins += float(edge.get("duration_mins", 0))

    def _access_leg(frm: dict[str, Any], to: dict[str, Any], dist_km: float) -> dict[str, Any]:
        is_walk = dist_km <= 0.4
        leg_geo = _osrm_leg_route(
            float(frm["lat"]), float(frm["lon"]),
            float(to["lat"]), float(to["lon"]),
        )
        dur = float(leg_geo.get("duration_mins") or (round(dist_km / (4.5 if is_walk else 22.0) * 60.0, 1)))
        return {
            "mode": "walk" if is_walk else "shared_auto",
            "operator": "Walk" if is_walk else "Local Shared Auto",
            "route_name": f"{frm['name']} → {to['name']}",
            "from": {"name": frm["name"], "lat": float(frm["lat"]), "lon": float(frm["lon"])},
            "to": {"name": to["name"], "lat": float(to["lat"]), "lon": float(to["lon"])},
            "fare_inr": 0 if is_walk else max(10, int(round(dist_km * 8 / 5.0) * 5)),
            "duration_mins": dur,
            "distance_km": round(float(leg_geo.get("distance_km") or dist_km), 2),
            "cutoff_time": None if is_walk else "19:30",
            "after_cutoff": False,
            "notes": "First/last mile from exact coordinate.",
            "verified": True,
            "geometry": leg_geo.get("geometry"),
            "geometry_source": leg_geo.get("source"),
            "steps": leg_geo.get("steps", []),
        }

    # Prepend exact first-mile leg if origin is > 50m from the boarding stop
    if o_dist > 0.05:
        first_leg = _access_leg(origin, o_stop, o_dist)
        legs.insert(0, first_leg)
        total_fare += int(first_leg["fare_inr"])
        total_mins += float(first_leg["duration_mins"])

    # Append exact last-mile leg if destination is > 50m from the alighting stop
    if d_dist > 0.05:
        last_leg = _access_leg(d_stop, destination, d_dist)
        legs.append(last_leg)
        total_fare += int(last_leg["fare_inr"])
        total_mins += float(last_leg["duration_mins"])

    points = [(legs[0]["from"]["lat"], legs[0]["from"]["lon"])] + [(l["to"]["lat"], l["to"]["lon"]) for l in legs]
    geometry = _osrm_route(points)
    # Ensure every leg has accurate distance_km from OSRM if missing
    for leg in legs:
        if not leg.get("distance_km"):
            frm, to = leg["from"], leg["to"]
            leg["distance_km"] = estimate_road_distance_km(float(frm["lat"]), float(frm["lon"]), float(to["lat"]), float(to["lon"]))
    fare_breakdown = build_fare_breakdown(legs)
    total_fare = fare_breakdown["total_estimated_fare_inr"]
    total_dist_km = round(sum(float(l.get("distance_km") or 0.0) for l in legs), 2)
    geo_coords = (geometry.get("geometry") or {}).get("coordinates") or []
    intermediate_stops = find_intermediate_stops(geo_coords, origin, destination)

    boarding_point = legs[0]["from"] if legs else {"name": origin["name"], "lat": origin["lat"], "lon": origin["lon"]}
    dropping_point = legs[-1]["to"] if legs else {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"]}
    transfer_hub = legs[0]["to"] if len(legs) > 1 else None

    response = {
        "status": "ok",
        "data_source": "curated_corridor+osrm",
        "origin": {"name": origin["name"], "lat": origin["lat"], "lon": origin["lon"], "resolved_from": origin.get("source")},
        "destination": {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"], "resolved_from": destination.get("source")},
        "nearest_origin_stop": {"name": o_stop["name"], "distance_km": round(o_dist, 2)},
        "nearest_destination_stop": {"name": d_stop["name"], "distance_km": round(d_dist, 2)},
        "boarding_point": boarding_point,
        "transfer_hub": transfer_hub,
        "dropping_point": dropping_point,
        "intermediate_stops": intermediate_stops,
        "legs": legs,
        "distance_km": total_dist_km,
        "total_fare_inr": total_fare,
        "fare_breakdown": fare_breakdown,
        "total_duration_mins": round(total_mins, 1),
        "total_duration_text": _format_time_mins(total_mins),
        "cutoff_warning": cutoff_warning,
        "geometry": geometry.get("geometry"),
        "geometry_source": geometry.get("source"),
        "spoken_instruction_te": _telugu_instruction(legs, destination["name"], total_fare, cutoff_warning),
        "spoken_instruction_en": _english_summary(legs, destination["name"], total_fare),
    }
    return response


def _route_from_db(origin: dict[str, Any], destination: dict[str, Any]) -> dict[str, Any]:
    # Try to anchor to nearest bus/rail if the resolved point is a village/college/temple etc.
    o_anchor = origin
    d_anchor = destination
    legs: list[dict[str, Any]] = []
    total_fare = 0
    total_mins = 0.0
    cutoff_warning = False
    notes: list[str] = []

    def maybe_add_feeder(place: dict[str, Any], to_anchor: bool) -> dict[str, Any]:
        nonlocal total_fare, total_mins, cutoff_warning
        feeder = _feeder_for_place(place)
        if feeder and feeder["distance_km"] >= 1.0:
            after = _is_after_cutoff(feeder.get("service_cutoff"))
            if after:
                cutoff_warning = True
            if to_anchor:
                frm = {"name": place["name"], "lat": place["lat"], "lon": place["lon"]}
                to = {"name": feeder["target_name"], "lat": place["lat"], "lon": place["lon"]}
                # We don't have target coords from feeder_links; approximate by keeping target name and leaving coords unresolved.
                # Better: look up target in places.
                target = _lookup_place_by_id(feeder.get("target_place_id")) or _lookup_place_by_name(feeder.get("target_name"))
                if target:
                    to = {"name": target["name"], "lat": target["lat"], "lon": target["lon"]}
                leg = {
                    "mode": "shared_auto",
                    "operator": "Local Shared Auto (estimated)",
                    "route_name": f"{place['name']} - {feeder['target_name']}",
                    "from": frm,
                    "to": to,
                    "fare_inr": feeder["estimated_fare"],
                    "duration_mins": feeder["estimated_minutes"],
                    "distance_km": feeder["distance_km"],
                    "cutoff_time": feeder.get("service_cutoff", "19:30"),
                    "after_cutoff": after,
                    "notes": "Estimated feeder link from india_places.db (community verification pending).",
                    "verified": False,
                    "is_estimated": True,
                }
                legs.append(leg)
                total_fare += feeder["estimated_fare"]
                total_mins += feeder["estimated_minutes"]
                return to
            else:
                target = _lookup_place_by_id(feeder.get("target_place_id")) or _lookup_place_by_name(feeder.get("target_name"))
                frm = {"name": feeder["target_name"], "lat": place["lat"], "lon": place["lon"]}
                if target:
                    frm = {"name": target["name"], "lat": target["lat"], "lon": target["lon"]}
                to = {"name": place["name"], "lat": place["lat"], "lon": place["lon"]}
                leg = {
                    "mode": "shared_auto",
                    "operator": "Local Shared Auto (estimated)",
                    "route_name": f"{feeder['target_name']} - {place['name']}",
                    "from": frm,
                    "to": to,
                    "fare_inr": feeder["estimated_fare"],
                    "duration_mins": feeder["estimated_minutes"],
                    "distance_km": feeder["distance_km"],
                    "cutoff_time": feeder.get("service_cutoff", "19:30"),
                    "after_cutoff": after,
                    "notes": "Estimated feeder link from india_places.db (community verification pending).",
                    "verified": False,
                    "is_estimated": True,
                }
                # appended later in reverse position; caller handles
                legs.append(leg)
                total_fare += feeder["estimated_fare"]
                total_mins += feeder["estimated_minutes"]
                return frm
        return {"name": place["name"], "lat": place["lat"], "lon": place["lon"]}

    # Origin feeder (if origin is not already a major stop)
    if origin.get("category") in {"village", "hamlet", "temple", "college", "locality"}:
        feeder = _feeder_for_place(origin)
        if feeder:
            after = _is_after_cutoff(feeder.get("service_cutoff"))
            if after:
                cutoff_warning = True
            target = _lookup_place_by_id(feeder.get("target_place_id")) or _lookup_place_by_name(feeder.get("target_name"))
            to = {"name": feeder["target_name"], "lat": (target or {}).get("lat", origin["lat"]), "lon": (target or {}).get("lon", origin["lon"])}
            legs.append({
                "mode": "shared_auto",
                "operator": "Local Shared Auto (estimated)",
                "route_name": f"{origin['name']} - {feeder['target_name']}",
                "from": {"name": origin["name"], "lat": origin["lat"], "lon": origin["lon"]},
                "to": to,
                "fare_inr": feeder["estimated_fare"],
                "duration_mins": feeder["estimated_minutes"],
                "distance_km": feeder["distance_km"],
                "cutoff_time": feeder.get("service_cutoff", "19:30"),
                "after_cutoff": after,
                "notes": "Estimated feeder link from india_places.db (community verification pending).",
                "verified": False,
                "is_estimated": True,
            })
            total_fare += feeder["estimated_fare"]
            total_mins += feeder["estimated_minutes"]
            o_anchor = to

    # Main leg: try RTC route match
    rtc = _route_match_in_db(o_anchor, destination) or _route_match_in_db(origin, destination)
    if rtc:
        dist_km = _haversine_km(float(o_anchor["lat"]), float(o_anchor["lon"]), float(destination["lat"]), float(destination["lon"]))
        fare = max(10, int(round(dist_km * 1.6 / 5.0) * 5))  # rough estimate when fare unknown
        dur = max(15.0, dist_km / 35.0 * 60.0)
        legs.append({
            "mode": "rtc_bus",
            "operator": rtc.get("agency") or "State RTC",
            "route_name": rtc.get("route_long_name") or rtc.get("route_short_name") or "RTC route",
            "from": {"name": o_anchor["name"], "lat": o_anchor["lat"], "lon": o_anchor["lon"]},
            "to": {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"]},
            "fare_inr": fare,
            "duration_mins": round(dur, 1),
            "distance_km": round(dist_km, 1),
            "cutoff_time": "20:00",
            "after_cutoff": _is_after_cutoff("20:00"),
            "notes": f"Matched RTC route from india_places.db ({rtc.get('agency_name','')}, {rtc.get('state','')}). Fare/time are estimates.",
            "verified": False,
            "is_estimated": True,
            "rtc_match": rtc,
        })
        total_fare += fare
        total_mins += dur
        d_anchor = {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"]}
    else:
        # No exact route row: bridge via nearest bus/rail anchors when available.
        o_hub = _nearest_bus_or_rail(o_anchor, limit_km=25.0)
        d_hub = _nearest_bus_or_rail(destination, limit_km=25.0)
        bridged = False
        if o_hub and d_hub and o_hub["place_id"] != d_hub["place_id"]:
            # anchor->origin hub (if different)
            d0 = _haversine_km(float(o_anchor["lat"]), float(o_anchor["lon"]), o_hub["lat"], o_hub["lon"])
            if d0 > 1.0:
                fare0 = max(10, int(round(d0 * 2.0 / 5.0) * 5))
                dur0 = max(5.0, d0 / 25.0 * 60.0)
                legs.append({
                    "mode": "shared_auto",
                    "operator": "Local connector (estimated)",
                    "route_name": f"{o_anchor['name']} - {o_hub['name']}",
                    "from": {"name": o_anchor["name"], "lat": o_anchor["lat"], "lon": o_anchor["lon"]},
                    "to": {"name": o_hub["name"], "lat": o_hub["lat"], "lon": o_hub["lon"]},
                    "fare_inr": fare0, "duration_mins": round(dur0,1), "distance_km": round(d0,1),
                    "cutoff_time": "19:30", "after_cutoff": _is_after_cutoff("19:30"),
                    "notes": "Estimated connector to nearest bus/rail hub.", "verified": False, "is_estimated": True,
                })
                total_fare += fare0; total_mins += dur0
                cutoff_warning = cutoff_warning or _is_after_cutoff("19:30")

            d1 = _haversine_km(o_hub["lat"], o_hub["lon"], d_hub["lat"], d_hub["lon"])
            if d1 > 1.0:
                fare1 = max(10, int(round(d1 * 1.6 / 5.0) * 5))
                dur1 = max(15.0, d1 / 35.0 * 60.0)
                legs.append({
                    "mode": "rtc_bus",
                    "operator": "State RTC (estimated)",
                    "route_name": f"{o_hub['name']} - {d_hub['name']}",
                    "from": {"name": o_hub["name"], "lat": o_hub["lat"], "lon": o_hub["lon"]},
                    "to": {"name": d_hub["name"], "lat": d_hub["lat"], "lon": d_hub["lon"]},
                    "fare_inr": fare1, "duration_mins": round(dur1,1), "distance_km": round(d1,1),
                    "cutoff_time": "20:00", "after_cutoff": _is_after_cutoff("20:00"),
                    "notes": "Estimated intercity bus connection between nearest hubs (no exact GTFS route row matched).",
                    "verified": False, "is_estimated": True,
                })
                total_fare += fare1; total_mins += dur1
                bridged = True

            d2 = _haversine_km(d_hub["lat"], d_hub["lon"], float(destination["lat"]), float(destination["lon"]))
            if d2 > 1.0:
                fare2 = max(10, int(round(d2 * 2.0 / 5.0) * 5))
                dur2 = max(5.0, d2 / 25.0 * 60.0)
                legs.append({
                    "mode": "shared_auto",
                    "operator": "Local last-mile (estimated)",
                    "route_name": f"{d_hub['name']} - {destination['name']}",
                    "from": {"name": d_hub["name"], "lat": d_hub["lat"], "lon": d_hub["lon"]},
                    "to": {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"]},
                    "fare_inr": fare2, "duration_mins": round(dur2,1), "distance_km": round(d2,1),
                    "cutoff_time": "19:30", "after_cutoff": _is_after_cutoff("19:30"),
                    "notes": "Estimated last-mile connector from nearest hub.", "verified": False, "is_estimated": True,
                })
                total_fare += fare2; total_mins += dur2
                cutoff_warning = cutoff_warning or _is_after_cutoff("19:30")
                bridged = True

        if not bridged:
            dist_km = _haversine_km(float(o_anchor["lat"]), float(o_anchor["lon"]), float(destination["lat"]), float(destination["lon"]))
            if dist_km > 1.0:
                dur = max(10.0, dist_km / 28.0 * 60.0)
                fare = max(10, int(round(dist_km * 2.0 / 5.0) * 5))
                legs.append({
                    "mode": "direct_road",
                    "operator": "Road estimate",
                    "route_name": f"{o_anchor['name']} - {destination['name']}",
                    "from": {"name": o_anchor["name"], "lat": o_anchor["lat"], "lon": o_anchor["lon"]},
                    "to": {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"]},
                    "fare_inr": fare,
                    "duration_mins": round(dur, 1),
                    "distance_km": round(dist_km, 1),
                    "cutoff_time": None,
                    "after_cutoff": False,
                    "notes": "No verified RTC/feeder match found in local DB; showing road distance estimate.",
                    "verified": False,
                    "is_estimated": True,
                })
                total_fare += fare
                total_mins += dur
                notes.append("No direct RTC route record matched in india_places.db; used road estimate.")

    # Enrich every leg with per-leg road-snapped geometry + turn-by-turn steps BEFORE fare calculation
    # so fares always use real OSRM road distance (or Haversine * 1.28 fallback).
    total_mins = 0.0
    for leg in legs:
        frm = leg.get("from", {})
        to = leg.get("to", {})
        leg_geo = _osrm_leg_route(
            float(frm.get("lat", 0)), float(frm.get("lon", 0)),
            float(to.get("lat", 0)), float(to.get("lon", 0)),
        )
        leg["geometry"] = leg_geo.get("geometry")
        leg["geometry_source"] = leg_geo.get("source")
        leg["steps"] = leg_geo.get("steps", [])
        real_dist_km = estimate_road_distance_km(
            float(frm.get("lat", 0)), float(frm.get("lon", 0)),
            float(to.get("lat", 0)), float(to.get("lon", 0)),
            osrm_distance_km=leg_geo.get("distance_km"),
        )
        leg["distance_km"] = real_dist_km
        # Adjust transit duration slightly for bus/shared-auto stops if OSRM car time is faster
        osrm_mins = float(leg_geo.get("duration_mins") or 0.0)
        if leg.get("mode") in ("rtc_bus", "bus"):
            leg["duration_mins"] = round(max(10.0, osrm_mins * 1.18 if osrm_mins > 0 else real_dist_km / 35.0 * 60.0), 1)
        elif leg.get("mode") == "shared_auto":
            leg["duration_mins"] = round(max(5.0, osrm_mins * 1.12 if osrm_mins > 0 else real_dist_km / 24.0 * 60.0), 1)
        else:
            leg["duration_mins"] = round(max(5.0, osrm_mins if osrm_mins > 0 else real_dist_km / 32.0 * 60.0), 1)
        total_mins += leg["duration_mins"]

    fare_breakdown = build_fare_breakdown(legs)
    total_fare = fare_breakdown["total_estimated_fare_inr"]
    total_dist_km = round(sum(float(l.get("distance_km") or 0.0) for l in legs), 2)

    points = []
    if legs:
        points.append((float(legs[0]["from"]["lat"]), float(legs[0]["from"]["lon"])))
        for leg in legs:
            points.append((float(leg["to"]["lat"]), float(leg["to"]["lon"])))
    else:
        points = [(float(origin["lat"]), float(origin["lon"])), (float(destination["lat"]), float(destination["lon"]))]
    geometry = _osrm_route(points)
    geo_coords = (geometry.get("geometry") or {}).get("coordinates") or []
    intermediate_stops = find_intermediate_stops(geo_coords, origin, destination)

    boarding_point = legs[0]["from"] if legs else {"name": origin["name"], "lat": origin["lat"], "lon": origin["lon"]}
    dropping_point = legs[-1]["to"] if legs else {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"]}
    transfer_hub = legs[0]["to"] if len(legs) > 1 else None

    cutoff_warning = cutoff_warning or any(l.get("after_cutoff") for l in legs)
    return {
        "status": "ok",
        "data_source": "india_places.db+osrm",
        "origin": {"name": origin["name"], "lat": origin["lat"], "lon": origin["lon"], "resolved_from": origin.get("source"), "category": origin.get("category")},
        "destination": {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"], "resolved_from": destination.get("source"), "category": destination.get("category")},
        "boarding_point": boarding_point,
        "transfer_hub": transfer_hub,
        "dropping_point": dropping_point,
        "intermediate_stops": intermediate_stops,
        "legs": legs,
        "distance_km": total_dist_km,
        "total_fare_inr": total_fare,
        "fare_breakdown": fare_breakdown,
        "total_duration_mins": round(total_mins, 1),
        "total_duration_text": _format_time_mins(total_mins),
        "cutoff_warning": cutoff_warning,
        "geometry": geometry.get("geometry"),
        "geometry_source": geometry.get("source"),
        "spoken_instruction_te": _telugu_instruction(legs, destination["name"], total_fare, cutoff_warning),
        "spoken_instruction_en": _english_summary(legs, destination["name"], total_fare),
        "notes": notes,
    }


def _lookup_place_by_id(place_id: str | None) -> dict[str, Any] | None:
    if not place_id or not DB_PATH.exists():
        return None
    with _db_connect() as conn:
        row = conn.execute(
            "SELECT place_id,name,category,latitude,longitude,state,district,source FROM places WHERE place_id=? LIMIT 1",
            (place_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "place_id": row["place_id"], "name": row["name"], "category": row["category"],
        "lat": float(row["latitude"]), "lon": float(row["longitude"]),
        "state": row["state"] or "", "district": row["district"] or "", "source": row["source"],
    }


def _lookup_place_by_name(name: str | None) -> dict[str, Any] | None:
    if not name or not DB_PATH.exists():
        return None
    with _db_connect() as conn:
        row = conn.execute(
            "SELECT place_id,name,category,latitude,longitude,state,district,source FROM places WHERE lower(name)=lower(?) LIMIT 1",
            (name,),
        ).fetchone()
    if not row:
        return None
    return {
        "place_id": row["place_id"], "name": row["name"], "category": row["category"],
        "lat": float(row["latitude"]), "lon": float(row["longitude"]),
        "state": row["state"] or "", "district": row["district"] or "", "source": row["source"],
    }


def plan_route(origin: dict[str, Any], destination: dict[str, Any]) -> dict[str, Any]:
    curated = _route_from_curated(origin, destination)
    if curated:
        return curated
    return _route_from_db(origin, destination)


def _build_direct_road_option(
    option_id: str,
    label: str,
    icon: str,
    mode: str,
    operator: str,
    origin: dict[str, Any],
    destination: dict[str, Any],
    leg_geo: dict[str, Any],
    intermediate_stops: list[dict[str, Any]],
    recommended: bool = True,
    note: str = "",
) -> dict[str, Any]:
    dist_km = estimate_road_distance_km(
        float(origin["lat"]), float(origin["lon"]),
        float(destination["lat"]), float(destination["lon"]),
        osrm_distance_km=leg_geo.get("distance_km"),
    )
    osrm_mins = float(leg_geo.get("duration_mins") or 0.0)
    if mode == "private_auto":
        dur_mins = round(max(6.0, osrm_mins * 1.15 if osrm_mins > 0 else dist_km / 24.0 * 60.0), 1)
    else:
        dur_mins = round(max(5.0, osrm_mins if osrm_mins > 0 else dist_km / 42.0 * 60.0), 1)

    leg = {
        "mode": mode,
        "operator": operator,
        "route_name": f"{origin['name']} → {destination['name']}",
        "from": {"name": origin["name"], "lat": origin["lat"], "lon": origin["lon"]},
        "to": {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"]},
        "fare_inr": 0,
        "duration_mins": dur_mins,
        "distance_km": dist_km,
        "cutoff_time": None,
        "after_cutoff": False,
        "notes": note or f"Direct road route via OSRM ({label}).",
        "verified": False,
        "is_estimated": True,
        "geometry": leg_geo.get("geometry"),
        "geometry_source": leg_geo.get("source"),
        "steps": leg_geo.get("steps", []),
    }
    legs = [leg]
    fare_breakdown = build_fare_breakdown(legs)
    total_fare = fare_breakdown["total_estimated_fare_inr"]
    return {
        "id": option_id,
        "label": label,
        "icon": icon,
        "recommended": recommended,
        "note": note,
        "boarding_point": leg["from"],
        "transfer_hub": None,
        "dropping_point": leg["to"],
        "intermediate_stops": intermediate_stops,
        "legs": legs,
        "distance_km": dist_km,
        "total_fare_inr": total_fare,
        "fare_breakdown": fare_breakdown,
        "total_duration_mins": dur_mins,
        "total_duration_text": _format_time_mins(dur_mins),
        "cutoff_warning": False,
        "geometry": leg_geo.get("geometry"),
        "geometry_source": leg_geo.get("source"),
        "spoken_instruction_te": (
            f"{origin['name']} నుండి {destination['name']} కు {label} లో వెళ్ళండి. "
            f"దూరం {dist_km} కి.మీ, అంచనా ఛార్జీ ₹{total_fare}, సమయం {dur_mins} నిమిషాలు."
        ),
        "spoken_instruction_en": (
            f"Take {label} from {origin['name']} to {destination['name']} "
            f"({dist_km} km, ~{dur_mins} mins, est. ₹{total_fare})."
        ),
    }


def find_best_route(
    origin: dict[str, Any],
    destination: dict[str, Any],
    route_mode: str = "transit",
) -> dict[str, Any]:
    """Multi-modal transit graph + multi-alternative route engine.

    Always returns up to 3 realistic alternatives:
      1. Public Transit (RTC Bus + Shared Auto)
      2. Private Auto-Rickshaw (Direct Road)
      3. Tourist Cab / Outstation Taxi (Fastest Highway)
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        fut_geo = pool.submit(
            _osrm_leg_route,
            float(origin["lat"]), float(origin["lon"]),
            float(destination["lat"]), float(destination["lon"]),
        )
        fut_plan = pool.submit(plan_route, origin, destination)
        direct_geo = fut_geo.result()
        transit_plan = fut_plan.result()
    direct_coords = (direct_geo.get("geometry") or {}).get("coordinates") or []
    direct_intermediate = find_intermediate_stops(direct_coords, origin, destination)
    direct_dist_km = estimate_road_distance_km(
        float(origin["lat"]), float(origin["lon"]),
        float(destination["lat"]), float(destination["lon"]),
        osrm_distance_km=direct_geo.get("distance_km"),
    )
    transit_option = {
        "id": "public_transit",
        "label": "Bus + Auto",
        "icon": "🚌",
        "recommended": True,
        "note": "Most economical public transit option",
        "boarding_point": transit_plan.get("boarding_point"),
        "transfer_hub": transit_plan.get("transfer_hub"),
        "dropping_point": transit_plan.get("dropping_point"),
        "intermediate_stops": transit_plan.get("intermediate_stops", []),
        "legs": transit_plan.get("legs", []),
        "distance_km": transit_plan.get("distance_km", direct_dist_km),
        "total_fare_inr": transit_plan.get("total_fare_inr", 0),
        "fare_breakdown": transit_plan.get("fare_breakdown"),
        "total_duration_mins": transit_plan.get("total_duration_mins", 0),
        "total_duration_text": transit_plan.get("total_duration_text", ""),
        "cutoff_warning": transit_plan.get("cutoff_warning", False),
        "geometry": transit_plan.get("geometry"),
        "geometry_source": transit_plan.get("geometry_source"),
        "spoken_instruction_te": transit_plan.get("spoken_instruction_te", ""),
        "spoken_instruction_en": transit_plan.get("spoken_instruction_en", ""),
    }

    auto_note = "Door-to-door metered auto" if direct_dist_km <= 35.0 else "Long-distance auto (cab recommended >35 km)"
    auto_option = _build_direct_road_option(
        option_id="private_auto",
        label="Private Auto",
        icon="🛺",
        mode="private_auto",
        operator="Private Auto-Rickshaw",
        origin=origin,
        destination=destination,
        leg_geo=direct_geo,
        intermediate_stops=direct_intermediate,
        recommended=direct_dist_km <= 35.0,
        note=auto_note,
    )

    cab_option = _build_direct_road_option(
        option_id="cab_taxi",
        label="Cab / Direct Road",
        icon="🚕",
        mode="cab_taxi",
        operator="Tourist Cab / Highway Direct",
        origin=origin,
        destination=destination,
        leg_geo=direct_geo,
        intermediate_stops=direct_intermediate,
        recommended=True,
        note="Fastest door-to-door highway route",
    )

    alternatives = [transit_option, auto_option, cab_option]
    primary = cab_option if route_mode == "driving" else transit_plan

    result = dict(primary)
    result["status"] = "ok"
    result["data_source"] = transit_plan.get("data_source", "india_places.db+osrm") if route_mode != "driving" else "osrm_driving"
    result["origin"] = {"name": origin["name"], "lat": origin["lat"], "lon": origin["lon"], "resolved_from": origin.get("source"), "category": origin.get("category")}
    result["destination"] = {"name": destination["name"], "lat": destination["lat"], "lon": destination["lon"], "resolved_from": destination.get("source"), "category": destination.get("category")}
    result["alternatives"] = alternatives
    return result


def geometry_for_places(origin: dict[str, Any], destination: dict[str, Any]) -> dict[str, Any]:
    return _osrm_route([(float(origin["lat"]), float(origin["lon"])), (float(destination["lat"]), float(destination["lon"]))])
