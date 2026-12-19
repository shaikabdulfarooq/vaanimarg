"""Pydantic models for the VaaniMarg configurable Indian language registry."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class SupportTier(str, Enum):
    """Describes real-world speech model readiness for a language."""

    STANDARD = "standard"
    EXPERIMENTAL = "experimental"
    UNAVAILABLE = "unavailable"


class VoiceOption(BaseModel):
    """A supported Text-to-Speech voice profile."""

    voice_id: str = Field(..., description="Identifier passed to the TTS provider")
    gender: str = Field(..., description="Voice gender (e.g., female, male)")
    label: str = Field(..., description="Human-readable description of the voice")
    sample_rate_hz: int = Field(
        default=22050, description="Recommended audio sampling rate in Hz"
    )


class ASRCapability(BaseModel):
    """Speech-to-Text (Automatic Speech Recognition) capability metadata."""

    available: bool = Field(
        ..., description="Whether an ASR model is configured and usable"
    )
    provider: str = Field(
        default="sarvam", description="Preferred ASR provider (e.g., sarvam)"
    )
    support_tier: SupportTier = Field(
        default=SupportTier.STANDARD,
        description="Readiness level: standard, experimental, or unavailable",
    )
    service_id: Optional[str] = Field(
        default=None, description="Provider model identifier (e.g., saaras:v4)"
    )
    verified_live: bool = Field(
        default=False,
        description="True only after verified against the live provider API",
    )
    notes: str = Field(
        default="", description="Details on dialect, noise handling, or limitations"
    )


class TTSCapability(BaseModel):
    """Text-to-Speech capability metadata."""

    available: bool = Field(
        ..., description="Whether a TTS model is configured and usable"
    )
    provider: str = Field(
        default="sarvam", description="Preferred TTS provider (e.g., sarvam)"
    )
    support_tier: SupportTier = Field(
        default=SupportTier.STANDARD,
        description="Readiness level: standard, experimental, or unavailable",
    )
    service_id: Optional[str] = Field(
        default=None, description="Provider model identifier (e.g., bulbul:v3)"
    )
    voices: list[VoiceOption] = Field(
        default_factory=list, description="Available TTS speaker voices"
    )
    verified_live: bool = Field(
        default=False,
        description="True only after verified against the live provider API",
    )
    notes: str = Field(
        default="", description="Details on voice quality or model availability"
    )


class LanguageConfig(BaseModel):
    """Complete configuration and speech capability record for one language."""

    code: str = Field(..., description="Primary ISO/BCP-47 short code (e.g., te)")
    sarvam_asr_code: str = Field(
        ..., description="BCP-47 language code used by Sarvam Saaras ASR (e.g., te-IN)"
    )
    sarvam_tts_code: Optional[str] = Field(
        default=None,
        description="BCP-47 language code used by Sarvam Bulbul TTS (e.g., od-IN), or None if unsupported",
    )
    name: str = Field(..., description="English name of the language")
    native_name: str = Field(..., description="Name of the language in native script")
    script: str = Field(..., description="Primary writing script")
    aliases: list[str] = Field(
        default_factory=list,
        description="Spoken, transliterated, and native variants for voice matching",
    )
    asr: ASRCapability
    tts: TTSCapability
    fallback_language: Optional[str] = Field(
        default=None,
        description="Language code to offer when ASR or TTS is unavailable",
    )
    limitation_notice: Optional[str] = Field(
        default=None,
        description="Clear explanation when speech support is partial or unavailable",
    )
    confirmation_prompt: Optional[str] = Field(
        default=None,
        description="Opening prompt spoken after the caller selects this language",
    )

    @property
    def fully_voice_supported(self) -> bool:
        """Return True if both ASR and TTS are available for this language."""
        return self.asr.available and self.tts.available


class LanguageSummary(BaseModel):
    """Concise summary returned by list/filter endpoints."""

    code: str
    sarvam_asr_code: str
    sarvam_tts_code: Optional[str] = None
    name: str
    native_name: str
    asr_available: bool
    asr_tier: SupportTier
    tts_available: bool
    tts_tier: SupportTier
    fully_voice_supported: bool
    fallback_language: Optional[str] = None
    limitation_notice: Optional[str] = None


class LanguageResolutionRequest(BaseModel):
    """Input payload for resolving a caller's spoken or typed language preference."""

    utterance: str = Field(
        ...,
        min_length=1,
        max_length=300,
        description="What the caller said (e.g., 'Telugu', 'తెలుగు', 'I want Hindi')",
    )


class LanguageResolutionResponse(BaseModel):
    """Result of matching a caller's utterance against the language registry."""

    matched: bool = Field(..., description="True when a single language was identified")
    needs_clarification: bool = Field(
        default=False,
        description="True when input was unclear or matched multiple languages",
    )
    confidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Match confidence score (0.0 to 1.0)"
    )
    selected_language: Optional[LanguageConfig] = None
    effective_voice_language: Optional[str] = Field(
        default=None,
        description="Language code actually used for ASR/TTS (selected or fallback)",
    )
    fallback_offered: bool = Field(
        default=False,
        description="True if selected language lacks full speech support and a fallback is offered",
    )
    fallback_language_config: Optional[LanguageConfig] = None
    candidates: list[str] = Field(
        default_factory=list,
        description="Candidate language codes when disambiguation is needed",
    )
    message: str = Field(
        ...,
        description="Human-readable explanation or follow-up question for the caller",
    )
