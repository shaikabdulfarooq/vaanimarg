import sqlite3
from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from r2_transit import DB_PATH, ensure_db
from r4_security import (
    init_security_db, authenticate_user, create_token,
    require_roles, write_audit, get_audit_logs,
    ask_rate_limit, gtfs_rate_limit,
)
import base64
import io
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from gtts import gTTS
from pydantic import BaseModel
from router import CorridorRouter
from nlu import build_gazetteer_text, resolve_landmarks, generate_spoken_directions
from schedule import get_bus_schedule_info
from r2_transit import get_gtfs_summary, get_auto_stands, find_next_buses
from r3_offline import build_offline_bundle

app = FastAPI()
init_security_db()


@app.exception_handler(Exception)
async def safe_exception_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal server error (safely handled)"})

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_FILE = "corridor_data_enriched.json"
router = CorridorRouter(DATA_FILE)
GAZETTEER_TEXT = build_gazetteer_text(DATA_FILE)


class AskRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=200)
    language: str = Field(default="te", pattern="^(te|hi|en)$")


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=4, max_length=100)


class NewStandRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    lat: float = Field(..., ge=15.0, le=20.0)
    lon: float = Field(..., ge=79.0, le=85.0)
    routes: str = Field(..., min_length=2, max_length=150)
    typical_fare: str = Field(default="₹10–₹20", max_length=30)

def text_to_audio_base64(text: str, lang: str) -> str | None:
    try:
        tts_lang = lang if lang in ("te", "hi", "en") else "en"
        buf = io.BytesIO()
        gTTS(text=text, lang=tts_lang).write_to_fp(buf)
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception as e:
        print(f"[TTS Warning] {e}")
        return None


@app.get("/route")
def get_route(origin: str = "rjy_rtc", dest: str = "aditya_uni"):
    try:
        return router.find_route(origin, dest)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/gtfs/summary")
def gtfs_summary():
    return get_gtfs_summary()


@app.get("/gtfs/next-bus", dependencies=[Depends(gtfs_rate_limit)])
def gtfs_next_bus(origin: str, dest: str):
    return find_next_buses(origin, dest)


@app.get("/stands")
def auto_stands():
    return {"stands": get_auto_stands()}

@app.get("/offline/bundle")
def offline_bundle():
    return build_offline_bundle()

@app.post("/ask", dependencies=[Depends(ask_rate_limit)])
def ask_route(req: AskRequest):
    try:
        lang = req.language if req.language in ("te", "hi", "en") else "te"
        intent = resolve_landmarks(req.query, GAZETTEER_TEXT, language=lang)
        route_data = router.find_route(intent.origin_id, intent.dest_id)

        bus_leg = next((leg for leg in route_data["legs"] if leg["mode"] == "rtc_bus"), None)
        bus_info = None
        if bus_leg:
            name_to_id = {n["name"]: n["id"] for n in router.nodes.values()}
            bus_start_id = name_to_id.get(bus_leg["from"], intent.origin_id)
            bus_end_id = name_to_id.get(bus_leg["to"], intent.dest_id)
            bus_info = get_bus_schedule_info(bus_start_id, bus_end_id, router.nodes)

        spoken_text = generate_spoken_directions(route_data, lang, bus_info)
        audio_b64 = text_to_audio_base64(spoken_text, lang)

        return {
            "intent": intent.model_dump(),
            "route": route_data,
            "bus_schedule": bus_info,
            "spoken_text": spoken_text,
            "audio_base64": audio_b64,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
@app.post("/auth/login")
def login(req: LoginRequest):
    user = authenticate_user(req.username, req.password)
    token = create_token(user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/stands")
def add_auto_stand(
    req: NewStandRequest,
    user: dict = Depends(require_roles("contributor", "admin")),
):
    ensure_db()
    stand_id = f"as_{abs(hash(req.name)) % 100000}"
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR REPLACE INTO auto_stands VALUES (?, ?, ?, ?, ?, ?)",
        (stand_id, req.name, req.lat, req.lon, req.routes, req.typical_fare),
    )
    conn.commit()
    conn.close()
    # Log action without exposing raw coordinates
    write_audit(user["username"], user["role"], "ADD_AUTO_STAND", f"Added stand '{req.name}'")
    return {"status": "created", "id": stand_id, "name": req.name}


@app.get("/admin/audit-logs")
def admin_audit_logs(user: dict = Depends(require_roles("admin"))):
    write_audit(user["username"], user["role"], "VIEW_AUDIT_LOGS", "Admin inspected audit trail")
    return {"logs": get_audit_logs(30)}