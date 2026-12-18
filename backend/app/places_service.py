from __future__ import annotations

import asyncio
import math
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

import httpx

from .router_engine import DATA_DIR, _haversine_km

DB_PATH = DATA_DIR / "india_master" / "india_places.db"
NOMINATIM_URL = os.getenv("NOMINATIM_REVERSE_URL", "https://nominatim.openstreetmap.org/reverse").strip()
OVERPASS_URL = os.getenv("OVERPASS_API_URL", "https://overpass-api.de/api/interpreter").strip()
OSRM_BASE = os.getenv("OSRM_BASE_URL", "http://router.project-osrm.org").rstrip("/")
WIKIMEDIA_API_URL = "https://commons.wikimedia.org/w/api.php"
MAPILLARY_GRAPH_URL = "https://graph.mapillary.com/images"
USER_AGENT = "VaaniMarg-Transit/1.0 (https://vaanimarg.local)"

# In-memory TTL cache (seconds) to respect Nominatim's 1 req/sec policy and avoid Overpass throttling.
_TTL_SECONDS = 900.0
_CACHE: dict[str, tuple[float, Any]] = {}

# Common Andhra Pradesh / Telangana city alias pairs for GTFS route matching.
_CITY_ALIASES: dict[str, list[str]] = {
    "rajahmundry": ["rajahmundry", "rajamahendravaram"],
    "rajamahendravaram": ["rajamahendravaram", "rajahmundry"],
    "vijayawada": ["vijayawada", "bezawada"],
    "visakhapatnam": ["visakhapatnam", "vizag", "waltair"],
    "samalkot": ["samalkot", "samalkota"],
    "kakinada": ["kakinada", "kakinada town"],
}


def _cache_get(key: str) -> Any | None:
    entry = _CACHE.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.monotonic() > expires_at:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any, ttl: float = _TTL_SECONDS) -> None:
    if len(_CACHE) > 512:
        # Evict oldest 100 entries
        oldest = sorted(_CACHE.items(), key=lambda kv: kv[1][0])[:100]
        for k, _ in oldest:
            _CACHE.pop(k, None)
    _CACHE[key] = (time.monotonic() + ttl, value)


def _db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _bbox(lat: float, lon: float, radius_km: float) -> tuple[float, float, float, float]:
    dlat = radius_km / 111.32
    dlon = radius_km / max(0.1, 111.32 * math.cos(math.radians(lat)))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon


def _format_distance(dist_km: float) -> str:
    if dist_km < 1.0:
        return f"{int(round(dist_km * 1000))} m"
    return f"{round(dist_km, 2)} km"


def _source_label(source: str | None) -> str:
    s = (source or "").lower()
    if "apsrtc" in s:
        return "APSRTC GTFS"
    if "gtfs" in s:
        return "India GTFS"
    if "osm" in s:
        return "OpenStreetMap"
    if "datameet" in s:
        return "DataMeet Railways"
    if "geonames" in s:
        return "GeoNames / India Post"
    return source or "OpenStreetMap + India GTFS"


def _lookup_stop_in_db(
    lat: float | None = None,
    lon: float | None = None,
    name: str | None = None,
    place_id: str | None = None,
) -> dict[str, Any] | None:
    if not DB_PATH.exists():
        return None
    try:
        with _db_connect() as conn:
            if place_id:
                row = conn.execute(
                    """
                    SELECT place_id, name, local_name, category, district, state, pincode, latitude, longitude, source
                    FROM places WHERE place_id = ? LIMIT 1
                    """,
                    (place_id,),
                ).fetchone()
                if row:
                    return dict(row)

            if lat is not None and lon is not None:
                min_lat, max_lat, min_lon, max_lon = _bbox(lat, lon, 0.8)
                rows = conn.execute(
                    """
                    SELECT place_id, name, local_name, category, district, state, pincode, latitude, longitude, source
                    FROM places
                    WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?
                    LIMIT 120
                    """,
                    (min_lat, max_lat, min_lon, max_lon),
                ).fetchall()
                if rows:
                    name_l = (name or "").strip().lower()
                    best_row = None
                    best_score = float("inf")
                    for r in rows:
                        d_km = _haversine_km(lat, lon, float(r["latitude"]), float(r["longitude"]))
                        r_name_l = (r["name"] or "").lower()
                        is_transit = r["category"] in ("bus_station", "railway_station", "bus_stop", "auto_stand")
                        if name_l and name_l not in r_name_l and r_name_l not in name_l:
                            # If caller gave an explicit name that doesn't match, only snap if very close (< 80m) and transit
                            if d_km > 0.08 or not is_transit:
                                continue
                        score = d_km - (0.05 if is_transit else 0.0)
                        if score < best_score:
                            best_score = score
                            best_row = r
                    if best_row:
                        return dict(best_row)

            if name:
                clean = " ".join(re.sub(r"[^\w\s]", " ", name).split())
                if clean:
                    tokens = [f'"{t}"*' for t in clean.split()[:4] if len(t) >= 2]
                    if tokens:
                        row = conn.execute(
                            """
                            SELECT p.place_id, p.name, p.local_name, p.category, p.district, p.state, p.pincode,
                                   p.latitude, p.longitude, p.source
                            FROM places_fts f
                            JOIN places p ON p.id = f.rowid
                            WHERE places_fts MATCH ?
                            LIMIT 1
                            """,
                            (" ".join(tokens),),
                        ).fetchone()
                        if row:
                            return dict(row)
    except Exception:
        return None
    return None


async def _reverse_geocode_nominatim(lat: float, lon: float) -> dict[str, Any] | None:
    cache_key = f"nom:{round(lat, 4)}:{round(lon, 4)}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    params = {
        "format": "jsonv2",
        "lat": f"{lat:.6f}",
        "lon": f"{lon:.6f}",
        "addressdetails": "1",
        "zoom": "18",
    }
    try:
        async with httpx.AsyncClient(timeout=5.5) as client:
            resp = await client.get(NOMINATIM_URL, params=params, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return None

    addr = data.get("address") or {}
    road = addr.get("road") or addr.get("pedestrian") or addr.get("footway") or ""
    locality = (
        addr.get("suburb")
        or addr.get("neighbourhood")
        or addr.get("village")
        or addr.get("town")
        or addr.get("city")
        or ""
    )
    mandal_district = addr.get("state_district") or addr.get("county") or ""
    state = addr.get("state") or ""
    postcode = addr.get("postcode") or ""
    display_name = data.get("display_name") or ""

    result = {
        "display_name": display_name,
        "street": road,
        "locality": locality,
        "district": mandal_district,
        "state": state,
        "pincode": postcode,
    }
    _cache_set(cache_key, result, ttl=_TTL_SECONDS)
    return result


async def _query_overpass_nearby(lat: float, lon: float, radius_m: int = 2200) -> dict[str, list[dict[str, Any]]]:
    cache_key = f"ovp:{round(lat, 3)}:{round(lon, 3)}:{radius_m}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    empty: dict[str, list[dict[str, Any]]] = {
        "tourist_attractions": [],
        "hospitals_and_medical": [],
        "hotels_and_stays": [],
        "restaurants_and_food": [],
    }
    query = f"""
    [out:json][timeout:8];
    (
      node(around:{radius_m},{lat:.5f},{lon:.5f})["tourism"~"attraction|museum|viewpoint|temple|monument|hotel|guest_house|hostel|motel"];
      node(around:{radius_m},{lat:.5f},{lon:.5f})["historic"];
      node(around:{radius_m},{lat:.5f},{lon:.5f})["leisure"="park"];
      node(around:{radius_m},{lat:.5f},{lon:.5f})["amenity"~"hospital|clinic|pharmacy|restaurant|cafe|fast_food|place_of_worship"];
    );
    out body 80;
    """
    try:
        async with httpx.AsyncClient(timeout=7.5) as client:
            resp = await client.post(
                OVERPASS_URL,
                data={"data": query},
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception:
        _cache_set(cache_key, empty, ttl=180.0)
        return empty

    seen: set[str] = set()
    for el in payload.get("elements") or []:
        tags = el.get("tags") or {}
        name = (tags.get("name") or tags.get("name:en") or "").strip()
        if not name:
            continue
        elat = el.get("lat")
        elon = el.get("lon")
        if elat is None or elon is None:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)

        dist_km = _haversine_km(lat, lon, float(elat), float(elon))
        item = {
            "place_id": f"osm-{el.get('id')}",
            "name": name,
            "lat": round(float(elat), 6),
            "lon": round(float(elon), 6),
            "distance_km": round(dist_km, 2),
            "distance_m": int(round(dist_km * 1000)),
            "distance_text": _format_distance(dist_km),
            "source": "OpenStreetMap Overpass",
        }
        tourism = tags.get("tourism", "")
        amenity = tags.get("amenity", "")
        historic = tags.get("historic", "")
        leisure = tags.get("leisure", "")

        if tourism in ("hotel", "guest_house", "hostel", "motel"):
            item["category"] = tourism
            empty["hotels_and_stays"].append(item)
        elif amenity in ("restaurant", "cafe", "fast_food"):
            item["category"] = amenity
            empty["restaurants_and_food"].append(item)
        elif amenity in ("hospital", "clinic", "pharmacy"):
            item["category"] = amenity
            empty["hospitals_and_medical"].append(item)
        elif tourism or historic or leisure == "park" or amenity == "place_of_worship":
            item["category"] = tourism or historic or leisure or "attraction"
            empty["tourist_attractions"].append(item)

    for bucket in empty.values():
        bucket.sort(key=lambda x: x["distance_m"])
        del bucket[10:]

    _cache_set(cache_key, empty, ttl=_TTL_SECONDS)
    return empty


def _query_db_nearby(lat: float, lon: float) -> dict[str, list[dict[str, Any]]]:
    buckets: dict[str, list[dict[str, Any]]] = {
        "tourist_attractions": [],
        "hospitals_and_medical": [],
        "hotels_and_stays": [],
        "restaurants_and_food": [],
        "connecting_stops": [],
    }
    if not DB_PATH.exists():
        return buckets

    min_lat, max_lat, min_lon, max_lon = _bbox(lat, lon, 2.5)
    try:
        with _db_connect() as conn:
            rows = conn.execute(
                """
                SELECT place_id, name, category, district, state, latitude, longitude, source
                FROM places
                WHERE latitude BETWEEN ? AND ?
                  AND longitude BETWEEN ? AND ?
                  AND category IN ('temple', 'hospital', 'bus_stop', 'bus_station', 'railway_station', 'auto_stand', 'marketplace', 'shop', 'college')
                LIMIT 400
                """,
                (min_lat, max_lat, min_lon, max_lon),
            ).fetchall()
    except Exception:
        return buckets

    seen_names: set[str] = set()
    for r in rows:
        rlat = float(r["latitude"])
        rlon = float(r["longitude"])
        dist_km = _haversine_km(lat, lon, rlat, rlon)
        if dist_km > 2.5 or dist_km < 0.015:
            continue
        name = (r["name"] or "").strip()
        if not name:
            continue
        dedup = f"{r['category']}:{name.lower()}"
        if dedup in seen_names:
            continue
        seen_names.add(dedup)

        item = {
            "place_id": r["place_id"],
            "name": name,
            "category": r["category"],
            "lat": round(rlat, 6),
            "lon": round(rlon, 6),
            "distance_km": round(dist_km, 2),
            "distance_m": int(round(dist_km * 1000)),
            "distance_text": _format_distance(dist_km),
            "walk_mins": max(1, int(round(dist_km / 4.5 * 60))),
            "source": _source_label(r["source"]),
        }

        cat = r["category"]
        if cat == "temple":
            buckets["tourist_attractions"].append(item)
        elif cat == "hospital":
            buckets["hospitals_and_medical"].append(item)
        elif cat in ("bus_stop", "bus_station", "railway_station", "auto_stand"):
            if dist_km <= 1.5:
                buckets["connecting_stops"].append(item)

    for k, arr in buckets.items():
        arr.sort(key=lambda x: x["distance_m"])
        buckets[k] = arr[:10]
    return buckets


def _query_connecting_rtc_routes(stop_name: str, locality: str = "", district: str = "") -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    tokens: list[str] = []
    for candidate in (stop_name, locality, district):
        if not candidate:
            continue
        # Strip generic suffixes to match GTFS route endpoints
        cleaned = re.sub(
            r"\b(rtc|complex|bus\s*stand|bus\s*station|bus\s*stop|railway\s*station|junction|stand|stop|mandal|district)\b",
            " ",
            candidate,
            flags=re.IGNORECASE,
        )
        for word in re.findall(r"[A-Za-z]{3,}", cleaned):
            wl = word.lower()
            if wl not in tokens:
                tokens.append(wl)
            for alias in _CITY_ALIASES.get(wl, []):
                if alias not in tokens:
                    tokens.append(alias)

    if not tokens:
        return []

    routes: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        with _db_connect() as conn:
            for tok in tokens[:4]:
                rows = conn.execute(
                    """
                    SELECT r.agency_code, r.agency_name, r.route_short_name, r.route_long_name,
                           r.origin_stop, r.destination_stop, r.state, r.source
                    FROM rtc_routes_fts f
                    JOIN rtc_routes r ON r.id = f.rowid
                    WHERE rtc_routes_fts MATCH ?
                    LIMIT 12
                    """,
                    (f'"{tok}"*',),
                ).fetchall()
                for r in rows:
                    key = f"{r['agency_code']}:{r['route_short_name']}:{r['origin_stop']}:{r['destination_stop']}"
                    if key in seen:
                        continue
                    seen.add(key)
                    routes.append({
                        "agency_code": r["agency_code"] or "RTC",
                        "agency_name": r["agency_name"] or r["agency_code"] or "State RTC",
                        "route_number": r["route_short_name"] or "Express",
                        "route_name": r["route_long_name"] or f"{r['origin_stop']} → {r['destination_stop']}",
                        "origin": r["origin_stop"] or "",
                        "destination": r["destination_stop"] or "",
                        "state": r["state"] or "",
                        "source": r["source"] or "india_gtfs",
                    })
                    if len(routes) >= 12:
                        return routes
    except Exception:
        return routes
    return routes


def _merge_nearby(primary: list[dict[str, Any]], fallback: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
    seen = {item["name"].strip().lower() for item in primary}
    merged = list(primary)
    for item in fallback:
        key = item["name"].strip().lower()
        if key not in seen:
            seen.add(key)
            merged.append(item)
    merged.sort(key=lambda x: x["distance_m"])
    return merged[:limit]


async def get_stop_details(
    lat: float | None = None,
    lon: float | None = None,
    name: str | None = None,
    place_id: str | None = None,
) -> dict[str, Any]:
    cache_key = f"stop_details:{place_id or ''}:{round(lat, 4) if lat is not None else ''}:{round(lon, 4) if lon is not None else ''}:{(name or '').lower().strip()}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    db_row = _lookup_stop_in_db(lat=lat, lon=lon, name=name, place_id=place_id)
    eff_lat = float(db_row["latitude"]) if db_row else lat
    eff_lon = float(db_row["longitude"]) if db_row else lon
    if eff_lat is None or eff_lon is None:
        return {"status": "not_found", "detail": "Stop coordinates or place_id could not be resolved."}

    eff_name = (name or (db_row["name"] if db_row else "") or "Selected Stop").strip()
    eff_category = (db_row["category"] if db_row else "place") or "place"
    eff_source = _source_label(db_row["source"] if db_row else None)

    # Run local SQLite lookup + external Nominatim/Overpass/Wikimedia enrichments concurrently
    db_nearby = _query_db_nearby(eff_lat, eff_lon)
    need_overpass = (
        len(db_nearby["hotels_and_stays"]) == 0
        or len(db_nearby["restaurants_and_food"]) < 2
        or len(db_nearby["tourist_attractions"]) < 2
        or len(db_nearby["hospitals_and_medical"]) < 2
    )

    async def _empty_ovp() -> dict[str, list[dict[str, Any]]]:
        return {}

    nom, ovp_nearby, photos, osm_tags = await asyncio.gather(
        _reverse_geocode_nominatim(eff_lat, eff_lon),
        _query_overpass_nearby(eff_lat, eff_lon) if need_overpass else _empty_ovp(),
        _fetch_wikimedia_photos(eff_lat, eff_lon, radius_m=800, limit=3),
        _fetch_osm_place_tags(eff_lat, eff_lon, eff_name),
    )

    tourist_attractions = _merge_nearby(db_nearby["tourist_attractions"], ovp_nearby.get("tourist_attractions", []))
    hospitals_and_medical = _merge_nearby(db_nearby["hospitals_and_medical"], ovp_nearby.get("hospitals_and_medical", []))
    hotels_and_stays = _merge_nearby(db_nearby["hotels_and_stays"], ovp_nearby.get("hotels_and_stays", []))
    restaurants_and_food = _merge_nearby(db_nearby["restaurants_and_food"], ovp_nearby.get("restaurants_and_food", []))
    connecting_stops = db_nearby["connecting_stops"]

    district = (nom or {}).get("district") or (db_row or {}).get("district") or ""
    locality = (nom or {}).get("locality") or ""
    state = (nom or {}).get("state") or (db_row or {}).get("state") or ""
    pincode = (nom or {}).get("pincode") or (db_row or {}).get("pincode") or ""
    street = (nom or {}).get("street") or ""
    formatted_address = (nom or {}).get("display_name") or ", ".join(p for p in [eff_name, locality, district, state, pincode] if p)

    connecting_routes = _query_connecting_rtc_routes(eff_name, locality=locality, district=district)

    data_sources = [eff_source]
    if nom:
        data_sources.append("Live Nominatim Address")
    if ovp_nearby and any(ovp_nearby.values()):
        data_sources.append("OpenStreetMap Overpass")

    result = {
        "status": "ok",
        "stop": {
            "place_id": (db_row or {}).get("place_id") or place_id or "",
            "name": eff_name,
            "local_name": (db_row or {}).get("local_name") or "",
            "category": eff_category,
            "lat": round(eff_lat, 6),
            "lon": round(eff_lon, 6),
            "address": formatted_address,
            "street": street,
            "locality": locality,
            "district": district,
            "state": state,
            "pincode": pincode,
            "photo_url": photos[0]["thumb"] if photos else None,
            "photo_attribution": photos[0].get("author") if photos else None,
            "opening_hours": osm_tags.get("opening_hours"),
            "phone": osm_tags.get("phone"),
            "website": osm_tags.get("website"),
        },
        "data_source": " + ".join(dict.fromkeys(data_sources)),
        "live_realtime_available": False,
        "realtime_note": "Live GPS bus arrival telemetry is not published by this operator; showing static GTFS & OpenStreetMap schedule data.",
        "nearby": {
            "tourist_attractions": tourist_attractions,
            "hospitals_and_medical": hospitals_and_medical,
            "hotels_and_stays": hotels_and_stays,
            "restaurants_and_food": restaurants_and_food,
            "connecting_stops": connecting_stops,
        },
        "connecting_routes": connecting_routes,
    }
    _cache_set(cache_key, result, ttl=_TTL_SECONDS)
    return result


async def _fetch_osm_place_tags(lat: float, lon: float, name: str) -> dict[str, str]:
    """Fetch genuine OSM tags (opening_hours, phone, website) if present within 80m. Never fabricates."""
    cache_key = f"osm_tags:{round(lat, 4)}:{round(lon, 4)}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    tags_out: dict[str, str] = {}
    query = f"""
    [out:json][timeout:5];
    (
      node(around:80,{lat:.5f},{lon:.5f})["opening_hours"];
      node(around:80,{lat:.5f},{lon:.5f})["phone"];
      node(around:80,{lat:.5f},{lon:.5f})["contact:phone"];
      node(around:80,{lat:.5f},{lon:.5f})["website"];
    );
    out body 5;
    """
    try:
        async with httpx.AsyncClient(timeout=4.5) as client:
            resp = await client.post(OVERPASS_URL, data={"data": query}, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            elements = (resp.json() or {}).get("elements") or []
            name_l = name.lower()
            for el in elements:
                t = el.get("tags") or {}
                el_name = (t.get("name") or "").lower()
                if el_name and name_l and el_name not in name_l and name_l not in el_name:
                    continue
                if t.get("opening_hours"):
                    tags_out["opening_hours"] = str(t["opening_hours"])
                if t.get("phone") or t.get("contact:phone"):
                    tags_out["phone"] = str(t.get("phone") or t.get("contact:phone"))
                if t.get("website") or t.get("contact:website"):
                    tags_out["website"] = str(t.get("website") or t.get("contact:website"))
                if tags_out:
                    break
    except Exception:
        pass
    _cache_set(cache_key, tags_out, ttl=_TTL_SECONDS)
    return tags_out


async def _fetch_wikimedia_photos(lat: float, lon: float, radius_m: int = 1000, limit: int = 12) -> list[dict[str, Any]]:
    cache_key = f"wiki:{round(lat, 3)}:{round(lon, 3)}:{radius_m}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    photos: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            r1 = await client.get(
                WIKIMEDIA_API_URL,
                params={
                    "action": "query",
                    "list": "geosearch",
                    "gscoord": f"{lat:.5f}|{lon:.5f}",
                    "gsradius": str(min(10000, max(100, radius_m))),
                    "gslimit": str(limit),
                    "gsnamespace": "6",
                    "format": "json",
                },
                headers={"User-Agent": USER_AGENT},
            )
            r1.raise_for_status()
            items = ((r1.json() or {}).get("query") or {}).get("geosearch") or []
            if not items:
                _cache_set(cache_key, [], ttl=300.0)
                return []
            titles = "|".join(i["title"] for i in items if i.get("title"))
            r2 = await client.get(
                WIKIMEDIA_API_URL,
                params={
                    "action": "query",
                    "titles": titles,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiurlwidth": "800",
                    "format": "json",
                },
                headers={"User-Agent": USER_AGENT},
            )
            r2.raise_for_status()
            pages = ((r2.json() or {}).get("query") or {}).get("pages") or {}
            geo_by_title = {i["title"]: i for i in items if i.get("title")}
            for pg in pages.values():
                ii = (pg.get("imageinfo") or [None])[0]
                if not ii:
                    continue
                title = pg.get("title", "")
                geo = geo_by_title.get(title, {})
                plat = float(geo.get("lat", lat))
                plon = float(geo.get("lon", lon))
                dist_km = _haversine_km(lat, lon, plat, plon)
                meta = ii.get("extmetadata") or {}
                author_raw = (meta.get("Artist") or {}).get("value") or "Wikimedia Commons"
                author = re.sub(r"<[^>]+>", "", str(author_raw)).strip()[:80]
                photos.append({
                    "id": f"wiki-{pg.get('pageid', title)}",
                    "title": title.replace("File:", ""),
                    "thumb": ii.get("thumburl") or ii.get("url"),
                    "url": ii.get("url"),
                    "lat": round(plat, 6),
                    "lon": round(plon, 6),
                    "distance_m": int(round(dist_km * 1000)),
                    "distance_text": _format_distance(dist_km),
                    "author": author,
                    "source": "Wikimedia Commons",
                })
        photos.sort(key=lambda x: x["distance_m"])
    except Exception:
        photos = []
    _cache_set(cache_key, photos, ttl=600.0)
    return photos


async def _fetch_mapillary_photos(lat: float, lon: float, radius_m: int = 400) -> list[dict[str, Any]]:
    token = os.getenv("MAPILLARY_ACCESS_TOKEN", "").strip()
    if not token:
        return []
    min_lat, max_lat, min_lon, max_lon = _bbox(lat, lon, max(0.2, radius_m / 1000.0))
    try:
        async with httpx.AsyncClient(timeout=5.5) as client:
            resp = await client.get(
                MAPILLARY_GRAPH_URL,
                params={
                    "access_token": token,
                    "fields": "id,thumb_1024_url,thumb_256_url,compass_angle,computed_geometry,captured_at",
                    "bbox": f"{min_lon:.5f},{min_lat:.5f},{max_lon:.5f},{max_lat:.5f}",
                    "limit": "12",
                },
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
            rows = (resp.json() or {}).get("data") or []
    except Exception:
        return []

    out: list[dict[str, Any]] = []
    for r in rows:
        coords = ((r.get("computed_geometry") or {}).get("coordinates")) or [lon, lat]
        plon, plat = float(coords[0]), float(coords[1])
        dist_km = _haversine_km(lat, lon, plat, plon)
        url = r.get("thumb_1024_url") or r.get("thumb_256_url")
        if not url:
            continue
        out.append({
            "id": f"mapillary-{r.get('id')}",
            "title": f"Street Capture ({round(r.get('compass_angle') or 0)}°)",
            "thumb": r.get("thumb_256_url") or url,
            "url": url,
            "lat": round(plat, 6),
            "lon": round(plon, 6),
            "distance_m": int(round(dist_km * 1000)),
            "distance_text": _format_distance(dist_km),
            "compass_angle": r.get("compass_angle"),
            "author": "Mapillary Contributor",
            "source": "Mapillary 360°",
        })
    out.sort(key=lambda x: x["distance_m"])
    return out


async def _osrm_street_step(lat: float, lon: float) -> dict[str, Any]:
    """Snap (lat, lon) to nearest OSRM road and compute 50m forward/backward street step coordinates."""
    fallback_step_deg = 50.0 / 111320.0
    result: dict[str, Any] = {
        "snapped_lat": round(lat, 6),
        "snapped_lon": round(lon, 6),
        "street_name": "",
        "forward": {"lat": round(lat + fallback_step_deg, 6), "lon": round(lon, 6)},
        "backward": {"lat": round(lat - fallback_step_deg, 6), "lon": round(lon, 6)},
    }
    try:
        async with httpx.AsyncClient(timeout=4.5) as client:
            r = await client.get(
                f"{OSRM_BASE}/nearest/v1/driving/{lon:.6f},{lat:.6f}",
                params={"number": "2"},
                headers={"User-Agent": USER_AGENT},
            )
            r.raise_for_status()
            wps = (r.json() or {}).get("waypoints") or []
            if wps:
                loc = wps[0].get("location") or [lon, lat]
                slon, slat = float(loc[0]), float(loc[1])
                result["snapped_lat"] = round(slat, 6)
                result["snapped_lon"] = round(slon, 6)
                result["street_name"] = wps[0].get("name") or ""
                # Probe a 120m road segment via OSRM route to get true street bearing
                probe_lat = slat + 0.0012
                probe_lon = slon + 0.0012
                rr = await client.get(
                    f"{OSRM_BASE}/route/v1/driving/{slon:.6f},{slat:.6f};{probe_lon:.6f},{probe_lat:.6f}",
                    params={"overview": "full", "geometries": "geojson"},
                    headers={"User-Agent": USER_AGENT},
                )
                if rr.status_code == 200:
                    coords = ((((rr.json() or {}).get("routes") or [{}])[0]).get("geometry") or {}).get("coordinates") or []
                    if len(coords) >= 2:
                        p0, p1 = coords[0], coords[1]
                        dlat = float(p1[1]) - float(p0[1])
                        dlon = float(p1[0]) - float(p0[0])
                        norm = math.hypot(dlat, dlon) or 1e-9
                        step_deg = 50.0 / 111320.0
                        ux, uy = (dlat / norm) * step_deg, (dlon / norm) * step_deg
                        result["forward"] = {"lat": round(slat + ux, 6), "lon": round(slon + uy, 6)}
                        result["backward"] = {"lat": round(slat - ux, 6), "lon": round(slon - uy, 6)}
    except Exception:
        pass
    return result


async def get_street_view(lat: float, lon: float, radius: int = 1000) -> dict[str, Any]:
    """Pan-India & global real street-level imagery + OSRM road-snapped navigation."""
    cache_key = f"sv:{round(lat, 4)}:{round(lon, 4)}:{radius}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    street = await _osrm_street_step(lat, lon)
    snapped_lat = street["snapped_lat"]
    snapped_lon = street["snapped_lon"]

    mapillary, wikimedia, nom = await asyncio.gather(
        _fetch_mapillary_photos(snapped_lat, snapped_lon, radius_m=radius),
        _fetch_wikimedia_photos(snapped_lat, snapped_lon, radius_m=max(radius, 1200), limit=12),
        _reverse_geocode_nominatim(snapped_lat, snapped_lon),
    )

    images = mapillary + wikimedia
    images.sort(key=lambda x: x["distance_m"])

    street_label = street["street_name"] or (nom or {}).get("street") or (nom or {}).get("locality") or "Road Segment"
    address = (nom or {}).get("display_name") or f"{snapped_lat:.5f}, {snapped_lon:.5f}"

    payload = {
        "status": "ok",
        "requested": {"lat": round(lat, 6), "lon": round(lon, 6)},
        "snapped": {"lat": snapped_lat, "lon": snapped_lon},
        "street_name": street_label,
        "address": address,
        "navigation": {
            "forward": street["forward"],
            "backward": street["backward"],
        },
        "sources_checked": [s for s in [
            "Mapillary Graph API" if os.getenv("MAPILLARY_ACCESS_TOKEN", "").strip() else None,
            "Wikimedia Commons Geosearch",
            "OSRM Nearest Street",
        ] if s],
        "has_imagery": len(images) > 0,
        "count": len(images),
        "images": images,
        "empty_message": (
            None
            if images
            else "No street-level imagery captured at this exact rural spot — try a nearby main road or town center."
        ),
    }
    _cache_set(cache_key, payload, ttl=600.0)
    return payload


def _grid_tile_key(prefix: str, min_lat: float, max_lat: float, min_lon: float, max_lon: float) -> str:
    """Round bbox bounds to 0.05-degree grid tiles for 15-minute Overpass caching."""
    def r05(v: float) -> str:
        return f"{round(v * 20.0) / 20.0:.2f}"
    return f"{prefix}:{r05(min_lat)}:{r05(max_lat)}:{r05(min_lon)}:{r05(max_lon)}"


async def fetch_overpass_signals_bbox(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], str]:
    """Query OpenStreetMap Overpass API for traffic signals, zebra crossings, and roundabouts
    with a 15-minute TTL cache keyed by 0.05-degree grid tiles. Never raises on rate-limit/timeout."""
    lat_span = max_lat - min_lat
    lon_span = max_lon - min_lon
    if lat_span <= 0 or lon_span <= 0 or lat_span > 0.65 or lon_span > 0.65:
        return [], [], [], "skipped_bbox_too_large"

    cache_key = _grid_tile_key("ovp_sig", min_lat, max_lat, min_lon, max_lon)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached["signals"], cached["crossings"], cached["roundabouts"], cached.get("status", "cached")

    query = f"""
    [out:json][timeout:15];
    (
      node["highway"="traffic_signals"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      node["crossing"="zebra"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
      way["junction"="roundabout"]({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});
    );
    out center 150;
    """
    signals: list[dict[str, Any]] = []
    crossings: list[dict[str, Any]] = []
    roundabouts: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    overpass_status = "ok"
    base_disclaimer = "Verified static OSM signal location (no live municipal timing feed connected)"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(OVERPASS_URL, data={"data": query}, headers={"User-Agent": USER_AGENT})
            if resp.status_code == 429:
                overpass_status = "rate_limited"
            else:
                resp.raise_for_status()
                elements = (resp.json() or {}).get("elements") or []
                for el in elements:
                    tags = el.get("tags") or {}
                    elat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
                    elon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
                    if elat is None or elon is None:
                        continue
                    raw_id = el.get("id")
                    hw = tags.get("highway", "")
                    junc = tags.get("junction", "")
                    crossing = tags.get("crossing", "")
                    road_name = (tags.get("name") or tags.get("name:en") or tags.get("crossing_ref") or "").strip()
                    lat_val = round(float(elat), 6)
                    lon_val = round(float(elon), 6)

                    if hw == "traffic_signals":
                        sig_id = f"OSM_SIG_{raw_id}"
                        if sig_id in seen_ids:
                            continue
                        seen_ids.add(sig_id)
                        signals.append({
                            "signal_id": sig_id,
                            "id": sig_id,
                            "name": road_name or "Traffic Signal Junction",
                            "category": "traffic_signal",
                            "infrastructure_type": "Verified OpenStreetMap Traffic Signal",
                            "latitude": lat_val,
                            "longitude": lon_val,
                            "lat": lat_val,
                            "lon": lon_val,
                            "status_type": "static_osm_location",
                            "preempt_radius_m": 400,
                            "disclaimer": base_disclaimer,
                            "status_note": base_disclaimer,
                            "source": "OpenStreetMap Overpass",
                        })
                    elif crossing == "zebra" or hw == "crossing":
                        eid = f"OSM_CRS_{raw_id}"
                        if eid in seen_ids:
                            continue
                        seen_ids.add(eid)
                        crossings.append({
                            "id": eid,
                            "signal_id": eid,
                            "name": road_name or "Zebra Crossing",
                            "category": "crossing",
                            "infrastructure_type": "Zebra Crossing",
                            "latitude": lat_val,
                            "longitude": lon_val,
                            "lat": lat_val,
                            "lon": lon_val,
                            "status_type": "static_osm_location",
                            "disclaimer": base_disclaimer,
                            "status_note": base_disclaimer,
                            "source": "OpenStreetMap Overpass",
                        })
                    elif junc == "roundabout":
                        eid = f"OSM_RND_{raw_id}"
                        if eid in seen_ids:
                            continue
                        seen_ids.add(eid)
                        roundabouts.append({
                            "id": eid,
                            "signal_id": eid,
                            "name": road_name or "Road Roundabout",
                            "category": "roundabout",
                            "infrastructure_type": "Roundabout",
                            "latitude": lat_val,
                            "longitude": lon_val,
                            "lat": lat_val,
                            "lon": lon_val,
                            "status_type": "static_osm_location",
                            "disclaimer": base_disclaimer,
                            "status_note": base_disclaimer,
                            "source": "OpenStreetMap Overpass",
                        })
    except Exception:
        overpass_status = "unavailable"

    if overpass_status == "ok":
        _cache_set(
            cache_key,
            {"signals": signals, "crossings": crossings, "roundabouts": roundabouts, "status": "ok"},
            ttl=_TTL_SECONDS,
        )
    return signals, crossings, roundabouts, overpass_status


async def get_infrastructure(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    zoom: int = 14,
) -> dict[str, Any]:
    """Nationwide real-world traffic signals, crossings & roundabouts from india_places.db + OSM Overpass."""
    tile_key = _grid_tile_key(f"infra:{zoom}", min_lat, max_lat, min_lon, max_lon)
    cached = _cache_get(tile_key)
    if cached is not None:
        return cached

    signals: list[dict[str, Any]] = []
    crossings: list[dict[str, Any]] = []
    roundabouts: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    base_disclaimer = "Verified static OSM signal location (no live municipal timing feed connected)"

    # 1. Local SQLite traffic signals in bbox
    if DB_PATH.exists():
        try:
            with _db_connect() as conn:
                for r in conn.execute(
                    """
                    SELECT place_id, name, category, district, state, latitude, longitude, source
                    FROM places
                    WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?
                      AND category = 'traffic_signal'
                    LIMIT 120
                    """,
                    (min_lat, max_lat, min_lon, max_lon),
                ).fetchall():
                    pid = r["place_id"]
                    seen_ids.add(pid)
                    lat_v = float(r["latitude"])
                    lon_v = float(r["longitude"])
                    signals.append({
                        "signal_id": pid,
                        "id": pid,
                        "name": r["name"] or "Traffic Signal Junction",
                        "category": "traffic_signal",
                        "infrastructure_type": "Verified OpenStreetMap Traffic Signal",
                        "latitude": lat_v,
                        "longitude": lon_v,
                        "lat": lat_v,
                        "lon": lon_v,
                        "district": r["district"] or "",
                        "state": r["state"] or "",
                        "status_type": "static_osm_location",
                        "preempt_radius_m": 400,
                        "disclaimer": base_disclaimer,
                        "status_note": base_disclaimer,
                        "source": r["source"] or "india_places.db",
                    })
        except Exception:
            pass

    # 2. Live Overpass query at zoom >= 12 (or when sparse) for pan-India coverage (15-min 0.05° tile cache)
    overpass_status = "skipped_low_zoom"
    if zoom >= 12 or len(signals) < 2:
        ovp_sigs, ovp_crs, ovp_rnd, overpass_status = await fetch_overpass_signals_bbox(
            min_lat, max_lat, min_lon, max_lon
        )
        for s in ovp_sigs:
            if s["id"] not in seen_ids:
                seen_ids.add(s["id"])
                signals.append(s)
        for c in ovp_crs:
            if c["id"] not in seen_ids:
                seen_ids.add(c["id"])
                crossings.append(c)
        for rb in ovp_rnd:
            if rb["id"] not in seen_ids:
                seen_ids.add(rb["id"])
                roundabouts.append(rb)

    total = len(signals) + len(crossings) + len(roundabouts)
    source_label = (
        "india_places.db+overpass"
        if overpass_status == "ok" and any(s.get("source") != "OpenStreetMap Overpass" for s in signals)
        else ("OpenStreetMap Overpass" if overpass_status == "ok" else "india_places.db")
    )
    payload = {
        "status": "ok",
        "zoom": zoom,
        "source": source_label,
        "overpass_status": overpass_status,
        "signals": signals[:150],
        "crossings": crossings[:80],
        "roundabouts": roundabouts[:60],
        "count": total,
        "empty_message": (
            "No mapped traffic signals in OpenStreetMap for this rural area"
            if (zoom >= 13 and total == 0)
            else ("Zoom in (level 12+) to inspect traffic signals & crossings" if zoom < 12 and total == 0 else None)
        ),
    }
    _cache_set(tile_key, payload, ttl=_TTL_SECONDS)
    return payload


_OVERPASS_CAT_FILTERS: dict[str, list[str]] = {
    "tourist_attractions": ['["tourism"~"attraction|museum|viewpoint|monument|heritage|zoo"]', '["historic"]'],
    "restaurants": ['["amenity"="restaurant"]'],
    "hotels": ['["tourism"~"hotel|guest_house|hostel|motel|resort"]'],
    "cafes": ['["amenity"~"cafe|coffee_shop|bakery"]'],
    "shopping_malls": ['["shop"~"mall|department_store|supermarket"]'],
    "hospitals": ['["amenity"~"hospital|clinic|doctors"]'],
    "temples": ['["amenity"="place_of_worship"]'],
    "parks": ['["leisure"~"park|garden|nature_reserve"]'],
    "transportation": ['["highway"="bus_stop"]', '["amenity"="bus_station"]', '["railway"="station"]'],
    "entertainment": ['["amenity"~"cinema|theatre|arts_centre|nightclub"]', '["leisure"~"amusement_arcade|water_park|stadium"]'],
    "educational": ['["amenity"~"university|college|school"]'],
}


async def query_overpass_category_pois(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    category_key: str,
    limit: int = 80,
) -> list[dict[str, Any]]:
    """Live Overpass fallback for categories sparse or absent in SQLite when zoomed into a city."""
    if (max_lat - min_lat) > 0.35 or (max_lon - min_lon) > 0.35:
        return []
    filters = _OVERPASS_CAT_FILTERS.get(category_key)
    if not filters:
        return []
    cache_key = f"ovp_cat:{category_key}:{round(min_lat, 2)}:{round(max_lat, 2)}:{round(min_lon, 2)}:{round(max_lon, 2)}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    clauses = "\n".join(
        f'node{f}({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});\n'
        f'way{f}({min_lat:.5f},{min_lon:.5f},{max_lat:.5f},{max_lon:.5f});'
        for f in filters
    )
    query = f"[out:json][timeout:8];\n(\n{clauses}\n);\nout center {limit};"
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        async with httpx.AsyncClient(timeout=8.5) as client:
            resp = await client.post(OVERPASS_URL, data={"data": query}, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            elements = (resp.json() or {}).get("elements") or []
        for el in elements:
            tags = el.get("tags") or {}
            name = (tags.get("name") or tags.get("name:en") or "").strip()
            if not name:
                continue
            elat = el.get("lat") or (el.get("center") or {}).get("lat")
            elon = el.get("lon") or (el.get("center") or {}).get("lon")
            if elat is None or elon is None:
                continue
            nl = name.lower()
            if nl in seen:
                continue
            seen.add(nl)
            items.append({
                "place_id": f"osm-{el.get('type','n')}-{el.get('id')}",
                "name": name,
                "local_name": tags.get("name:te") or "",
                "category": category_key,
                "district": tags.get("addr:district") or tags.get("addr:city") or "",
                "state": tags.get("addr:state") or "",
                "lat": round(float(elat), 6),
                "lon": round(float(elon), 6),
                "source": "overpass_live",
                "opening_hours": tags.get("opening_hours"),
                "phone": tags.get("phone") or tags.get("contact:phone"),
                "website": tags.get("website"),
            })
    except Exception:
        items = []
    _cache_set(cache_key, items, ttl=_TTL_SECONDS)
    return items

