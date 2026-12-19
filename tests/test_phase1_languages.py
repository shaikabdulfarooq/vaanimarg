"""Phase 1 tests: FastAPI backend and configurable Indian language registry."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "Welcome to VaaniMarg!" in data["greeting"]
    assert data["health"] == "/health"


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["languages"]["total_registered"] >= 22
    assert data["languages"]["fully_voice_supported"] == 11
    assert isinstance(data["integrations_configured"]["sarvam"], bool)
    assert isinstance(data["integrations_configured"]["gemini"], bool)
    assert isinstance(data["integrations_configured"]["exotel"], bool)


def test_list_all_requested_indian_languages():
    response = client.get("/api/v1/languages")
    assert response.status_code == 200
    items = response.json()
    codes = {item["code"] for item in items}

    expected_codes = {
        "te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa", "or",
        "as", "ur", "sa", "ks", "kok", "mni", "ne", "brx", "doi",
        "sat", "sd", "mai", "en",
    }
    assert expected_codes.issubset(codes)


def test_voice_ready_filter_excludes_incomplete_languages():
    response = client.get("/api/v1/languages?voice_ready_only=true")
    assert response.status_code == 200
    items = response.json()
    assert len(items) > 0
    assert all(item["fully_voice_supported"] for item in items)
    codes = {item["code"] for item in items}
    assert "sat" not in codes  # Santali TTS is marked unavailable
    assert "te" in codes


def test_get_language_by_code_and_sarvam_alias():
    te_resp = client.get("/api/v1/languages/te")
    assert te_resp.status_code == 200
    te_data = te_resp.json()
    assert te_data["name"] == "Telugu"
    assert te_data["native_name"] == "తెలుగు"
    assert te_data["sarvam_asr_code"] == "te-IN"
    assert te_data["sarvam_tts_code"] == "te-IN"
    assert te_data["asr"]["provider"] == "sarvam"
    assert te_data["tts"]["provider"] == "sarvam"
    assert len(te_data["tts"]["voices"]) >= 1
    assert (
        te_data["confirmation_prompt"]
        == "సరే! తెలుగులో మాట్లాడుకుందాం. మీరు ఎక్కడి నుంచి ప్రయాణం ప్రారంభించాలనుకుంటున్నారు?"
    )

    # Konkani resolves both via 'kok-IN' and legacy alias 'gom'
    gom_resp = client.get("/api/v1/languages/gom")
    assert gom_resp.status_code == 200
    assert gom_resp.json()["code"] == "kok"


def test_get_unknown_language_returns_404():
    response = client.get("/api/v1/languages/xx-unknown")
    assert response.status_code == 404


def test_resolve_spoken_telugu_exact_and_fuzzy():
    resp = client.post("/api/v1/languages/resolve", json={"utterance": "Telugu"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["matched"] is True
    assert data["needs_clarification"] is False
    assert data["selected_language"]["code"] == "te"
    assert data["effective_voice_language"] == "te"
    assert data["fallback_offered"] is False
    assert (
        data["message"]
        == "సరే! తెలుగులో మాట్లాడుకుందాం. మీరు ఎక్కడి నుంచి ప్రయాణం ప్రారంభించాలనుకుంటున్నారు?"
    )

    fuzzy_resp = client.post("/api/v1/languages/resolve", json={"utterance": "telgu"})
    assert fuzzy_resp.status_code == 200
    assert fuzzy_resp.json()["matched"] is True
    assert fuzzy_resp.json()["selected_language"]["code"] == "te"


def test_resolve_native_script_and_alias():
    hindi_resp = client.post(
        "/api/v1/languages/resolve",
        json={"utterance": "I want to speak in हिन्दी"},
    )
    assert hindi_resp.status_code == 200
    assert hindi_resp.json()["matched"] is True
    assert hindi_resp.json()["selected_language"]["code"] == "hi"

    meitei_resp = client.post(
        "/api/v1/languages/resolve",
        json={"utterance": "Meitei"},
    )
    assert meitei_resp.status_code == 200
    assert meitei_resp.json()["matched"] is True
    assert meitei_resp.json()["selected_language"]["code"] == "mni"


def test_resolve_language_with_missing_tts_offers_honest_fallback():
    resp = client.post("/api/v1/languages/resolve", json={"utterance": "Santali"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["matched"] is True
    assert data["selected_language"]["code"] == "sat"
    assert data["fallback_offered"] is True
    assert data["effective_voice_language"] == "hi"
    assert "unavailable" in data["message"].lower()


def test_resolve_unclear_utterance_never_guesses_randomly():
    resp = client.post("/api/v1/languages/resolve", json={"utterance": "xyz123"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["matched"] is False
    assert data["needs_clarification"] is True
    assert data["selected_language"] is None

    empty_resp = client.post("/api/v1/languages/resolve", json={"utterance": "   "})
    assert empty_resp.status_code == 200
    empty_data = empty_resp.json()
    assert empty_data["matched"] is False
    assert empty_data["needs_clarification"] is True


def test_reload_languages_endpoint():
    resp = client.post("/api/v1/languages/reload")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "reloaded"
    assert data["total_registered"] >= 22
