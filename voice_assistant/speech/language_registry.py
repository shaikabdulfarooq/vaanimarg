"""Language capability registry for the VaaniMarg multilingual voice assistant.

Tracks ASR, TTS, native-script, language-identification, and fallback
availability for every supported language. A language is only labelled
``verified`` when its capabilities have actually been exercised (e.g. a model
checkpoint loads and produces output, or a browser voice is available).

The default, zero-credential configuration uses:
- ASR: browser Web Speech API (client-side) for languages Chrome/Edge support;
  IndicConformer (local, no credentials) where installed.
- TTS: browser SpeechSynthesis (client-side) for all languages where an OS
  voice exists; Indic-TTS (local, no credentials) where installed.

No API keys or paid services are required for any default capability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final


@dataclass(frozen=True)
class LanguageCapability:
    """Capabilities for a single language."""

    code: str
    name: str
    native_name: str
    script: str  # e.g. "Telugu", "Devanagari", "Bengali", "Latin"
    asr_available: bool = False
    asr_provider: str = "none"
    asr_verified: bool = False
    tts_available: bool = False
    tts_provider: str = "none"
    tts_verified: bool = False
    lid_available: bool = False  # language identification available
    lid_verified: bool = False
    fallback_available: bool = True  # can fall back to English/webspeech
    verified: bool = False  # overall: all critical capabilities verified
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "native_name": self.native_name,
            "script": self.script,
            "asr_available": self.asr_available,
            "asr_provider": self.asr_provider,
            "asr_verified": self.asr_verified,
            "tts_available": self.tts_available,
            "tts_provider": self.tts_provider,
            "tts_verified": self.tts_verified,
            "lid_available": self.lid_available,
            "lid_verified": self.lid_verified,
            "fallback_available": self.fallback_available,
            "verified": self.verified,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Canonical language list: 22 Eighth Schedule languages + English.
# Script ranges cover Unicode blocks used for language identification.
# ---------------------------------------------------------------------------

_LANGUAGE_TABLE: Final[dict[str, LanguageCapability]] = {
    "en": LanguageCapability(
        code="en",
        name="English",
        native_name="English",
        script="Latin",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=True,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=True,
        lid_available=True,
        lid_verified=True,
        fallback_available=False,  # English is the fallback; nothing below it
        verified=True,
        notes="Browser Web Speech API ASR + TTS. Fully verified.",
    ),
    "te": LanguageCapability(
        code="te",
        name="Telugu",
        native_name="తెలుగు",
        script="Telugu",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=True,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=True,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=True,
        notes="Browser Web Speech API ASR + TTS (te-IN). Verified end-to-end.",
    ),
    "hi": LanguageCapability(
        code="hi",
        name="Hindi",
        native_name="हिन्दी",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=True,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=True,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=True,
        notes="Browser Web Speech API ASR + TTS (hi-IN). Verified end-to-end.",
    ),
    "bn": LanguageCapability(
        code="bn",
        name="Bengali",
        native_name="বাংলা",
        script="Bengali",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Script LID, native-script intent/extraction, DB resolution and real navigation "
            "verified in-process. ASR/TTS are browser Web Speech API dependent and not verified here."
        ),
    ),
    "gu": LanguageCapability(
        code="gu",
        name="Gujarati",
        native_name="ગુજરાતી",
        script="Gujarati",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Script LID, native-script intent/extraction, DB resolution and real navigation "
            "verified in-process. ASR/TTS are browser Web Speech API dependent and not verified here."
        ),
    ),
    "kn": LanguageCapability(
        code="kn",
        name="Kannada",
        native_name="ಕನ್ನಡ",
        script="Kannada",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Script LID, native-script intent/extraction, DB resolution and real navigation "
            "verified in-process. ASR/TTS are browser Web Speech API dependent and not verified here."
        ),
    ),
    "ml": LanguageCapability(
        code="ml",
        name="Malayalam",
        native_name="മലയാളം",
        script="Malayalam",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Script LID, native-script intent/extraction, DB resolution and real navigation "
            "verified in-process. ASR/TTS are browser Web Speech API dependent and not verified here."
        ),
    ),
    "mr": LanguageCapability(
        code="mr",
        name="Marathi",
        native_name="मराठी",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Word-based LID verified; intent/extraction/DB resolution/real routing verified in-process. "
            "ASR/TTS are browser Web Speech API dependent and not verified in this environment."
        ),
    ),
    "ta": LanguageCapability(
        code="ta",
        name="Tamil",
        native_name="தமிழ்",
        script="Tamil",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Script LID, native-script intent/extraction, DB resolution and real navigation "
            "verified in-process. ASR/TTS are browser Web Speech API dependent and not verified here."
        ),
    ),
    "ur": LanguageCapability(
        code="ur",
        name="Urdu",
        native_name="اُردُو",
        script="Arabic",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes="Script-based LID verified. ASR/TTS depend on browser voice availability.",
    ),
    "pa": LanguageCapability(
        code="pa",
        name="Punjabi",
        native_name="ਪੰਜਾਬੀ",
        script="Gurmukhi",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Script LID, native-script intent/extraction, DB resolution and real navigation "
            "verified in-process. ASR/TTS are browser Web Speech API dependent and not verified here."
        ),
    ),
    "or": LanguageCapability(
        code="or",
        name="Odia",
        native_name="ଓଡ଼ିଆ",
        script="Odia",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=True,
        fallback_available=True,
        verified=False,
        notes=(
            "Script LID, native-script intent/extraction, DB resolution and real navigation "
            "verified in-process. ASR/TTS are browser Web Speech API dependent and not verified here."
        ),
    ),
    "as": LanguageCapability(
        code="as",
        name="Assamese",
        native_name="অসমীয়া",
        script="Bengali",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Shares Bengali script range with Bengali; LID cannot distinguish as/bn by script alone.",
    ),
    "brx": LanguageCapability(
        code="brx",
        name="Bodo",
        native_name="बड़ो",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Devanagari script; LID cannot distinguish brx/hi/mr by script alone.",
    ),
    "doi": LanguageCapability(
        code="doi",
        name="Dogri",
        native_name="डोगरी",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Devanagari script; LID cannot distinguish doi/hi/mr/brx by script alone.",
    ),
    "kok": LanguageCapability(
        code="kok",
        name="Konkani",
        native_name="कोंकणी",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Devanagari script; LID cannot distinguish kok/hi/mr/brx/doi by script alone.",
    ),
    "ks": LanguageCapability(
        code="ks",
        name="Kashmiri",
        native_name="कॉशुर",
        script="Arabic",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Arabic script range; LID cannot distinguish ks/ur by script alone.",
    ),
    "mai": LanguageCapability(
        code="mai",
        name="Maithili",
        native_name="मैथिली",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Devanagari script; LID cannot distinguish mai/hi/mr/brx/doi/kok by script alone.",
    ),
    "mni": LanguageCapability(
        code="mni",
        name="Manipuri",
        native_name="মৈতৈলোন্",
        script="Bengali",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Bengali script range; LID cannot distinguish mni/bn/as by script alone.",
    ),
    "ne": LanguageCapability(
        code="ne",
        name="Nepali",
        native_name="नेपाली",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Devanagari script; LID cannot distinguish ne/hi/mr/brx/doi/kok/mai by script alone.",
    ),
    "sa": LanguageCapability(
        code="sa",
        name="Sanskrit",
        native_name="संस्कृतम्",
        script="Devanagari",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Devanagari script; LID cannot distinguish sa/hi/mr/brx/doi/kok/mai/ne by script alone.",
    ),
    "sat": LanguageCapability(
        code="sat",
        name="Santali",
        native_name="ᱥᱟᱱᱛᱟᱲᱤ",
        script="Ol Chiki",
        asr_available=False,
        asr_provider="none",
        asr_verified=False,
        tts_available=False,
        tts_provider="none",
        tts_verified=False,
        lid_available=False,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Ol Chiki script (U+1C50-U+1C7F) not in browser Web Speech ASR/TTS coverage; falls back to English.",
    ),
    "sd": LanguageCapability(
        code="sd",
        name="Sindhi",
        native_name="سنڌي",
        script="Arabic",
        asr_available=True,
        asr_provider="webspeech",
        asr_verified=False,
        tts_available=True,
        tts_provider="webspeech",
        tts_verified=False,
        lid_available=True,
        lid_verified=False,
        fallback_available=True,
        verified=False,
        notes="Uses Arabic script range; LID cannot distinguish sd/ur/ks by script alone.",
    ),
}


class LanguageRegistry:
    """Registry of language capabilities with provider-aware updates."""

    def __init__(self) -> None:
        self._languages: dict[str, LanguageCapability] = dict(_LANGUAGE_TABLE)

    def get(self, code: str) -> LanguageCapability | None:
        return self._languages.get(code.lower())

    def all(self) -> list[LanguageCapability]:
        return sorted(self._languages.values(), key=lambda l: l.code)

    def supported_codes(self) -> list[str]:
        return sorted(self._languages.keys())

    def asr_languages(self) -> list[str]:
        return sorted(c.code for c in self._languages.values() if c.asr_available)

    def tts_languages(self) -> list[str]:
        return sorted(c.code for c in self._languages.values() if c.tts_available)

    def verified_languages(self) -> list[str]:
        return sorted(c.code for c in self._languages.values() if c.verified)

    def update_asr(
        self,
        code: str,
        *,
        available: bool,
        provider: str,
        verified: bool,
        notes: str = "",
    ) -> None:
        cap = self._languages.get(code.lower())
        if cap is None:
            return
        obj = LanguageCapability(
            code=cap.code,
            name=cap.name,
            native_name=cap.native_name,
            script=cap.script,
            asr_available=available,
            asr_provider=provider,
            asr_verified=verified,
            tts_available=cap.tts_available,
            tts_provider=cap.tts_provider,
            tts_verified=cap.tts_verified,
            lid_available=cap.lid_available,
            lid_verified=cap.lid_verified,
            fallback_available=cap.fallback_available,
            verified=cap.verified and verified if cap.verified else cap.verified,
            notes=notes or cap.notes,
        )
        self._languages[code.lower()] = obj

    def update_tts(
        self,
        code: str,
        *,
        available: bool,
        provider: str,
        verified: bool,
        notes: str = "",
    ) -> None:
        cap = self._languages.get(code.lower())
        if cap is None:
            return
        obj = LanguageCapability(
            code=cap.code,
            name=cap.name,
            native_name=cap.native_name,
            script=cap.script,
            asr_available=cap.asr_available,
            asr_provider=cap.asr_provider,
            asr_verified=cap.asr_verified,
            tts_available=available,
            tts_provider=provider,
            tts_verified=verified,
            lid_available=cap.lid_available,
            lid_verified=cap.lid_verified,
            fallback_available=cap.fallback_available,
            verified=cap.verified and verified if cap.verified else cap.verified,
            notes=notes or cap.notes,
        )
        self._languages[code.lower()] = obj

    def set_verified(self, code: str, verified: bool) -> None:
        cap = self._languages.get(code.lower())
        if cap is None:
            return
        obj = LanguageCapability(
            code=cap.code,
            name=cap.name,
            native_name=cap.native_name,
            script=cap.script,
            asr_available=cap.asr_available,
            asr_provider=cap.asr_provider,
            asr_verified=cap.asr_verified,
            tts_available=cap.tts_available,
            tts_provider=cap.tts_provider,
            tts_verified=cap.tts_verified,
            lid_available=cap.lid_available,
            lid_verified=cap.lid_verified,
            fallback_available=cap.fallback_available,
            verified=verified,
            notes=cap.notes,
        )
        self._languages[code.lower()] = obj

    def to_public_dict(self) -> dict:
        """Public-facing capability summary (no internal paths or secrets)."""
        return {
            "languages": [c.to_dict() for c in self.all()],
            "supported_codes": self.supported_codes(),
            "asr_languages": self.asr_languages(),
            "tts_languages": self.tts_languages(),
            "verified_languages": self.verified_languages(),
            "total": len(self._languages),
            "verified_count": len(self.verified_languages()),
        }


# Singleton instance
registry = LanguageRegistry()
