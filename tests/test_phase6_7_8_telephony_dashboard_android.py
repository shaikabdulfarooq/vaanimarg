"""Phases 6, 7, and 8 tests: Exotel streaming, Agent Dashboard, and Android client."""

import base64
import json

from fastapi.testclient import TestClient

from app.ai.speech_to_text import MockSTTProvider, get_stt_provider
from app.ai.text_to_speech import MockTTSProvider, get_tts_provider
from app.main import app


def test_exotel_incoming_passthru_and_human_escalation_dashboard():
    client = TestClient(app)

    # 1. Incoming Exotel call creates a session linked to CallSid
    call_sid = "CA_TEST_98765"
    inc = client.get(
        f"/api/v1/telephony/exotel/incoming?CallSid={call_sid}&CallFrom=%2B919876543210&CallTo=%2B914412345678"
    )
    assert inc.status_code == 200
    session_id = inc.json()["session_id"]

    # Before escalation, Passthru returns 302 (no transfer)
    pt_before = client.get(f"/api/v1/telephony/exotel/passthru?CallSid={call_sid}", follow_redirects=False)
    assert pt_before.status_code == 302

    # 2. Caller selects Telugu, then asks for human support
    client.post(f"/api/v1/sessions/{session_id}/turn", json={"utterance": "Telugu"})
    esc = client.post(
        f"/api/v1/sessions/{session_id}/turn",
        json={"utterance": "Please connect me to a human agent"},
    )
    assert esc.status_code == 200
    assert esc.json()["handoff_triggered"] is True
    assert esc.json()["stage"] == "needs_human_help"

    # Now Passthru returns 200 (route to Exotel Connect Applet -> human agent)
    pt_after = client.get(f"/api/v1/telephony/exotel/passthru?CallSid={call_sid}")
    assert pt_after.status_code == 200
    assert pt_after.json()["transfer"] is True
    assert pt_after.json()["selected_language"] == "te"

    # 3. Verify Phase 7 Agent Dashboard lists & resolves the ticket
    dash_html = client.get("/dashboard")
    assert dash_html.status_code == 200
    assert "VaaniMarg" in dash_html.text

    tickets = client.get("/api/v1/dashboard/tickets?status_filter=open").json()
    matched = [t for t in tickets if t["session_id"] == session_id]
    assert len(matched) == 1
    assert matched[0]["selected_language"] == "te"
    assert len(matched[0]["history"]) >= 3

    resolved = client.post(
        f"/api/v1/dashboard/tickets/{session_id}/resolve",
        json={
            "assigned_agent": "agent_anita",
            "agent_notes": "Guided caller to Samalkot Bus Stand.",
            "status": "resolved",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["assigned_agent"] == "agent_anita"


def test_exotel_agentstream_bidirectional_websocket():
    app.dependency_overrides[get_stt_provider] = lambda: MockSTTProvider(
        canned_text="Telugu", detected_language="en"
    )
    app.dependency_overrides[get_tts_provider] = lambda: MockTTSProvider()

    try:
        client = TestClient(app)
        with client.websocket_connect("/ws/exotel/stream") as ws:
            ws.send_text(json.dumps({"event": "connected", "protocol": "Call"}))
            ws.send_text(
                json.dumps(
                    {
                        "event": "start",
                        "stream_sid": "MZ_STREAM_1",
                        "start": {
                            "call_sid": "CA_WS_101",
                            "media_format": {"encoding": "raw/slin", "sample_rate": 8000, "channels": 1},
                        },
                    }
                )
            )

            # Should receive outbound greeting audio chunks
            greeting_msg = json.loads(ws.receive_text())
            assert greeting_msg["event"] == "media"
            assert greeting_msg["stream_sid"] == "MZ_STREAM_1"

            # Send 24000 bytes of PCM audio (exceeds default threshold -> triggers STT + language switch + TTS)
            pcm_chunk = base64.b64encode(b"\x01\x00" * 12000).decode("ascii")
            ws.send_text(
                json.dumps(
                    {
                        "event": "media",
                        "stream_sid": "MZ_STREAM_1",
                        "media": {"track": "inbound", "payload": pcm_chunk},
                    }
                )
            )

            reply_msg = json.loads(ws.receive_text())
            assert reply_msg["event"] == "media"
            decoded = base64.b64decode(reply_msg["media"]["payload"]).decode("utf-8")
            assert decoded.startswith("MOCK_AUDIO:te:")

            ws.send_text(json.dumps({"event": "stop", "stream_sid": "MZ_STREAM_1"}))
    finally:
        app.dependency_overrides.clear()


def test_exotel_account_check_when_unconfigured():
    from app.config import Settings
    from app.telephony.exotel_webhook import check_exotel_account_capabilities

    unconfigured = check_exotel_account_capabilities(
        Settings(exotel_account_sid="", exotel_api_key="", exotel_api_token="")
    )
    assert unconfigured["configured"] is False
    assert unconfigured["verified"] is False

    client = TestClient(app)
    resp = client.get("/api/v1/telephony/exotel/account-check")
    assert resp.status_code == 200
    assert isinstance(resp.json()["configured"], bool)


def test_android_gps_permission_and_unified_voice_flow():
    from app.ai.conversation import ConversationEngine
    from app.ai.gemini_assistant import GeminiAssistant
    from app.automation.location_finder import LocationFinder
    from app.automation.route_finder import RouteFinder
    from app.config import Settings
    from app.services.geographical_api import (
        GeographicalAPIService,
        get_geographical_api_service,
    )
    from app.telephony.call_session import SessionManager, get_session_manager

    mock_geo = GeographicalAPIService(
        settings=Settings(geo_api_base_url="", use_mock_geo_data=True)
    )
    mock_manager = SessionManager(
        conversation=ConversationEngine(
            assistant=GeminiAssistant(settings=Settings(gemini_api_key=""))
        ),
        route_finder=RouteFinder(
            geo_service=mock_geo,
            location_finder=LocationFinder(geo_service=mock_geo),
        ),
    )
    app.dependency_overrides[get_tts_provider] = lambda: MockTTSProvider()
    app.dependency_overrides[get_geographical_api_service] = lambda: mock_geo
    app.dependency_overrides[get_session_manager] = lambda: mock_manager
    try:
        client = TestClient(app)

        # 1. GPS stops endpoint must reject when permission is False
        denied = client.post(
            "/api/v1/android/gps-stops",
            json={"latitude": 17.0531, "longitude": 82.1766, "gps_permission_granted": False},
        )
        assert denied.status_code == 403

        # 2. Permitted GPS returns nearby stops
        allowed = client.post(
            "/api/v1/android/gps-stops",
            json={"latitude": 17.0531, "longitude": 82.1766, "gps_permission_granted": True},
        )
        assert allowed.status_code == 200
        assert allowed.json()[0]["name"] == "Samalkot Bus Stand"

        # 3. Unified Android voice query: select Telugu -> ask destination with GPS origin -> get route
        q1 = client.post(
            "/api/v1/android/voice-query",
            json={"utterance": "Telugu", "gps_permission_granted": False},
        ).json()
        sid = q1["session_id"]
        assert q1["selected_language_code"] == "te"
        assert q1["tts_audio_base64"] is not None

        q2 = client.post(
            "/api/v1/android/voice-query",
            json={
                "session_id": sid,
                "utterance": "Naku Samalkot Bus Stand nunchi Aditya University vellali",
                "gps_permission_granted": True,
                "latitude": 17.0531,
                "longitude": 82.1766,
            },
        ).json()
        assert len(q2["nearby_stops"]) >= 1

        q3 = client.post(
            "/api/v1/android/voice-query",
            json={
                "session_id": sid,
                "utterance": "easiest",
                "gps_permission_granted": True,
                "latitude": 17.0531,
                "longitude": 82.1766,
            },
        ).json()
        assert q3["stage"] == "route_provided"
        assert q3["route_plan"]["found"] is True
        assert q3["route_plan"]["best_option"]["total_fare_inr"] == 35.0
    finally:
        app.dependency_overrides.clear()


def test_exotel_full_vad_call_flow_sarvam_route_and_dtmf_transfer():
    import struct
    from app.ai.conversation import ConversationEngine
    from app.ai.gemini_assistant import GeminiAssistant
    from app.ai.speech_to_text import SpeechToTextProvider, STTResult
    from app.automation.location_finder import LocationFinder
    from app.automation.route_finder import RouteFinder
    from app.config import Settings
    from app.services.geographical_api import GeographicalAPIService
    from app.telephony.call_session import SessionManager, get_session_manager
    from app.telephony.exotel_webhook import verify_exotel_webhook_secret

    class SequenceSTT(SpeechToTextProvider):
        def __init__(self):
            self.calls = []
            self.replies = iter([
                ("Telugu", "en"),
                ("Naku Samalkot Bus Stand nunchi Aditya University vellali", "te"),
                ("easiest", "te"),
            ])

        def transcribe(self, audio_bytes: bytes, language_hint=None) -> STTResult:
            self.calls.append(language_hint)
            text, lang = next(self.replies)
            return STTResult(
                text=text,
                detected_language=lang,
                confidence=0.95,
                provider="sarvam_saaras_asr",
            )

    mock_geo = GeographicalAPIService(
        settings=Settings(geo_api_base_url="", use_mock_geo_data=True)
    )
    mock_mgr = SessionManager(
        conversation=ConversationEngine(
            assistant=GeminiAssistant(settings=Settings(gemini_api_key=""))
        ),
        route_finder=RouteFinder(
            geo_service=mock_geo,
            location_finder=LocationFinder(geo_service=mock_geo),
        ),
    )
    seq_stt = SequenceSTT()
    app.dependency_overrides[get_stt_provider] = lambda: seq_stt
    app.dependency_overrides[get_tts_provider] = lambda: MockTTSProvider()
    app.dependency_overrides[get_session_manager] = lambda: mock_mgr

    # Loud 100ms speech chunk (800 samples at amplitude 2000 -> RMS 2000 > 350 threshold)
    speech_frame = base64.b64encode(struct.pack("<800h", *([2000] * 800))).decode("ascii")
    # Silent 100ms chunk (800 samples at 0 -> RMS 0)
    silent_frame = base64.b64encode(b"\x00" * 1600).decode("ascii")

    try:
        client = TestClient(app)

        # Verify webhook secret helper
        sec_cfg = Settings(exotel_webhook_secret="my-secret")
        assert verify_exotel_webhook_secret("my-secret", sec_cfg) is True
        assert verify_exotel_webhook_secret("wrong", sec_cfg) is False

        # Dynamic Voicebot URL endpoint
        vb = client.get("/api/v1/telephony/exotel/voicebot-url?CallSid=CA_VAD_1&CallFrom=%2B919876543210")
        assert vb.status_code == 200
        assert vb.json()["url"].endswith("/ws/exotel/stream")

        with client.websocket_connect("/ws/exotel/stream") as ws:
            ws.send_text(json.dumps({"event": "connected"}))
            ws.send_text(
                json.dumps(
                    {
                        "event": "start",
                        "stream_sid": "MZ_VAD_1",
                        "start": {
                            "call_sid": "CA_VAD_1",
                            "media_format": {"encoding": "raw/slin", "sample_rate": 8000, "channels": 1},
                        },
                    }
                )
            )
            greeting = json.loads(ws.receive_text())
            assert "Welcome to VaaniMarg!" in base64.b64decode(greeting["media"]["payload"]).decode("utf-8")

            # Turn 1: Caller speaks "Telugu" in 100ms chunks + trailing silence
            for _ in range(3):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": speech_frame}}))
            for _ in range(7):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": silent_frame}}))
            r1 = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert r1.startswith("MOCK_AUDIO:te:")

            # Turn 2: Caller speaks Telugu trip query -> ASR receives language_hint='te'
            for _ in range(3):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": speech_frame}}))
            for _ in range(7):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": silent_frame}}))
            r2 = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert r2.startswith("MOCK_AUDIO:te:")

            # Turn 3: Caller says "easiest" -> route computed -> spoken in Telugu
            for _ in range(2):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": speech_frame}}))
            for _ in range(7):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": silent_frame}}))
            r3 = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert "Samalkot Bus Stand" in r3

            # Turn 4: Caller presses keypad '0' for human customer care
            ws.send_text(json.dumps({"event": "dtmf", "dtmf": {"digit": "0"}}))
            r4 = base64.b64decode(json.loads(ws.receive_text())["media"]["payload"]).decode("utf-8")
            assert r4.startswith("MOCK_AUDIO:te:")

        assert seq_stt.calls == [None, "te", "te"]

        # Passthru now returns 200 to trigger Exotel Connect applet to human agent
        pt = client.get("/api/v1/telephony/exotel/passthru?CallSid=CA_VAD_1")
        assert pt.status_code == 200
        assert pt.json()["transfer"] is True
        assert pt.json()["selected_language"] == "te"

        # Status callback logs termination cleanly
        st = client.post(
            "/api/v1/telephony/exotel/status",
            data={"CallSid": "CA_VAD_1", "Status": "completed"},
        )
        assert st.status_code == 200
        assert st.json()["received"] is True
    finally:
        app.dependency_overrides.clear()
