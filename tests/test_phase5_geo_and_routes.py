"""Phase 5 tests: Geographical API integration, landmark matching, and route/fare automation."""

import json

import httpx
from fastapi.testclient import TestClient

from app.ai.conversation import ConversationEngine
from app.ai.gemini_assistant import GeminiAssistant
from app.automation.location_finder import LocationFinder
from app.automation.route_finder import RouteFinder
from app.config import Settings
from app.main import app
from app.services.geographical_api import GeographicalAPIService
from app.telephony.call_session import SessionManager, get_session_manager


def _mock_dev_geo() -> GeographicalAPIService:
    return GeographicalAPIService(
        settings=Settings(geo_api_base_url="", use_mock_geo_data=True)
    )


def test_live_geographical_api_uses_post_navigate_and_x_api_key():
    captured_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(
            {
                "method": request.method,
                "url": str(request.url),
                "x_api_key": request.headers.get("x-api-key"),
                "body": request.content.decode("utf-8", errors="ignore"),
            }
        )
        url = str(request.url)
        if "/api/stops" in url:
            return httpx.Response(
                200,
                json={
                    "curated_matches": [
                        {
                            "stop_id": "samalkot-bus-stand",
                            "name": "Samalkot Bus Stand",
                            "type": "bus_station",
                            "district": "Kakinada",
                            "lat": 17.0531,
                            "lon": 82.1766,
                            "aliases": ["samalkot bus"],
                        },
                        {
                            "stop_id": "aditya-university",
                            "name": "Aditya University",
                            "type": "landmark",
                            "district": "Kakinada",
                            "lat": 17.0897,
                            "lon": 82.0669,
                            "aliases": ["aditya college"],
                        },
                    ],
                    "db_matches": [],
                },
            )
        if "/api/navigate" in url:
            return httpx.Response(
                200,
                json={
                    "routes": [
                        {
                            "option_id": "live_r1",
                            "summary": "Take bus from Samalkot Bus Stand to Surampalem. Take shared auto to Aditya University.",
                            "legs": [
                                {
                                    "mode": "bus",
                                    "from_stop": "Samalkot Bus Stand",
                                    "to_stop": "Surampalem",
                                    "fare_inr": 25.0,
                                    "fare_available": True,
                                },
                                {
                                    "mode": "shared_auto",
                                    "from_stop": "Surampalem",
                                    "to_stop": "Aditya University",
                                    "fare_inr": 10.0,
                                    "fare_available": True,
                                },
                            ],
                            "transfer_points": ["Surampalem"],
                            "source": "geographical_api",
                        }
                    ]
                },
            )
        return httpx.Response(404, json={"detail": "Not Found"})

    settings = Settings(
        geo_api_base_url="https://vaanimarg-api-latest.onrender.com",
        geo_api_key="test-geo-secret",
        geo_api_auth_header="X-API-Key",
        use_mock_geo_data=False,
    )
    geo = GeographicalAPIService(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert geo.is_live_configured is True

    finder = RouteFinder(geo_service=geo, location_finder=LocationFinder(geo_service=geo))
    plan = finder.find_routes("Samalkot Bus Stand", "Aditya University", "easiest", language_code="te")

    navigate_calls = [r for r in captured_requests if "/api/navigate" in r["url"]]
    assert len(navigate_calls) == 1
    assert navigate_calls[0]["method"] == "POST"
    assert navigate_calls[0]["x_api_key"] == "test-geo-secret"
    assert json.loads(navigate_calls[0]["body"])["language"] == "te"
    assert plan.found is True
    assert plan.is_mock_data is False
    assert plan.best_option.total_fare_inr == 35.0


def test_production_refuses_mock_geo_data_without_base_url():
    settings = Settings(
        app_env="production",
        geo_api_base_url="",
        use_mock_geo_data=True,
    )
    geo = GeographicalAPIService(settings=settings)
    try:
        geo.search_locations("Samalkot")
        assert False, "Expected RuntimeError in production without live geo URL"
    except RuntimeError as exc:
        assert "not configured" in str(exc).lower()


def test_ambiguous_landmark_asks_clarification_instead_of_guessing():
    finder = LocationFinder(geo_service=_mock_dev_geo())
    res = finder.resolve_spoken_location("Samalkot")
    assert res.matched is False
    assert res.ambiguous is True
    assert res.needs_confirmation is True
    assert len(res.candidates) >= 2
    assert "which one" in res.message.lower()


def test_networkx_multihop_transfer_and_missing_fare_honesty():
    geo = _mock_dev_geo()
    finder = RouteFinder(geo_service=geo, location_finder=LocationFinder(geo_service=geo))

    plan = finder.find_routes("Samalkot Bus Stand", "Aditya University", "easiest")
    assert plan.found is True
    assert plan.is_mock_data is True
    assert len(plan.best_option.legs) == 2
    assert plan.best_option.transfer_points == ["Surampalem Transfer Point"]
    assert plan.best_option.total_fare_inr == 35.0
    assert plan.best_option.fare_status == "available"

    no_fare_plan = finder.find_routes("Kakinada RTC Complex", "Peddapuram Bus Stand", "shared_auto")
    assert no_fare_plan.found is True
    assert no_fare_plan.best_option.fare_status == "unavailable"
    assert no_fare_plan.best_option.total_fare_inr is None

    no_route = finder.find_routes("Samalkot Bus Stand", "Maredumilli Forest Hamlet", "easiest")
    assert no_route.found is False


def test_end_to_end_session_resolves_route_in_telugu():
    geo = _mock_dev_geo()
    manager = SessionManager(
        conversation=ConversationEngine(
            assistant=GeminiAssistant(settings=Settings(gemini_api_key=""))
        ),
        route_finder=RouteFinder(
            geo_service=geo,
            location_finder=LocationFinder(geo_service=geo),
        ),
    )
    app.dependency_overrides[get_session_manager] = lambda: manager

    try:
        client = TestClient(app)
        s = client.post("/api/v1/sessions", json={"channel": "simulated"}).json()
        sid = s["session_id"]

        t1 = client.post(f"/api/v1/sessions/{sid}/turn", json={"utterance": "Telugu"}).json()
        assert t1["selected_language_code"] == "te"

        t2 = client.post(
            f"/api/v1/sessions/{sid}/turn",
            json={"utterance": "Naku Samalkot Bus Stand nunchi Aditya University vellali"},
        ).json()
        assert t2["stage"] == "language_confirmed"

        t3 = client.post(
            f"/api/v1/sessions/{sid}/turn", json={"utterance": "easiest"}
        ).json()
        assert t3["stage"] == "route_provided"
        assert t3["route_plan"]["found"] is True
        assert t3["route_plan"]["best_option"]["total_fare_inr"] == 35.0
        assert t3["tts_language_code"] == "te"
    finally:
        app.dependency_overrides.clear()
