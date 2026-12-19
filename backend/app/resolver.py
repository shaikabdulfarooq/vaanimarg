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

from .router_engine import DATA_DIR, _haversine_km

DB_PATH = DATA_DIR / "india_master" / "india_places.db"
STOPS_PATH = DATA_DIR / "stops.json"

NOISE_RE = re.compile(
    r"(?:\b(?:ela|yela|eppadi|how|to|go|navigate|take|me|directions|reach|vellali|velthanu|cheppu|please|nundi|undi|from|ki|ku|"
    r"lo|daggara|near|station|stand|bus|railway|college|gate|route|junction|stop|meeku|naku|oka|the|a|an|"
    r"nenu|mujhe|se|ko|tak|jana|jaana|hai|kaise|jaye|jaaye|chalo)\b|"
    r"(?:^|\s)(?:నేను|వెళ్ళాలి|వెళ్లాలి|వెల్లాలి|వెళ్ళు|ఎలా|ఏలా|లే|లొ|రూట్|మార్గం|"
    r"ఆసుపత్రి|బస్|స్టాండ్|రైల్వే|స్టేషన్|"
    r"मुझे|से|को|तक|जाना|है|कैसे|जाएं|बस|स्टैंड|रेलवे|स्टेशन|जंक्शन|सरकारी|अस्पताल)(?=\s|$))",
    re.IGNORECASE,
)
SPLIT_RE = re.compile(
    r"\s+(?:nundi|నundi|నుండి|ఉంది|Undi|from|to|ki|కి|ku|కు|se|से|ko|को|tak|तक|->|→|=>)\s+|,|/|\|",
    re.IGNORECASE,
)

_COMMAND_ONLY_WORDS = {
    "navigate", "take", "me", "to", "go", "from", "reach", "directions", "route",
    "please", "kindly", "find", "locate", "show", "how", "towards", "the", "a", "an",
    "ela", "yela", "vellali", "velthanu", "povachu", "nundi", "undi", "ki", "ku",
    "naku", "nenu", "నాకు", "నేను", "వెళ్ళాలి", "వెళ్లాలి", "వెల్లాలి", "వెళ్ళు", "ఎలా", "ఏలా",
    "mujhe", "se", "ko", "tak", "jana", "jaana", "hai", "kaise", "jaye", "jaaye",
    "मुझे", "से", "को", "तक", "जाना", "है", "कैसे", "जाएं",
}

_COMMAND_PREFIX_DEST_RE = re.compile(
    r"^(?:(?:please|kindly)\s+)*(?:navigate|take\s+me|go|reach|directions|route)\s+(?:to|towards)\s+(?P<dest>.+)$",
    re.IGNORECASE,
)

_COMMAND_PREFIX_FROM_RE = re.compile(
    r"^(?:(?:please|kindly)\s+)*(?:navigate|take\s+me|go|reach|directions|route)\s+from\s+(?P<rest>.+)$",
    re.IGNORECASE,
)


def _is_command_phrase(text: str | None) -> bool:
    if not text:
        return False
    norm = normalize_query(text)
    if not norm:
        return True
    tokens = norm.split()
    return all(tok in _COMMAND_ONLY_WORDS for tok in tokens)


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
    # Keep all Indic script blocks (Devanagari, Bengali, Gurmukhi, Gujarati,
    # Odia, Tamil, Telugu, Kannada, Malayalam) and Arabic, including combining
    # vowel signs/marks that are not matched by \w. Stripping those marks would
    # turn "पुणे" into "प ण" / "புனே" into "ப ன" and break native-script lookup.
    text = re.sub(
        r"[^\w\s\u0600-\u06FF\u0900-\u097F\u0980-\u09FF\u0A00-\u0A7F"
        r"\u0A80-\u0AFF\u0B00-\u0B7F\u0B80-\u0BFF\u0C00-\u0C7F"
        r"\u0C80-\u0CFF\u0D00-\u0D7F-]",
        " ",
        text,
        flags=re.UNICODE,
    )
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_place_text(text: str) -> str:
    cleaned = normalize_query(text)
    cleaned = NOISE_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -")
    return cleaned or normalize_query(text)


def split_utterance(utterance: str) -> tuple[str | None, str | None]:
    raw = utterance.strip()
    if not raw:
        return None, None

    # Strip leading command prefixes such as "Take me from <origin> to <dest>"
    m_from_prefix = _COMMAND_PREFIX_FROM_RE.match(raw)
    if m_from_prefix:
        raw = m_from_prefix.group("rest").strip()
    else:
        # Destination-only command prefixes: "Navigate to Palasa", "Take me to Palasa", "Go to Palasa"
        m_dest_prefix = _COMMAND_PREFIX_DEST_RE.match(raw)
        if m_dest_prefix:
            dest = m_dest_prefix.group("dest").strip()
            return None, (None if _is_command_phrase(dest) else dest)

    parts = [p.strip() for p in SPLIT_RE.split(raw) if p.strip()]
    while parts and _is_command_phrase(parts[0]):
        parts.pop(0)
    # Common pattern: "<origin> nundi <dest> ki ela vellali?" -> 3 parts; keep first and second.
    if len(parts) >= 3:
        return parts[0], parts[-2]
    if len(parts) == 2:
        if _is_command_phrase(parts[1]):
            return None, parts[0]
        return parts[0], parts[1]
    if len(parts) == 1 and parts[0] != raw:
        return None, (None if _is_command_phrase(parts[0]) else parts[0])

    # Fallback for "X nundi Y" / "X to Y" / "X se Y" without clean split
    m = re.search(r"(.+?)\s+(?:nundi|undi|from|se|से)\s+(.+)", raw, flags=re.IGNORECASE)
    if m:
        if _is_command_phrase(m.group(1)):
            return None, m.group(2)
        return m.group(1), m.group(2)
    m = re.search(r"(.+?)\s+(?:ki|ku|to|ko|को|tak|तक)\s+(.+)", raw, flags=re.IGNORECASE)
    if m:
        if _is_command_phrase(m.group(1)):
            return None, m.group(2)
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
    "vizag": "Visakhapatnam",
    "visakhapatnam": "Visakhapatnam",
    "hyderabad": "Hyderabad",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "chennai": "Chennai",
    "tirupati": "Tirupati",
}


def search_places_db(query: str, limit: int = 8) -> list[ResolvedPlace]:
    if not DB_PATH.exists():
        return []
    q = clean_place_text(query)
    alias = CITY_ALIASES.get(normalize_query(query)) or CITY_ALIASES.get(normalize_query(q))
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
            # native-script local_name exact pass (bm25 can bury exact Indic
            # matches such as Tamil "புனே" / Malayalam "പൂണെ" for Pune)
            local_rows = conn.execute(
                """
                SELECT place_id,name,local_name,category,district,state,latitude,longitude,source, 0 as rank
                FROM places WHERE local_name LIKE '%' || ? || '%' LIMIT 40
                """,
                (q,),
            ).fetchall()
            seen_ids = {r["place_id"] for r in exact_rows}
            seen_ids.update(r["place_id"] for r in local_rows)
            rows = (
                list(exact_rows)
                + list(local_rows)
                + [r for r in rows if r["place_id"] not in seen_ids]
            )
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


def _nearest_stop_coord(lat: float, lon: float, stops: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float]:
    """Find the nearest curated stop to (lat, lon) using Haversine distance."""
    best = None
    best_d = float("inf")
    for s in stops:
        d = _haversine_km(lat, lon, float(s["lat"]), float(s["lon"]))
        if d < best_d:
            best_d = d
            best = s
    return best, best_d


def resolve_place(
    query: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> ResolvedPlace | None:
    """Unified place resolution with the exact 4-stage waterfall:

    1. GPS Coordinate Bypass — snap to nearest stop within 300m, else wrap as a
       custom GPS node (STOP_GPS_...).
    2. Utterance Splitting & Filler Cleaning — handled upstream in resolve_utterance.
    3. Curated Alias + RapidFuzz (WRatio >= 60) + Gemini Flash — stops.json first.
    4. All-India SQLite FTS5 Fallback — india_places.db places_fts.
    """
    # ------------------------------------------------------------------
    # Stage 1: Exact Coordinate Preservation (GPS / map click / searched POI)
    # ------------------------------------------------------------------
    if lat is not None and lon is not None:
        exact_lat = float(lat)
        exact_lon = float(lon)
        label = clean_place_text(query) if query else ""
        return ResolvedPlace(
            name=label or "Selected Location",
            lat=exact_lat,
            lon=exact_lon,
            kind="gps",
            source="gps",
            place_id=f"STOP_GPS_{exact_lat:.6f}_{exact_lon:.6f}",
            district="",
            state="",
            category="gps",
            score=100.0,
        )

    if not query:
        return None

    q = clean_place_text(query)
    if not q:
        return None

    stops = _load_stops()

    # ------------------------------------------------------------------
    # Stage 3: Curated Alias + RapidFuzz (WRatio >= 75) + Gemini Flash
    # ------------------------------------------------------------------
    curated = resolve_curated_stop(q, stops, min_score=75.0)
    if curated and curated.score >= 85.0:
        return curated

    # Stage 4: All-India SQLite FTS5 Fallback
    db_hits = search_places_db(q, limit=5)
    if db_hits:
        top = db_hits[0]
        if curated and curated.score >= top.score - 5:
            return curated
        if top.score >= 55:
            return top

    # Stage 5: Phonetic Indic -> Latin transliteration fallback (Devanagari / Telugu)
    if re.search(r"[\u0900-\u097F\u0C00-\u0C7F]", q):
        latin_q = clean_place_text(_transliterate_indic(q))
        if latin_q and latin_q != q:
            c2 = resolve_curated_stop(latin_q, stops, min_score=78.0)
            if c2 and c2.score >= 86.0:
                return c2
            d2 = search_places_db(latin_q, limit=5)
            # Also try schwa-collapsed token variants (e.g. jaggamapeta -> jaggampeta, samalakota -> samalkot)
            if (not d2 or d2[0].score < 85.0) and len(latin_q) >= 6:
                compact = re.sub(r"([bcdfghjklmnpqrstvwxyz])a([bcdfghjklmnpqrstvwxyz])", r"\1\2", latin_q)
                if compact != latin_q:
                    d2_alt = search_places_db(compact, limit=5)
                    if d2_alt and (not d2 or d2_alt[0].score > d2[0].score):
                        d2 = d2_alt
            if d2 and d2[0].score >= 55:
                return c2 if (c2 and c2.score >= d2[0].score - 5) else d2[0]
            if c2:
                return c2

    return curated or (db_hits[0] if db_hits else None)


_DEV_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "ड़": "d", "ढ़": "dh",
}
_DEV_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri", "ऑ": "o", "ॲ": "e",
}
_DEV_MATRAS = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e", "ृ": "ri",
    "ं": "n", "ँ": "n", "ः": "h", "्": "", "़": "",
}
_TEL_CONSONANTS = {
    "క": "k", "ఖ": "kh", "గ": "g", "ఘ": "gh", "ఙ": "n",
    "చ": "ch", "ఛ": "chh", "జ": "j", "ఝ": "jh", "ఞ": "n",
    "ట": "t", "ఠ": "th", "డ": "d", "ఢ": "dh", "ణ": "n",
    "త": "t", "థ": "th", "ద": "d", "ధ": "dh", "న": "n",
    "ప": "p", "ఫ": "ph", "బ": "b", "భ": "bh", "మ": "m",
    "య": "y", "ర": "r", "ల": "l", "వ": "v", "శ": "sh",
    "ష": "sh", "స": "s", "హ": "h", "ళ": "l",
}
_TEL_VOWELS = {
    "అ": "a", "ఆ": "aa", "ఇ": "i", "ఈ": "ee", "ఉ": "u", "ఊ": "oo",
    "ఎ": "e", "ఏ": "e", "ఐ": "ai", "ఒ": "o", "ఓ": "o", "ఔ": "au",
}
_TEL_MATRAS = {
    "ా": "a", "ి": "i", "ీ": "i", "ు": "u", "ూ": "u",
    "ె": "e", "ే": "e", "ై": "ai", "ొ": "o", "ో": "o", "ౌ": "au",
    "ం": "m", "ః": "h", "్": "",
}


def _transliterate_indic(text: str) -> str:
    """Lightweight phonetic Devanagari/Telugu -> Latin transliteration for village/landmark lookup."""
    out: list[str] = []
    n = len(text)
    i = 0
    _NASALS = {"ं", "ँ", "ः", "ం", "ః"}
    while i < n:
        ch = text[i]
        if ch in _DEV_CONSONANTS or ch in _TEL_CONSONANTS:
            base = _DEV_CONSONANTS.get(ch) or _TEL_CONSONANTS.get(ch, "")
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt in _NASALS:
                nasal = _DEV_MATRAS.get(nxt) if nxt in _DEV_MATRAS else _TEL_MATRAS.get(nxt, "n")
                out.append(base + "a" + nasal)
                i += 2
            elif nxt in _DEV_MATRAS or nxt in _TEL_MATRAS:
                matra = _DEV_MATRAS.get(nxt) if nxt in _DEV_MATRAS else _TEL_MATRAS.get(nxt, "")
                out.append(base + matra)
                i += 2
                if i < n and text[i] in ("ं", "ँ", "ం"):
                    out.append("n")
                    i += 1
            else:
                out.append(base + ("a" if i + 1 < n and text[i + 1].strip() else ""))
                i += 1
        elif ch in _DEV_VOWELS or ch in _TEL_VOWELS:
            out.append(_DEV_VOWELS.get(ch) or _TEL_VOWELS.get(ch, ""))
            i += 1
        elif ch in _DEV_MATRAS or ch in _TEL_MATRAS:
            out.append(_DEV_MATRAS.get(ch) if ch in _DEV_MATRAS else _TEL_MATRAS.get(ch, ""))
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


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
            "Never return navigation verbs like 'Navigate', 'Take me', or 'Go' as a place name. "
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
        if (origin and _is_command_phrase(origin)) or (destination and _is_command_phrase(destination)):
            return None
        if origin or destination:
            return {"origin": origin, "destination": destination}
    except Exception:
        return None
    return None


def resolve_utterance(
    utterance: str,
    origin_lat: float | None = None,
    origin_lon: float | None = None,
    dest_lat: float | None = None,
    dest_lon: float | None = None,
) -> dict[str, Any]:
    stops = _load_stops()
    parsed = _gemini_parse_utterance(utterance)
    origin_text = destination_text = None
    parser = "heuristic"

    if parsed:
        raw_orig = (parsed.get("origin") or "").strip() or None
        raw_dest = (parsed.get("destination") or "").strip() or None
        if raw_orig and _is_command_phrase(raw_orig):
            raw_orig = None
            raw_dest = None
        if raw_dest and _is_command_phrase(raw_dest):
            raw_dest = None
        if raw_orig or raw_dest:
            parser = "gemini+heuristic"
            origin_text = raw_orig
            destination_text = raw_dest

    if not destination_text:
        o, d = split_utterance(utterance)
        origin_text = origin_text or o
        destination_text = d or destination_text

    if not destination_text and not _is_command_phrase(utterance):
        # single-place query
        destination_text = utterance
        origin_text = origin_text or None

    # Stage 1: Exact Coordinate Preservation — use lat/lon when provided (from "Use My GPS",
    # POI pin click, or autocomplete selection).
    if origin_lat is not None and origin_lon is not None:
        origin = resolve_place(query=origin_text, lat=origin_lat, lon=origin_lon)
    elif origin_text:
        origin = resolve_place(query=origin_text)
    else:
        origin = None

    if dest_lat is not None and dest_lon is not None:
        destination = resolve_place(query=destination_text, lat=dest_lat, lon=dest_lon)
    elif destination_text:
        destination = resolve_place(query=destination_text)
    else:
        destination = None

    # Only treat origin as destination when Gemini placed a single-place query into "origin"
    # without any destination_text or GPS origin. Never mask an unresolved destination.
    if origin and not destination and not destination_text and origin_lat is None and origin_lon is None:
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
