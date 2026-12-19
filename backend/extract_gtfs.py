import csv
import json
from collections import defaultdict
from pathlib import Path

GTFS_DIR = Path("gtfs")
OUTPUT_FILE = Path("apsrtc_corridor_schedule.json")

# Keywords to match your corridor stops in stops.txt
KEYWORDS = ["rajahmundry", "rajamahendravaram", "rajanagaram", "gandepalli", "surampalem", "kakinada", "peddapuram", "samalkot"]


def load_csv(filename):
    with open(GTFS_DIR / filename, mode="r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    stops = load_csv("stops.txt")
    routes = {r["route_id"]: r for r in load_csv("routes.txt")}
    trips = {t["trip_id"]: t for t in load_csv("trips.txt")}

    # 1. Find matching stop_ids in your corridor
    matched_stops = {}
    for s in stops:
        name_lower = s.get("stop_name", "").lower()
        if any(kw in name_lower for kw in KEYWORDS):
            matched_stops[s["stop_id"]] = {
                "stop_id": s["stop_id"],
                "stop_name": s["stop_name"],
                "lat": float(s["stop_lat"]) if s.get("stop_lat") else None,
                "lon": float(s["stop_lon"]) if s.get("stop_lon") else None,
            }

    print(f"Found {len(matched_stops)} matching corridor stops:")
    for st in list(matched_stops.values())[:15]:
        print(f"  - {st['stop_id']}: {st['stop_name']}")

    # 2. Scan stop_times.txt and group stops per trip
    trip_stops = defaultdict(list)
    with open(GTFS_DIR / "stop_times.txt", mode="r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["stop_id"] in matched_stops:
                trip_stops[row["trip_id"]].append({
                    "stop_id": row["stop_id"],
                    "stop_name": matched_stops[row["stop_id"]]["stop_name"],
                    "arrival_time": row["arrival_time"],
                    "departure_time": row["departure_time"],
                    "stop_sequence": int(row["stop_sequence"]),
                })

    # 3. Keep only trips that hit at least 2 of your corridor stops
    corridor_trips = []
    for trip_id, st_list in trip_stops.items():
        if len(st_list) < 2:
            continue
        st_list.sort(key=lambda x: x["stop_sequence"])
        t = trips.get(trip_id, {})
        r = routes.get(t.get("route_id", ""), {})
        corridor_trips.append({
            "trip_id": trip_id,
            "route_short_name": r.get("route_short_name") or r.get("route_long_name") or "APSRTC Service",
            "route_long_name": r.get("route_long_name", ""),
            "stops": st_list,
        })

    output = {
        "matched_stops": list(matched_stops.values()),
        "trips": corridor_trips,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\nSaved {len(corridor_trips)} real APSRTC corridor trips to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()