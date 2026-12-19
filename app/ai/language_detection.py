"""Automatic language identification from spoken language names or natural speech."""

from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from app.models.language import LanguageResolutionResponse
from app.services.language_registry import LanguageRegistry, get_language_registry

# Unicode script block ranges mapped to unambiguous or shared Indian languages
_SCRIPT_RANGES: list[tuple[int, int, list[str]]] = [
    (0x0C00, 0x0C7F, ["te"]),        # Telugu
    (0x0B80, 0x0BFF, ["ta"]),        # Tamil
    (0x0C80, 0x0CFF, ["kn"]),        # Kannada
    (0x0D00, 0x0D7F, ["ml"]),        # Malayalam
    (0x0A80, 0x0AFF, ["gu"]),        # Gujarati
    (0x0A00, 0x0A7F, ["pa"]),        # Gurmukhi (Punjabi)
    (0x0B00, 0x0B7F, ["or"]),        # Odia
    (0x1C50, 0x1C7F, ["sat"]),       # Ol Chiki (Santali)
    (0xABC0, 0xABFF, ["mni"]),       # Meitei Mayek (Manipuri)
    (0x0900, 0x097F, ["hi", "mr", "ne", "sa", "mai", "kok", "brx", "doi"]),  # Devanagari
    (0x0980, 0x09FF, ["bn", "as"]),  # Bengali-Assamese
    (0x0600, 0x06FF, ["ur", "ks", "sd"]),  # Perso-Arabic
]

# Distinctive native-script keywords for shared scripts (Devanagari / Bengali-Assamese / Perso-Arabic)
_NATIVE_SHARED_MARKERS: dict[str, set[str]] = {
    "hi": {"मुझे", "मेरा", "कहाँ", "जाना", "है", "हूँ", "चाहिए", "से", "बस", "बताइए"},
    "mr": {"मला", "माझे", "कुठे", "जायचे", "आहे", "पाहिजे", "पासून", "सांगा"},
    "ne": {"मलाई", "मेरो", "कहाँ", "जानु", "छ", "चाहिन्छ", "बाट", "भन्नुहोस्"},
    "bn": {"আমি", "আমার", "কোথায়", "যেতে", "চাই", "আছে", "বলুন", "থেকে"},
    "as": {"মই", "মোৰ", "ক'ত", "যাব", "বিচাৰোঁ", "আছে", "কওক"},
    "ur": {"مجھے", "میرا", "کہاں", "جانا", "ہے", "چاہیے", "سے"},
}

# Common Romanized / code-mixed spoken markers when caller speaks naturally in English letters
_ROMAN_PHRASE_MARKERS: dict[str, set[str]] = {
    "te": {"naku", "naaku", "vellali", "velali", "nunchi", "kavali", "kaavali", "ekkada", "undhi", "undi", "cheppandi"},
    "hi": {"mujhe", "mujhko", "jaana", "jana", "kahan", "kaha", "chahiye", "batao", "bataiye", "hai", "hain", "mera"},
    "ta": {"enakku", "poganum", "pokanum", "irukku", "enga", "venum", "sollunga", "irundhu"},
    "kn": {"nanage", "nange", "hogabeku", "hogbeku", "yelli", "elli", "beku", "heli", "inda"},
    "ml": {"enikku", "pokanam", "poganam", "evide", "venam", "parayoo", "ninnu"},
    "bn": {"amar", "amake", "jete", "kothay", "kothai", "chai", "bolun", "theke"},
    "mr": {"mala", "jayche", "jaycha", "kuthe", "aahe", "pahije", "sanga", "pasun"},
    "gu": {"mare", "mane", "javu", "kya", "chhe", "joiye", "kaho"},
    "pa": {"mainu", "jana", "kithe", "chahida", "dasso", "ton"},
}


class LanguageDetectionResult(BaseModel):
    """Outcome of attempting to identify a caller's language from text or speech."""

    matched: bool
    language_code: Optional[str] = None
    language_name: Optional[str] = None
    detection_method: str = Field(
        ...,
        description="explicit_name | unicode_script | natural_phrase | ambiguous | unresolved",
    )
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_clarification: bool = Field(default=False)
    candidates: list[str] = Field(default_factory=list)
    resolution: Optional[LanguageResolutionResponse] = None
    message: str


class LanguageDetector:
    """Identifies caller language from explicit naming OR natural multilingual speech."""

    def __init__(self, registry: Optional[LanguageRegistry] = None) -> None:
        self._registry = registry or get_language_registry()

    def _detect_by_unicode_script(self, text: str) -> Optional[list[str]]:
        counts: dict[tuple[str, ...], int] = {}
        for ch in text:
            cp = ord(ch)
            for start, end, langs in _SCRIPT_RANGES:
                if start <= cp <= end:
                    key = tuple(langs)
                    counts[key] = counts.get(key, 0) + 1
                    break

        if not counts:
            return None
        dominant = max(counts.items(), key=lambda item: item[1])[0]
        return list(dominant)

    def _disambiguate_shared_script(
        self, text: str, candidates: list[str]
    ) -> Optional[str]:
        words = set(re.findall(r"\S+", text))
        scores: list[tuple[int, str]] = []
        for code in candidates:
            markers = _NATIVE_SHARED_MARKERS.get(code, set())
            hits = len(words & markers)
            if hits > 0:
                scores.append((hits, code))

        if not scores:
            return None
        scores.sort(reverse=True)
        if len(scores) == 1 or scores[0][0] > scores[1][0]:
            return scores[0][1]
        return None

    def _detect_romanized_natural_speech(self, text: str) -> Optional[str]:
        tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
        if not tokens:
            return None

        scores: list[tuple[int, str]] = []
        for code, markers in _ROMAN_PHRASE_MARKERS.items():
            hits = len(tokens & markers)
            if hits >= 2:
                scores.append((hits, code))

        if not scores:
            return None
        scores.sort(reverse=True)
        if len(scores) == 1 or scores[0][0] > scores[1][0]:
            return scores[0][1]
        return None

    def detect(self, utterance: str) -> LanguageDetectionResult:
        """Detect language from explicit language name OR natural speech."""
        cleaned = (utterance or "").strip()
        if not cleaned:
            return LanguageDetectionResult(
                matched=False,
                detection_method="unresolved",
                confidence=0.0,
                needs_clarification=True,
                message=(
                    "I did not hear anything clearly. "
                    "Please say which language you would like to speak."
                ),
            )

        # 1. Explicit language name (e.g., "Telugu", "తెలుగు", "I want Hindi")
        explicit = self._registry.resolve_spoken_language(cleaned)
        if explicit.matched and explicit.selected_language:
            return LanguageDetectionResult(
                matched=True,
                language_code=explicit.selected_language.code,
                language_name=explicit.selected_language.name,
                detection_method="explicit_name",
                confidence=explicit.confidence,
                needs_clarification=False,
                resolution=explicit,
                message=explicit.message,
            )

        if explicit.candidates:
            return LanguageDetectionResult(
                matched=False,
                detection_method="ambiguous",
                confidence=explicit.confidence,
                needs_clarification=True,
                candidates=explicit.candidates,
                resolution=explicit,
                message=explicit.message,
            )

        # 2. Natural speech in a native Indian script (e.g., "నాకు బస్సు కావాలి")
        script_candidates = self._detect_by_unicode_script(cleaned)
        if script_candidates:
            detected_code: Optional[str] = None
            if len(script_candidates) == 1:
                detected_code = script_candidates[0]
            else:
                detected_code = self._disambiguate_shared_script(
                    cleaned, script_candidates
                )

            if detected_code:
                resolution = self._registry.resolve_spoken_language(detected_code)
                if resolution.matched and resolution.selected_language:
                    return LanguageDetectionResult(
                        matched=True,
                        language_code=resolution.selected_language.code,
                        language_name=resolution.selected_language.name,
                        detection_method="unicode_script",
                        confidence=0.9,
                        needs_clarification=False,
                        resolution=resolution,
                        message=resolution.message,
                    )

            # Shared script without enough disambiguating words: ask rather than guess!
            top_options = [
                self._registry.get(c).name
                for c in script_candidates[:3]
                if self._registry.get(c) is not None
            ]
            return LanguageDetectionResult(
                matched=False,
                detection_method="ambiguous",
                confidence=0.5,
                needs_clarification=True,
                candidates=script_candidates[:3],
                message=(
                    f"I heard speech that could be {' or '.join(top_options)}. "
                    "Please say the exact name of your language."
                ),
            )

        # 3. Code-mixed Romanized natural speech (e.g., "Naku Samalkot nunchi college vellali")
        roman_code = self._detect_romanized_natural_speech(cleaned)
        if roman_code:
            resolution = self._registry.resolve_spoken_language(roman_code)
            if resolution.matched and resolution.selected_language:
                return LanguageDetectionResult(
                    matched=True,
                    language_code=resolution.selected_language.code,
                    language_name=resolution.selected_language.name,
                    detection_method="natural_phrase",
                    confidence=0.82,
                    needs_clarification=False,
                    resolution=resolution,
                    message=resolution.message,
                )

        # 4. Never randomly select a language
        return LanguageDetectionResult(
            matched=False,
            detection_method="unresolved",
            confidence=0.0,
            needs_clarification=True,
            resolution=explicit,
            message=(
                "I could not identify your language clearly. "
                "Please repeat your preferred language name, such as Telugu, Hindi, Tamil, or English."
            ),
        )
