import base64
import io
import json
import sqlite3
from pathlib import Path
from gtts import gTTS
from r2_transit import DB_PATH, ensure_db, get_auto_stands

CORRIDOR_FILE = Path("corridor_data_enriched.json")
AUDIO_CACHE_FILE = Path("offline_audio_cache.json")

OFFLINE_PROMPTS = {
    "te": {
        "offline_ready": "ఆఫ్‌లైన్ మ్యాప్ మరియు బస్ టైమ్‌టేబుల్ డౌన్‌లోడ్ పూర్తయింది. ఇప్పుడు సిగ్నల్ లేకపోయినా నావిగేషన్ పనిచేస్తుంది.",
        "route_ready": "ఆఫ్‌లైన్ మార్గం సిద్ధంగా ఉంది. మ్యాప్‌లో చూపిన బస్సు మరియు ఆటో మార్గాన్ని అనుసరించండి.",
        "alight_500m": "జాగ్రత్త! మీ గమ్యస్థానం కేవలం 500 మీటర్ల దూరంలో ఉంది. దయచేసి దిగడానికి సిద్ధంగా ఉండండి.",
    },
    "hi": {
        "offline_ready": "ऑफ़लाइन मैप और बस टाइमटेबल डाउनलोड हो गया है। अब बिना सिग्नल के भी नेविगेशन काम करेगा।",
        "route_ready": "ऑफ़लाइन रास्ता तैयार है। मैप पर दिखाए गए बस और ऑटो मार्ग का पालन करें।",
        "alight_500m": "सावधान! आपका स्टॉप केवल 500 मीटर दूर है। कृपया उतरने के लिए तैयार हो जाएं।",
    },
    "en": {
        "offline_ready": "Offline map and bus timetables downloaded. Navigation will now work without signal.",
        "route_ready": "Offline route is ready. Follow the bus and auto route shown on the map.",
        "alight_500m": "Attention! Your destination stop is 500 meters away. Please get ready to alight.",
    },
}


def _gen_mp3_b64(text: str, lang: str) -> str:
    buf = io.BytesIO()
    gTTS(text=text, lang=lang).write_to_fp(buf)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def get_pregenerated_audio() -> dict:
    """Pre-generates and caches offline MP3 prompts in TE, HI, and EN."""
    if AUDIO_CACHE_FILE.exists():
        return json.loads(AUDIO_CACHE_FILE.read_text(encoding="utf-8"))

    audio_map = {}
    for lang, prompts in OFFLINE_PROMPTS.items():
        audio_map[lang] = {}
        for key, text in prompts.items():
            audio_map[lang][key] = {
                "text": text,
                "audio_base64": _gen_mp3_b64(text, lang),
            }

    AUDIO_CACHE_FILE.write_text(json.dumps(audio_map, ensure_ascii=False), encoding="utf-8")
    return audio_map


def build_offline_bundle() -> dict:
    """Packages corridor graph, GTFS timetables, auto stands, and offline audio."""
    ensure_db()
    corridor = json.loads(CORRIDOR_FILE.read_text(encoding="utf-8"))

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    routes = cur.execute("SELECT route_short_name, route_long_name FROM routes").fetchall()
    # Compact timetable snapshot for offline next-bus lookup
    trips = cur.execute("""
        SELECT r.route_short_name, s1.stop_name, s2.stop_name, s1.dep_min, s2.dep_min
        FROM stop_times s1
        JOIN stop_times s2 ON s1.trip_id = s2.trip_id
        JOIN trips t ON s1.trip_id = t.trip_id
        JOIN routes r ON t.route_id = r.route_id
        WHERE s1.stop_sequence < s2.stop_sequence
          AND (s2.dep_min - s1.dep_min) BETWEEN 5 AND 180
        LIMIT 800
    """).fetchall()
    conn.close()

    return {
        "corridor": corridor,
        "auto_stands": get_auto_stands(),
        "gtfs_route_count": len(routes),
        "gtfs_trips": [
            {"bus": r, "from": o, "to": d, "dep": dep, "arr": arr}
            for r, o, d, dep, arr in trips
        ],
        "offline_audio": get_pregenerated_audio(),
    }


if __name__ == "__main__":
    bundle = build_offline_bundle()
    size_kb = len(json.dumps(bundle).encode("utf-8")) / 1024
    print(f"Offline bundle ready: {bundle['gtfs_route_count']} routes, {len(bundle['gtfs_trips'])} timetable pairs, 9 pre-gen audio prompts ({size_kb:.1f} KB)")