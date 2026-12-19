# VaaniMarg (HWA26-L43L)

Voice-first, offline-capable vernacular transit navigator for East Godavari (APSRTC Bus + Shared Auto + Walk).

## Environment Variables (`backend/.env`)
Copy `.env.example` to `backend/.env` and set:
- `GEMINI_API_KEY` — Google Gemini API key for fallback NLU
- `JWT_SECRET` — Secret key for signing RBAC auth tokens

## One-Command Startup
```cmd
start.bat