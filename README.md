# VaaniMarg

VaaniMarg is a voice-oriented public transit and place lookup API for India, with an emphasis on smaller towns and rural areas. It resolves place names (including Telugu queries), combines curated local transit routes with India-wide place and RTC data when available, and returns route guidance and spoken instruction text.

The current repository provides a **FastAPI backend**. It does not include a web or mobile interface, speech recognition, or a Bhashini integration. Gemini-assisted parsing is optional; place resolution and route planning can run without a Gemini key.

## Features

- Search curated stops and place records from a local SQLite database.
- Resolve single-place lookups and origin-to-destination queries.
- Plan routes using the curated stop and route files, RTC records and feeder links in the database, or an estimated road route when no match is found.
- Return Telugu and English instruction text.
- Expose health, stop search, navigation, call-guide, and community-submitted stop endpoints.
- Optionally request road geometry and estimates from the public OSRM routing service; the API uses a straight-line fallback if the service is unavailable.

Route, fare, and feeder values may be estimates. Community-submitted data is unverified; check the response notes and verification fields before relying on it for travel.

## Requirements

- Python 3.12 or newer
- pip
- Optional: Docker and Docker Compose
- Optional: a Gemini API key for Gemini-assisted query parsing

## Quick start (Python)

Run commands from the repository root (`vaanimarg/`):

```bash
python -m venv .venv
```

Activate the environment:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Install dependencies and create the backend environment file:

```bash
python -m pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
```

On Windows PowerShell, use `Copy-Item backend/.env.example backend/.env` for the last command. Set a private API key in `backend/.env` before starting the service:

```dotenv
VAANIMARG_API_KEY=replace-with-a-long-random-secret
GEMINI_API_KEY=
```

`VAANIMARG_API_KEY` is required for the protected endpoints. `GEMINI_API_KEY` is optional. Do not commit real secrets or share them in issue reports.

Start the API from the repository root:

```bash
uvicorn app.main:app --app-dir backend --reload
```

The API is available at `http://127.0.0.1:8000`. Interactive API documentation is at `http://127.0.0.1:8000/docs` and OpenAPI JSON at `http://127.0.0.1:8000/openapi.json`.

## Run with Docker Compose

Create `backend/.env` as described above, then run from the repository root:

```bash
docker compose up --build
```

Compose publishes the API on port `8000`, loads configuration from `backend/.env`, and mounts the repository's `data/` directory into the container. Stop it with `Ctrl+C`; to run in the background, add `-d` and stop it later with `docker compose down`.

## Data

- `data/stops.json` and `data/routes.json` contain curated local stops and route examples used by the route planner.
- `data/india_master/india_places.db` is the SQLite place and transit database. It provides wider place search, RTC route matches, and feeder links. The database is excluded from Git because of its size; a fresh clone may not include it. Without it, the API can still serve curated stops and routes, but India-wide database lookup and RTC/feeder features are unavailable.
- Other files under `data/india_master/` contain supporting railway, PIN code, RTC agency, and APSRTC corridor data.

See [`data/india_master/README_DATA.md`](data/india_master/README_DATA.md) for the dataset report and details about its contents. The Docker image copies the local `data/` directory at build time; Compose also mounts it at runtime.

## API overview

| Method | Path | Authentication | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | None | Service status, loaded curated records, and database availability. |
| `GET` | `/api/stops` | None | List curated stops; optionally search with `?q=Samalkot`. |
| `POST` | `/api/navigate` | `X-API-Key` | Resolve a place or plan a route from a natural-language query. |
| `POST` | `/api/call-guide` | `X-API-Key` | Create call-oriented destination guidance from caller input. |
| `POST` | `/api/crowdsource` | `X-API-Key` | Submit a community stop and optional connection for review. |

Example health check:

```bash
curl http://127.0.0.1:8000/health
```

Example stop search:

```bash
curl "http://127.0.0.1:8000/api/stops?q=Samalkot"
```

Example navigation request (replace the key with the value in `backend/.env`):

```bash
curl -X POST "http://127.0.0.1:8000/api/navigate" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: replace-with-a-long-random-secret" \
  -d '{"utterance":"Samalkot nundi Aditya college ki ela vellali?","language":"te"}'
```

`language` defaults to `te`. The response includes resolved places, route legs, fare and duration totals, geometry, and Telugu and English instruction text when available. See `/docs` for request schemas and response details.

## Project layout

```text
backend/
  app/                 FastAPI application, place resolver, and route planner
  requirements.txt     Python dependencies
  .env.example         Environment variable template
data/
  stops.json           Curated local stops
  routes.json          Curated local routes
  india_master/        Supporting datasets and optional SQLite database
Dockerfile
docker-compose.yml
```

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
