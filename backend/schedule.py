import json
from datetime import datetime, timedelta
from pathlib import Path

GTFS_SCHEDULE_PATH = Path("apsrtc_corridor_schedule.json")

# Map our graph node_ids to matching GTFS stop_name keywords
NODE_TO_GTFS_KEYWORDS = {
    "rjy_rtc": ["rajamahendravaram", "rajahmundry"],
    "rajanagaram": ["rajanagaram"],
    "gandepalli": ["gandepalli"],
    "surampalem_stop": ["surampalem"],
}

# Corridor order & relative position (0.0 = Rajahmundry, 1.0 = Surampalem)
# Used to determine direction and interpolate smaller unmapped stops
CORRIDOR_ORDER = [
    ("rjy_rtc", 0.0),
    ("lalacheruvu", 0.14),
    ("divancheruvu", 0.31),
    ("rajanagaram", 0.52),
    ("gandepalli", 0.69),
    ("rameswarampeta", 0.90),
    ("surampalem_stop", 1.0),
]
POS_MAP = dict(CORRIDOR_ORDER)

# Extra GTFS stops beyond Surampalem (towards Kakinada) so we know a bus passes Surampalem
EAST_OF_SURAMPALEM = ["peddapuram", "kakinada", "samalkot"]


def _load_gtfs_trips() -> list[dict]:
    if not GTFS_SCHEDULE_PATH.exists():
        return []
    with open(GTFS_SCHEDULE_PATH, "r", encoding="utf-8") as f:
        return json.load(f).get("trips", [])


GTFS_TRIPS = _load_gtfs_trips()


def _parse_gtfs_minutes(time_str: str) -> int | None:
    """Convert GTFS HH:MM:SS (even >24:00:00) to minutes since midnight."""
    try:
        parts = time_str.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return None


def _format_minutes(total_min: int) -> str:
    base = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    dt = base + timedelta(minutes=total_min % (24 * 60))
    return dt.strftime("%I:%M %p")


def _gtfs_stop_to_pos(stop_name: str) -> float | None:
    name = stop_name.lower()
    for node_id, kws in NODE_TO_GTFS_KEYWORDS.items():
        if any(kw in name for kw in kws):
            return POS_MAP[node_id]
    if any(kw in name for kw in EAST_OF_SURAMPALEM):
        return 1.25  # Past Surampalem towards Kakinada
    return None


def _build_candidates(origin_id: str, dest_id: str) -> list[dict]:
    if origin_id not in POS_MAP or dest_id not in POS_MAP:
        return []

    orig_pos = POS_MAP[origin_id]
    dest_pos = POS_MAP[dest_id]
    going_east = dest_pos > orig_pos  # True: RJY -> Surampalem, False: Surampalem -> RJY

    candidates = []
    for trip in GTFS_TRIPS:
        # Map this trip's GTFS stops onto our 0.0 -> 1.25 corridor axis
        mapped = []
        for st in trip["stops"]:
            pos = _gtfs_stop_to_pos(st["stop_name"])
            mins = _parse_gtfs_minutes(st["departure_time"] or st["arrival_time"])
            if pos is not None and mins is not None:
                mapped.append((pos, mins, st["stop_name"]))

        if len(mapped) < 2:
            continue

        # Check if trip is moving in the requested direction
        first_pos, first_min, first_name = mapped[0]
        last_pos, last_min, _ = mapped[-1]
        if going_east and not (last_pos > first_pos and first_pos <= orig_pos and last_pos >= dest_pos):
            continue
        if not going_east and not (last_pos < first_pos and first_pos >= orig_pos and last_pos <= dest_pos):
            continue

        # Interpolate exact arrival minute at origin_id using the two bracketing GTFS stops
        boarding_min = None
        for i in range(len(mapped) - 1):
            p1, m1, _ = mapped[i]
            p2, m2, _ = mapped[i + 1]
            if (p1 <= orig_pos <= p2) or (p2 <= orig_pos <= p1):
                if p2 == p1:
                    boarding_min = m1
                else:
                    ratio = (orig_pos - p1) / (p2 - p1)
                    boarding_min = int(round(m1 + (m2 - m1) * ratio))
                break

        if boarding_min is None:
            continue

        # Clean up service name
        label = trip.get("route_short_name") or trip.get("route_long_name") or "APSRTC Service"
        if not label.upper().startswith("APSRTC"):
            label = f"APSRTC {label}"

        candidates.append({
            "bus_no": label,
            "route_long_name": trip.get("route_long_name", ""),
            "first_stop_name": first_name,
            "first_min": first_min,
            "boarding_min": boarding_min,
            "mapped_stops": mapped,
        })

    # Deduplicate identical departure times for the same bus label
    seen = set()
    unique = []
    for c in sorted(candidates, key=lambda x: x["boarding_min"]):
        key = (c["bus_no"], c["boarding_min"])
        if key not in seen:
            seen.add(key)
            unique.append(c)
    return unique


def _estimate_bus_position(candidate: dict, now_min: int, nodes: dict, going_east: bool) -> tuple[str, list[float]]:
    first_min = candidate["first_min"]
    boarding_min = candidate["boarding_min"]
    stops_order = CORRIDOR_ORDER if going_east else list(reversed(CORRIDOR_ORDER))

    if now_min < first_min:
        mins_to_start = first_min - now_min
        status = f"Scheduled to depart {candidate['first_stop_name']} in {mins_to_start} mins"
        start_node = nodes[stops_order[0][0]]
        return status, [start_node["lat"], start_node["lon"]]

    # Interpolate position along our corridor stops between first_min and last mapped stop
    mapped = candidate["mapped_stops"]
    cur_pos = mapped[0][0]
    for i in range(len(mapped) - 1):
        p1, m1, _ = mapped[i]
        p2, m2, _ = mapped[i + 1]
        if m1 <= now_min <= m2 and m2 > m1:
            ratio = (now_min - m1) / (m2 - m1)
            cur_pos = p1 + (p2 - p1) * ratio
            break

    # Clamp to [0.0, 1.0] so the live pin stays inside our mapped Rajahmundry <-> Surampalem nodes
    cur_pos = max(0.0, min(1.0, cur_pos))
    for i in range(len(CORRIDOR_ORDER) - 1):
        id1, p1 = CORRIDOR_ORDER[i]
        id2, p2 = CORRIDOR_ORDER[i + 1]
        if p1 <= cur_pos <= p2:
            ratio = (cur_pos - p1) / max(0.001, (p2 - p1))
            n1, n2 = nodes[id1], nodes[id2]
            coords = [
                round(n1["lat"] + (n2["lat"] - n1["lat"]) * ratio, 5),
                round(n1["lon"] + (n2["lon"] - n1["lon"]) * ratio, 5),
            ]
            status = f"En route between {n1['name']} and {n2['name']}"
            return status, coords

    fallback = nodes[stops_order[0][0]]
    return f"Approaching {fallback['name']}", [fallback["lat"], fallback["lon"]]


def get_bus_schedule_info(origin_id: str, dest_id: str, nodes: dict) -> dict | None:
    """Returns real APSRTC GTFS next bus schedule, ETA, and estimated live position."""
    candidates = _build_candidates(origin_id, dest_id)
    if not candidates:
        return None

    now = datetime.now()
    now_min = now.hour * 60 + now.minute
    going_east = POS_MAP[dest_id] > POS_MAP[origin_id]

    # Pick the next upcoming bus today; if none left tonight, wrap to earliest bus tomorrow
    upcoming = [c for c in candidates if c["boarding_min"] >= now_min]
    if upcoming:
        next_bus = upcoming[0]
        eta_min = max(1, next_bus["boarding_min"] - now_min)
        following = upcoming[1] if len(upcoming) > 1 else candidates[0]
    else:
        next_bus = candidates[0]
        eta_min = (24 * 60 - now_min) + next_bus["boarding_min"]
        following = candidates[1] if len(candidates) > 1 else candidates[0]

    current_status, bus_coords = _estimate_bus_position(next_bus, now_min, nodes, going_east)

    return {
        "bus_no": next_bus["bus_no"],
        "bus_type": "APSRTC GTFS Verified",
        "boarding_stop": nodes[origin_id]["name"],
        "terminal_start_time": _format_minutes(next_bus["first_min"]),
        "eta_at_stop_min": eta_min,
        "arrival_at_stop_time": _format_minutes(next_bus["boarding_min"]),
        "following_bus_time": _format_minutes(following["boarding_min"]),
        "current_status": current_status,
        "bus_coords": bus_coords,
        "total_daily_services": len(candidates),
    }