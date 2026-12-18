"""Lightweight, dependency-free intent classification for navigation.

No LLM is used. Intent is derived from multilingual keyword/phrase patterns
(Telugu, Hindi, English) plus conversation context. Returns an Intent with a
validated action from the allowlist in actions.py. Recognised text is preserved
as-is; place names are never translated before resolution.
"""

from __future__ import annotations

import re
from typing import Any

from ..core.types import ConversationState, Intent

_ACTIONS = {
    "navigate_to_destination",
    "search_nearby_place",
    "search_place_along_route",
    "request_alternative_route",
    "request_shortest_route",
    "request_fastest_route",
    "avoid_tolls",
    "repeat_last_instruction",
    "change_response_language",
    "ask_for_clarification",
    "stop_navigation",
}

_PATTERNS: list[tuple[str, str]] = [
    (
        r"(?:\b(?:take me to|take me from|go to|go from|reach|navigate to|directions to|"
        r"vellali|velthanu|povachu|povacchu|jaana|jaane|le jaana|pohunchana)\b|"
        r"(?:^|\s)(?:వెళ్ళాలి|వెళ్లాలి|వెల్లాలి|వెల్లు|వెళ్ళు|వెళ్ళండి|వెళ్లండి|వేలాలీ|పోవాలి|పొను|ले चलें|चलें|जा|जाण्याचा|जायचे|जाण्यासाठी|पोहोच|घे|दाखवा|रस्ता|मार्ग|"
        r"செல்ல|செல்லவேண்டும்|போக|போகணும்|போய்|சேர்|அழைத்துச்செல்|வழிகாட்டு|காட்டு|"
        r"ಹೋಗಬೇಕು|ಹೋಗು|ಹೋಗುವ|ತಲುಪಲು|ತೋರಿಸಿ|ಮಾರ್ಗ|ದಾರಿ|"
        r"പോകണം|പോകുക|പോകാൻ|എത്താൻ|കാണിക്കുക|കാണിക്കൂ|വഴി|"
        r"যেতে|যাওয়া|যায়|যাব|পৌঁছাতে|পৌঁছানো|দেখাও|রাস্তা|পথ|"
        r"જવું|જવા|જાઓ|જાવું|પહોંચવું|બતાવો|રસ્તો|દિશા|"
        r"ਜਾਣਾ|ਜਾਓ|ਜਾਣ|ਪਹੁੰਚਣਾ|ਦਿਖਾਓ|ਰਸਤਾ|ਮਾਰਗ|"
        r"ଯିବା|ଯାଆନ୍ତୁ|ଯିବ|ପହଞ୍ଚିବା|ଦେଖାନ୍ତୁ|ରାସ୍ତା|ପଥ)(?=\s|$))",
        "navigate_to_destination",
    ),
    (
        r"(?:\bfrom\s+.+\s+(?:to|ki|ku|->|→)\s+.+|"
        r"\S+\s+(?:nundi|undi|से|se|पासून|कडून|मधून|ला|कडे|पर्यंत|from|to)\s+.+|"
        r"[\u0C00-\u0C7F]+(?:\s*(?:నుండి|నుంచి))\s+.+|"
        r"\S*(?:யிலிருந்து|இலிருந்து|லிருந்து|இருந்து|ನಿಂದ|ಿಂದ|ಇಂದ|ರಿಂದ|നിന്ന്|മുതൽ|থেকে|হতে|થી|ਤੋਂ|ਵੱਲੋਂ|ଠାରୁ|ରୁ)\s+\S+|"
        r"\S+\s+(?:இருந்து|ಇಂದ|നിന്ന്|മുതൽ|থেকে|হতে|ਵੱਲੋਂ|ଠାରୁ)\s+\S+|"
        r"^(?!(?:change|switch|set|repeat)\b).+\s+(?:to|->|→)\s+.+)",
        "navigate_to_destination",
    ),
    (
        r"\b(?:find|search|locate|show|look for|vetthu|dhundho|khojo)\s+(?:for\s+)?(?:(?:a|an|the)\s+)?(?:nearest|closest|nearby)?\s*.+?\s+(?:near\s+me|nearby|around\s+me|close\s+to\s+me|daggara|pas|kareeb)\b",
        "search_nearby_place",
    ),
    (
        r"\b(nearest|closest|daggara|lo|pas|kareeb|sannidhilo|sannidhiki)\s+(hospital|petrol(?:\s+pump)?|fuel|pump|bus(?:\s+(?:stop|station|stand))?|station|stand|railway(?:\s+station)?|temple|medical|restaurant|hotel|pharmacy|atm)\b",
        "search_nearby_place",
    ),
    (
        r"\b(find|search|locate|show|vetthu|dhundho|khojo)\s+(?:for\s+)?(?:(?:a|an|the)\s+)?(nearest|closest|nearby|daggara|pas|kareeb)\b",
        "search_nearby_place",
    ),
    (
        r"\b(on this route|along the route|marghamlo|route lo|rastay|sadak pe)\s+(petrol|pump|hotel|hospital|restaurant|dhabha|temple)\b",
        "search_place_along_route",
    ),
    (r"\b(shorter|shortest|more short|china margam|chhota|laghugama)\b", "request_shortest_route"),
    (r"\b(fastest|quickest|vegam|teevram|tej)\b", "request_fastest_route"),
    (r"\b(alternative|another route|ite margam|dusra|vikalpa)\b", "request_alternative_route"),
    (r"\b(avoid tolls?|no toll|toll free|toll ledha|toll mat jao)\b", "avoid_tolls"),
    (r"\b(repeat|again|say that|malli|punchi|puna|dobara|phir)\b", "repeat_last_instruction"),
    (
        r"(?:^|\s)(?:पुन्हा|மீண்டும்|ಮತ್ತೆ|വീണ്ടും|আবার|ફરી|ਦੁਬਾਰਾ|ପୁଣି)(?=\s|$|[.!?।])",
        "repeat_last_instruction",
    ),
    (r"\b(repeat that in|in telugu|in hindi|in english|telugu lo|hindi lo|english lo|bhasha|language)\b", "change_response_language"),
    (
        r"(?:^\s*(?:please\s+)?(?:stop|end|cancel)(?:\s+(?:the\s+)?(?:navigation|route|trip|guidance))?\s*[.!?]*$|"
        r"\b(?:stop navigation|end navigation|cancel navigation|cancel route|stop route|navigation band|band karo)\b|"
        r"^\s*(?:nillu|band|ఆపు|నిలుపు|थांबवा|थांब|நிறுத்து|நிறுத்தவும்|ನಿಲ್ಲಿಸಿ|ನಿಲ್ಲಿಸು|"
        r"നിർത്തുക|നിർത്തൂ|থামুন|বন্ধ\s+করুন|બંધ\s+કરો|બંધ|ਰੋਕੋ|ਬੰਦ\s+ਕਰੋ|"
        r"ବନ୍ଦ\s+କରନ୍ତୁ|ବନ୍ଦ)\s*[.!?।]*$)",
        "stop_navigation",
    ),
]

_LEADING_FILLER_RE = re.compile(
    r"^(?:please|kindly|i want to go|how to go|how to reach|take me|go|reach|navigate|directions|"
    r"naku|nenu|dayachesi|ela|yela|mujhe|kripaya|నాకు|నేను|దయచేసి|मुझे|कृपया|मला|मी|"
    r"தயவுசெய்து|நான்|எனக்கு|ದಯವಿಟ್ಟು|ನಾನು|ನನಗೆ|ദയവായി|ഞാൻ|എനിക്ക്|"
    r"দয়া\s+করে|আমি|আমাকে|કૃપા\s+કરીને|હું|મને|ਕਿਰਪਾ\s+ਕਰਕੇ|ਮੈਂ|ਮੈਨੂੰ|"
    r"ଦୟାକରି|ମୁଁ|ମୋତେ)(?=\s|$)\s*",
    re.IGNORECASE,
)

_TRAILING_VERB_RE = re.compile(
    r"\s+(?:please|route|vellali|velthanu|povachu|povacchu|jaana|jaana hai|jaane|le jaana|le chalo|pohunchana|"
    r"వెళ్ళాలి|వెళ్లాలి|వెల్లాలి|వెల్లు|వెళ్ళు|వెళ్ళండి|వెళ్లండి|వేలాలీ|పోవాలి|పొను|ఎలా|ఏలా|తీసుకెళ్లు|తీసుకెళ్ళు|వెళ్లాలనుకుంటున్నాను|"
    r"ले चलें|जाना|पहुंचना|है|ki|ku|కి|కు|కీ|కో|को|तक|"
    r"जायचे|जाण्याचा|जाण्यासाठी|आहे|हवे|पर्यंत|कडे|ला|"
    r"வேண்டும்|செல்ல|போக|போகணும்|போய்|வரை|நோக்கி|"
    r"ಹೋಗಬೇಕು|ಹೋಗು|ಬೇಕು|ತಲುಪಲು|ತೋರಿಸಿ|ಮಾರ್ಗ|ದಾರಿ|ವರೆಗೆ|ಕಡೆಗೆ|"
    r"പോകണം|പോകുക|പോകാൻ|എത്താൻ|വഴി|കാണിക്കുക|കാണിക്കൂ|വരെ|ലേക്ക്|ഇലേക്ക്|"
    r"যেতে|হবে|যাওয়া|যায়|যাব|পৌঁছাতে|পৌঁছানো|দেখাও|রাস্তা|পথ|পর্যন্ত|দিকে|"
    r"જવું|જવા|જાઓ|જાવું|છે|પહોંચવું|બતાવો|રસ્તો|દિશા|સુધી|તરફ|"
    r"ਜਾਣਾ|ਹੈ|ਜਾਓ|ਜਾਣ|ਪਹੁੰਚਣਾ|ਦਿਖਾਓ|ਰਸਤਾ|ਮਾਰਗ|ਤੱਕ|ਨੂੰ|"
    r"ଯିବା|ଯାଆନ୍ତୁ|ଯିବ|ଅଛି|ପହଞ୍ଚିବା|ଦେଖାନ୍ତୁ|ରାସ୍ତା|ପଥ|ପର୍ଯ୍ୟନ୍ତ|କୁ)$",
    re.IGNORECASE,
)

_LEADING_IMPERATIVE_DEST_RE = re.compile(
    r"^(?:(?:please|kindly)\s+)*(?:i\s+want\s+to\s+go|how\s+to\s+(?:go|reach)|take\s+me|go|reach|navigate|directions)\s+(?:to|ki|ku|towards)\s+",
    re.IGNORECASE,
)

_LEADING_PREPOSITION_RE = re.compile(r"^(?:from|to|at|in|on|into|towards)\b\s*", re.IGNORECASE)

_NOISE = {
    "take", "me", "to", "go", "reach", "navigate", "directions", "the", "a", "an", "please",
    "find", "search", "nearest", "near", "vellali", "velthanu", "povachu", "povacchu",
    "jaana", "jaane", "pohunchana", "le jaana", "దయచేయి", "దయచేసి", "పొద్దాలి", "పొను",
    "ఎలా", "పోవాలి", "కాదు", "ఏలా", "రూట్", "మార్గం", "లేదా", "నేను", "నా", "నాకు",
    "నుండి", "నుంచి", "కి", "కు", "కీ", "వెల్లాలి", "వెళ్ళాలి", "వెళ్లాలి", "వెల్లు", "వెళ్ళు",
    "వెళ్ళండి", "వెళ్లండి", "వేలాలీ", "తీసుకెళ్లు", "తీసుకెళ్ళు", "వెళ్లాలనుకుంటున్నాను",
    "ले चलें", "जाना", "पहुंचना", "निकट", "पास", "कृपया", "मुझे", "को", "से", "है",
    "जायचे", "जाण्याचा", "जाण्यासाठी", "आहे", "हवे", "पासून", "कडून", "मधून", "पर्यंत",
    "कडे", "ला", "मला", "मी",
    "தயவுசெய்து", "நான்", "எனக்கு", "இருந்து", "இலிருந்து", "யிலிருந்து", "லிருந்து",
    "வேண்டும்", "செல்ல", "போக", "போகணும்", "போய்", "வரை", "நோக்கி", "சேர்",
    "ದಯವಿಟ್ಟು", "ನಾನು", "ನನಗೆ", "ಇಂದ", "ನಿಂದ", "ಿಂದ", "ರಿಂದ", "ಹೋಗಬೇಕು", "ಹೋಗು",
    "ಬೇಕು", "ತಲುಪಲು", "ತೋರಿಸಿ", "ಮಾರ್ಗ", "ದಾರಿ", "ಗೆ", "ವರೆಗೆ", "ಕಡೆಗೆ",
    "ദയവായി", "ഞാൻ", "എനിക്ക്", "നിന്ന്", "മുതൽ", "പോകണം", "പോകുക", "പോകാൻ",
    "എത്താൻ", "വഴി", "കാണിക്കുക", "കാണിക്കൂ", "ലേക്ക്", "ഇലേക്ക്", "വരെ", "ക്ക്",
    "দয়া", "করে", "আমি", "আমাকে", "থেকে", "হতে", "যেতে", "হবে", "যাওয়া", "যায়",
    "যাব", "পৌঁছাতে", "পৌঁছানো", "দেখাও", "রাস্তা", "পথ", "পর্যন্ত", "দিকে", "তে",
    "કૃપા", "કરીને", "હું", "મને", "થી", "જવું", "જવા", "જાઓ", "જાવું", "છે",
    "પહોંચવું", "બતાવો", "રસ્તો", "દિશા", "સુધી", "તરફ", "માં",
    "ਕਿਰਪਾ", "ਕਰਕੇ", "ਮੈਂ", "ਮੈਨੂੰ", "ਤੋਂ", "ਵੱਲੋਂ", "ਜਾਣਾ", "ਹੈ", "ਜਾਓ", "ਜਾਣ",
    "ਪਹੁੰਚਣਾ", "ਦਿਖਾਓ", "ਰਸਤਾ", "ਮਾਰਗ", "ਤੱਕ", "ਨੂੰ",
    "ଦୟାକରି", "ମୁଁ", "ମୋତେ", "ଠାରୁ", "ରୁ", "ଯିବା", "ଯାଆନ୍ତୁ", "ଯିବ", "ଅଛି",
    "ପହଞ୍ଚିବା", "ଦେଖାନ୍ତୁ", "ରାସ୍ତା", "ପଥ", "ପର୍ଯ୍ୟନ୍ତ", "କୁ",
}


def _strip_noise(text: str) -> str:
    words = re.findall(r"\S+", text)
    kept = [w for w in words if w.strip(".,?!।-").lower() not in _NOISE]
    return " ".join(kept).strip(" .,?!।-")


def _has_telugu_script(text: str) -> bool:
    return any(0x0C00 <= ord(c) <= 0x0C7F for c in text)


# Unicode blocks for the supported Indic scripts (plus Arabic for Urdu).
_INDIC_RANGES = (
    (0x0600, 0x06FF),  # Arabic (Urdu)
    (0x0900, 0x097F),  # Devanagari (Hindi/Marathi)
    (0x0980, 0x09FF),  # Bengali
    (0x0A00, 0x0A7F),  # Gurmukhi (Punjabi)
    (0x0A80, 0x0AFF),  # Gujarati
    (0x0B00, 0x0B7F),  # Odia
    (0x0B80, 0x0BFF),  # Tamil
    (0x0C00, 0x0C7F),  # Telugu
    (0x0C80, 0x0CFF),  # Kannada
    (0x0D00, 0x0D7F),  # Malayalam
)

_INDIC_LANGUAGES = {"te", "hi", "mr", "ta", "kn", "ml", "bn", "gu", "pa", "or"}

# Origin postpositions across scripts. Longest-first so attached suffixes such
# as "யிலிருந்து" win over their shorter tails.
_SCRIPT_ORIGIN_MARKERS = (
    "யிலிருந்து", "இலிருந்து", "லிருந்து", "இருந்து",
    "ನಿಂದ", "ಿಂದ", "ಇಂದ", "ರಿಂದ",
    "നിന്ന്", "മുതൽ",
    "থেকে", "হতে",
    "થી",
    "ਤੋਂ", "ਵੱਲੋਂ",
    "ଠାରୁ", "ରୁ",
    "पासून", "कडून", "मधून",
)

# Destination markers that appear as separate tokens at the end of the phrase.
_DEST_TRAILING_MARKERS = (
    "வரை", "நோக்கி", "ವರೆಗೆ", "ಕಡೆಗೆ", "വരെ", "ലേക്ക്", "ഇലേക്ക്",
    "পর্যন্ত", "দিকে", "સુધી", "તરફ", "ਤੱਕ", "ਨੂੰ", "ପର୍ଯ୍ୟନ୍ତ", "କୁ",
    "पर्यंत", "कडे", "ला", "तक", "को",
)

# Destination case suffixes that are attached to the final place token.
_ATTACHED_DEST_SUFFIXES = (
    "வுக்கு", "க்கு", "உக்கு",       # Tamil
    "ಕ್ಕೆ", "ಿಗೆ", "ಗೆ",              # Kannada
    "യിലേക്ക്", "ഇലേക്ക്", "ലേക്ക്", "യ്ക്ക്", "ക്ക്",  # Malayalam
    "তে", "কে",                        # Bengali
    "માં",                             # Gujarati (locative)
    "ਨੂੰ",                             # Punjabi
    "କୁ",                              # Odia
    "ला", "को",                        # Marathi/Hindi
)

# Locative suffixes that may remain on the origin token (e.g. "மும்பையில்"
# after the "இருந்து" postposition has been removed).
_ORIGIN_LOCATIVE_SUFFIXES = (
    "ಯಲ್ಲಿ", "ನಲ್ಲಿ", "ಲ್ಲಿ", "இல்", "யில்", "ில்", "യിൽ", "ിൽ",
    "માં", "ਵਿੱਚ", "ରେ", "তে", "য়ে",
)


def _contains_indic(text: str) -> bool:
    return any(
        lo <= ord(c) <= hi for c in text for lo, hi in _INDIC_RANGES
    )


def _strip_case_suffix(token: str) -> str:
    """Strip a trailing Telugu dative marker (కు / కీ / కి) from a place token."""
    token = token.strip(" .,?!।-")
    for suf in ("కు", "కీ", "కి"):
        if token.endswith(suf) and len(token) > len(suf) + 1:
            token = token[: -len(suf)]
            break
    return token


def _strip_attached_suffix(token: str, suffixes: tuple[str, ...]) -> str:
    token = token.strip(" .,?!।-")
    for suf in suffixes:
        if token.endswith(suf) and len(token) > len(suf) + 1:
            return token[: -len(suf)].strip(" .,?!।-")
    return token


def _deoblique(token: str, language: str | None) -> str:
    # Marathi/Hindi oblique forms such as "पुण्याला" -> "पुण्या" -> "पुणे".
    if language in ("mr", "hi") and token.endswith("्या") and len(token) > 3:
        return token[:-3] + "े"
    return token


def _clean_place_phrase(
    text: str, *, is_origin: bool = False, language: str | None = None
) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip(" .,?!।-")
    while cleaned:
        updated = _LEADING_FILLER_RE.sub("", cleaned).strip(" .,?!।-")
        if updated == cleaned:
            break
        cleaned = updated
    if is_origin:
        cleaned = _LEADING_PREPOSITION_RE.sub("", cleaned).strip(" .,?!।-")
        cleaned = re.sub(
            r"\s+(?:nundi|undi|నుండి|నుంచి|se|సే|से|पासून|कडून|मधून)$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip(" .,?!।-")
    else:
        cleaned = _LEADING_PREPOSITION_RE.sub("", cleaned).strip(" .,?!।-")
    while cleaned:
        updated = _TRAILING_VERB_RE.sub("", cleaned).strip(" .,?!।-")
        if updated == cleaned:
            break
        cleaned = updated
    # Remove trailing destination marker tokens (e.g. "புனே வரை", "ପୁଣେ କୁ").
    while cleaned:
        tokens = cleaned.split()
        if len(tokens) > 1 and tokens[-1].strip(" .,?!।-") in _DEST_TRAILING_MARKERS:
            cleaned = " ".join(tokens[:-1]).strip(" .,?!।-")
            continue
        break
    if not cleaned:
        return ""
    tokens = cleaned.split()
    if is_origin:
        tokens[-1] = _strip_attached_suffix(tokens[-1], _ORIGIN_LOCATIVE_SUFFIXES)
        if language == "mr" and tokens[-1].endswith("त") and len(tokens[-1]) > 2:
            tokens[-1] = tokens[-1][:-1]
    else:
        tokens[-1] = _strip_attached_suffix(tokens[-1], _ATTACHED_DEST_SUFFIXES)
        tokens[-1] = _deoblique(tokens[-1], language)
    tokens[-1] = _strip_case_suffix(tokens[-1])
    return " ".join(t for t in tokens if t).strip(" .,?!।-")


def _score_patterns(text: str) -> tuple[str | None, float]:
    best_action: str | None = None
    best_conf = 0.0
    lowered = text.strip().lower()
    for pattern, action in _PATTERNS:
        if re.search(pattern, lowered):
            conf = 0.78
            if action == "navigate_to_destination":
                conf = 0.84
            elif action == "search_nearby_place":
                conf = 0.86
            elif action in ("request_shortest_route", "request_fastest_route", "request_alternative_route", "search_place_along_route"):
                conf = 0.85
            elif action in ("change_response_language", "repeat_last_instruction", "avoid_tolls"):
                conf = 0.88
            elif action == "stop_navigation":
                conf = 0.90
            if conf > best_conf:
                best_conf = conf
                best_action = action
    return best_action, best_conf


def _extract_with_script_markers(
    raw: str, language: str | None
) -> tuple[str | None, str | None]:
    """Split "<origin> <origin-marker> <destination>" for Indic scripts.

    Handles both spaced postpositions ("மும்பை இருந்து புனே") and suffixes
    attached to the origin token ("மும்பையிலிருந்து புனே").
    """
    for marker in _SCRIPT_ORIGIN_MARKERS:
        m = re.search(
            r"(?P<orig>.+?)" + re.escape(marker) + r"(?=\s|$)", raw
        )
        if not m:
            continue
        orig = _clean_place_phrase(
            m.group("orig"), is_origin=True, language=language
        )
        rest = raw[m.end():].strip()
        dest = _clean_place_phrase(rest, is_origin=False, language=language)
        if orig and dest and _contains_indic(orig) and _contains_indic(dest):
            return orig, dest

    # Marathi "X ते Y" (X to Y). "ते" is ambiguous in Hindi, so gate on mr.
    if language == "mr":
        m_te = re.match(r"^(?P<orig>.+?)\s+ते\s+(?P<dest>.+)$", raw)
        if m_te:
            orig = _clean_place_phrase(
                m_te.group("orig"), is_origin=True, language=language
            )
            dest = _clean_place_phrase(
                m_te.group("dest"), is_origin=False, language=language
            )
            if orig and dest and _contains_indic(orig) and _contains_indic(dest):
                return orig, dest

    return None, None


def _extract_origin_and_destination(
    text: str, language: str | None = None
) -> tuple[str | None, str | None]:
    raw = re.sub(r"\s+", " ", text.strip()).strip(" .,?!।-")
    if not raw:
        return None, None

    # 1. Explicit "from <origin> to/ki/ku <destination>"
    m_from = re.match(
        r"^(?:.*?\bfrom\s+)(?P<orig>.+?)\s+(?:to|ki|ku|->|→)\s+(?P<dest>.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_from:
        orig = _clean_place_phrase(
            m_from.group("orig"), is_origin=True, language=language
        )
        dest = _clean_place_phrase(
            m_from.group("dest"), is_origin=False, language=language
        )
        if dest:
            return (orig or None), dest

    # 2. Origin postposition markers: nundi / undi / నుండి / నుంచి / se / సే (spaced or Telugu-attached)
    m_nundi = re.match(
        r"^(?P<orig>.+?)(?:\s+(?:nundi|undi|నుండి|నుంచి|से|se|సే)|(?<=[\u0C00-\u0C7F])(?:నుండి|నుంచి))\s+(?P<dest>.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_nundi:
        orig = _clean_place_phrase(
            m_nundi.group("orig"), is_origin=True, language=language
        )
        dest = _clean_place_phrase(
            m_nundi.group("dest"), is_origin=False, language=language
        )
        if dest:
            return (orig or None), dest

    # 2b. Other Indic scripts (Tamil, Kannada, Malayalam, Bengali, Gujarati,
    # Punjabi, Odia, Marathi postpositions).
    orig, dest = _extract_with_script_markers(raw, language)
    if dest:
        return (orig or None), dest

    # 3. Leading imperative ("Navigate to <dest>", "Take me to <dest>")
    m_imp = _LEADING_IMPERATIVE_DEST_RE.match(raw)
    if m_imp:
        remainder = raw[m_imp.end():].strip()
        # Handle "take me to <origin> to <destination>" edge case if ever used
        dest = _clean_place_phrase(remainder, is_origin=False, language=language)
        return None, (dest or None)

    # 4. "<origin> to <destination>" (or arrow)
    m_to = re.match(r"^(?P<orig>.+?)\s+(?:to|->|→)\s+(?P<dest>.+)$", raw, flags=re.IGNORECASE)
    if m_to:
        orig = _clean_place_phrase(
            m_to.group("orig"), is_origin=True, language=language
        )
        dest = _clean_place_phrase(
            m_to.group("dest"), is_origin=False, language=language
        )
        if orig and dest:
            return orig, dest
        if dest:
            return None, dest

    # 5. Destination-only fallback (e.g. Telugu "<place>[కు] వెళ్ళాలి")
    dest = _clean_place_phrase(raw, is_origin=False, language=language)
    if dest and len(dest) >= 2:
        return None, dest

    stripped = _strip_noise(raw)
    if stripped:
        tokens = [t.strip(".,?!।-") for t in stripped.split() if t.strip(".,?!।-")]
        if tokens:
            tokens[-1] = _strip_case_suffix(tokens[-1])
            return None, " ".join(t for t in tokens if t) or None

    return None, None


def _extract_destination(text: str) -> str | None:
    _, dest = _extract_origin_and_destination(text)
    return dest


def _extract_nearby_place_type(text: str) -> str | None:
    lowered = re.sub(r"\s+", " ", text.strip().lower()).strip(" .,?!।")
    patterns = (
        r"(?:find|search|locate|show|look for|vetthu|dhundho|khojo)\s+(?:for\s+)?(?:(?:a|an|the)\s+)?(?:nearest|closest|nearby)?\s*(?P<pt>.+?)\s+(?:near\s+me|nearby|around\s+me|close\s+to\s+me|daggara|pas|kareeb)\b",
        r"(?:find|search|locate|show|vetthu|dhundho|khojo)\s+(?:for\s+)?(?:(?:a|an|the)\s+)?(?:nearest|closest|nearby|daggara|pas|kareeb)\s+(?P<pt>.+)$",
        r"(?:nearest|closest|daggara|lo|pas|kareeb|sannidhilo|sannidhiki)\s+(?P<pt>.+)$",
    )
    for pat in patterns:
        m = re.search(pat, lowered)
        if m:
            pt = m.group("pt").strip(" .,?!।")
            pt = re.sub(r"^(?:a|an|the)\s+", "", pt).strip()
            if pt:
                return pt
    return None


# Destination suffixes / case markers that can follow a place name in an
# unambiguous destination-only utterance (e.g. "Palasa ki", "పలassemకు").
_DESTINATION_SUFFIXES = {"కు", "కీ", "కి", "ki", "ku", "se", "to", " Ike"}


def _is_destination_only(text: str) -> bool:
    """Return True if the utterance is essentially just a place name,
    optionally followed by a single destination suffix / case marker.

    Multi-word sentences that contain a place name but also a question,
    statement, or unrelated word are NOT destination-only and must not be
    classified as navigation requests.
    """
    cleaned = _strip_noise(text)
    tokens = [t.strip(".,?!।-") for t in re.split(r"\s+", cleaned) if t.strip(".,?!।-")]
    if not tokens:
        return False
    if len(tokens) == 1:
        return True
    if len(tokens) == 2:
        return tokens[1].lower() in _DESTINATION_SUFFIXES
    return False


def classify_intent(
    text: str,
    language: str = "en",
    context: ConversationState | None = None,
) -> Intent:
    lowered = text.strip().lower()
    action, confidence = _score_patterns(text)

    entities: dict[str, Any] = {}

    if action == "navigate_to_destination":
        orig, dest = _extract_origin_and_destination(text, language)
        if orig:
            entities["origin"] = orig
        if dest:
            entities["destination"] = dest
        if not dest or len(dest) < 2:
            action = "ask_for_clarification"
            confidence = 0.55
            entities = {}

    if action == "search_nearby_place":
        place_type = _extract_nearby_place_type(text)
        if place_type:
            entities["place_type"] = place_type

    if action == "change_response_language":
        if "telugu" in lowered:
            entities["target_language"] = "te"
        elif "hindi" in lowered:
            entities["target_language"] = "hi"
        else:
            entities["target_language"] = "en"

    if action in ("request_shortest_route", "request_fastest_route", "request_alternative_route", "avoid_tolls"):
        entities["route_preference"] = action

    # Best-effort: for Indic-language destination-only utterances (a single
    # place name, optionally followed by a case marker / suffix), treat as a
    # navigation request rather than pure clarification. This runs when no
    # pattern matched at all (action is None), which is the common Telugu case.
    # Only apply when the extracted destination contains Indic script
    # characters, so Latin gibberish with language='te' still returns
    # clarification. Multi-word sentences containing a place name but also a
    # question, statement, or unrelated word are NOT classified as navigation.
    if (action is None or action == "ask_for_clarification") and language in _INDIC_LANGUAGES and _is_destination_only(text):
        _, dest = _extract_origin_and_destination(text, language)
        if dest and len(dest) >= 2:
            if _contains_indic(dest):
                action = "navigate_to_destination"
                confidence = 0.6
                entities = {"destination": dest}

    needs_clarification = action == "ask_for_clarification"
    prompt = None
    if needs_clarification:
        prompt = _clarification_prompt(language)

    if action is None:
        action = "ask_for_clarification"
        confidence = 0.4
        needs_clarification = True
        prompt = _clarification_prompt(language)

    if action not in _ACTIONS:
        action = "ask_for_clarification"
        confidence = 0.4
        needs_clarification = True
        prompt = _clarification_prompt(language)

    return Intent(
        action=action,
        confidence=round(confidence, 2),
        entities=entities,
        needs_clarification=needs_clarification,
        clarification_prompt=prompt,
    )


def _clarification_prompt(language: str) -> str:
    prompts = {
        "te": "Dayachesi maraka cheppandi. Nenu artham chesaledu.",
        "hi": "Kripaya phir se kahan. Maine samajh nahi paya.",
        "mr": "कृपया पुन्हा सांगा. मला समजले नाही.",
        "ta": "தயவுசெய்து மீண்டும் சொல்லுங்கள். எனக்கு புரியவில்லை.",
        "kn": "ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ. ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ.",
        "ml": "ദയവായി വീണ്ടും പറയൂ. എനിക്ക് മനസ്സിലായില്ല.",
        "bn": "দয়া করে আবার বলুন। আমি বুঝতে পারিনি।",
        "gu": "કૃપા કરીને ફરી કહો. મને સમજાયું નહીં.",
        "pa": "ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਕਹੋ। ਮੈਨੂੰ ਸਮਝ ਨਹੀਂ ਆਈ।",
        "or": "ଦୟାକରି ପୁଣି କୁହନ୍ତୁ। ମୁଁ ବୁଝିପାରିଲି ନାହିଁ।",
    }
    return prompts.get(language, "I did not understand that. Please say it again.")
