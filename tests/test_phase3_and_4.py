"""Phase 3 & Phase 4 tests: Sarvam fallback, Gemini NLU, and travel slot extraction."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.ai.conversation import ConversationEngine
from app.ai.gemini_assistant import GeminiAssistant
from app.ai.speech_to_text import CompositeSTTProvider, MockSTTProvider, SarvamSTTProvider
from app.ai.text_to_speech import CompositeTTSProvider, MockTTSProvider, SarvamTTSProvider
from app.config import Settings
from app.main import app
from app.models.conversation import (
    ConversationIntent,
    GeminiTurnOutput,
    TransportPreference,
    TravelSlots,
)
from app.services.sarvam_service import SarvamService
from app.telephony.call_session import SessionManager


def test_composite_providers_fall_back_when_sarvam_unconfigured():
    settings = Settings(sarvam_api_key="your_sarvam_api_key")
    service = SarvamService(settings=settings)
    stt = CompositeSTTProvider(
        primary=SarvamSTTProvider(service=service),
        fallback=MockSTTProvider(canned_text="Hindi", detected_language="en"),
    )
    tts = CompositeTTSProvider(
        primary=SarvamTTSProvider(service=service),
        fallback=MockTTSProvider(),
    )

    stt_res = stt.transcribe(b"dummy")
    tts_res = tts.synthesize("Hello", language_code="en")
    assert stt_res.provider == "mock_stt"
    assert stt_res.text == "Hindi"
    assert tts_res.provider == "mock_tts"


def test_verify_sarvam_endpoint_when_unconfigured():
    client = TestClient(app)
    resp = client.post("/api/v1/languages/verify-sarvam")
    assert resp.status_code == 200
    data = resp.json()
    assert "asr_supported_languages" in data
    assert "tts_supported_languages" in data
    assert "te" in data["tts_supported_languages"]
    assert "sat" not in data["tts_supported_languages"]


def test_gemini_assistant_structured_extraction_with_mocked_client():
    class FakeModels:
        def generate_content(self, model, contents, config):
            parsed = GeminiTurnOutput(
                intent=ConversationIntent.PROVIDE_TRAVEL_INFO,
                starting_location="Samalkot",
                destination="Aditya College",
                preferred_transport=TransportPreference.UNKNOWN,
                additional_requirements=["student_commute"],
                reply_in_caller_language=(
                    "సరే! మీరు సామర్లకోట నుంచి ఆదిత్య కాలేజీకి వెళ్లాలనుకుంటున్నారు. "
                    "మీరు బస్సులో వెళ్లాలనుకుంటున్నారా, షేర్ ఆటోలోనా, లేక సులభమైన మార్గం కావాలా?"
                ),
            )
            return SimpleNamespace(parsed=parsed, text=parsed.model_dump_json())

    fake_client = SimpleNamespace(models=FakeModels())
    assistant = GeminiAssistant(
        settings=Settings(gemini_api_key="test-gemini-key"),
        genai_client=fake_client,
    )

    result = assistant.process_travel_turn(
        utterance="Naku Samalkot nunchi Aditya college vellali.",
        current_slots=TravelSlots(language_code="te"),
        history=[],
        language_code="te",
    )
    assert result.ai_provider == "gemini"
    assert result.travel_slots.starting_location == "Samalkot"
    assert result.travel_slots.destination == "Aditya College"
    assert result.travel_slots.language_code == "te"
    assert "student_commute" in result.travel_slots.additional_requirements
    assert result.ready_for_route_lookup is False


def test_offline_fallback_handles_code_mixed_examples_and_session_flow():
    offline_assistant = GeminiAssistant(settings=Settings(gemini_api_key=""))
    manager = SessionManager(
        conversation=ConversationEngine(assistant=offline_assistant)
    )
    session = manager.create_session(channel="simulated")

    t1 = manager.process_turn(session.session_id, "Telugu", auto_lookup_route=False)
    assert t1.selected_language_code == "te"

    t2 = manager.process_turn(
        session.session_id,
        "Naku Samalkot nunchi Aditya college vellali.",
        auto_lookup_route=False,
    )
    assert t2.travel_slots.starting_location == "Samalkot"
    assert t2.travel_slots.destination == "Aditya college"
    assert t2.ready_for_route_lookup is False

    t3 = manager.process_turn(session.session_id, "bus", auto_lookup_route=False)
    assert t3.travel_slots.preferred_transport == TransportPreference.BUS
    assert t3.travel_slots.language_code == "te"
    assert t3.ready_for_route_lookup is True
    assert t3.stage.value == "ready_for_route_lookup"


def test_offline_fallback_handles_hindi_code_mixed_and_destination_only():
    assistant = GeminiAssistant(settings=Settings(gemini_api_key=""))

    hi_res = assistant.process_travel_turn(
        utterance="Mujhe railway station se college jaana hai.",
        current_slots=TravelSlots(language_code="hi"),
        history=[],
        language_code="hi",
    )
    assert hi_res.ai_provider == "rule_based_fallback"
    assert hi_res.travel_slots.starting_location == "railway station"
    assert hi_res.travel_slots.destination == "college"

    en_res = assistant.process_travel_turn(
        utterance="I want to go to Aditya College.",
        current_slots=TravelSlots(language_code="en"),
        history=[],
        language_code="en",
    )
    assert en_res.travel_slots.destination == "Aditya College"
    assert en_res.travel_slots.starting_location is None
    assert "where are you" in en_res.reply_text.lower()
