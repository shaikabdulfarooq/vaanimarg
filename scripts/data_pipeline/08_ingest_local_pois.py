#!/usr/bin/env python3
"""Ingest local shops and amenities into india_places.db for the Godavari corridor.

Extracts OSM `shop` / `amenity` / bus-stop / railway nodes (and ways, using their
centre) inside the pilot bbox and upserts them into the `places` table with
`category = 'shop'` for shops and markets (plus hospital, temple, atm, college,
bus_stop, bus_station, railway_station and auto_stand for the other POIs).

Source priority:
  1. local PBF via the `osmium` CLI (if installed)
  2. Overpass API fallback

Usage:
    python3 scripts/data_pipeline/08_ingest_local_pois.py
    python3 scripts/data_pipeline/08_ingest_local_pois.py --dry-run
    python3 scripts/data_pipeline/08_ingest_local_pois.py --bbox 16.93,81.75,17.12,82.28
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "india_master" / "india_places.db"
RAW_DOWNLOADS = ROOT / "data" / "raw_downloads"
PBF_CANDIDATES = [
    RAW_DOWNLOADS / "southern-zone-latest.osm.pbf",
    RAW_DOWNLOADS / "india-latest.osm.pbf",
]
BBOX = {"min_lat": 16.93, "min_lon": 81.75, "max_lat": 17.12, "max_lon": 82.28}
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "VaaniMarg-Hackathon/1.0"
STATE_DEFAULT = "Andhra Pradesh"

AMENITY_CATEGORY = {
    "marketplace": "shop",
    "hospital": "hospital",
    "clinic": "hospital",
    "doctors": "hospital",
    "pharmacy": "hospital",
    "dentist": "hospital",
    "place_of_worship": "temple",
    "atm": "atm",
    "bank": "atm",
    "bureau_de_change": "atm",
    "bus_station": "bus_station",
    "taxi": "auto_stand",
    "college": "college",
    "university": "college",
    "school": "college",
}


def log(msg: str) -> None:
    print(f"[08_ingest_local_pois] {msg}", flush=True)


def bbox_str(bbox: dict[str, float]) -> str:
    return f"{bbox['min_lat']},{bbox['min_lon']},{bbox['max_lat']},{bbox['max_lon']}"


def categorize(tags: dict[str, str]) -> str | None:
    if tags.get("shop"):
        return "shop"
    if tags.get("amenity") in AMENITY_CATEGORY:
        return AMENITY_CATEGORY[tags["amenity"]]
    if tags.get("highway") == "bus_stop" or tags.get("public_transport") == "platform" and tags.get("bus") == "yes":
        return "bus_stop"
    if tags.get("railway") in ("station", "halt"):
        return "railway_station"
    return None


def display_name(tags: dict[str, str], category: str) -> tuple[str, str]:
    local = tags.get("name:te") or ""
    name = (
        tags.get("name")
        or tags.get("name:en")
        or tags.get("brand")
        or tags.get("operator")
        or ""
    ).strip()
    if not name:
        label = tags.get("shop") or tags.get("amenity") or category
        name = label.replace("_", " ").title()
    return name, local


def http_get(url: str, data: bytes | None = None, timeout: int = 240) -> bytes:
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_overpass(bbox: dict[str, float]) -> list[dict[str, Any]]:
    area = bbox_str(bbox)
    query = (
        "[out:json][timeout:180];"
        "("
        f'node["shop"]({area});'
        f'way["shop"]({area});'
        f'node["amenity"]({area});'
        f'way["amenity"]({area});'
        f'node["highway"="bus_stop"]({area});'
        f'node["railway"~"^(station|halt)$"]({area});'
        f'node["public_transport"="platform"]({area});'
        ");"
        "out center tags;"
    )
    payload = urllib.parse.urlencode({"data": query}).encode()
    last_err: Exception | None = None
    for attempt in range(3):
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                log(f"querying Overpass: {endpoint}")
                raw = http_get(endpoint, data=payload)
                doc = json.loads(raw)
                if doc.get("elements"):
                    return doc["elements"]
            except Exception as exc:  # noqa: BLE001 - try the next mirror
                last_err = exc
                log(f"Overpass mirror failed ({endpoint}): {exc}")
        if attempt < 2:
            wait = 10 * (attempt + 1)
            log(f"retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"Overpass request failed: {last_err}")


def fetch_pbf(pbf: Path, bbox: dict[str, float]) -> list[dict[str, Any]]:
    osmium = shutil.which("osmium")
    if not osmium:
        return []
    with tempfile.TemporaryDirectory(prefix="vaanimarg_poi_") as tmp:
        extracted = Path(tmp) / "pois.osm.pbf"
        exported = Path(tmp) / "pois.geojson"
        box = f"{bbox['min_lon']},{bbox['min_lat']},{bbox['max_lon']},{bbox['max_lat']}"
        subprocess.run(
            [
                osmium, "extract", "-b", box, str(pbf),
                "--strategy", "smart", "-o", str(extracted), "--overwrite",
            ],
            check=True, capture_output=True,
        )
        subprocess.run(
            [osmium, "export", str(extracted), "-f", "geojson", "-o", str(exported), "--overwrite"],
            check=True, capture_output=True,
        )
        doc = json.loads(exported.read_text(encoding="utf-8"))

    elements: list[dict[str, Any]] = []
    for feat in doc.get("features", []):
        props = feat.get("properties") or {}
        if not categorize(props):
            continue
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates")
        if not coords:
            continue
        if geom.get("type") == "Point":
            lon, lat = coords[0], coords[1]
        elif geom.get("type") in ("Polygon", "LineString"):
            ring = coords[0] if geom.get("type") == "Polygon" else coords
            lon = sum(p[0] for p in ring) / len(ring)
            lat = sum(p[1] for p in ring) / len(ring)
        else:
            continue
        el_type = "w" if feat.get("id", 0) < 0 or geom.get("type") != "Point" else "n"
        osm_id = abs(int(feat.get("id") or 0))
        elements.append(
            {
                "type": el_type,
                "id": osm_id,
                "lat": lat,
                "lon": lon,
                "tags": {k: str(v) for k, v in props.items() if v not in (None, "")},
            }
        )
    return elements


def element_point(el: dict[str, Any]) -> tuple[float, float] | None:
    if "lat" in el and "lon" in el:
        return float(el["lat"]), float(el["lon"])
    center = el.get("center") or {}
    if "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


def record_for(el: dict[str, Any]) -> dict[str, Any] | None:
    tags = el.get("tags") or {}
    category = categorize(tags)
    point = element_point(el)
    if not category or not point:
        return None
    lat, lon = point
    name, local = display_name(tags, category)
    el_type = "n" if el.get("type") == "node" else "w"
    return {
        "place_id": f"osm:{el_type}:{el['id']}",
        "name": name,
        "local_name": local,
        "category": category,
        "district": tags.get("addr:district") or "",
        "state": tags.get("addr:state") or STATE_DEFAULT,
        "pincode": tags.get("addr:postcode") or "",
        "latitude": round(lat, 7),
        "longitude": round(lon, 7),
        "source": "osm_overpass",
    }


def upsert(records: list[dict[str, Any]], dry_run: bool) -> tuple[int, int]:
    if dry_run:
        return 0, len(records)
    inserted = 0
    skipped = 0
    con = sqlite3.connect(str(DB_PATH))
    try:
        cur = con.cursor()
        for rec in records:
            cur.execute(
                """
                INSERT OR IGNORE INTO places
                    (place_id, name, local_name, category, district, state, pincode,
                     latitude, longitude, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec["place_id"], rec["name"], rec["local_name"], rec["category"],
                    rec["district"], rec["state"], rec["pincode"], rec["latitude"],
                    rec["longitude"], rec["source"],
                ),
            )
            if cur.rowcount:
                inserted += 1
            else:
                skipped += 1
        log("rebuilding places_fts index")
        cur.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")
        con.commit()
    finally:
        con.close()
    return inserted, skipped


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="fetch and categorise but do not write to the database")
    parser.add_argument("--bbox", default="", help="min_lat,min_lon,max_lat,max_lon (default: pilot corridor)")
    parser.add_argument("--input", default="", help="use a saved Overpass JSON response instead of querying live")
    args = parser.parse_args(list(argv) if argv is not None else None)

    bbox = dict(BBOX)
    if args.bbox:
        parts = [float(p) for p in args.bbox.split(",")]
        if len(parts) != 4:
            parser.error("--bbox expects min_lat,min_lon,max_lat,max_lon")
        bbox = {"min_lat": parts[0], "min_lon": parts[1], "max_lat": parts[2], "max_lon": parts[3]}
    if not DB_PATH.exists():
        log(f"database not found: {DB_PATH}")
        return 1

    elements: list[dict[str, Any]] = []
    pbf = next((p for p in PBF_CANDIDATES if p.exists()), None)
    if args.input:
        log(f"reading saved Overpass response: {args.input}")
        elements = json.loads(Path(args.input).read_text(encoding="utf-8")).get("elements", [])
    elif pbf and shutil.which("osmium"):
        log(f"extracting POIs from local PBF: {pbf}")
        try:
            elements = fetch_pbf(pbf, bbox)
        except Exception as exc:  # noqa: BLE001 - fall back to Overpass
            log(f"PBF extraction failed ({exc}); falling back to Overpass")
    if not elements:
        if pbf:
            log("osmium not installed - using Overpass API instead")
        elements = fetch_overpass(bbox)

    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for el in elements:
        rec = record_for(el)
        if rec and rec["place_id"] not in seen:
            seen.add(rec["place_id"])
            records.append(rec)

    by_category: dict[str, int] = {}
    for rec in records:
        by_category[rec["category"]] = by_category.get(rec["category"], 0) + 1
    log(f"{len(records)} candidate POIs in bbox: {by_category}")

    inserted, skipped = upsert(records, args.dry_run)
    log(f"done: {inserted} inserted, {skipped} already present" + (" (dry run)" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
