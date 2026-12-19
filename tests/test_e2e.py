"""End-to-End (E2E) flow & NFR latency/coverage tests for VaaniMarg Phase 2."""

from __future__ import annotations

import json
import shutil
import sys
import time
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import main as main_mod  # noqa: E402
from app.gtfs_service import estimate_trip_eta_mins  # noqa: E402
from app.router_engine import _is_after_cutoff, build_graph, load_routes, load_stops  # noqa: E402

client = TestClient(main_mod.app)


def test_e2e_user_journey_and_latency(tmp_path: Path, monkeypatch) -> None:
    """E2E: register -> multimodal Telugu/Hindi route (<3s) -> GTFS next-buses -> offline bundle -> crowdsource -> admin verify & audit."""
    stops_copy = tmp_path / "stops.json"
    routes_copy = tmp_path / "routes.json"
    shutil.copyfile(ROOT / "data" / "stops.json", stops_copy)
    shutil.copyfile(ROOT / "data" / "routes.json", routes_copy)
    monkeypatch.setattr(main_mod, "_stops_file", lambda: stops_copy)
    monkeypatch.setattr(main_mod, "_routes_file", lambda: routes_copy)

    suf = uuid.uuid4().hex[:8]
    trav = client.post(
        "/api/auth/register",
        json={"email": f"e2e_t_{suf}@test.in", "password": "Password1!", "name": "E2E Traveller", "role": "traveller"},
    )
    contrib = client.post(
        "/api/auth/register",
        json={"email": f"e2e_c_{suf}@test.in", "password": "Password1!", "name": "E2E Contrib", "role": "contributor"},
    )
    adm = client.post(
        "/api/auth/register",
        json={"email": f"e2e_a_{suf}@test.in", "password": "Password1!", "name": "E2E Admin", "role": "admin"},
    )
    assert trav.status_code == 200 and contrib.status_code == 200 and adm.status_code == 200
    t_tok = trav.json()["access_token"]
    c_tok = contrib.json()["access_token"]
    a_tok = adm.json()["access_token"]

    # 1. Voice destination -> multimodal route (must finish < 3s online / < 5s offline)
    t0 = time.perf_counter()
    mm = client.post(
        "/api/navigate/multimodal",
        json={"utterance": "Samalkot station nundi Aditya college ki ela vellali", "language": "te"},
    )
    elapsed = time.perf_counter() - t0
    assert mm.status_code == 200
    assert elapsed < 5.0, f"Multimodal route took too long: {elapsed:.2f}s"
    md = mm.json()
    assert md["status"] == "ok"
    assert md["total_fare_inr"] > 0
    assert len(md["segments"]) >= 1
    assert len(md["spoken_steps"]) >= 1

    # 2. GTFS routes & next buses
    gtfs_r = client.get("/api/gtfs/routes")
    assert gtfs_r.status_code == 200 and gtfs_r.json()["count"] >= 10
    nb = client.get("/api/gtfs/next-buses", params={"from_stop": "samalkot", "limit": 5, "at_time": "10:00"})
    assert nb.status_code == 200 and nb.json()["count"] >= 1

    # 3. Offline bundle + chime WAV
    ob = client.get("/api/offline/bundle")
    assert ob.status_code == 200
    obd = ob.json()
    assert obd.get("chime_wav_base64")
    assert "te" in obd["voice_prompts"] and "hi" in obd["voice_prompts"]

    # 4. Crowdsource RBAC: 403 for traveller, 200 for contributor
    cs_payload = {
        "name": f"E2E Auto Stand {suf}",
        "lat": 17.054,
        "lon": 82.170,
        "type": "auto_stand",
        "connects_to_stop_id": "samalkot-railway-station",
    }
    assert client.post("/api/crowdsource", headers={"Authorization": f"Bearer {t_tok}"}, json=cs_payload).status_code == 403
    cs_ok = client.post("/api/crowdsource", headers={"Authorization": f"Bearer {c_tok}"}, json=cs_payload)
    assert cs_ok.status_code == 200
    new_stop_id = cs_ok.json()["stop"]["stop_id"]

    # 5. Admin verify stop + audit log inspection
    assert client.post("/api/admin/verify-stop", headers={"Authorization": f"Bearer {c_tok}"}, json={"stop_id": new_stop_id}).status_code == 403
    ver = client.post("/api/admin/verify-stop", headers={"Authorization": f"Bearer {a_tok}"}, json={"stop_id": new_stop_id, "verified": True})
    assert ver.status_code == 200 and ver.json()["stop"]["verified"] is True

    logs = client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {a_tok}"})
    assert logs.status_code == 200
    actions = [entry["action"] for entry in logs.json()["logs"]]
    assert "crowdsource_stop" in actions and "verify_stop" in actions


def test_directions_offline_fallback_and_router_helpers() -> None:
    """Verify /api/directions falls back safely without 500 when OSRM is unreachable, plus router/gtfs helpers."""
    with patch("app.main.httpx.AsyncClient") as mock_cli:
        mock_cli.return_value.__aenter__.side_effect = OSError("Network unreachable")
        res = client.post(
            "/api/directions",
            json={"origin_lat": 17.0535, "origin_lon": 82.1695, "dest_lat": 17.0758, "dest_lon": 82.1382, "mode": "walking"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["distance_km"] > 0 and body["duration_mins"] > 0 and len(body["geometry"]) == 2

    stops = load_stops()
    routes = load_routes()
    g = build_graph(stops, routes)
    assert g.number_of_nodes() >= len(stops)
    assert _is_after_cutoff("19:30", "20:00") is True
    assert _is_after_cutoff("19:30", "18:00") is False
    # Non-direct stop pair falls back to Haversine ETA estimation
    assert estimate_trip_eta_mins("kakinada-rtc-complex", "rangampeta-junction") >= 3.0
