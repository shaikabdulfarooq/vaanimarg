"""Lightweight language identification.

Preserves the recognised text (no translation of place names). Detection is
script-based and heuristic so no large model is required on an 8 GB laptop:

- Telugu script (U+0C00-U+0C7F) -> te
- Devanagari script (U+0900-U+097F) -> hi
- Bengali (U+0980-U+09FF) -> bn
- Gujarati (U+0A80-U+0AFF) -> gu
- Gurmukhi (U+0A00-U+0A7F) -> pa
- Odia (U+0B00-U+0B7F) -> or
- Tamil (U+0B80-U+0BFF) -> ta
- Kannada (U+0C80-U+0CFF) -> kn
- Malayalam (U+0D00-U+0D7F) -> ml
- Urdu / Arabic script (U+0600-U+06FF) -> ur
- Marathi uses Devanagari script; Marathi-specific words (ला, पासून, जायचे, घे) can distinguish mr from hi
- Otherwise -> preferred language or 'en'

Code-mixed Telugu-English / Hindi-English is retained as-is; the dominant
script decides the response language.
"""

from __future__ import annotations

from ..core.types import LanguageHint

_SCRIPT_RANGES = [
    (range(0x0C00, 0x0C7F), "te"),
    (range(0x0900, 0x097F), "hi"),
    (range(0x0980, 0x09FF), "bn"),
    (range(0x0A80, 0x0AFF), "gu"),
    (range(0x0A00, 0x0A7F), "pa"),
    (range(0x0B00, 0x0B7F), "or"),
    (range(0x0B80, 0x0BFF), "ta"),
    (range(0x0C80, 0x0CFF), "kn"),
    (range(0x0D00, 0x0D7F), "ml"),
    (range(0x0600, 0x06FF), "ur"),
]


_MARATHI_WORDS = {
    "ला", "लां", "पासून", "कडून", "मधून", "पर्यंत", "कडे", "कुठे", "कसे",
    "जायचे", "जाण्यासाठी", "जाऊ", "घे", "दाखवा", "चालू", "येत", "गेलो",
    "गेली", "मला", "तूला", "हवे", "आहे", "रस्ता", "मी", "थांबवा", "थांब", "निलंबित", "पुन्हा",
}


def _script_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ch in text:
        code = ord(ch)
        for rng, lang in _SCRIPT_RANGES:
            if code in rng:
                counts[lang] = counts.get(lang, 0) + 1
                break
    return counts


def identify_language(text: str, preferred: str | None = None) -> LanguageHint:
    if not text or not text.strip():
        return LanguageHint(code=preferred or "en", confidence=0.0, method="script", note="empty")

    counts = _script_counts(text)
    total_indic = sum(counts.values())
    latin = sum(1 for c in text if ("a" <= c.lower() <= "z"))

    if total_indic == 0:
        return LanguageHint(
            code=preferred or "en",
            confidence=0.5 if latin else 0.3,
            method="script",
            note="latin-only or mixed",
        )

    detected = max(counts, key=counts.get)
    confidence = min(0.95, 0.55 + 0.40 * (counts[detected] / max(total_indic + latin, 1)))
    note = f"dominant script: {detected}"
    if total_indic > 0 and latin > 0:
        note += " (code-mixed)"

    # Devanagari is shared by Hindi and Marathi. Use Marathi-specific words to
    # prefer mr when present, without changing behavior for Hindi-only text.
    if detected == "hi" and any(w in text for w in _MARATHI_WORDS):
        detected = "mr"
        note = "marathi word detected"

    return LanguageHint(code=detected, confidence=confidence, method="script", note=note)
