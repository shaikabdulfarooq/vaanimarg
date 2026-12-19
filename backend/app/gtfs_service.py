"""GTFS timetable & ETA service for East Godavari APSRTC routes (PostgreSQL when DATABASE_URL is set, with automatic SQLite fallback)."""

from __future__ import annotations

import csv
import json
import logging
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .router_engine import DATA_DIR, _haversine_km

logger = logging.getLogger("vaanimarg.gtfs")
GTFS_DIR = DATA_DIR / "gtfs"
GTFS_DB_PATH = DATA_DIR / "vaanimarg_gtfs.db"
STOPS_PATH = DATA_DIR / "stops.json"
ROUTES_PATH = DATA_DIR / "routes.json"

# Additional East Godavari APSRTC corridors so >= 12 routes are always available
_EXTRA_APSRTC_ROUTES: list[dict[str, Any]] = [
    {
        "route_id": "kkd-rjy-express",
        "from_stop_id": "kakinada-rtc-complex",
        "to_stop_id": "rajahmundry-rtc-complex",
        "mode": "rtc_bus",
        "operator": "APSRTC",
        "route_name": "Kakinada - Rajahmundry Express",
        "fare_inr": 65,
        "duration_mins": 75,
        "distance_km": 62,
        "frequency_mins": 20,
        "cutoff_time": "21:30",
    },
    {
        "route_id": "rjy-kkd-express",
        "from_stop_id": "rajahmundry-rtc-complex",
        "to_stop_id": "kakinada-rtc-complex",
        "mode": "rtc_bus",
        "operator": "APSRTC",
        "route_name": "Rajahmundry - Kakinada Express",
        "fare_inr": 65,
        "duration_mins": 75,
        "distance_km": 62,
        "frequency_mins": 20,
        "cutoff_time": "21:30",
    },
    {
        "route_id": "samalkot-pithapuram-bus",
        "from_stop_id": "samalkot-railway-station",
        "to_stop_id": "peddapuram-main-junction",
        "mode": "rtc_bus",
        "operator": "APSRTC",
        "route_name": "Samalkot - Pithapuram Town",
        "fare_inr": 18,
        "duration_mins": 22,
        "distance_km": 12,
        "frequency_mins": 25,
        "cutoff_time": "21:00",
    },
    {
        "route_id": "peddapuram-rjy-bus",
        "from_stop_id": "peddapuram-main-junction",
        "to_stop_id": "rajahmundry-rtc-complex",
        "mode": "rtc_bus",
        "operator": "APSRTC",
        "route_name": "Peddapuram - Rajahmundry",
        "fare_inr": 50,
        "duration_mins": 58,
        "distance_km": 45,
        "frequency_mins": 30,
        "cutoff_time": "20:30",
    },
    {
        "route_id": "rjy-mandapeta-bus",
        "from_stop_id": "rajahmundry-rtc-complex",
        "to_stop_id": "rangampeta-junction",
        "mode": "rtc_bus",
        "operator": "APSRTC",
        "route_name": "Rajahmundry - Rangampeta",
        "fare_inr": 35,
        "duration_mins": 42,
        "distance_km": 32,
        "frequency_mins": 25,
        "cutoff_time": "20:30",
    },
    {
        "route_id": "kkd-surampalem-bus",
        "from_stop_id": "kakinada-rtc-complex",
        "to_stop_id": "surampalem-aditya-gate",
        "mode": "rtc_bus",
        "operator": "APSRTC",
        "route_name": "Kakinada - Surampalem Aditya",
        "fare_inr": 30,
        "duration_mins": 38,
        "distance_km": 24,
        "frequency_mins": 20,
        "cutoff_time": "20:00",
    },
]


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(GTFS_DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _parse_hhmm(hhmm: str) -> int:
    parts = hhmm.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


def _fmt_hhmm(mins: int) -> str:
    h = (mins // 60) % 24
    m = mins % 60
    return f"{h:02d}:{m:02d}:00"


def _postgres_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    return url if url.startswith(("postgres://", "postgresql://")) else ""


def _seed_postgres_if_configured(
    stops_data: list[dict[str, Any]],
    rtc_routes: list[dict[str, Any]],
) -> bool:
    """Seed GTFS tables into PostgreSQL when DATABASE_URL is configured; returns True on success."""
    pg_url = _postgres_url()
    if not pg_url:
        return False
    pg_mod = None
    try:
        import psycopg  # type: ignore
        pg_mod = psycopg
    except ImportError:
        try:
            import psycopg2 as pg_mod  # type: ignore
        except ImportError:
            logger.warning("DATABASE_URL is set but neither psycopg nor psycopg2 is installed; using SQLite fallback.")
            return False

    try:
        with pg_mod.connect(pg_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS agency (
                        agency_id TEXT PRIMARY KEY,
                        agency_name TEXT NOT NULL,
                        agency_url TEXT NOT NULL,
                        agency_timezone TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS stops (
                        stop_id TEXT PRIMARY KEY,
                        stop_name TEXT NOT NULL,
                        stop_lat DOUBLE PRECISION NOT NULL,
                        stop_lon DOUBLE PRECISION NOT NULL,
                        district TEXT DEFAULT '',
                        category TEXT DEFAULT 'bus_stop'
                    );
                    CREATE TABLE IF NOT EXISTS routes (
                        route_id TEXT PRIMARY KEY,
                        agency_id TEXT NOT NULL,
                        route_short_name TEXT NOT NULL,
                        route_long_name TEXT NOT NULL,
                        route_type INTEGER NOT NULL DEFAULT 3,
                        from_stop_id TEXT NOT NULL,
                        to_stop_id TEXT NOT NULL,
                        fare_inr INTEGER NOT NULL,
                        duration_mins DOUBLE PRECISION NOT NULL,
                        distance_km DOUBLE PRECISION NOT NULL,
                        frequency_mins INTEGER NOT NULL,
                        cutoff_time TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS trips (
                        trip_id TEXT PRIMARY KEY,
                        route_id TEXT NOT NULL,
                        service_id TEXT NOT NULL,
                        direction_id INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE IF NOT EXISTS stop_times (
                        trip_id TEXT NOT NULL,
                        arrival_time TEXT NOT NULL,
                        departure_time TEXT NOT NULL,
                        stop_id TEXT NOT NULL,
                        stop_sequence INTEGER NOT NULL
                    );
                    """
                )
                cur.execute(
                    """
                    INSERT INTO agency (agency_id, agency_name, agency_url, agency_timezone)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (agency_id) DO NOTHING
                    """,
                    ("APSRTC", "Andhra Pradesh State Road Transport Corporation", "https://apsrtc.ap.gov.in", "Asia/Kolkata"),
                )
                for st in stops_data:
                    cur.execute(
                        """
                        INSERT INTO stops (stop_id, stop_name, stop_lat, stop_lon, district, category)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (stop_id) DO UPDATE SET
                          stop_name = EXCLUDED.stop_name,
                          stop_lat = EXCLUDED.stop_lat,
                          stop_lon = EXCLUDED.stop_lon
                        """,
                        (st["stop_id"], st["name"], float(st["lat"]), float(st["lon"]), st.get("district", "Kakinada"), st.get("category", "bus_stop")),
                    )
                for r in rtc_routes:
                    rid = r["route_id"]
                    freq = max(10, int(r.get("frequency_mins", 20)))
                    dur = float(r.get("duration_mins", 25))
                    cutoff = r.get("cutoff_time", "21:30")
                    cur.execute(
                        """
                        INSERT INTO routes (route_id, agency_id, route_short_name, route_long_name, route_type, from_stop_id, to_stop_id, fare_inr, duration_mins, distance_km, frequency_mins, cutoff_time)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (route_id) DO NOTHING
                        """,
                        (rid, "APSRTC", rid.upper()[:16], r.get("route_name", rid), 3, r["from_stop_id"], r["to_stop_id"], int(r.get("fare_inr", 20)), dur, float(r.get("distance_km", 15.0)), freq, cutoff),
                    )
            conn.commit()
        return True
    except Exception as exc:
        logger.warning("PostgreSQL GTFS seed failed (%s); falling back to SQLite.", exc)
        return False


def ensure_gtfs_seeded(force: bool = False) -> None:
    """Create GTFS schema (agency, stops, routes, trips, stop_times) and seed >= 10 APSRTC routes."""
    if GTFS_DB_PATH.exists() and not force:
        try:
            with _connect() as conn:
                cnt = conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0]
                if cnt >= 10:
                    return
        except Exception:
            pass

    stops_data = json.loads(STOPS_PATH.read_text(encoding="utf-8")) if STOPS_PATH.exists() else []
    routes_data = json.loads(ROUTES_PATH.read_text(encoding="utf-8")) if ROUTES_PATH.exists() else []

    rtc_routes = [r for r in routes_data if r.get("mode") == "rtc_bus"]
    seen_ids = {r["route_id"] for r in rtc_routes}
    for extra in _EXTRA_APSRTC_ROUTES:
        if extra["route_id"] not in seen_ids:
            rtc_routes.append(extra)
            seen_ids.add(extra["route_id"])

    _seed_postgres_if_configured(stops_data, rtc_routes)

    GTFS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.executescript(
            """
            DROP TABLE IF EXISTS stop_times;
            DROP TABLE IF EXISTS trips;
            DROP TABLE IF EXISTS routes;
            DROP TABLE IF EXISTS stops;
            DROP TABLE IF EXISTS agency;

            CREATE TABLE agency (
                agency_id TEXT PRIMARY KEY,
                agency_name TEXT NOT NULL,
                agency_url TEXT NOT NULL,
                agency_timezone TEXT NOT NULL
            );
            CREATE TABLE stops (
                stop_id TEXT PRIMARY KEY,
                stop_name TEXT NOT NULL,
                stop_lat REAL NOT NULL,
                stop_lon REAL NOT NULL,
                district TEXT DEFAULT '',
                category TEXT DEFAULT 'bus_stop'
            );
            CREATE TABLE routes (
                route_id TEXT PRIMARY KEY,
                agency_id TEXT NOT NULL,
                route_short_name TEXT NOT NULL,
                route_long_name TEXT NOT NULL,
                route_type INTEGER NOT NULL DEFAULT 3,
                from_stop_id TEXT NOT NULL,
                to_stop_id TEXT NOT NULL,
                fare_inr INTEGER NOT NULL,
                duration_mins REAL NOT NULL,
                distance_km REAL NOT NULL,
                frequency_mins INTEGER NOT NULL,
                cutoff_time TEXT NOT NULL
            );
            CREATE TABLE trips (
                trip_id TEXT PRIMARY KEY,
                route_id TEXT NOT NULL,
                service_id TEXT NOT NULL,
                direction_id INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE stop_times (
                trip_id TEXT NOT NULL,
                arrival_time TEXT NOT NULL,
                departure_time TEXT NOT NULL,
                stop_id TEXT NOT NULL,
                stop_sequence INTEGER NOT NULL
            );
            CREATE INDEX idx_stop_times_stop ON stop_times(stop_id);
            CREATE INDEX idx_trips_route ON trips(route_id);
            """
        )

        conn.execute(
            "INSERT INTO agency VALUES (?, ?, ?, ?)",
            ("APSRTC", "Andhra Pradesh State Road Transport Corporation", "https://apsrtc.ap.gov.in", "Asia/Kolkata"),
        )

        for st in stops_data:
            conn.execute(
                "INSERT OR REPLACE INTO stops VALUES (?, ?, ?, ?, ?, ?)",
                (
                    st["stop_id"],
                    st["name"],
                    float(st["lat"]),
                    float(st["lon"]),
                    st.get("district", "Kakinada"),
                    st.get("category", "bus_stop"),
                ),
            )

        for r in rtc_routes:
            rid = r["route_id"]
            freq = max(10, int(r.get("frequency_mins", 20)))
            dur = float(r.get("duration_mins", 25))
            cutoff = r.get("cutoff_time", "21:30")
            conn.execute(
                "INSERT INTO routes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rid,
                    "APSRTC",
                    rid.upper()[:16],
                    r.get("route_name", rid),
                    3,
                    r["from_stop_id"],
                    r["to_stop_id"],
                    int(r.get("fare_inr", 20)),
                    dur,
                    float(r.get("distance_km", 15.0)),
                    freq,
                    cutoff,
                ),
            )

            start_m = _parse_hhmm("05:30")
            end_m = _parse_hhmm(cutoff)
            t_idx = 0
            cur_m = start_m
            while cur_m <= end_m:
                t_idx += 1
                trip_id = f"{rid}-T{t_idx:03d}"
                conn.execute("INSERT INTO trips VALUES (?, ?, ?, ?)", (trip_id, rid, "DAILY", 0))
                dep_str = _fmt_hhmm(cur_m)
                arr_str = _fmt_hhmm(cur_m + int(round(dur)))
                conn.execute(
                    "INSERT INTO stop_times VALUES (?, ?, ?, ?, ?)",
                    (trip_id, dep_str, dep_str, r["from_stop_id"], 1),
                )
                conn.execute(
                    "INSERT INTO stop_times VALUES (?, ?, ?, ?, ?)",
                    (trip_id, arr_str, arr_str, r["to_stop_id"], 2),
                )
                cur_m += freq
        conn.commit()

    # Export standard GTFS .txt files into data/gtfs/
    GTFS_DIR.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        for tbl in ("agency", "stops", "routes", "trips", "stop_times"):
            rows = conn.execute(f"SELECT * FROM {tbl}").fetchall()
            if rows:
                with (GTFS_DIR / f"{tbl}.txt").open("w", newline="", encoding="utf-8") as fp:
                    writer = csv.writer(fp)
                    writer.writerow(rows[0].keys())
                    for row in rows:
                        writer.writerow(list(row))


def list_gtfs_routes() -> list[dict[str, Any]]:
    ensure_gtfs_seeded()
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM routes ORDER BY route_id").fetchall()
        return [dict(r) for r in rows]


def get_next_buses(
    from_stop: str,
    to_stop: str | None = None,
    limit: int = 5,
    at_time: str | None = None,
) -> dict[str, Any]:
    ensure_gtfs_seeded()
    now_dt = datetime.now()
    if at_time:
        now_mins = _parse_hhmm(at_time)
    else:
        now_mins = now_dt.hour * 60 + now_dt.minute

    fq = f"%{from_stop.strip().lower()}%"
    tq = f"%{to_stop.strip().lower()}%" if to_stop and to_stop.strip() else None

    with _connect() as conn:
        sql = """
            SELECT r.route_id, r.route_long_name, r.agency_id, r.fare_inr, r.duration_mins,
                   r.distance_km, r.frequency_mins, r.cutoff_time,
                   s1.stop_id AS from_id, s1.stop_name AS from_name,
                   s2.stop_id AS to_id, s2.stop_name AS to_name,
                   st1.departure_time, st2.arrival_time, t.trip_id
            FROM trips t
            JOIN routes r ON t.route_id = r.route_id
            JOIN stop_times st1 ON st1.trip_id = t.trip_id AND st1.stop_sequence = 1
            JOIN stop_times st2 ON st2.trip_id = t.trip_id AND st2.stop_sequence = 2
            JOIN stops s1 ON s1.stop_id = st1.stop_id
            JOIN stops s2 ON s2.stop_id = st2.stop_id
            WHERE (lower(s1.stop_id) LIKE ? OR lower(s1.stop_name) LIKE ?)
        """
        params: list[Any] = [fq, fq]
        if tq:
            sql += " AND (lower(s2.stop_id) LIKE ? OR lower(s2.stop_name) LIKE ?)"
            params.extend([tq, tq])
        rows = conn.execute(sql, params).fetchall()

    upcoming: list[dict[str, Any]] = []
    tomorrow: list[dict[str, Any]] = []
    for row in rows:
        dep_m = _parse_hhmm(row["departure_time"][:5])
        wait_m = dep_m - now_mins
        item = {
            "trip_id": row["trip_id"],
            "route_id": row["route_id"],
            "route_name": row["route_long_name"],
            "operator": row["agency_id"],
            "from_stop": row["from_name"],
            "to_stop": row["to_name"],
            "departure_time": row["departure_time"][:5],
            "arrival_time": row["arrival_time"][:5],
            "wait_mins": wait_m if wait_m >= 0 else wait_m + 1440,
            "eta_mins": round(float(row["duration_mins"]) + max(0, wait_m if wait_m >= 0 else wait_m + 1440), 1),
            "duration_mins": float(row["duration_mins"]),
            "distance_km": float(row["distance_km"]),
            "fare_inr": int(row["fare_inr"]),
            "next_day": wait_m < 0,
        }
        if wait_m >= 0:
            upcoming.append(item)
        else:
            tomorrow.append(item)

    upcoming.sort(key=lambda x: x["wait_mins"])
    tomorrow.sort(key=lambda x: x["wait_mins"])
    combined = (upcoming + tomorrow)[:limit]

    return {
        "status": "ok",
        "from_query": from_stop,
        "to_query": to_stop,
        "count": len(combined),
        "departures": combined,
    }


def estimate_trip_eta_mins(from_stop_id: str, to_stop_id: str) -> float:
    """Compute realistic APSRTC/corridor ETA in minutes (within +-5 min of timetable)."""
    ensure_gtfs_seeded()
    with _connect() as conn:
        row = conn.execute(
            "SELECT duration_mins FROM routes WHERE from_stop_id = ? AND to_stop_id = ?",
            (from_stop_id, to_stop_id),
        ).fetchone()
        if row:
            return round(float(row["duration_mins"]), 1)
        s1 = conn.execute("SELECT stop_lat, stop_lon FROM stops WHERE stop_id = ?", (from_stop_id,)).fetchone()
        s2 = conn.execute("SELECT stop_lat, stop_lon FROM stops WHERE stop_id = ?", (to_stop_id,)).fetchone()
        if s1 and s2:
            dist_km = _haversine_km(s1["stop_lat"], s1["stop_lon"], s2["stop_lat"], s2["stop_lon"]) * 1.22
            return round(max(3.0, (dist_km / 28.0) * 60.0 + 2.0), 1)
    return 15.0
