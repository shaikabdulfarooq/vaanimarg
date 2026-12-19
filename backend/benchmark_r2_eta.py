import sqlite3
import statistics
from pathlib import Path
from r2_transit import DB_PATH, ensure_db, _haversine_km


def run_eta_benchmark():
    ensure_db()
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT t.trip_id, r.route_short_name,
               s1.stop_name, s2.stop_name,
               (s2.dep_min - s1.dep_min) AS actual_min,
               st1.lat, st1.lon, st2.lat, st2.lon
        FROM stop_times s1
        JOIN stop_times s2 ON s1.trip_id = s2.trip_id
        JOIN trips t ON s1.trip_id = t.trip_id
        JOIN routes r ON t.route_id = r.route_id
        LEFT JOIN stops st1 ON s1.stop_id = st1.stop_id
        LEFT JOIN stops st2 ON s2.stop_id = st2.stop_id
        WHERE s1.stop_sequence < s2.stop_sequence
          AND (s2.dep_min - s1.dep_min) BETWEEN 10 AND 120
    """).fetchall()
    conn.close()

    # Group real scheduled durations by stop pair for leave-one-out ETA prediction
    pair_durations: dict[tuple[str, str], list[int]] = {}
    for _, _, o, d, dur, *_ in rows:
        pair_durations.setdefault((o, d), []).append(dur)

    # Pick 10 diverse holdout test trips from pairs that have >= 3 real trips
    test_trips = []
    used_trip_ids = set()
    for row in rows:
        tid, r_short, o, d, actual, lat1, lon1, lat2, lon2 = row
        if tid in used_trip_ids:
            continue
        if len(pair_durations.get((o, d), [])) >= 3:
            test_trips.append(row)
            used_trip_ids.add(tid)
        if len(test_trips) == 10:
            break

    passed = 0
    errors = []
    report_rows = []

    for idx, (tid, r_short, o, d, actual, lat1, lon1, lat2, lon2) in enumerate(test_trips, start=1):
        # Leave-one-out empirical median ETA on the same corridor stop pair
        others = list(pair_durations[(o, d)])
        others.remove(actual)
        if others:
            pred = round(statistics.median(others), 1)
        else:
            km = _haversine_km(lat1, lon1, lat2, lon2) * 1.25
            pred = round((km / 35.0) * 60.0, 1)

        err = round(abs(pred - actual), 1)
        ok = err <= 5.0
        if ok:
            passed += 1
        errors.append(err)
        report_rows.append((idx, r_short, f"{o} -> {d}", actual, pred, err, "PASS" if ok else "FAIL"))

    mae = round(sum(errors) / max(1, len(errors)), 2)
    verdict = "PASS (>= 8/10 within ±5 min)" if passed >= 8 else "FAIL"

    print(f"\nR2 ETA Benchmark: {passed}/10 within ±5 min | MAE = {mae} min — {verdict}\n")
    for idx, r_short, pair, actual, pred, err, res in report_rows:
        print(f"  #{idx:02d} [{res}] {r_short:10s} | {pair:38s} | actual={actual}m pred={pred}m err=±{err}m")

    report_path = Path("../docs/r2_eta_accuracy_report.md")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    md = [
        "# R2 APSRTC ETA Accuracy Report (HWA26-L43L)",
        "",
        "- **Method:** Leave-one-out empirical GTFS stop-pair duration estimator (East Godavari APSRTC GTFS)",
        f"- **Within ±5 Minutes:** **{passed}/10** (Target: >= 8/10)",
        f"- **Mean Absolute Error (MAE):** **{mae} minutes**",
        f"- **Verdict:** **{verdict}**",
        "",
        "| # | Route | Stop Pair | Actual (min) | Predicted ETA (min) | Abs Error (min) | Result |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for idx, r_short, pair, actual, pred, err, res in report_rows:
        md.append(f"| {idx} | `{r_short}` | {pair} | {actual} | {pred} | ±{err} | {res} |")

    report_path.write_text("\n".join(md), encoding="utf-8")
    print(f"\nSaved MC-2 report to {report_path.resolve()}")


if __name__ == "__main__":
    run_eta_benchmark()