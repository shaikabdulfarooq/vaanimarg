"""40-name Telugu & Hindi spoken/transliterated village & landmark accuracy benchmark."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.resolver import resolve_utterance  # noqa: E402

# 20 Telugu + 20 Hindi queries (mix of native script and transliterated spoken queries)
TEST_CASES: list[tuple[str, str, list[str]]] = [
    # --- 20 Telugu / Transliterated Telugu ---
    ("te", "సామర్లకోట రైల్వే స్టేషన్", ["samalkot"]),
    ("te", "పెద్దాపురం", ["peddapuram"]),
    ("te", "సూరంపాలెం ఆదిత్య కాలేజ్", ["surampalem", "aditya"]),
    ("te", "రంగంపేట", ["rangampeta"]),
    ("te", "కాకినాడ బస్ స్టాండ్", ["kakinada"]),
    ("te", "రాజమండ్రి", ["rajahmundry", "rajamahendravaram"]),
    ("te", "బిక్కవోలు", ["bikkavolu"]),
    ("te", "మండపేట", ["mandapeta"]),
    ("te", "పిఠాపురం", ["pithapuram"]),
    ("te", "జగ్గంపేట", ["jaggampeta"]),
    ("te", "Samalkot station nundi Aditya college ki ela vellali", ["surampalem", "aditya"]),
    ("te", "Peddapuram nundi Kakinada bus stand ki vellali", ["kakinada"]),
    ("te", "Rajahmundry RTC complex", ["rajahmundry"]),
    ("te", "Kakinada GGH hospital", ["ggh", "kakinada"]),
    ("te", "Bikkavolu nundi Samalkot ki ela vellali", ["samalkot"]),
    ("te", "Mandapeta bus stand", ["mandapeta"]),
    ("te", "Pithapuram railway station", ["pithapuram"]),
    ("te", "Jaggampeta junction", ["jaggampeta"]),
    ("te", "Rangampeta nundi Peddapuram ki vellali", ["peddapuram"]),
    ("te", "కాకినాడ జిజిహెచ్ ఆసుపత్రి", ["ggh", "kakinada"]),
    # --- 20 Hindi / Transliterated Hindi ---
    ("hi", "मुझे समलकोट से आदित्य कॉलेज जाना है", ["surampalem", "aditya"]),
    ("hi", "काकीनाडा बस स्टैंड", ["kakinada"]),
    ("hi", "पेद्दापुरम जंक्शन", ["peddapuram"]),
    ("hi", "राजमुंदरी रेलवे स्टेशन", ["rajahmundry"]),
    ("hi", "रंगमपेटा", ["rangampeta"]),
    ("hi", "बिक्कावोलु", ["bikkavolu"]),
    ("hi", "मंडपेटा", ["mandapeta"]),
    ("hi", "पिठापुरम", ["pithapuram"]),
    ("hi", "जग्गमपेटा", ["jaggampeta"]),
    ("hi", "सूरमपालेम", ["surampalem", "aditya"]),
    ("hi", "mujhe Samalkot se Peddapuram jana hai", ["peddapuram"]),
    ("hi", "Kakinada se Rajahmundry kaise jaye", ["rajahmundry"]),
    ("hi", "Peddapuram se Kakinada bus stand", ["kakinada"]),
    ("hi", "Mandapeta se Samalkot jana hai", ["samalkot"]),
    ("hi", "Pithapuram railway station jana hai", ["pithapuram"]),
    ("hi", "Jaggampeta bus stop", ["jaggampeta"]),
    ("hi", "Bikkavolu se Kakinada", ["kakinada"]),
    ("hi", "Rangampeta jana hai", ["rangampeta"]),
    ("hi", "Rajahmundry RTC complex jana hai", ["rajahmundry"]),
    ("hi", "काकीनाडा सरकारी अस्पताल", ["ggh", "kakinada"]),
]


def main() -> int:
    passed = 0
    total = len(TEST_CASES)
    for idx, (lang, query, expected_tokens) in enumerate(TEST_CASES, 1):
        t0 = time.perf_counter()
        res = resolve_utterance(query)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        dest = res.get("destination") or {}
        dest_name = (dest.get("name") or "").lower()
        score = dest.get("score", 0)
        ok = bool(dest_name) and any(tok in dest_name for tok in expected_tokens)
        if ok:
            passed += 1
        status = "PASS" if ok else "FAIL"
        print(
            f"[{idx:02d}/{total}] {status} ({lang}) | q={query!r} -> "
            f"resolved={dest.get('name')!r} (expected any {expected_tokens}, score={score}, {dt_ms:.1f}ms)"
        )

    pct = (passed / total) * 100.0
    print(f"\nBenchmark Result: {passed}/{total} ({pct:.1f}%)")
    return 0 if pct >= 85.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
