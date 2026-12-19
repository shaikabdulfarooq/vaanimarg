import difflib
import json
import os
import re
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel

load_dotenv()

MODEL_ID = "gemini-2.5-flash"
client = genai.Client() if os.getenv("GEMINI_API_KEY") else None


class RouteIntent(BaseModel):
    origin_id: str
    dest_id: str
    language: str  # "te", "hi", or "en"


# Expanded Telugu, Hindi, Tenglish, Hinglish & colloquial village aliases
EXTRA_VILLAGE_ALIASES: dict[str, list[str]] = {
    "rjy_rtc": [
        "rajahmundry", "rajamahendravaram", "rjy", "rtc complex", "bus stand",
        "రాజమండ్రి", "రాజమహేంద్రవరం", "ఆర్టీసీ కాంప్లెక్స్", "బస్ స్టాండ్",
        "राजामंड्री", "राजमहेंद्रवरम", "बस स्टैंड", "आरटीसी कॉम्प्लेक्स",
    ],
    "lalacheruvu": [
        "lalacheruvu", "lala cheruvu", "lalachervu", "lala cheruvu junction",
        "లాలాచెరువు", "లాల చెరువు", "లాలాచెరువు సెంటర్",
        "लालाचेरुवु", "लाला चेरुवु",
    ],
    "divancheruvu": [
        "divancheruvu", "diwancheruvu", "divan cheruvu", "diwan cheruvu", "divanchervu",
        "దివాన్ చెరువు", "దివాంచెరువు", "దివాన్ చెరువు జంక్షన్",
        "दिवांचेरुवु", "दीवान चेरुवु", "दिवान चेरुवु",
    ],
    "rajanagaram": [
        "rajanagaram", "rajnagaram", "rajanagram", "rajanagaram center", "rajanagaram junction",
        "రాజానగరం", "రాజనగరం", "రాజానగరం సెంటర్", "రాజానగరం జంక్షన్",
        "राजनगरम", "राजानगरम", "राजनगरम सेंटर",
    ],
    "gandepalli": [
        "gandepalli", "gandepally", "gandipalli", "gandepalli village", "gandepalli stop",
        "గండేపల్లి", "గండిపల్లి", "గండేపల్లి గ్రామం", "గండేపల్లి స్టాప్",
        "गंडेपल्ली", "गंदेपल्ली", "गंडेपल्ली गांव",
    ],
    "rameswarampeta": [
        "rameswarampeta", "ramesampeta", "rameswaram peta", "ramesam peta", "rameswarampet",
        "రామేశంపేట", "రామేశ్వరంపేట", "రామేశం పేట",
        "रामेश्वरमपेटा", "रामेशमपेटा", "रामेश्वरम पेटा",
    ],
    "surampalem_stop": [
        "surampalem", "surampallem", "surampalem gate", "surampalem bus stop",
        "surampalem x road", "adb road stop", "aditya main gate",
        "సురంపాలెం", "సురంపాలెం గేట్", "సురంపాలెం బస్ స్టాప్", "ఆదిత్య మెయిన్ గేట్",
        "सुरमपालेम", "सुरंपालेम", "सुरमपालेम बस स्टॉप", "आदित्य मेन गेट",
    ],
    "aditya_uni": [
        "aditya university", "aditya uni", "aditya college", "aditya campus", "hackathon venue",
        "ఆదిత్య యూనివర్సిటీ", "ఆదిత్య కాలేజ్", "ఆదిత్య క్యాంపస్",
        "आदित्य यूनिवर्सिटी", "आदित्य कॉलेज", "आदित्य कैंपस",
    ],
    "aditya_aec": [
        "aec", "aditya engineering college", "buses ground", "aditya buses ground",
        "ఆదిత్య ఇంజనీరింగ్ కాలేజ్", "బస్సెస్ గ్రౌండ్", "ఏఈసీ",
        "आदित्य इंजीनियरिंग कॉलेज", "बस ग्राउंड",
    ],
}





def build_gazetteer_text(json_path: str) -> str:
    with open(json_path, "r", encoding="utf-8") as f:
        nodes = json.load(f)["nodes"]
    lines = []
    for n in nodes:
        merged = list(dict.fromkeys(n.get("aliases", []) + EXTRA_VILLAGE_ALIASES.get(n["id"], [])))
        lines.append(f'- id: "{n["id"]}" | name: "{n["name"]}" | aliases: {", ".join(merged)}')
    return "\n".join(lines)


def _match_place_local(text: str) -> list[tuple[int, str]]:
    """Find all matching node_ids in text ordered by position; supports fuzzy matching."""
    norm = re.sub(r"[^\w\s\u0900-\u097F\u0C00-\u0C7F]", " ", text.lower())
    norm = re.sub(r"\s+", " ", norm).strip()

    found: list[tuple[int, int, str]] = []  # (start_idx, -alias_len, node_id)
    for node_id, aliases in EXTRA_VILLAGE_ALIASES.items():
        for alias in sorted(aliases, key=len, reverse=True):
            a = alias.lower().strip()
            idx = norm.find(a)
            if idx != -1:
                found.append((idx, -len(a), node_id))
                break

    if found:
        found.sort(key=lambda x: (x[0], x[1]))
        ordered = []
        for _, _, nid in found:
            if nid not in ordered:
                ordered.append((0, nid))
        return ordered

    # Fuzzy fallback for phonetic STT misspellings (e.g., "gandepali", "rajnagrm")
    best_score, best_id = 0.0, None
    tokens = norm.split()
    candidates = [norm] + tokens + [" ".join(tokens[i:i + 2]) for i in range(len(tokens) - 1)]
    for cand in candidates:
        if len(cand) < 3:
            continue
        for node_id, aliases in EXTRA_VILLAGE_ALIASES.items():
            for alias in aliases:
                score = difflib.SequenceMatcher(None, cand, alias.lower()).ratio()
                if score > best_score:
                    best_score, best_id = score, node_id

    if best_score >= 0.72 and best_id:
        return [(0, best_id)]
    return []


def resolve_landmarks(
    user_query: str,
    gazetteer_text: str,
    language: str = "te",
    use_llm_fallback: bool = True,
) -> RouteIntent:
    lang = language if language in ("te", "hi", "en") else "te"
    matches = _match_place_local(user_query)

    # 1. Fast local match: 2 places found -> origin & dest directly
    if len(matches) >= 2:
        return RouteIntent(origin_id=matches[0][1], dest_id=matches[-1][1], language=lang)

    # 2. Fast local match: 1 place found (user spoke only destination village)
    if len(matches) == 1:
        dest_id = matches[0][1]
        origin_id = "rjy_rtc" if dest_id != "rjy_rtc" else "surampalem_stop"
        return RouteIntent(origin_id=origin_id, dest_id=dest_id, language=lang)

    # 3. Gemini Flash fallback for indirect/complex phrasing
    if use_llm_fallback and client is not None:
        prompt = f"""
You are a transit assistant for East Godavari, Andhra Pradesh.
Map the commuter's query to the exact origin_id and dest_id from this stop list:

{gazetteer_text}

Rules:
- If origin is not mentioned, default origin_id to "rjy_rtc".
- Set language to "{lang}".

Commuter query: "{user_query}"
"""
        response = client.models.generate_content(
            model=MODEL_ID,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": RouteIntent,
            },
        )
        intent = RouteIntent.model_validate_json(response.text)
        intent.language = lang  # Always enforce the user's selected language
        return intent

    raise ValueError(f"Could not match place in query: {user_query}")

LOCALIZED_STOPS = {
    "Rajahmundry RTC Complex": {"te": "రాజమండ్రి ఆర్టీసీ కాంప్లెక్స్", "hi": "राजामंड्री आरटीसी कॉम्प्लेक्स"},
    "Lalacheruvu": {"te": "లాలాచెరువు", "hi": "लालाचेरुवु"},
    "Divancheruvu": {"te": "దివాన్ చెరువు", "hi": "दिवांचेरुवु"},
    "Rajanagaram Junction": {"te": "రాజానగరం జంక్షన్", "hi": "राजनगरम जंक्शन"},
    "Gandepalli": {"te": "గండేపల్లి", "hi": "गंडेपल्ली"},
    "Rameswarampeta": {"te": "రామేశంపేట", "hi": "रामेशमपेटा"},
    "Surampalem Bus Stop (ADB Road)": {"te": "సురంపాలెం బస్ స్టాప్", "hi": "सुरमपालेम बस स्टॉप"},
    "Aditya University Main Block": {"te": "ఆదిత్య యూనివర్సిటీ", "hi": "आदित्य यूनिवर्सिटी"},
    "Aditya Engineering College / Buses Ground": {"te": "ఆదిత్య ఇంజనీరింగ్ కాలేజ్", "hi": "आदित्य इंजीनियरिंग कॉलेज"},
}


def _loc_stop(name: str, lang: str) -> str:
    if lang == "en":
        return name
    return LOCALIZED_STOPS.get(name, {}).get(lang, name)


def _deterministic_step_by_step(route_data: dict, language: str, bus_schedule: dict | None = None) -> str:
    """Guaranteed 100% single-language step-by-step spoken directions."""
    legs = route_data.get("legs", [])
    steps = []

    for idx, leg in enumerate(legs, start=1):
        mode = leg["mode"]
        frm = _loc_stop(leg["from"], language)
        to = _loc_stop(leg["to"], language)
        mins, fare = leg["time_min"], leg["fare_inr"]

        if language == "te":
            if mode == "rtc_bus":
                extra = ""
                if bus_schedule:
                    extra = f" తదుపరి బస్సు {bus_schedule['eta_at_stop_min']} నిమిషాల్లో వస్తుంది."
                steps.append(f"దశ {idx}: {frm} నుండి {to} వరకు ఆర్టీసీ బస్సు ఎక్కండి. ప్రయాణం {mins} నిమిషాలు, టికెట్ {fare} రూపాయలు.{extra}")
            elif mode == "shared_auto":
                steps.append(f"దశ {idx}: {frm} వద్ద దిగి {to} వరకు షేర్ ఆటో తీసుకోండి. సమయం {mins} నిమిషాలు, ఛార్జీ {fare} రూపాయలు.")
            else:
                steps.append(f"దశ {idx}: {frm} నుండి {to} వరకు {mins} నిమిషాలు నడవండి.")
        elif language == "hi":
            if mode == "rtc_bus":
                extra = ""
                if bus_schedule:
                    extra = f" अगली बस {bus_schedule['eta_at_stop_min']} मिनट में आएगी।"
                steps.append(f"कदम {idx}: {frm} से {to} तक आरटीसी बस लें। समय {mins} मिनट और किराया {fare} रुपये है।{extra}")
            elif mode == "shared_auto":
                steps.append(f"कदम {idx}: {frm} पर उतरकर {to} के लिए शेयर ऑटो लें। समय {mins} मिनट और किराया {fare} रुपये है।")
            else:
                steps.append(f"कदम {idx}: {frm} से {to} तक {mins} मिनट पैदल चलें।")
        else:
            if mode == "rtc_bus":
                extra = f" Next bus arrives in {bus_schedule['eta_at_stop_min']} minutes." if bus_schedule else ""
                steps.append(f"Step {idx}: Take the APSRTC bus from {frm} to {to} ({mins} minutes, {fare} rupees).{extra}")
            elif mode == "shared_auto":
                steps.append(f"Step {idx}: Get down at {frm} and take a shared auto to {to} ({mins} minutes, {fare} rupees).")
            else:
                steps.append(f"Step {idx}: Walk from {frm} to {to} for {mins} minutes.")

    total_t = route_data.get("total_time_min", 0)
    total_f = route_data.get("total_fare_inr", 0)
    if language == "te":
        steps.append(f"మొత్తం ప్రయాణ సమయం {total_t} నిమిషాలు, మొత్తం ఖర్చు {total_f} రూపాయలు.")
    elif language == "hi":
        steps.append(f"कुल समय {total_t} मिनट और कुल किराया {total_f} रुपये है।")
    else:
        steps.append(f"Total journey time is {total_t} minutes and total fare is {total_f} rupees.")

    return " ".join(steps)


def generate_spoken_directions(route_data: dict, language: str, bus_schedule: dict | None = None) -> str:
    """Generates step-by-step spoken directions strictly in the selected language."""
    if client is None:
        return _deterministic_step_by_step(route_data, language, bus_schedule)

    lang_name = {
        "te": "pure spoken Telugu (Telugu script ONLY — zero English letters)",
        "hi": "pure spoken Hindi (Devanagari script ONLY — zero English letters)",
        "en": "simple spoken English",
    }.get(language, "simple spoken English")

    bus_ctx = json.dumps(bus_schedule, ensure_ascii=False) if bus_schedule else "None"
    prompt = f"""
Convert this transit route into clear STEP-BY-STEP spoken guidance in {lang_name}.
Strict rules:
1. Write EVERY word, place name, and bus name strictly in {lang_name}. Do NOT mix English words or letters if Telugu or Hindi is selected.
2. Speak each segment as a numbered step (Step 1, Step 2, etc. in {lang_name}).
3. ONLY if Live Bus Schedule Info is not None, mention arrival minutes. Never invent bus times.
4. No markdown, no bullet symbols, no ₹ symbol—plain speakable sentences only.

Route JSON: {json.dumps(route_data["legs"], ensure_ascii=False)}
Total time: {route_data["total_time_min"]} mins, Total fare: {route_data["total_fare_inr"]} rupees.
Live Bus Schedule Info: {bus_ctx}
"""
    try:
        response = client.models.generate_content(model=MODEL_ID, contents=prompt)
        return response.text.strip()
    except Exception:
        return _deterministic_step_by_step(route_data, language, bus_schedule)