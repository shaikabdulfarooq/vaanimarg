#!/usr/bin/env python3
"""Build offline map assets for the VaaniMarg pilot corridor.

Outputs
-------
data/raw/corridor_roads.geojson   highway ways inside the pilot bbox
frontend/tiles/{z}/{x}/{y}.png    cached OpenStreetMap tiles (z11-14)
frontend/data/*.json             static copies for the offline demo frontend

Road source priority:
  1. local PBF via the `osmium` CLI (if installed)
  2. Overpass API fallback

Usage:
    python3 scripts/data_pipeline/07_build_map_assets.py
    python3 scripts/data_pipeline/07_build_map_assets.py --skip-tiles
    python3 scripts/data_pipeline/07_build_map_assets.py --force
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
RAW_DOWNLOADS = ROOT / "data" / "raw_downloads"
PBF_CANDIDATES = [
    RAW_DOWNLOADS / "southern-zone-latest.osm.pbf",
    RAW_DOWNLOADS / "india-latest.osm.pbf",
]
ROADS_OUT = RAW_DIR / "corridor_roads.geojson"
TILES_DIR = ROOT / "frontend" / "tiles"
FRONTEND_DATA = ROOT / "frontend" / "data"
GITIGNORE = ROOT / ".gitignore"

# Pilot corridor: Kakinada - Samalkot - Peddapuram - Surampalem - Rajahmundry
BBOX = {"min_lon": 81.75, "min_lat": 16.93, "max_lon": 82.28, "max_lat": 17.12}
HIGHWAYS = ("trunk", "primary", "secondary", "tertiary", "unclassified")
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
TILE_ZOOMS = (11, 12, 13, 14)
TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
TILE_DELAY_SECONDS = 0.15
USER_AGENT = "VaaniMarg-Hackathon/1.0"
MAX_ROADS_BYTES = 5 * 1024 * 1024
TILE_GITIGNORE_THRESHOLD = 20 * 1024 * 1024


def log(msg: str) -> None:
    print(f"[07_build_map_assets] {msg}", flush=True)


def in_bbox(lat: float, lon: float) -> bool:
    return (
        BBOX["min_lat"] <= lat <= BBOX["max_lat"]
        and BBOX["min_lon"] <= lon <= BBOX["max_lon"]
    )


def http_get(url: str, data: bytes | None = None, timeout: int = 120) -> bytes:
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ---------------------------------------------------------------------------
# Roads
# ---------------------------------------------------------------------------

def clip_and_simplify(coords: list[tuple[float, float]], decimals: int) -> list[list[list[float]]]:
    """Split a way at the bbox boundary; round + dedupe each kept segment."""
    segments: list[list[list[float]]] = []
    current: list[list[float]] = []
    for lat, lon in coords:
        if not in_bbox(lat, lon):
            if len(current) >= 2:
                segments.append(current)
            current = []
            continue
        pt = [round(lon, decimals), round(lat, decimals)]
        if current and current[-1] == pt:
            continue
        current.append(pt)
    if len(current) >= 2:
        segments.append(current)
    return segments


def roads_from_osmium(pbf: Path) -> list[dict[str, Any]]:
    osmium = shutil.which("osmium")
    if not osmium:
        return []
    with tempfile.TemporaryDirectory(prefix="vaanimarg_osm_") as tmp:
        filtered = Path(tmp) / "highways.osm.pbf"
        exported = Path(tmp) / "highways.geojson"
        subprocess.run(
            [
                osmium, "tags-filter", str(pbf),
                *(f"w/highway={h}" for h in HIGHWAYS),
                "-o", str(filtered), "--overwrite",
            ],
            check=True, capture_output=True,
        )
        subprocess.run(
            [osmium, "export", str(filtered), "-f", "geojson", "-o", str(exported), "--overwrite"],
            check=True, capture_output=True,
        )
        doc = json.loads(exported.read_text(encoding="utf-8"))

    features: list[dict[str, Any]] = []
    for feat in doc.get("features", []):
        geom = feat.get("geometry") or {}
        if geom.get("type") != "LineString":
            continue
        coords = [(lat, lon) for lon, lat in geom.get("coordinates", [])]
        props = feat.get("properties") or {}
        highway = props.get("highway")
        if highway not in HIGHWAYS:
            continue
        for seg in clip_and_simplify(coords, 5):
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "osm_id": props.get("@id") or props.get("osm_id") or "",
                        "highway": highway,
                        "name": props.get("name") or "",
                        "source": "osmium",
                    },
                    "geometry": {"type": "LineString", "coordinates": seg},
                }
            )
    return features


def roads_from_overpass() -> list[dict[str, Any]]:
    bbox = f"{BBOX['min_lat']},{BBOX['min_lon']},{BBOX['max_lat']},{BBOX['max_lon']}"
    regex = "|".join(HIGHWAYS)
    query = (
        "[out:json][timeout:120];"
        f'(way["highway"~"^({regex})$"]({bbox}););'
        "out geom tags;"
    )
    payload = urllib.parse.urlencode({"data": query}).encode()
    last_err: Exception | None = None
    raw = b""
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            log(f"querying Overpass: {endpoint}")
            raw = http_get(endpoint, data=payload)
            if raw:
                break
        except Exception as exc:  # noqa: BLE001 - fall through to next mirror
            last_err = exc
            log(f"Overpass mirror failed ({endpoint}): {exc}")
    if not raw:
        raise RuntimeError(f"Overpass request failed: {last_err}")

    doc = json.loads(raw)
    features: list[dict[str, Any]] = []
    for el in doc.get("elements", []):
        if el.get("type") != "way":
            continue
        tags = el.get("tags") or {}
        highway = tags.get("highway")
        if highway not in HIGHWAYS:
            continue
        coords = [(g["lat"], g["lon"]) for g in el.get("geometry") or []]
        for seg in clip_and_simplify(coords, 5):
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "osm_id": el.get("id"),
                        "highway": highway,
                        "name": tags.get("name") or "",
                        "source": "overpass",
                    },
                    "geometry": {"type": "LineString", "coordinates": seg},
                }
            )
    return features


def _collection(features: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "bbox": [BBOX["min_lon"], BBOX["min_lat"], BBOX["max_lon"], BBOX["max_lat"]],
        "features": features,
    }


def _dump_roads(features: list[dict[str, Any]], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(_collection(features), ensure_ascii=False, separators=(",", ":"))
    path.write_text(payload + "\n", encoding="utf-8")
    return path.stat().st_size


def build_roads() -> Path:
    features: list[dict[str, Any]] = []
    pbf = next((p for p in PBF_CANDIDATES if p.exists()), None)
    if pbf and shutil.which("osmium"):
        log(f"extracting highways from local PBF with osmium: {pbf}")
        try:
            features = roads_from_osmium(pbf)
        except Exception as exc:  # noqa: BLE001 - fall back to Overpass
            log(f"osmium extraction failed ({exc}); falling back to Overpass")
            features = []
    elif pbf:
        log("osmium not installed - using Overpass API instead")
    if not features:
        features = roads_from_overpass()

    size = _dump_roads(features, ROADS_OUT)
    if size > MAX_ROADS_BYTES:
        log(f"roads file {size / 1e6:.2f} MB > 5 MB, reducing precision to 4 decimals")
        for feat in features:
            feat["geometry"]["coordinates"] = [
                [round(x, 4) for x in pt] for pt in feat["geometry"]["coordinates"]
            ]
        size = _dump_roads(features, ROADS_OUT)
    if size > MAX_ROADS_BYTES:
        log(f"still {size / 1e6:.2f} MB, keeping only trunk/primary/secondary")
        features = [f for f in features if f["properties"]["highway"] in ("trunk", "primary", "secondary")]
        size = _dump_roads(features, ROADS_OUT)

    by_class: dict[str, int] = {}
    for feat in features:
        hw = feat["properties"]["highway"]
        by_class[hw] = by_class.get(hw, 0) + 1
    log(f"wrote {ROADS_OUT.relative_to(ROOT)}: {len(features)} segments, {size / 1024:.1f} KB, {by_class}")
    return ROADS_OUT


# ---------------------------------------------------------------------------
# Offline tiles
# ---------------------------------------------------------------------------

def deg2num(lat: float, lon: float, zoom: int) -> tuple[int, int]:
    n = 2**zoom
    x = int((lon + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def tile_ranges(zoom: int) -> tuple[range, range]:
    x0, y0 = deg2num(BBOX["max_lat"], BBOX["min_lon"], zoom)
    x1, y1 = deg2num(BBOX["min_lat"], BBOX["max_lon"], zoom)
    return range(min(x0, x1), max(x0, x1) + 1), range(min(y0, y1), max(y0, y1) + 1)


def download_tile(path: Path, zoom: int, x: int, y: int, force: bool) -> bool:
    if not force and path.exists() and path.stat().st_size > 100:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for attempt in range(4):
        url = TILE_URL.format(z=zoom, x=x, y=y)
        try:
            data = http_get(url, timeout=30)
            if not data.startswith(b"\x89PNG"):
                raise ValueError("response is not a PNG")
            path.write_bytes(data)
            return True
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            last_err = exc
            time.sleep(0.5 * (attempt + 1))
    log(f"tile {zoom}/{x}/{y} failed: {last_err}")
    return False


def dir_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def update_gitignore(include_tiles: bool) -> None:
    entry = "frontend/tiles/"
    lines = GITIGNORE.read_text(encoding="utf-8").splitlines() if GITIGNORE.exists() else []
    has = entry in lines
    if include_tiles and not has:
        lines.append(entry)
        GITIGNORE.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
        log(f"added {entry} to .gitignore (cache exceeds 20 MB)")
    elif not include_tiles and has:
        lines = [ln for ln in lines if ln != entry]
        GITIGNORE.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
        log(f"removed {entry} from .gitignore (cache stays in the demo bundle)")


def build_tiles(force: bool) -> None:
    TILES_DIR.mkdir(parents=True, exist_ok=True)
    planned = 0
    downloaded = 0
    failed = 0
    started = time.time()
    for zoom in TILE_ZOOMS:
        xs, ys = tile_ranges(zoom)
        count = len(xs) * len(ys)
        planned += count
        log(f"zoom {zoom}: {len(xs)} x {len(ys)} = {count} tiles")
        for x in xs:
            for y in ys:
                path = TILES_DIR / str(zoom) / str(x) / f"{y}.png"
                try:
                    if download_tile(path, zoom, x, y, force):
                        downloaded += 1
                        time.sleep(TILE_DELAY_SECONDS)  # polite rate limit
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    log(f"tile {zoom}/{x}/{y} error: {exc}")
    total = dir_size(TILES_DIR)
    log(
        f"tiles: {planned} planned, {downloaded} downloaded, {failed} failed, "
        f"{total / 1e6:.2f} MB in {time.time() - started:.1f}s"
    )
    update_gitignore(total > TILE_GITIGNORE_THRESHOLD)


# ---------------------------------------------------------------------------
# Frontend static copies
# ---------------------------------------------------------------------------

def copy_frontend_data() -> None:
    FRONTEND_DATA.mkdir(parents=True, exist_ok=True)
    sources = [
        ROADS_OUT,
        ROOT / "data" / "stops.json",
        ROOT / "data" / "routes.json",
        ROOT / "data" / "signals.json",
    ]
    for src in sources:
        if src.exists():
            shutil.copy2(src, FRONTEND_DATA / src.name)
            log(f"copied {src.relative_to(ROOT)} -> {(FRONTEND_DATA / src.name).relative_to(ROOT)}")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-roads", action="store_true", help="do not rebuild corridor_roads.geojson")
    parser.add_argument("--skip-tiles", action="store_true", help="do not download offline tiles")
    parser.add_argument("--force", action="store_true", help="re-download tiles that already exist")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.skip_roads:
        build_roads()
    if not args.skip_tiles:
        build_tiles(force=args.force)
    copy_frontend_data()
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
