from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz, process

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

if load_dotenv:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from .router_engine import DATA_DIR

DB_PATH = DATA_DIR / "india_master" / "india_places.db"
STOPS_PATH = DATA_DIR / "stops.json"

NOISE_RE = re.compile(
    r"\b(ela|yela|eppadi|how|to|go|vellali|velthanu|reach|cheppu|please|nundi|undi|from|ki|ku|to|"
    r"se|tak|kaise|jaye|jaana|jana|hai|mujhe|lo|daggara|near|station|stand|bus|railway|college|"
    r"gate|route|meeku|naku|oka|the|a|an|junction|complex)\b|"
    r"(?:मुझे|से|तक|को|जाना|है|कैसे|जायें|बस|स्टैंड|जंक्शन|रेलवे|स्टेशन|सरकारी|अस्पताल|ఆసుపత్రి)",
    re.IGNORECASE,
)
SPLIT_RE = re.compile(r"\s+(?:nundi|undi|from|to|ki|ku|se|से|tak|तक|->|→|=>)\s+|,|/|\|", re.IGNORECASE)

_SCRIPT_PLACE_ALIASES: dict[str, str] = {
    "సామర్లకోట": "samalkot",
    "పెద్దాపురం": "peddapuram",
    "సూరంపాలెం": "surampalem",
    "ఆదిత్య": "aditya",
    "రంగంపేట": "rangampeta",
    "కాకినాడ": "kakinada",
    "రాజమండ్రి": "rajahmundry",
    "బిక్కవోలు": "bikkavolu",
    "మండపేట": "mandapeta",
    "పిఠాపురం": "pithapuram",
    "జగ్గంపేట": "jaggampeta",
    "జిజిహెచ్": "ggh",
    "समलकोट": "samalkot",
    "आदित्य": "aditya",
    "काकीनाडा": "kakinada",
    "पेद्दापुरम": "peddapuram",
    "राजमुंदरी": "rajahmundry",
    "रंगमपेटा": "rangampeta",
    "बिक्कावोलु": "bikkavolu",
    "मंडपेटा": "mandapeta",
    "पिठापुरम": "pithapuram",
    "जग्गमपेटा": "jaggampeta",
    "सूरमपालेम": "surampalem",
}


@dataclass
class ResolvedPlace:
    name: str
    lat: float
    lon: float
    kind: str
    source: str
    place_id: str = ""
    district: str = ""
    state: str = ""
    category: str = ""
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "lat": self.lat,
            "lon": self.lon,
            "kind": self.kind,
            "source": self.source,
            "place_id": self.place_id,
            "district": self.district,
            "state": self.state,
            "category": self.category,
            "score": round(float(self.score), 2),
        }


def _load_stops() -> list[dict[str, Any]]:
    if not STOPS_PATH.exists():
        return []
    return json.loads(STOPS_PATH.read_text(encoding="utf-8"))


def normalize_query(text: str) -> str:
    text = text.strip().lower()
    for src, dst in _SCRIPT_PLACE_ALIASES.items():
        if src in text:
            text = text.replace(src, f" {dst} ")
    text = re.sub(r"[^\w\s\u0900-\u097F\u0C00-\u0C7F-]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_place_text(text: str) -> str:
    cleaned = normalize_query(text)
    cleaned = NOISE_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -")
    return cleaned or normalize_query(text)


def split_utterance(utterance: str) -> tuple[str | None, str | None]:
    raw = utterance.strip()
    parts = [p.strip() for p in SPLIT_RE.split(raw) if p.strip()]
    # Common pattern: "<origin> nundi <dest> ki ela vellali?" -> 3 parts; keep first and second.
    if len(parts) >= 3:
        return parts[0], parts[-2]
    if len(parts) == 2:
        return parts[0], parts[1]

    # Fallback for "X nundi Y" / "X se Y" / "X to Y" without clean split
    m = re.search(r"(.+?)\s+(?:nundi|undi|from|se|से)\s+(.+)", raw, flags=re.IGNORECASE)
    if m:
        return m.group(1), m.group(2)
    m = re.search(r"(.+?)\s+(?:ki|ku|to|tak|तक)\s+(.+)", raw, flags=re.IGNORECASE)
    if m:
        return m.group(1), m.group(2)
    return None, None


def _fts_query(text: str) -> str:
    # Use prefix tokens for forgiving FTS5 matching.
    tokens = [t for t in re.split(r"\s+", normalize_query(text)) if len(t) >= 2]
    if not tokens:
        return ""
    return " ".join(f'"{t.replace(chr(34), chr(34)*2)}"*' for t in tokens[:6])


def _score_candidate(query: str, name: str, aliases: list[str] | None = None) -> float:
    q = normalize_query(query)
    choices = [name] + (aliases or [])
    best = 0.0
    for c in choices:
        cn = normalize_query(c)
        if not cn:
            continue
        best = max(
            best,
            float(fuzz.token_set_ratio(q, cn)),
            float(fuzz.partial_ratio(q, cn)),
            100.0 if q and (q == cn or q in cn or cn in q) else 0.0,
        )
    return best


def resolve_curated_stop(query: str, stops: list[dict[str, Any]], min_score: float = 72.0) -> ResolvedPlace | None:
    best: tuple[float, dict[str, Any]] | None = None
    for stop in stops:
        score = _score_candidate(query, stop.get("name", ""), stop.get("aliases", []))
        if best is None or score > best[0]:
            best = (score, stop)
    if best and best[0] >= min_score:
        stop = best[1]
        return ResolvedPlace(
            name=stop["name"],
            lat=float(stop["lat"]),
            lon=float(stop["lon"]),
            kind="curated_stop",
            source="stops.json",
            place_id=stop.get("stop_id", ""),
            district=stop.get("district", ""),
            state=stop.get("state", ""),
            category=stop.get("type", ""),
            score=best[0],
        )

    # Extra pass using process.extractOne over alias strings.
    alias_map: dict[str, dict[str, Any]] = {}
    choices: list[str] = []
    for stop in stops:
        for label in [stop.get("name", ""), *stop.get("aliases", [])]:
            if label:
                alias_map[label] = stop
                choices.append(label)
    if choices:
        match = process.extractOne(query, choices, scorer=fuzz.token_set_ratio)
        if match and match[1] >= min_score:
            stop = alias_map[match[0]]
            return ResolvedPlace(
                name=stop["name"],
                lat=float(stop["lat"]),
                lon=float(stop["lon"]),
                kind="curated_stop",
                source="stops.json",
                place_id=stop.get("stop_id", ""),
                district=stop.get("district", ""),
                state=stop.get("state", ""),
                category=stop.get("type", ""),
                score=float(match[1]),
            )
    return None


def _db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _curated_coords() -> list[tuple[float, float]]:
    return [(float(s["lat"]), float(s["lon"])) for s in _load_stops()]


def _nearest_curated_distance_km(lat: float, lon: float) -> float:
    coords = _curated_coords()
    if not coords:
        return 99999.0
    # cheap equirectangular distance good enough for ranking
    best = 99999.0
    for clat, clon in coords:
        x = (lon - clon) * 111.0 * max(0.2, abs(math_cos_deg((lat + clat) / 2)))
        y = (lat - clat) * 111.0
        d = (x * x + y * y) ** 0.5
        if d < best:
            best = d
    return best


def math_cos_deg(deg: float) -> float:
    import math

    return math.cos(math.radians(deg))


CITY_ALIASES = {
    "guntur": "Guntur",
    "vijayawada": "Vijayawada",
    "bza": "Vijayawada",
    "vizag": "Visakhapatnam",
    "visakhapatnam": "Visakhapatnam",
    "vskp": "Visakhapatnam",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "banglore": "Bengaluru",
    "bangalor": "Bengaluru",
    "blr": "Bengaluru",
    "chennai": "Chennai",
    "maa": "Chennai",
    "tirupati": "Tirupati",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "delhi": "New Delhi",
    "new delhi": "New Delhi",
    "kolkata": "Kolkata",
    "pune": "Pune",
    "rjy": "Rajahmundry",
    "rajahmundry": "Rajahmundry",
    "rajamahendravaram": "Rajahmundry",
    "kkd": "Kakinada",
    "kakinada": "Kakinada",
    "slk": "Samalkot",
    "samalkot": "Samalkot",
}


def _match_city_alias(text: str) -> str | None:
    nq = normalize_query(text)
    if not nq:
        return None
    if nq in CITY_ALIASES:
        return CITY_ALIASES[nq]
    if len(nq) >= 4 and " " not in nq:
        best = process.extractOne(nq, list(CITY_ALIASES.keys()), scorer=fuzz.ratio)
        if best and best[1] >= 80:
            return CITY_ALIASES[best[0]]
    return None


def search_places_db(query: str, limit: int = 8) -> list[ResolvedPlace]:
    if not DB_PATH.exists():
        return []
    q = clean_place_text(query)
    alias = _match_city_alias(query) or _match_city_alias(q)
    fts = _fts_query(alias or q)
    if not fts:
        return []

    sql = """
        SELECT p.place_id, p.name, p.local_name, p.category, p.district, p.state,
               p.latitude, p.longitude, p.source,
               bm25(places_fts) AS rank
        FROM places_fts
        JOIN places p ON p.id = places_fts.rowid
        WHERE places_fts MATCH ?
        ORDER BY rank
        LIMIT ?
    """
    results: list[ResolvedPlace] = []
    rows = []
    try:
        with _db_connect() as conn:
            rows = conn.execute(sql, (fts, max(limit * 6, 40))).fetchall()
            # exact-name boost pass (FTS can bury exact city rows)
            exact_rows = conn.execute(
                """
                SELECT place_id,name,local_name,category,district,state,latitude,longitude,source, 0 as rank
                FROM places WHERE lower(name)=lower(?) LIMIT 20
                """,
                (alias or q,),
            ).fetchall()
            seen_ids = {r["place_id"] for r in rows}
            rows = list(exact_rows) + [r for r in rows if r["place_id"] not in seen_ids]
    except Exception:
        rows = rows or []

    for row in rows:
        name = row["name"]
        local_name = row["local_name"] or ""
        aliases = [a for a in local_name.split("|") if a.strip()] if local_name else []
        text_score = _score_candidate(q, name, aliases)
        # Prefer stronger place categories slightly for route intents.
        cat = (row["category"] or "").lower()
        cat_boost = {
            "city": 8,
            "town": 6,
            "bus_station": 6,
            "railway_station": 6,
            "village": 3,
            "bus_stop": 2,
            "auto_stand": 2,
        }.get(cat, 0)
        qn = normalize_query(q)
        nn = normalize_query(name)
        exact = 12 if nn == qn else 0
        starts = 5 if nn.startswith(qn) else 0
        dist = _nearest_curated_distance_km(float(row["latitude"]), float(row["longitude"]))
        corridor_boost = 3 if dist < 60 else 0
        score = text_score + cat_boost + exact + starts + corridor_boost
        if alias and nn == normalize_query(alias) and cat in {"city","town","bus_station","railway_station"}:
            score += 20
        results.append(
            ResolvedPlace(
                name=name,
                lat=float(row["latitude"]),
                lon=float(row["longitude"]),
                kind="db_place",
                source="india_places.db",
                place_id=row["place_id"],
                district=row["district"] or "",
                state=row["state"] or "",
                category=cat,
                score=score,
            )
        )

    results.sort(key=lambda r: r.score, reverse=True)
    dedup: list[ResolvedPlace] = []
    seen: set[tuple[str, float, float]] = set()
    for r in results:
        key = (normalize_query(r.name), round(r.lat, 3), round(r.lon, 3))
        if key in seen:
            continue
        seen.add(key)
        dedup.append(r)
        if len(dedup) >= limit:
            break
    return dedup


def resolve_place(query: str) -> ResolvedPlace | None:
    q = clean_place_text(query)
    if not q:
        return None
    stops = _load_stops()
    curated = resolve_curated_stop(q, stops)
    if curated and curated.score >= 95:
        return curated

    db_hits = search_places_db(q, limit=5)
    if db_hits:
        top = db_hits[0]
        if curated and curated.score >= max(74.0, top.score - 2.0):
            return curated
        if top.score >= 55:
            return top

    return curated or (db_hits[0] if db_hits else None)


def _gemini_parse_utterance(utterance: str) -> dict[str, str] | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=api_key)
        prompt = (
            "Extract origin and destination place names from this Indian transit query. "
            "Return strict JSON with keys origin and destination. "
            "If only one place is present, set destination to that place and origin to empty string. "
            f"Query: {utterance!r}"
        )
        resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
        text = (resp.text or "").strip()
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not m:
            return None
        obj = json.loads(m.group(0))
        origin = str(obj.get("origin") or "").strip()
        destination = str(obj.get("destination") or "").strip()
        if origin or destination:
            return {"origin": origin, "destination": destination}
    except Exception:
        return None
    return None


def resolve_utterance(utterance: str) -> dict[str, Any]:
    stops = _load_stops()
    parsed = _gemini_parse_utterance(utterance)
    origin_text = destination_text = None
    parser = "heuristic"

    if parsed:
        parser = "gemini+heuristic"
        origin_text = parsed.get("origin") or None
        destination_text = parsed.get("destination") or None

    if not destination_text:
        o, d = split_utterance(utterance)
        origin_text = origin_text or o
        destination_text = d or destination_text

    if not destination_text:
        # single-place query
        destination_text = utterance
        origin_text = origin_text or None

    origin = resolve_place(origin_text) if origin_text else None
    destination = resolve_place(destination_text) if destination_text else None

    # If Gemini gave only one place, treat as destination lookup.
    if origin and not destination:
        destination = origin
        origin = None

    return {
        "parser": parser,
        "origin_query": origin_text,
        "destination_query": destination_text,
        "origin": origin.to_dict() if origin else None,
        "destination": destination.to_dict() if destination else None,
        "curated_stops_loaded": len(stops),
    }


def db_place_count() -> int:
    if not DB_PATH.exists():
        return 0
    with _db_connect() as conn:
        row = conn.execute("SELECT COUNT(*) FROM places").fetchone()
    return int(row[0]) if row else 0
