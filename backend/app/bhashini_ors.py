"""Async Bhashini ASR/TTS and OpenRouteService (ORS) routing helpers with graceful fallbacks."""

from __future__ import annotations

import base64
import math
import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

BHASHINI_PIPELINE_URL = os.getenv(
    "BHASHINI_PIPELINE_URL",
    "https://dhruva-api.bhashini.gov.in/services/inference/pipeline",
).strip()
ORS_BASE_URL = "https://api.openrouteservice.org/v2/directions"
OSRM_BASE_URL = os.getenv("OSRM_BASE_URL", "http://router.project-osrm.org").rstrip("/")
USER_AGENT = "VaaniMarg-Multimodal/1.0"

_ORS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_ORS_TTL_SECONDS = 600.0


def _cache_get(key: str) -> dict[str, Any] | None:
    entry = _ORS_CACHE.get(key)
    if not entry:
        return None
    exp, val = entry
    if time.monotonic() > exp:
        _ORS_CACHE.pop(key, None)
        return None
    return val


def _cache_set(key: str, val: dict[str, Any]) -> None:
    if len(_ORS_CACHE) > 256:
        oldest = sorted(_ORS_CACHE.items(), key=lambda kv: kv[1][0])[:64]
        for k, _ in oldest:
            _ORS_CACHE.pop(k, None)
    _ORS_CACHE[key] = (time.monotonic() + _ORS_TTL_SECONDS, val)

_ASR_SERVICE_IDS = {
    "te": "ai4bharat/conformer-multilingual-dravidian-gpu--t4",
    "hi": "ai4bharat/conformer-hi-gpu--t4",
}

_TTS_SERVICE_IDS = {
    "te": "ai4bharat/indic-tts-coqui-dravidian-gpu--t4",
    "hi": "ai4bharat/indic-tts-coqui-indo_aryan-gpu--t4",
}


def _short_lang(lang: str | None) -> str:
    if not lang:
        return "te"
    return lang.strip().lower().split("-")[0]


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


async def bhashini_asr(audio_bytes: bytes, source_lang: str = "te") -> dict[str, Any]:
    """Transcribe speech audio using Bhashini Dhruva ASR for Telugu ('te') or Hindi ('hi').
    Falls back cleanly if BHASHINI_INFERENCE_API_KEY is missing or Bhashini is unreachable."""
    lang = _short_lang(source_lang)
    service_id = _ASR_SERVICE_IDS.get(lang)
    api_key = os.getenv("BHASHINI_INFERENCE_API_KEY", "").strip()

    if not api_key or not service_id or not audio_bytes:
        return {
            "ok": False,
            "text": "",
            "language": lang,
            "provider": "browser_fallback",
            "error": "Bhashini ASR key not configured or unsupported language; use browser SpeechRecognition.",
        }

    payload = {
        "pipelineTasks": [
            {
                "taskType": "asr",
                "config": {
                    "language": {"sourceLanguage": lang},
                    "serviceId": service_id,
                    "audioFormat": "wav",
                    "samplingRate": 16000,
                },
            }
        ],
        "inputData": {
            "audio": [{"audioContent": base64.b64encode(audio_bytes).decode("ascii")}]
        },
    }
    headers = {"Authorization": api_key, "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(BHASHINI_PIPELINE_URL, json=payload, headers=headers)
            if resp.status_code != 200:
                return {
                    "ok": False,
                    "text": "",
                    "language": lang,
                    "provider": "browser_fallback",
                    "error": f"Bhashini ASR returned HTTP {resp.status_code}",
                }
            data = resp.json() or {}
            pipeline_res = data.get("pipelineResponse") or []
            text = ""
            if pipeline_res and isinstance(pipeline_res, list):
                outputs = pipeline_res[0].get("output") or []
                if outputs and isinstance(outputs, list):
                    text = (outputs[0].get("source") or "").strip()
            return {
                "ok": bool(text),
                "text": text,
                "language": lang,
                "provider": "bhashini" if text else "browser_fallback",
            }
    except Exception as exc:
        return {
            "ok": False,
            "text": "",
            "language": lang,
            "provider": "browser_fallback",
            "error": str(exc),
        }


async def bhashini_tts(text: str, source_lang: str = "te", gender: str = "female") -> dict[str, Any]:
    """Synthesize speech WAV audio using Bhashini Dhruva TTS for Telugu ('te') or Hindi ('hi').
    Returns audio_base64=None when key is missing so the client uses Web SpeechSynthesis."""
    lang = _short_lang(source_lang)
    service_id = _TTS_SERVICE_IDS.get(lang)
    api_key = os.getenv("BHASHINI_INFERENCE_API_KEY", "").strip()

    if not api_key or not service_id or not text.strip():
        return {
            "ok": False,
            "audio_base64": None,
            "format": "wav",
            "provider": "browser_fallback",
        }

    payload = {
        "pipelineTasks": [
            {
                "taskType": "tts",
                "config": {
                    "language": {"sourceLanguage": lang},
                    "serviceId": service_id,
                    "gender": gender if gender in ("male", "female") else "female",
                    "samplingRate": 16000,
                },
            }
        ],
        "inputData": {"input": [{"source": text.strip()}]},
    }
    headers = {"Authorization": api_key, "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(BHASHINI_PIPELINE_URL, json=payload, headers=headers)
            if resp.status_code != 200:
                return {
                    "ok": False,
                    "audio_base64": None,
                    "format": "wav",
                    "provider": "browser_fallback",
                }
            data = resp.json() or {}
            pipeline_res = data.get("pipelineResponse") or []
            audio_b64 = None
            if pipeline_res and isinstance(pipeline_res, list):
                audios = pipeline_res[0].get("audio") or []
                if audios and isinstance(audios, list):
                    audio_b64 = audios[0].get("audioContent") or None
            return {
                "ok": bool(audio_b64),
                "audio_base64": audio_b64,
                "format": "wav",
                "provider": "bhashini" if audio_b64 else "browser_fallback",
            }
    except Exception:
        return {
            "ok": False,
            "audio_base64": None,
            "format": "wav",
            "provider": "browser_fallback",
        }


async def ors_segment_route(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    profile: str = "driving-car",
) -> dict[str, Any]:
    """Fetch a road/foot segment from OpenRouteService GeoJSON API, converting [lon, lat]
    to Leaflet [lat, lon]. Falls back to OSRM and then Haversine if ORS key is absent or fails."""
    cache_key = f"{profile}:{origin_lat:.4f},{origin_lon:.4f}->{dest_lat:.4f},{dest_lon:.4f}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    ors_key = os.getenv("OPENROUTESERVICE_API_KEY", "").strip()
    if ors_key:
        url = f"{ORS_BASE_URL}/{profile}/geojson"
        body = {
            "coordinates": [[origin_lon, origin_lat], [dest_lon, dest_lat]],
            "instructions": True,
        }
        headers = {"Authorization": ors_key, "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(url, json=body, headers=headers)
                if resp.status_code == 200:
                    gj = resp.json() or {}
                    feats = gj.get("features") or []
                    if feats:
                        feat = feats[0]
                        raw_coords = (feat.get("geometry") or {}).get("coordinates") or []
                        geometry = [[round(float(lat), 6), round(float(lon), 6)] for lon, lat in raw_coords]
                        props = feat.get("properties") or {}
                        summary = props.get("summary") or {}
                        dist_m = round(float(summary.get("distance", 0.0)), 1)
                        dur_mins = round(float(summary.get("duration", 0.0)) / 60.0, 1)
                        steps: list[dict[str, Any]] = []
                        for seg in props.get("segments") or []:
                            for st in seg.get("steps") or []:
                                steps.append({
                                    "instruction": st.get("instruction") or "Continue",
                                    "distance_m": round(float(st.get("distance", 0.0)), 1),
                                    "duration_s": round(float(st.get("duration", 0.0)), 1),
                                    "road_name": st.get("name") or "",
                                })
                        res_ors = {
                            "provider": "openrouteservice",
                            "profile": profile,
                            "distance_m": dist_m,
                            "duration_mins": max(1.0, dur_mins),
                            "geometry": geometry,
                            "steps": steps,
                        }
                        _cache_set(cache_key, res_ors)
                        return res_ors
        except Exception:
            pass

    # Fallback to OSRM
    osrm_profile = "foot" if profile == "foot-walking" else "driving"
    osrm_url = f"{OSRM_BASE_URL}/route/v1/{osrm_profile}/{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                osrm_url,
                params={"overview": "full", "geometries": "geojson", "steps": "true"},
                headers={"User-Agent": USER_AGENT},
            )
            if resp.status_code == 200:
                data = resp.json() or {}
                routes = data.get("routes") or []
                if routes:
                    rt = routes[0]
                    raw_coords = (rt.get("geometry") or {}).get("coordinates") or []
                    geometry = [[round(float(lat), 6), round(float(lon), 6)] for lon, lat in raw_coords]
                    dist_m = round(float(rt.get("distance", 0.0)), 1)
                    # Note: OSRM public demo 'foot' sometimes mirrors driving speeds, so enforce ~5 km/h for walking
                    if profile == "foot-walking":
                        dur_mins = max(1.0, round((dist_m / 1000.0) / 5.0 * 60.0, 1))
                    else:
                        dur_mins = max(1.0, round(float(rt.get("duration", 0.0)) / 60.0, 1))
                    steps = []
                    for lg in rt.get("legs") or []:
                        for st in lg.get("steps") or []:
                            mn = st.get("maneuver") or {}
                            instr = " ".join(x for x in [mn.get("type"), mn.get("modifier"), st.get("name")] if x)
                            steps.append({
                                "instruction": instr or "Continue",
                                "distance_m": round(float(st.get("distance", 0.0)), 1),
                                "duration_s": round(float(st.get("duration", 0.0)), 1),
                                "road_name": st.get("name") or "",
                            })
                    res_osrm = {
                        "provider": "osrm_fallback",
                        "profile": profile,
                        "distance_m": dist_m,
                        "duration_mins": dur_mins,
                        "geometry": geometry,
                        "steps": steps,
                    }
                    _cache_set(cache_key, res_osrm)
                    return res_osrm
    except Exception:
        pass

    # Final Haversine straight-line fallback (never crashes)
    dist_m = round(_haversine_m(origin_lat, origin_lon, dest_lat, dest_lon), 1)
    speed_kmh = 5.0 if profile == "foot-walking" else 28.0
    dur_mins = max(1.0, round((dist_m / 1000.0) / speed_kmh * 60.0, 1))
    res_hav = {
        "provider": "haversine_fallback",
        "profile": profile,
        "distance_m": dist_m,
        "duration_mins": dur_mins,
        "geometry": [[round(origin_lat, 6), round(origin_lon, 6)], [round(dest_lat, 6), round(dest_lon, 6)]],
        "steps": [{"instruction": "Proceed toward destination", "distance_m": dist_m, "duration_s": round(dur_mins * 60, 1), "road_name": ""}],
    }
    _cache_set(cache_key, res_hav)
    return res_hav
