# VaaniMarg – Multilingual AI Voice-Based Public Transportation Assistant

VaaniMarg is an AI-powered, voice-first public transportation assistant designed for India—supporting rural and semi-urban callers on basic keypad phones (via Exotel) as well as Android smartphones.

## Core Stack & Workflow

**User speaks → Sarvam AI Saaras ASR → Gemini / NLU understands the request → VaaniMarg Geographical API & NetworkX find routes, transfers & fares → Gemini generates directions → Sarvam AI Bulbul TTS speaks the directions.**

- **Language Registry & Voice Selection:** 22 scheduled Indian languages + English in [app/data/languages.json](app/data/languages.json), with Sarvam Saaras ASR across all 23 languages and Sarvam Bulbul TTS across all 11 Bulbul-supported languages (`hi-IN`, `bn-IN`, `ta-IN`, `te-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `pa-IN`, `od-IN`, `en-IN`) plus honest fallbacks for other languages.
- **Speech Processing ([app/services/sarvam_service.py](app/services/sarvam_service.py)):** Dedicated Sarvam AI integration for Saaras (`POST https://api.sarvam.ai/speech-to-text`) and Bulbul (`POST https://api.sarvam.ai/text-to-speech`) with `api-subscription-key` authentication, timeouts, retries, and language capability checks.
- **Conversational Intelligence ([app/ai/gemini_assistant.py](app/ai/gemini_assistant.py)):** Gemini structured travel slot extraction (`starting_location`, `destination`, `preferred_transport`, `language_code`, `additional_requirements`) for code-mixed Indian speech.
- **Geographical API & Route Automation ([app/services/geographical_api.py](app/services/geographical_api.py) & [app/automation/](app/automation/)):** RapidFuzz landmark matching, multi-match disambiguation, NetworkX multi-hop bus/shared-auto transfer routing, and verified fare calculation.
- **Exotel Telephony ([app/telephony/](app/telephony/)):** Incoming call webhook, AgentStream bidirectional PCM WebSocket (`/ws/exotel/stream`) using 8 kHz audio, and Passthru call-transfer routing (`/api/v1/telephony/exotel/passthru`).
- **Human Customer-Care Dashboard:** SQLAlchemy persistence ([app/database/](app/database/)) and live Agent Dashboard at `/dashboard`.
- **Android Client:** Unified backend endpoint (`/api/v1/android/voice-query`) and Kotlin Android client in [android/](android/).

---

## Setup & Running Locally (Windows PowerShell)

```powershell
# 1. Activate virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy environment template and configure your API keys (never commit .env!)
Copy-Item .env.example .env
```

### Required Environment Variables (`.env`)

```dotenv
# Sarvam AI (Saaras ASR & Bulbul TTS)
SARVAM_API_KEY=

# Gemini NLU
GEMINI_API_KEY=

# VaaniMarg Geographical API
GEO_API_BASE_URL=https://your-geo-api-base-url
GEO_API_KEY=
USE_MOCK_GEO_DATA=false

# Exotel Telephony
EXOTEL_ACCOUNT_SID=
EXOTEL_API_KEY=
EXOTEL_API_TOKEN=
```

### Start the Server

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Key URLs:
- Swagger API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`
- Verify Sarvam Connectivity: `POST http://127.0.0.1:8000/api/v1/languages/verify-sarvam`
- Human Agent Dashboard: `http://127.0.0.1:8000/dashboard`
- Exotel WebSocket Stream: `ws://127.0.0.1:8000/ws/exotel/stream`

### Exotel Phone Call Setup & Testing

1. **Expose the local backend on a public HTTPS/WSS URL** (for example with ngrok or a cloud deployment like Render):
   ```powershell
   ngrok http 8000
   ```
   Copy the `https://xxxx.ngrok-free.app` URL into `.env` as `PUBLIC_BASE_URL=https://xxxx.ngrok-free.app`.
2. **Verify Exotel account & webhook URLs** (no real phone calls placed):
   ```powershell
   Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/telephony/exotel/account-check
   ```
3. **Configure your Exotel App Bazaar Call Flow** on ExoPhone `09513886363`:
   - **Greeting / Start → Voicebot (AgentStream) Applet:**
     - WebSocket URL: `wss://<your-public-host>/ws/exotel/stream` (or Dynamic URL: `https://<your-public-host>/api/v1/telephony/exotel/voicebot-url`)
     - Media format: `raw/slin` (8000 Hz mono PCM)
   - **Next Applet after Voicebot closes → Passthru Applet (Synchronous):**
     - URL: `https://<your-public-host>/api/v1/telephony/exotel/passthru`
     - **`200` branch → Connect Applet:** dial your human customer-care number (`EXOTEL_AGENT_TRANSFER_NUMBER`) while agents view `/dashboard`.
     - **`302` branch → Hangup Applet:** end call cleanly after route guidance.
   - **Status Callback:** `https://<your-public-host>/api/v1/telephony/exotel/status`

### Laptop Microphone Prototype

```powershell
python scripts/voice_language_prototype.py
```

### Running Tests

```powershell
pytest -v
```
