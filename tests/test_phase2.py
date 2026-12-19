"""Phase 2 NFR & Integration Test Suite: GTFS, RBAC (403), Rate Limit (429), Audit Log, Multimodal, Voice, Places."""

from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import main as main_mod  # noqa: E402
from app.auth import hash_password, verify_password  # noqa: E402
from app.bhashini_ors import bhashini_asr, bhashini_tts, ors_segment_route  # noqa: E402
from app.fare_engine import build_fare_breakdown  # noqa: E402
from app.places_service import fetch_overpass_signals_bbox, get_infrastructure, get_stop_details, get_street_view  # noqa: E402
from app.resolver import _is_command_phrase, clean_place_text, resolve_utterance, split_utterance  # noqa: E402
from app.router_engine import find_best_route, find_intermediate_stops, plan_route  # noqa: E402

client = TestClient(main_mod.app)


def test_health_and_gtfs_routes() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert client.get("/api/config/public").status_code == 200

    g = client.get("/api/gtfs/routes")
    assert g.status_code == 200
    gd = g.json()
    assert gd["count"] >= 10
    assert len(gd["routes"]) >= 10

    nb = client.get("/api/gtfs/next-buses", params={"from_stop": "kakinada", "to_stop": "samalkot", "at_time": "09:00"})
    assert nb.status_code == 200
    assert nb.json()["count"] >= 1

    # After-cutoff wrap-around to next day
    nb_late = client.get("/api/gtfs/next-buses", params={"from_stop": "kakinada", "at_time": "23:45"})
    assert nb_late.status_code == 200
    assert nb_late.json()["count"] >= 1


def test_stops_places_map_and_signals_endpoints() -> None:
    assert client.get("/api/stops").status_code == 200
    assert client.get("/api/stops/samalkot-railway-station").status_code in (200, 404)
    assert client.get("/api/stop-details", params={"lat": 17.0535, "lon": 82.1695, "name": "Samalkot"}).status_code == 200
    assert client.get("/api/places/search", params={"q": "Samalkot", "limit": 5}).status_code == 200
    for cat in ("all", "bus_stop", "auto_stand", "hospitals", "temples"):
        assert client.get("/api/pois", params={"min_lat": 17.0, "max_lat": 17.1, "min_lon": 82.1, "max_lon": 82.2, "category": cat}).status_code == 200
    assert client.get("/api/signals", params={"min_lat": 16.95, "max_lat": 17.10, "min_lon": 82.10, "max_lon": 82.26}).status_code == 200
    assert client.get("/api/buildings", params={"min_lat": 17.0, "max_lat": 17.1, "min_lon": 82.1, "max_lon": 82.2, "zoom": 15}).status_code == 200
    assert client.get("/api/map-features", params={"min_lat": 17.0, "max_lat": 17.1, "min_lon": 82.1, "max_lon": 82.2, "zoom": 13}).status_code == 200
    assert client.get("/api/infrastructure", params={"min_lat": 17.0, "max_lat": 17.1, "min_lon": 82.1, "max_lon": 82.2, "zoom": 11}).status_code == 200
    assert client.get("/api/street-view", params={"lat": 17.0535, "lon": 82.1695}).status_code == 200


def test_offline_bundle() -> None:
    r = client.get("/api/offline/bundle")
    assert r.status_code == 200
    d = r.json()
    assert len(d["stops"]) >= 5
    assert len(d["gtfs_routes"]) >= 10
    assert "te" in d["voice_prompts"] and "hi" in d["voice_prompts"]


def test_resolver_router_and_fare_engine() -> None:
    assert _is_command_phrase("navigate to") is True
    assert _is_command_phrase("Samalkot") is False
    assert clean_place_text("Samalkot station") == "samalkot"
    o, d = split_utterance("Samalkot se Peddapuram jana hai")
    assert o == "Samalkot" and clean_place_text(d) == "peddapuram"
    assert split_utterance("navigate to Samalkot") == (None, "Samalkot")

    res = resolve_utterance("Samalkot station nundi Aditya college ki ela vellali")
    assert res["origin"] is not None
    assert res["destination"] is not None
    for mode in ("transit", "private_auto", "driving"):
        plan = find_best_route(res["origin"], res["destination"], route_mode=mode)
        assert plan["status"] == "ok"
        assert len(plan["legs"]) >= 1
    p2 = plan_route(res["origin"], res["destination"])
    assert p2["status"] == "ok"

    fb = build_fare_breakdown([
        {"mode": "rtc_bus", "distance_km": 10, "duration_mins": 20, "from": {"name": "A"}, "to": {"name": "B"}, "verified": True},
        {"mode": "shared_auto", "distance_km": 4, "duration_mins": 10, "from": {"name": "B"}, "to": {"name": "C"}, "verified": True},
        {"mode": "walk", "distance_km": 0.4, "duration_mins": 5, "from": {"name": "C"}, "to": {"name": "D"}, "verified": True},
    ])
    assert fb["total_estimated_fare_inr"] > 0
    stops_along = find_intermediate_stops([[82.1695, 17.0535], [82.1382, 17.0758]], {"name": "Samalkot", "lat": 17.0535, "lon": 82.1695}, {"name": "Peddapuram", "lat": 17.0758, "lon": 82.1382})
    assert isinstance(stops_along, list)


def test_voice_and_multimodal_endpoints() -> None:
    assert client.get("/api/voice/health").status_code == 200
    assert client.get("/api/voice/languages").status_code == 200

    vp = client.post("/api/voice/process", json={"text": "Samalkot station nundi Aditya college ki ela vellali", "language": "te"})
    assert vp.status_code == 200
    assert vp.json()["detected_language"] == "te"

    asr = client.post("/api/voice/asr", files={"file": ("test.wav", b"RIFF0000WAVEfmt ", "audio/wav")}, data={"language": "te"})
    assert asr.status_code == 200
    assert asr.json()["provider"] in ("bhashini", "browser_fallback")

    tts = client.post("/api/voice/tts", json={"text": "నమస్కారం", "language": "te"})
    assert tts.status_code == 200
    assert tts.json()["format"] == "wav"

    r = client.post(
        "/api/navigate/multimodal",
        json={"utterance": "Samalkot station nundi Aditya college ki ela vellali", "language": "te"},
    )
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "ok"
    assert len(d["segments"]) >= 1
    assert len(d["spoken_steps"]) >= 1
    assert d["total_fare_inr"] > 0

    r_hi = client.post("/api/navigate/multimodal", json={"utterance": "काकीनाडा बस स्टैंड", "language": "hi"})
    assert r_hi.status_code == 200
    assert r_hi.json()["language"] == "hi"

    nav = client.post("/api/navigate", json={"utterance": "Samalkot to Peddapuram", "language": "en"})
    assert nav.status_code == 200
    pre = client.post("/api/ambulance/preempt", json={"dispatch_token": "EMRG_AP108_KKD-108-0412", "tta_seconds": 35, "signal_id": "OSM_SIG_99"})
    assert pre.status_code == 200

    # /api/call-guide auth check (401 without key)
    cg_401 = client.post("/api/call-guide", json={"caller_phone": "9999999999", "spoken_address": "Samalkot", "destination": "Peddapuram"})
    assert cg_401.status_code in (401, 503)


def test_bhashini_ors_and_places_service_with_mocks(monkeypatch) -> None:
    monkeypatch.setenv("BHASHINI_INFERENCE_API_KEY", "test_bhashini_key")
    monkeypatch.setenv("OPENROUTESERVICE_API_KEY", "test_ors_key")

    mock_asr_resp = MagicMock(status_code=200)
    mock_asr_resp.json.return_value = {"pipelineResponse": [{"output": [{"source": "సామర్లకోట"}]}]}
    mock_tts_resp = MagicMock(status_code=200)
    mock_tts_resp.json.return_value = {"pipelineResponse": [{"audio": [{"audioContent": "UklGRg=="}]}]}
    mock_ors_resp = MagicMock(status_code=200)
    mock_ors_resp.json.return_value = {
        "features": [{
            "geometry": {"coordinates": [[82.1695, 17.0535], [82.1750, 17.0600]]},
            "properties": {
                "summary": {"distance": 950.0, "duration": 680.0},
                "segments": [{"steps": [{"instruction": "Head north", "distance": 950.0, "duration": 680.0, "name": "Station Rd"}]}],
            },
        }]
    }

    with patch("app.bhashini_ors.httpx.AsyncClient") as mock_cli_cls:
        cli = AsyncMock()
        mock_cli_cls.return_value.__aenter__.return_value = cli
        cli.post.return_value = mock_asr_resp
        a = asyncio.run(bhashini_asr(b"RIFF", "te"))
        assert a["ok"] and a["provider"] == "bhashini"

        cli.post.return_value = mock_tts_resp
        t = asyncio.run(bhashini_tts("నమస్కారం", "te"))
        assert t["ok"] and t["audio_base64"] == "UklGRg=="

        cli.post.return_value = mock_ors_resp
        seg = asyncio.run(ors_segment_route(17.0535, 82.1695, 17.0600, 82.1750, "foot-walking"))
        assert seg["provider"] == "openrouteservice"
        assert seg["geometry"][0] == [17.0535, 82.1695]

    # Exercise places_service local functions
    sd = asyncio.run(get_stop_details(lat=17.0535, lon=82.1695, name="Samalkot"))
    assert sd["status"] == "ok"
    sv = asyncio.run(get_street_view(17.0535, 82.1695))
    assert "images" in sv
    inf = asyncio.run(get_infrastructure(17.0, 17.08, 82.1, 82.2, zoom=11))
    assert inf["status"] == "ok"
    sigs, crs, rnd, st = asyncio.run(fetch_overpass_signals_bbox(17.0, 17.05, 82.1, 82.15))
    assert isinstance(sigs, list)


def test_bcrypt_and_rbac_403_and_audit_log(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(main_mod, "_users_file", lambda: tmp_path / "users.json")
    pw_hash = hash_password("SecurePass123!")
    assert verify_password("SecurePass123!", pw_hash)
    assert not verify_password("WrongPass", pw_hash)

    suffix = uuid.uuid4().hex[:8]
    t_email = f"traveller_{suffix}@test.in"
    c_email = f"contrib_{suffix}@test.in"
    a_email = f"admin_{suffix}@test.in"

    r_t = client.post("/api/auth/register", json={"email": t_email, "password": "Password1!", "name": "Traveller", "role": "traveller"})
    assert r_t.status_code == 200
    assert "password_hash" not in str(r_t.json())
    t_tok = r_t.json()["access_token"]

    r_c = client.post("/api/auth/register", json={"email": c_email, "password": "Password1!", "name": "Contributor", "role": "contributor"})
    assert r_c.status_code == 200
    c_tok = r_c.json()["access_token"]

    r_a = client.post("/api/auth/register", json={"email": a_email, "password": "Password1!", "name": "Admin", "role": "admin"})
    assert r_a.status_code == 200
    a_tok = r_a.json()["access_token"]

    assert client.post("/api/auth/login", json={"email": t_email, "password": "Password1!"}).status_code == 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {t_tok}"})
    assert me.status_code == 200 and me.json()["user"]["role"] == "traveller"

    # Traveller calling /api/crowdsource -> 403 Forbidden
    cs_403 = client.post(
        "/api/crowdsource",
        headers={"Authorization": f"Bearer {t_tok}"},
        json={"name": "Test Auto Stand", "lat": 17.05, "lon": 82.16, "type": "auto_stand"},
    )
    assert cs_403.status_code == 403

    # Traveller and Contributor calling /api/admin/* -> 403 Forbidden
    assert client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {t_tok}"}).status_code == 403
    assert client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {c_tok}"}).status_code == 403
    assert client.post("/api/admin/verify-stop", headers={"Authorization": f"Bearer {c_tok}"}, json={"stop_id": "samalkot-railway-station"}).status_code == 403

    # Admin calling /api/admin/audit-logs & verify-stop -> 200 OK
    logs_res = client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {a_tok}"})
    assert logs_res.status_code == 200 and len(logs_res.json()["logs"]) >= 4
    ver_res = client.post("/api/admin/verify-stop", headers={"Authorization": f"Bearer {a_tok}"}, json={"stop_id": "samalkot-railway-station", "verified": True})
    assert ver_res.status_code == 200

    # Google auth & save route (uses tmp_path/users.json)
    assert client.post("/api/auth/google", json={"email": t_email, "name": "Traveller"}).status_code == 200
    assert client.post("/api/users/save-route", json={"email": t_email, "route_summary": {"route_id": "r1", "from": "A", "to": "B"}}).status_code == 200


def test_rate_limiting_429() -> None:
    got_429 = False
    for _ in range(35):
        resp = client.post("/api/auth/login", json={"email": "nobody@test.in", "password": "bad"})
        if resp.status_code == 429:
            got_429 = True
            break
    assert got_429, "Expected HTTP 429 Too Many Requests from slowapi rate limiter"
