# VaaniMarg

Voice-first vernacular public transit navigator for Tier-2/3 and rural India using **Bhashini**, **OpenRouteService**, **APSRTC GTFS**, and **OpenStreetMap**.

## One-Command Setup

1. Copy the environment template and fill in optional API keys:
   ```bash
   cp backend/.env.example backend/.env
   ```
   - `VAANIMARG_API_KEY`: API key for `/api/call-guide`
   - `JWT_SECRET_KEY`: Secret for JWT role-based auth (`traveller`, `contributor`, `admin`)
   - `BHASHINI_INFERENCE_API_KEY`: Optional (falls back to browser Web Speech API when empty)
   - `OPENROUTESERVICE_API_KEY`: Optional (falls back to OSRM / Haversine when empty)
   - `GEMINI_API_KEY`: Optional (falls back to RapidFuzz + SQLite FTS5 when empty)
   - `DATABASE_URL`: Optional PostgreSQL DSN for GTFS seeding (auto-falls back to `data/vaanimarg_gtfs.db` SQLite when empty)

2. Start the full stack (Backend API on `:8000` + Frontend UI on `:5500`) via Docker Compose:
   ```bash
   docker compose up -d --build
   ```
   Or run locally:
   ```bash
   cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
   python3 -m http.server 5500 --directory frontend
   ```

## Verification & Tests

- Syntax checks:
  ```bash
  python3 -m py_compile backend/app/*.py
  node --check frontend/app.js
  ```
- 40-name Telugu/Hindi accuracy benchmark (`>= 85%`):
  ```bash
  python3 tests/eval_40_names.py
  ```
- GTFS ETA accuracy check (`>= 8/10` within `±5 min`):
  ```bash
  python3 tests/test_eta.py
  ```
- Backend & E2E test suite with coverage (`>= 60%`):
  ```bash
  pytest --cov=backend/app tests/
  ```
- Browser UI & 360px responsive check:
  ```bash
  npx playwright test tests/vaanimarg.spec.js
  ```
