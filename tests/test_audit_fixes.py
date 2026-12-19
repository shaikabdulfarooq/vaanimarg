"""Audit regression tests: keypad DTMF, noise guard, retries, 422 handling, and exception hygiene."""

import base64
import json
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from app.ai.gemini_assistant import GeminiAssistant
from app.ai.speech_to_text import MockSTTProvider, get_stt_provider
from app.ai.text_to_speech import MockTTSProvider, get_tts_provider
from app.config import Settings
from app.main import app
from app.models.conversation import ConversationIntent, GeminiTurnOutput, TransportPreference, TravelSlots
from app.services.geographical_api import GeographicalAPIService
from app.automation.route_finder import RouteFinder
from app.telephony.websocket_handler import _is_meaningful_transcript


def test_is_meaningful_transcript_filters_silence_hallucinations():
    assert _is_meaningful_transcript("") is False
    assert _is_meaningful_transcript("ఆ.") is False
    assert _is_meaningful_transcript(".") is False
    assert _is_meaningful_transcript("Telugu") is True
    assert _is_meaningful_transcript("తెలుగు") is True


def test_gemini_retries_once_on_503_and_bare_to_fallback():
    attempts = {"count": 0}

    class FlakyModels:
        def generate_content(self, model, contents, config):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RuntimeError("503 UNAVAILABLE")
            parsed = GeminiTurnOutput(
                intent=ConversationIntent.PROVIDE_TRAVEL_INFO,
                starting_location="Samalkot",
                destination="Aditya College",
                preferred_transport=TransportPreference.UNKNOWN,
                reply_in_caller_language="Bus or auto?",
            )
            return SimpleNamespace(parsed=parsed, text=parsed.model_dump_json())

    assistant = GeminiAssistant(
        settings=Settings(gemini_api_key="test-key"),
        genai_client=SimpleNamespace(models=FlakyModels()),
    )
    res = assistant.process_travel_turn("Samalkot to Aditya", TravelSlots(language_code="en"), [], "en")
    assert attempts["count"] == 2
    assert res.ai_provider == "gemini"
    assert res.travel_slots.starting_location == "Samalkot"

    # Offline bare "<origin> to <dest>" parsing
    offline = GeminiAssistant(settings=Settings(gemini_api_key=""))
    fb = offline.process_travel_turn(
        "Samlkot staton to Adtya colge", TravelSlots(language_code="en"), [], "en"
    )
    assert fb.travel_slots.starting_location == "Samlkot staton"
    assert fb.travel_slots.destination == "Adtya colge"


def test_geographical_api_retries_503_and_surfaces_clean_422_detail():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        url = str(request.url)
        if "/api/stops" in url:
            if calls["count"] == 1:
                return httpx.Response(503, json={"detail": "Temporary overload"})
            return httpx.Response(
                200,
                json={
                    "curated_matches": [
                        {"stop_id": "s1", "name": "Samalkot Railway Station", "aliases": ["samalkot"]},
                        {"stop_id": "s2", "name": "Aditya University", "aliases": ["aditya"]},
                    ],
                    "db_matches": [],
                },
            )
        return httpx.Response(422, json={"detail": "Origin could not be resolved."})

    settings = Settings(
        geo_api_base_url="https://vaanimarg-api-latest.onrender.com",
        geo_api_key="test-key",
        use_mock_geo_data=False,
    )
    geo = GeographicalAPIService(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    plan = RouteFinder(geo_service=geo).find_routes("Samalkot Railway Station", "Aditya University")
    assert calls["count"] == 4  # 2 attempts on origin /api/stops (503 retry) + 1 dest /api/stops + 1 /api/navigate
    assert plan.found is False
    assert plan.explanation_text == "Origin could not be resolved."


def test_exotel_websocket_dtmf_language_shortcut_invalid_key_and_malformed_json():
    app.dependency_overrides[get_stt_provider] = lambda: MockSTTProvider(canned_text="ఆ.")
    app.dependency_overrides[get_tts_provider] = lambda: MockTTSProvider()
    try:
        client = TestClient(app)
        with client.websocket_connect("/ws/exotel/stream") as ws:
            ws.send_text("{not-valid-json")
            ws.send_text(
                json.dumps(
                    {
                        "event": "start",
                        "stream_sid": "MZ_DTMF_1",
                        "start": {"call_sid": "CA_DTMF_1", "media_format": {"sample_rate": 8000}},
                    }
                )
            )
            # Greeting
            g = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert "Welcome to VaaniMarg!" in g

            # Invalid keypad input '*' before language selection -> polite error prompt
            ws.send_text(json.dumps({"event": "dtmf", "dtmf": {"digit": "*"}}))
            inv = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert "Invalid keypad input" in inv

            # Valid keypad shortcut '1' -> switches session to Telugu
            ws.send_text(json.dumps({"event": "dtmf", "dtmf": {"digit": "1"}}))
            te_reply = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert te_reply.startswith("MOCK_AUDIO:te:")

            # Invalid keypad input '9' AFTER language already confirmed -> Telugu invalid prompt
            ws.send_text(json.dumps({"event": "dtmf", "dtmf": {"digit": "9"}}))
            te_inv = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert te_inv.startswith("MOCK_AUDIO:te:")

            ws.send_text(json.dumps({"event": "stop", "stream_sid": "MZ_DTMF_1"}))
    finally:
        app.dependency_overrides.clear()
