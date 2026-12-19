"""Phase 2 tests: Voice-based language selection, auto detection, and session memory."""

import io
import wave

from fastapi.testclient import TestClient

from app.ai.language_detection import LanguageDetector
from app.ai.speech_to_text import MockSTTProvider, get_stt_provider
from app.ai.text_to_speech import MockTTSProvider, get_tts_provider
from app.main import app
from app.telephony.call_session import OPENING_GREETING, SessionManager, SessionStage


def _make_dummy_wav_bytes() -> bytes:
    """Create a valid minimal 16 kHz mono PCM WAV clip in memory."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


def test_detector_explicit_and_natural_speech():
    detector = LanguageDetector()

    # 1. Explicit spoken language name
    res_te = detector.detect("Telugu")
    assert res_te.matched is True
    assert res_te.language_code == "te"
    assert res_te.detection_method == "explicit_name"

    # 2. Natural speech in Telugu script without saying the word "Telugu"
    res_native = detector.detect("నాకు సామర్లకోట నుండి ఆదిత్య కాలేజీకి బస్సు కావాలి")
    assert res_native.matched is True
    assert res_native.language_code == "te"
    assert res_native.detection_method == "unicode_script"

    # 3. Natural speech in shared Devanagari script with Marathi markers
    res_mr = detector.detect("मला रेल्वे स्टेशनपासून बस हवी आहे")
    assert res_mr.matched is True
    assert res_mr.language_code == "mr"
    assert res_mr.detection_method == "unicode_script"

    # 4. Natural code-mixed speech in Romanized Hindi
    res_roman_hi = detector.detect("Mujhe railway station se college jaana hai")
    assert res_roman_hi.matched is True
    assert res_roman_hi.language_code == "hi"
    assert res_roman_hi.detection_method == "natural_phrase"

    # 5. Natural code-mixed speech in Romanized Telugu
    res_roman_te = detector.detect("Naku Samalkot nunchi Aditya college vellali")
    assert res_roman_te.matched is True
    assert res_roman_te.language_code == "te"
    assert res_roman_te.detection_method == "natural_phrase"


def test_detector_never_guesses_on_unclear_input():
    detector = LanguageDetector()
    unclear = detector.detect("hmm uhh noise 123")
    assert unclear.matched is False
    assert unclear.needs_clarification is True
    assert unclear.language_code is None


def test_session_remembers_language_and_switches_on_request():
    manager = SessionManager()
    session = manager.create_session(channel="laptop_mic")
    assert session.history[0].text == OPENING_GREETING
    assert session.stage == SessionStage.AWAITING_LANGUAGE

    # Caller says "Telugu"
    turn1 = manager.process_turn(session.session_id, "Telugu")
    assert turn1.stage == SessionStage.LANGUAGE_CONFIRMED
    assert turn1.selected_language_code == "te"
    assert turn1.effective_voice_language == "te"
    assert (
        turn1.ai_reply
        == "సరే! తెలుగులో మాట్లాడుకుందాం. మీరు ఎక్కడి నుంచి ప్రయాణం ప్రారంభించాలనుకుంటున్నారు?"
    )

    # Next turn continues in remembered Telugu
    turn2 = manager.process_turn(session.session_id, "సామర్లకోట బస్టాండ్")
    assert turn2.stage == SessionStage.LANGUAGE_CONFIRMED
    assert turn2.effective_voice_language == "te"
    assert turn2.tts_language_code == "te"
    assert turn2.detection_method == "remembered_session_language"

    # Caller changes their mind mid-call
    turn3 = manager.process_turn(session.session_id, "Switch language to Hindi")
    assert turn3.stage == SessionStage.LANGUAGE_CONFIRMED
    assert turn3.selected_language_code == "hi"
    assert turn3.effective_voice_language == "hi"


def test_session_unclear_retries_and_fallback_flow():
    manager = SessionManager()
    session = manager.create_session()

    # Attempt 1: unclear -> asks to repeat, does NOT randomly pick a language
    t1 = manager.process_turn(session.session_id, "zzxxcc")
    assert t1.stage == SessionStage.AWAITING_LANGUAGE
    assert t1.needs_clarification is True
    assert t1.selected_language_code is None

    # Attempt 2: still unclear -> offers simple fallback
    t2 = manager.process_turn(session.session_id, "")
    assert t2.stage == SessionStage.AWAITING_FALLBACK_CONFIRMATION
    assert "hindi" in t2.ai_reply.lower()

    # Caller confirms fallback
    t3 = manager.process_turn(session.session_id, "Yes")
    assert t3.stage == SessionStage.LANGUAGE_CONFIRMED
    assert t3.effective_voice_language == "hi"


def test_session_api_endpoints_and_audio_turn():
    app.dependency_overrides[get_stt_provider] = lambda: MockSTTProvider(
        canned_text="Telugu", detected_language="en"
    )
    app.dependency_overrides[get_tts_provider] = lambda: MockTTSProvider()

    try:
        client = TestClient(app)

        create_resp = client.post("/api/v1/sessions", json={"channel": "laptop_mic"})
        assert create_resp.status_code == 201
        session_id = create_resp.json()["session_id"]
        assert "Welcome to VaaniMarg!" in create_resp.json()["greeting"]

        wav_bytes = _make_dummy_wav_bytes()
        audio_resp = client.post(
            f"/api/v1/sessions/{session_id}/audio-turn",
            files={"audio_file": ("caller.wav", wav_bytes, "audio/wav")},
            data={"include_tts_audio": "true"},
        )
        assert audio_resp.status_code == 200
        payload = audio_resp.json()
        assert payload["caller_transcript"] == "Telugu"
        assert payload["selected_language_code"] == "te"
        assert payload["effective_voice_language"] == "te"
        assert payload["stage"] == "language_confirmed"
        assert payload["stt_provider"] == "mock_stt"
        assert payload["tts_provider"] == "mock_tts"
        assert payload["tts_audio_base64"] is not None

        # Verify session memory persisted across requests
        get_resp = client.get(f"/api/v1/sessions/{session_id}")
        assert get_resp.status_code == 200
        session_data = get_resp.json()
        assert session_data["selected_language_code"] == "te"
        assert session_data["effective_voice_language"] == "te"
        assert len(session_data["history"]) == 3
    finally:
        app.dependency_overrides.clear()
