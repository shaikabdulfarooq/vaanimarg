from fastapi.testclient import TestClient
from main import app
from nlu import build_gazetteer_text, resolve_landmarks, _deterministic_step_by_step
from router import CorridorRouter
from r2_transit import get_gtfs_summary, find_next_buses, get_auto_stands
from r3_offline import build_offline_bundle

client = TestClient(app)


def test_r1_place_matching_te_hi():
    gaz = build_gazetteer_text("corridor_data_enriched.json")
    assert resolve_landmarks("గండేపల్లి వెళ్ళాలి", gaz, use_llm_fallback=False).dest_id == "gandepalli"
    assert resolve_landmarks("सुरमपालेम बस स्टॉप", gaz, use_llm_fallback=False).dest_id == "surampalem_stop"


def test_r1_multimodal_router_and_spoken_steps():
    router = CorridorRouter("corridor_data_enriched.json")
    route = router.find_route("rjy_rtc", "aditya_uni")
    assert route["total_time_min"] > 0
    assert len(route["legs"]) >= 1
    for lang in ("te", "hi", "en"):
        text = _deterministic_step_by_step(route, lang)
        assert len(text) > 20


def test_r2_gtfs_timetables_fares_and_stands():
    summary = get_gtfs_summary()
    assert summary["route_count"] >= 10
    assert summary["trip_count"] > 0
    assert len(get_auto_stands()) >= 5
    buses = find_next_buses("Rajamahendravaram", "Gandepalli")
    assert "buses" in buses


def test_r3_offline_bundle():
    bundle = build_offline_bundle()
    assert bundle["gtfs_route_count"] >= 10
    assert "te" in bundle["offline_audio"]
    assert "alight_500m" in bundle["offline_audio"]["te"]


def test_r4_rbac_and_audit_logs_e2e():
    # 1. Login as traveller -> POST /stands must return 403
    r_trav = client.post("/auth/login", json={"username": "traveller", "password": "traveller123"})
    assert r_trav.status_code == 200
    trav_token = r_trav.json()["access_token"]
    assert "password" not in str(r_trav.json())

    stand_payload = {
        "name": "Test Stand", "lat": 17.08, "lon": 82.06,
        "routes": "Surampalem", "typical_fare": "₹10"
    }
    res_403 = client.post("/stands", json=stand_payload, headers={"Authorization": f"Bearer {trav_token}"})
    assert res_403.status_code == 403

    # 2. Login as contributor -> POST /stands succeeds (200), /admin/audit-logs returns 403
    r_con = client.post("/auth/login", json={"username": "contributor", "password": "contrib123"})
    con_token = r_con.json()["access_token"]
    res_200 = client.post("/stands", json=stand_payload, headers={"Authorization": f"Bearer {con_token}"})
    assert res_200.status_code == 200
    res_audit_403 = client.get("/admin/audit-logs", headers={"Authorization": f"Bearer {con_token}"})
    assert res_audit_403.status_code == 403

    # 3. Login as admin -> /admin/audit-logs succeeds and contains ADD_AUTO_STAND
    r_adm = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    adm_token = r_adm.json()["access_token"]
    res_logs = client.get("/admin/audit-logs", headers={"Authorization": f"Bearer {adm_token}"})
    assert res_logs.status_code == 200
    actions = [log["action"] for log in res_logs.json()["logs"]]
    assert "ADD_AUTO_STAND" in actions


def test_e2e_main_user_flow():
    # End-to-end: route query -> GTFS summary -> auto stands -> offline bundle
    assert client.get("/route?origin=rajanagaram&dest=aditya_uni").status_code == 200
    assert client.get("/gtfs/summary").status_code == 200
    assert client.get("/stands").status_code == 200
    assert client.get("/offline/bundle").status_code == 200