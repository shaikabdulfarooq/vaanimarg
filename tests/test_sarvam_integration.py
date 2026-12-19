"""Tests for Sarvam AI Saaras ASR, Bulbul TTS, error handling, and end-to-end routing."""

import base64
import io
import json
import wave

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ai.speech_to_text import SarvamSTTProvider, get_stt_provider
from app.ai.text_to_speech import SarvamTTSProvider, get_tts_provider
from app.config import Settings
from app.main import app
from app.services.sarvam_service import SarvamService, SarvamServiceError


def _make_dummy_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 800)
    return buf.getvalue()


def _make_sarvam_service(handler) -> SarvamService:
    settings = Settings(
        sarvam_api_key="test-sarvam-key",
        sarvam_max_retries=2,
        sarvam_timeout_seconds=5.0,
    )
    return SarvamService(
        settings=settings,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_backoff_seconds=0.0,
    )


def test_sarvam_telugu_speech_recognition():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["header_key"] = request.headers.get("api-subscription-key")
        captured["url"] = str(request.url)
        captured["body"] = request.content.decode("utf-8", errors="ignore")
        return httpx.Response(
            200,
            json={
                "request_id": "req_te_1",
                "transcript": "నాకు సామర్లకోట బస్టాండ్ నుంచి ఆదిత్య యూనివర్సిటీకి వెళ్ళాలి",
                "language_code": "te-IN",
            },
        )

    service = _make_sarvam_service(handler)
    stt = SarvamSTTProvider(service=service)
    res = stt.transcribe(_make_dummy_wav_bytes(), language_hint="te")

    assert captured["header_key"] == "test-sarvam-key"
    assert captured["url"].endswith("/speech-to-text")
    assert "saaras:v4" in captured["body"]
    assert "te-IN" in captured["body"]
    assert res.provider == "sarvam_saaras_asr"
    assert res.detected_language == "te"
    assert "సామర్లకోట" in res.text


def test_sarvam_hindi_speech_recognition():
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("utf-8", errors="ignore")
        assert "hi-IN" in body
        return httpx.Response(
            200,
            json={
                "request_id": "req_hi_1",
                "transcript": "मुझे रेलवे स्टेशन से कॉलेज जाना है",
                "language_code": "hi-IN",
            },
        )

    stt = SarvamSTTProvider(service=_make_sarvam_service(handler))
    res = stt.transcribe(_make_dummy_wav_bytes(), language_hint="hi")

    assert res.provider == "sarvam_saaras_asr"
    assert res.detected_language == "hi"
    assert res.text == "मुझे रेलवे स्टेशन से कॉलेज जाना है"


def test_sarvam_tamil_speech_recognition():
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("utf-8", errors="ignore")
        assert "ta-IN" in body
        return httpx.Response(
            200,
            json={
                "request_id": "req_ta_1",
                "transcript": "எனக்கு பேருந்து நிலையத்தில் இருந்து கல்லூரிக்கு செல்ல வேண்டும்",
                "language_code": "ta-IN",
            },
        )

    stt = SarvamSTTProvider(service=_make_sarvam_service(handler))
    res = stt.transcribe(_make_dummy_wav_bytes(), language_hint="ta")

    assert res.provider == "sarvam_saaras_asr"
    assert res.detected_language == "ta"
    assert "பேருந்து" in res.text


def test_sarvam_tts_generation_and_language_support_check():
    wav_bytes = _make_dummy_wav_bytes()
    fake_b64 = base64.b64encode(wav_bytes).decode("ascii")
    seen_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"request_id": "tts_1", "audios": [fake_b64]},
        )

    service = _make_sarvam_service(handler)
    tts = SarvamTTSProvider(service=service)

    # Supported Telugu TTS
    te_res = tts.synthesize("సరే!", language_code="te", sample_rate_hz=8000)
    assert te_res.provider == "sarvam_bulbul_tts"
    assert te_res.audio_bytes == wav_bytes
    assert te_res.sample_rate_hz == 8000
    assert seen_payloads[0]["target_language_code"] == "te-IN"
    assert seen_payloads[0]["model"] == "bulbul:v3"

    # Odia uses 'od-IN' in Sarvam Bulbul
    or_res = service.text_to_speech("ନମସ୍କାର", language_code="or")
    assert or_res.sarvam_language_code == "od-IN"

    # Unsupported TTS language (Santali) must be rejected BEFORE calling API
    sat_res = tts.synthesize("Johar", language_code="sat")
    assert sat_res.audio_bytes == b""
    assert "unavailable" in sat_res.error.lower() or "does not support" in sat_res.error.lower()
    assert len(seen_payloads) == 2


def test_sarvam_invalid_api_key_fails_fast_without_retry():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(401, json={"error": "Invalid API key"})

    service = _make_sarvam_service(handler)

    with pytest.raises(SarvamServiceError) as exc_info:
        service.speech_to_text(_make_dummy_wav_bytes(), language_code="te")

    assert exc_info.value.code == "authentication_error"
    assert exc_info.value.status_code == 401
    assert calls["count"] == 1  # Never retries 401

    stt_res = SarvamSTTProvider(service=service).transcribe(_make_dummy_wav_bytes(), "te")
    assert stt_res.text == ""
    assert "rejected the subscription key" in stt_res.error


def test_sarvam_network_and_timeout_retries_then_handles_failure():
    attempts = {"count": 0}

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 2:
            return httpx.Response(503, json={"error": "Temporary overload"})
        return httpx.Response(
            200,
            json={"request_id": "ok_after_retry", "transcript": "Telugu", "language_code": "en-IN"},
        )

    flaky_service = _make_sarvam_service(flaky_handler)
    ok_res = flaky_service.speech_to_text(_make_dummy_wav_bytes())
    assert attempts["count"] == 2
    assert ok_res.transcript == "Telugu"

    def always_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("Simulated network timeout", request=request)

    timeout_service = _make_sarvam_service(always_timeout)
    with pytest.raises(SarvamServiceError) as exc_info:
        timeout_service.text_to_speech("Hello", language_code="en")
    assert exc_info.value.code == "timeout"


def test_end_to_end_audio_route_flow_with_sarvam_asr_and_tts():
    wav_bytes = _make_dummy_wav_bytes()
    fake_b64 = base64.b64encode(wav_bytes).decode("ascii")
    transcripts = iter(
        [
            ("Telugu", "en-IN"),
            ("Naku Samalkot Bus Stand nunchi Aditya University vellali", "te-IN"),
            ("easiest", "te-IN"),
        ]
    )
    tts_texts = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/speech-to-text"):
            text, lang = next(transcripts)
            return httpx.Response(
                200,
                json={"request_id": "asr_e2e", "transcript": text, "language_code": lang},
            )
        body = json.loads(request.content.decode("utf-8"))
        tts_texts.append((body["target_language_code"], body["text"]))
        return httpx.Response(
            200,
            json={"request_id": "tts_e2e", "audios": [fake_b64]},
        )

    from app.ai.conversation import ConversationEngine
    from app.ai.gemini_assistant import GeminiAssistant
    from app.automation.location_finder import LocationFinder
    from app.automation.route_finder import RouteFinder
    from app.services.geographical_api import GeographicalAPIService
    from app.telephony.call_session import SessionManager, get_session_manager

    sarvam = _make_sarvam_service(handler)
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
    app.dependency_overrides[get_stt_provider] = lambda: SarvamSTTProvider(service=sarvam)
    app.dependency_overrides[get_tts_provider] = lambda: SarvamTTSProvider(service=sarvam)
    app.dependency_overrides[get_session_manager] = lambda: mock_manager

    try:
        client = TestClient(app)
        session = client.post("/api/v1/sessions", json={"channel": "simulated"}).json()
        sid = session["session_id"]

        # Turn 1: Caller speaks "Telugu" -> Sarvam ASR -> Session locks Telugu -> Sarvam TTS speaks Telugu
        r1 = client.post(
            f"/api/v1/sessions/{sid}/audio-turn",
            files={"audio_file": ("t1.wav", wav_bytes, "audio/wav")},
            data={"include_tts_audio": "true"},
        ).json()
        assert r1["stt_provider"] == "sarvam_saaras_asr"
        assert r1["tts_provider"] == "sarvam_bulbul_tts"
        assert r1["selected_language_code"] == "te"

        # Turn 2: Caller speaks code-mixed Telugu trip -> Geographical API / RouteFinder
        r2 = client.post(
            f"/api/v1/sessions/{sid}/audio-turn",
            files={"audio_file": ("t2.wav", wav_bytes, "audio/wav")},
            data={"include_tts_audio": "true"},
        ).json()
        final = r2
        if final["stage"] != "route_provided":
            final = client.post(
                f"/api/v1/sessions/{sid}/audio-turn",
                files={"audio_file": ("t3.wav", wav_bytes, "audio/wav")},
                data={"include_tts_audio": "true"},
            ).json()

        assert final["stage"] == "route_provided"
        assert final["route_plan"]["found"] is True
        assert final["route_plan"]["best_option"]["total_fare_inr"] == 35.0
        assert final["tts_language_code"] == "te"
        assert final["tts_provider"] == "sarvam_bulbul_tts"
        assert final["tts_audio_base64"] == fake_b64
        assert any(lang == "te-IN" for lang, _ in tts_texts)
    finally:
        app.dependency_overrides.clear()
