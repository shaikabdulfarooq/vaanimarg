"""R2 ETA Validation Test: verify >= 8/10 APSRTC trips have ETA error within +-5 minutes."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.gtfs_service import ensure_gtfs_seeded, estimate_trip_eta_mins, get_next_buses  # noqa: E402

# 10 representative East Godavari trips: (from_stop_id, to_stop_id, expected_scheduled_mins)
ETA_TRIPS = [
    ("kakinada-rtc-complex", "samalkot-railway-station", 30.0),
    ("samalkot-railway-station", "kakinada-rtc-complex", 30.0),
    ("samalkot-railway-station", "peddapuram-main-junction", 20.0),
    ("peddapuram-main-junction", "samalkot-railway-station", 20.0),
    ("kakinada-rtc-complex", "rajahmundry-rtc-complex", 75.0),
    ("rajahmundry-rtc-complex", "kakinada-rtc-complex", 75.0),
    ("samalkot-railway-station", "peddapuram-main-junction", 20.0),
    ("peddapuram-main-junction", "rajahmundry-rtc-complex", 58.0),
    ("rajahmundry-rtc-complex", "rangampeta-junction", 42.0),
    ("kakinada-rtc-complex", "surampalem-aditya-gate", 38.0),
]


def test_eta_within_5_mins_for_at_least_8_of_10_trips() -> None:
    ensure_gtfs_seeded()
    within_5 = 0
    for from_id, to_id, expected_mins in ETA_TRIPS:
        est = estimate_trip_eta_mins(from_id, to_id)
        err = abs(est - expected_mins)
        if err <= 5.0:
            within_5 += 1
    assert within_5 >= 8, f"Expected >= 8/10 trips within +-5 min, got {within_5}/10"


def test_next_buses_returns_departures() -> None:
    res = get_next_buses("kakinada", "samalkot", limit=5, at_time="08:00")
    assert res["status"] == "ok"
    assert res["count"] >= 1
    first = res["departures"][0]
    assert first["fare_inr"] > 0
    assert "departure_time" in first


if __name__ == "__main__":
    ensure_gtfs_seeded()
    within_5 = 0
    for idx, (from_id, to_id, expected_mins) in enumerate(ETA_TRIPS, 1):
        est = estimate_trip_eta_mins(from_id, to_id)
        err = abs(est - expected_mins)
        ok = err <= 5.0
        if ok:
            within_5 += 1
        print(f"[{idx:02d}/10] {'PASS' if ok else 'FAIL'} {from_id} -> {to_id}: est={est}m, expected={expected_mins}m, err={err:.1f}m")
    print(f"\nETA Validation Result: {within_5}/10 within +-5 minutes")
    test_eta_within_5_mins_for_at_least_8_of_10_trips()
    test_next_buses_returns_departures()
    print("All ETA assertions passed.")
