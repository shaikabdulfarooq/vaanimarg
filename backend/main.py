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

app = FastAPI()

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
    query: str
    language: str = "te"  # "te", "hi", or "en"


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


@app.get("/gtfs/next-bus")
def gtfs_next_bus(origin: str, dest: str):
    return find_next_buses(origin, dest)


@app.get("/stands")
def auto_stands():
    return {"stands": get_auto_stands()}



@app.post("/ask")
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