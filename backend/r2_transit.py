import json
import math
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

GTFS_JSON = Path("apsrtc_corridor_schedule.json")
DB_PATH = Path("gtfs_district.db")

AUTO_STANDS = [
    {"id": "as_rjy", "name": "Rajahmundry RTC Complex Auto Stand", "lat": 17.0016, "lon": 81.7902, "routes": "Lalacheruvu, Divancheruvu, Dowleswaram", "typical_fare": "₹10–₹20"},
    {"id": "as_lala", "name": "Lalacheruvu Junction Shared Auto Stand", "lat": 17.0188, "lon": 81.8054, "routes": "RTC Complex, Divancheruvu", "typical_fare": "₹10–₹15"},
    {"id": "as_divan", "name": "Divancheruvu Highway Auto Stand", "lat": 17.0435, "lon": 81.8391, "routes": "Rajanagaram, Lalacheruvu", "typical_fare": "₹15–₹20"},
    {"id": "as_raj", "name": "Rajanagaram Center Shared Auto Stand", "lat": 17.0819, "lon": 81.8979, "routes": "Gandepalli, Surampalem, Gokavaram", "typical_fare": "₹15–₹30"},
    {"id": "as_gande", "name": "Gandepalli Bus Stop Auto Stand", "lat": 17.1082, "lon": 81.9619, "routes": "Rajanagaram, Jaggampeta, Surampalem", "typical_fare": "₹15–₹25"},
    {"id": "as_rames", "name": "Rameswarampeta Junction Auto Stand", "lat": 17.0945, "lon": 82.0464, "routes": "Surampalem Gate, Peddapuram", "typical_fare": "₹10–₹15"},
    {"id": "as_suram", "name": "Surampalem X Road / Aditya Gate Auto Stand", "lat": 17.0891, "lon": 82.0657, "routes": "Aditya University, AEC Buses Ground, Peddapuram", "typical_fare": "₹10–₹20"},
    {"id": "as_pedda", "name": "Peddapuram Bus Stand Auto Bay", "lat": 17.0772, "lon": 82.1380, "routes": "Samalkot, Surampalem, Kakinada", "typical_fare": "₹15–₹30"},
]


def _parse_min(t: str) -> int | None:
    try:
        h, m, *_ = t.strip().split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return None


def _fmt_min(m: int) -> str:
    base = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return (base + timedelta(minutes=m % 1440)).strftime("%I:%M %p")


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    if None in (lat1, lon1, lat2, lon2):
        return 12.0
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def estimate_apsrtc_fare(dist_km: float) -> int:
    """APSRTC district stage-based fare slab (minimum ₹10, rounded to nearest ₹5)."""
    road_km = dist_km * 1.25
    raw = max(10.0, 10.0 + road_km * 1.35)
    return int(round(raw / 5.0) * 5)


def build_gtfs_db():
    if not GTFS_JSON.exists():
        raise FileNotFoundError(f"Missing {GTFS_JSON}")

    data = json.loads(GTFS_JSON.read_text(encoding="utf-8"))
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript("""
        DROP TABLE IF EXISTS stops;
        DROP TABLE IF EXISTS routes;
        DROP TABLE IF EXISTS trips;
        DROP TABLE IF EXISTS stop_times;
        DROP TABLE IF EXISTS auto_stands;

        CREATE TABLE stops (stop_id TEXT PRIMARY KEY, stop_name TEXT, lat REAL, lon REAL);
        CREATE TABLE routes (route_id TEXT PRIMARY KEY, route_short_name TEXT, route_long_name TEXT);
        CREATE TABLE trips (trip_id TEXT PRIMARY KEY, route_id TEXT);
        CREATE TABLE stop_times (
            trip_id TEXT, stop_id TEXT, stop_name TEXT,
            stop_sequence INTEGER, dep_min INTEGER
        );
        CREATE TABLE auto_stands (
            id TEXT PRIMARY KEY, name TEXT, lat REAL, lon REAL, routes TEXT, typical_fare TEXT
        );
        CREATE INDEX idx_st_name ON stop_times(stop_name);
        CREATE INDEX idx_st_trip ON stop_times(trip_id);
    """)

    for s in data.get("matched_stops", []):
        cur.execute(
            "INSERT OR IGNORE INTO stops VALUES (?, ?, ?, ?)",
            (s["stop_id"], s["stop_name"].strip(), s.get("lat"), s.get("lon")),
        )

    routes_seen = set()
    for t in data.get("trips", []):
        r_short = (t.get("route_short_name") or "APSRTC").strip()
        r_long = (t.get("route_long_name") or r_short).strip()
        r_id = f"{r_short}|{r_long}"
        if r_id not in routes_seen:
            routes_seen.add(r_id)
            cur.execute("INSERT OR IGNORE INTO routes VALUES (?, ?, ?)", (r_id, r_short, r_long))
        cur.execute("INSERT OR IGNORE INTO trips VALUES (?, ?)", (t["trip_id"], r_id))

        for st in t.get("stops", []):
            dep = _parse_min(st.get("departure_time") or st.get("arrival_time") or "")
            if dep is not None:
                cur.execute(
                    "INSERT INTO stop_times VALUES (?, ?, ?, ?, ?)",
                    (t["trip_id"], st["stop_id"], st["stop_name"].strip(), st["stop_sequence"], dep),
                )

    for a in AUTO_STANDS:
        cur.execute(
            "INSERT INTO auto_stands VALUES (?, ?, ?, ?, ?, ?)",
            (a["id"], a["name"], a["lat"], a["lon"], a["routes"], a["typical_fare"]),
        )

    conn.commit()
    r_cnt = cur.execute("SELECT COUNT(*) FROM routes").fetchone()[0]
    t_cnt = cur.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
    conn.close()
    print(f"Built {DB_PATH}: {r_cnt} APSRTC district routes, {t_cnt} trips, {len(AUTO_STANDS)} auto stands.")


def ensure_db():
    if not DB_PATH.exists():
        build_gtfs_db()


def get_gtfs_summary() -> dict:
    ensure_db()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    routes = cur.execute("SELECT route_short_name, route_long_name FROM routes ORDER BY route_short_name").fetchall()
    stops = [r[0] for r in cur.execute("SELECT DISTINCT stop_name FROM stop_times ORDER BY stop_name").fetchall()]
    trip_count = cur.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
    conn.close()
    return {
        "district": "East Godavari (APSRTC)",
        "route_count": len(routes),
        "trip_count": trip_count,
        "stops": stops,
        "routes": [{"short_name": r[0], "long_name": r[1]} for r in routes],
    }


def get_auto_stands() -> list[dict]:
    ensure_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM auto_stands").fetchall()]
    conn.close()
    return rows


def find_next_buses(origin_stop: str, dest_stop: str, limit: int = 4) -> dict:
    ensure_db()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    rows = cur.execute("""
        SELECT r.route_short_name, r.route_long_name,
               s1.stop_name, s2.stop_name,
               s1.dep_min, s2.dep_min,
               st1.lat, st1.lon, st2.lat, st2.lon
        FROM stop_times s1
        JOIN stop_times s2 ON s1.trip_id = s2.trip_id
        JOIN trips t ON s1.trip_id = t.trip_id
        JOIN routes r ON t.route_id = r.route_id
        LEFT JOIN stops st1 ON s1.stop_id = st1.stop_id
        LEFT JOIN stops st2 ON s2.stop_id = st2.stop_id
        WHERE LOWER(s1.stop_name) LIKE LOWER(?)
          AND LOWER(s2.stop_name) LIKE LOWER(?)
          AND s1.stop_sequence < s2.stop_sequence
          AND s2.dep_min > s1.dep_min
    """, (f"%{origin_stop}%", f"%{dest_stop}%")).fetchall()
    conn.close()

    if not rows:
        return {"origin": origin_stop, "destination": dest_stop, "buses": [], "total_daily_buses": 0}

    now = datetime.now()
    now_min = now.hour * 60 + now.minute

    seen = set()
    all_buses = []
    for r_short, r_long, o_name, d_name, dep, arr, lat1, lon1, lat2, lon2 in rows:
        dur = arr - dep
        if dur <= 0 or dur > 240:
            continue
        key = (r_short, dep % 1440)
        if key in seen:
            continue
        seen.add(key)

        dist_km = _haversine_km(lat1, lon1, lat2, lon2)
        fare = estimate_apsrtc_fare(dist_km)
        wait = (dep - now_min) if dep >= now_min else (1440 - now_min + dep)

        label = r_short if r_short.upper().startswith("APSRTC") else f"APSRTC {r_short}"
        all_buses.append({
            "bus_no": label,
            "route_name": r_long,
            "origin_stop": o_name,
            "dest_stop": d_name,
            "departure_time": _fmt_min(dep),
            "arrival_time": _fmt_min(arr),
            "duration_min": dur,
            "eta_wait_min": wait,
            "fare_inr": fare,
        })

    all_buses.sort(key=lambda x: x["eta_wait_min"])
    return {
        "origin": origin_stop,
        "destination": dest_stop,
        "total_daily_buses": len(all_buses),
        "buses": all_buses[:limit],
    }


if __name__ == "__main__":
    build_gtfs_db()