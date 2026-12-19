"""Configurable Indian language & speech-capability registry for VaaniMarg."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from rapidfuzz import fuzz

from app.config import get_settings
from app.models.language import (
    LanguageConfig,
    LanguageResolutionResponse,
    LanguageSummary,
)

DEFAULT_LANGUAGES_FILE = (
    Path(__file__).resolve().parent.parent / "data" / "languages.json"
)

_FILLER_WORDS = {
    "i",
    "want",
    "to",
    "speak",
    "in",
    "please",
    "language",
    "prefer",
    "talk",
    "can",
    "you",
    "me",
    "the",
    "my",
    "is",
    "mein",
    "bhasha",
    "lo",
}


def _normalize_text(text: str) -> str:
    """Lowercase and strip punctuation while preserving Indic Unicode letters."""
    cleaned = re.sub(r"[^\w\s\u0900-\u0DFF\u1C50-\u1C7F\uABC0-\uABFF]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


class LanguageRegistry:
    """Manages supported Indian languages, Sarvam capabilities, and fallbacks."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self._config_path = config_path or DEFAULT_LANGUAGES_FILE
        self._languages: dict[str, LanguageConfig] = {}
        self._sarvam_index: dict[str, str] = {}
        self._load_from_file(self._config_path)

    def _load_from_file(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"Language config file not found: {path}")

        raw_items = json.loads(path.read_text(encoding="utf-8"))
        self._languages.clear()
        self._sarvam_index.clear()

        for item in raw_items:
            lang = LanguageConfig.model_validate(item)
            code_key = lang.code.lower()
            self._languages[code_key] = lang
            self._sarvam_index[lang.sarvam_asr_code.lower()] = code_key
            if lang.sarvam_tts_code:
                self._sarvam_index[lang.sarvam_tts_code.lower()] = code_key

    def reload(self) -> None:
        """Reload language definitions from the JSON configuration file."""
        self._load_from_file(self._config_path)

    def count(self) -> int:
        return len(self._languages)

    def list_all(self, voice_ready_only: bool = False) -> list[LanguageConfig]:
        items = list(self._languages.values())
        if voice_ready_only:
            items = [lang for lang in items if lang.fully_voice_supported]
        return items

    def list_summaries(self, voice_ready_only: bool = False) -> list[LanguageSummary]:
        return [
            LanguageSummary(
                code=lang.code,
                sarvam_asr_code=lang.sarvam_asr_code,
                sarvam_tts_code=lang.sarvam_tts_code,
                name=lang.name,
                native_name=lang.native_name,
                asr_available=lang.asr.available,
                asr_tier=lang.asr.support_tier,
                tts_available=lang.tts.available,
                tts_tier=lang.tts.support_tier,
                fully_voice_supported=lang.fully_voice_supported,
                fallback_language=lang.fallback_language,
                limitation_notice=lang.limitation_notice,
            )
            for lang in self.list_all(voice_ready_only=voice_ready_only)
        ]

    def get(self, code: str) -> Optional[LanguageConfig]:
        """Look up a language by short code ('te') or Sarvam BCP-47 code ('te-IN')."""
        if not code:
            return None
        key = code.strip().lower()
        if key in self._languages:
            return self._languages[key]
        if key in self._sarvam_index:
            return self._languages[self._sarvam_index[key]]
        # Also handle aliases like 'gom' -> Konkani
        for lang in self._languages.values():
            if key in [a.lower() for a in lang.aliases]:
                return lang
        return None

    def upsert(self, config: LanguageConfig) -> LanguageConfig:
        key = config.code.lower()
        self._languages[key] = config
        self._sarvam_index[config.sarvam_asr_code.lower()] = key
        if config.sarvam_tts_code:
            self._sarvam_index[config.sarvam_tts_code.lower()] = key
        return config

    def resolve_fallback(self, code: str) -> Optional[LanguageConfig]:
        settings = get_settings()
        visited: set[str] = set()
        current = self.get(code)

        while current is not None and current.code.lower() not in visited:
            visited.add(current.code.lower())
            next_code = current.fallback_language
            if not next_code:
                break
            candidate = self.get(next_code)
            if candidate and candidate.fully_voice_supported:
                return candidate
            current = candidate

        for default_code in (
            settings.default_fallback_language,
            settings.secondary_fallback_language,
        ):
            candidate = self.get(default_code)
            if candidate and candidate.fully_voice_supported:
                return candidate
        return None

    def _candidate_terms(self, lang: LanguageConfig) -> list[str]:
        terms = [
            lang.code,
            lang.sarvam_asr_code,
            lang.sarvam_tts_code or "",
            lang.name,
            lang.native_name,
            *lang.aliases,
        ]
        return [_normalize_text(t) for t in terms if _normalize_text(t)]

    def _score_utterance(self, normalized: str, lang: LanguageConfig) -> float:
        terms = self._candidate_terms(lang)
        tokens = [tok for tok in normalized.split() if tok not in _FILLER_WORDS]
        stripped_phrase = " ".join(tokens) if tokens else normalized

        best = 0.0
        for term in terms:
            if normalized == term or stripped_phrase == term:
                return 100.0
            if " " in term and term in normalized:
                best = max(best, 97.0)
            elif len(term) >= 3 and term in tokens:
                best = max(best, 96.0)
            elif len(term) >= 4 and re.search(rf"\b{re.escape(term)}\b", normalized):
                best = max(best, 94.0)
            else:
                if len(term) >= 3 and len(stripped_phrase) >= 3:
                    score = fuzz.ratio(stripped_phrase, term)
                    best = max(best, float(score))
        return best

    def resolve_spoken_language(self, utterance: str) -> LanguageResolutionResponse:
        normalized = _normalize_text(utterance)
        if not normalized:
            return LanguageResolutionResponse(
                matched=False,
                needs_clarification=True,
                confidence=0.0,
                message=(
                    "I did not hear a language name clearly. "
                    "Please say the name of the language you would like to speak, "
                    "such as Telugu, Hindi, Tamil, or English."
                ),
            )

        scored: list[tuple[float, LanguageConfig]] = []
        for lang in self._languages.values():
            score = self._score_utterance(normalized, lang)
            if score >= 74.0:
                scored.append((score, lang))

        scored.sort(key=lambda item: item[0], reverse=True)

        if not scored:
            return LanguageResolutionResponse(
                matched=False,
                needs_clarification=True,
                confidence=0.0,
                message=(
                    f"I could not identify a supported language from '{utterance.strip()}'. "
                    "Please repeat your preferred language clearly, or say Hindi or English."
                ),
            )

        top_score, top_lang = scored[0]

        if len(scored) > 1:
            second_score, second_lang = scored[1]
            if top_score < 95.0 and (top_score - second_score) < 8.0:
                return LanguageResolutionResponse(
                    matched=False,
                    needs_clarification=True,
                    confidence=round(top_score / 100.0, 2),
                    candidates=[top_lang.code, second_lang.code],
                    message=(
                        f"Did you say {top_lang.name} or {second_lang.name}? "
                        "Please say the language name once more."
                    ),
                )

        if top_lang.fully_voice_supported:
            prompt = top_lang.confirmation_prompt or (
                f"Okay, let's continue in {top_lang.name}. Where are you currently located?"
            )
            return LanguageResolutionResponse(
                matched=True,
                needs_clarification=False,
                confidence=round(top_score / 100.0, 2),
                selected_language=top_lang,
                effective_voice_language=top_lang.code,
                fallback_offered=False,
                message=prompt,
            )

        fallback_lang = self.resolve_fallback(top_lang.code)
        fallback_name = fallback_lang.name if fallback_lang else "Hindi or English"
        limitation = (
            top_lang.limitation_notice
            or f"Full voice input/output is not yet available for {top_lang.name}."
        )
        return LanguageResolutionResponse(
            matched=True,
            needs_clarification=False,
            confidence=round(top_score / 100.0, 2),
            selected_language=top_lang,
            effective_voice_language=fallback_lang.code if fallback_lang else None,
            fallback_offered=True,
            fallback_language_config=fallback_lang,
            message=(
                f"You selected {top_lang.name} ({top_lang.native_name}). "
                f"{limitation} Would you like to continue in {fallback_name}?"
            ),
        )


@lru_cache
def get_language_registry() -> LanguageRegistry:
    return LanguageRegistry()
