"""Application configuration loaded safely from environment variables."""

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings for VaaniMarg.

    All secrets and environment-specific values are read from environment
    variables or a local `.env` file (never hardcoded in source code).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Core application
    app_name: str = Field(default="VaaniMarg AI Public Transport Assistant")
    app_env: str = Field(default="development")
    app_version: str = Field(default="0.4.0")
    debug: bool = Field(default=True)
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8000)
    log_level: str = Field(default="INFO")

    # Language defaults
    default_fallback_language: str = Field(default="hi")
    secondary_fallback_language: str = Field(default="en")

    # Sarvam AI (Saaras ASR & Bulbul TTS)
    sarvam_api_key: str = Field(default="")
    sarvam_base_url: str = Field(default="https://api.sarvam.ai")
    sarvam_asr_model: str = Field(default="saaras:v4")
    sarvam_asr_mode: str = Field(default="transcribe")
    sarvam_tts_model: str = Field(default="bulbul:v3")
    sarvam_default_speaker: str = Field(default="ritu")
    sarvam_tts_pace: float = Field(default=0.85, ge=0.5, le=2.0)
    sarvam_timeout_seconds: float = Field(default=20.0)
    sarvam_max_retries: int = Field(default=2)

    # Voice experience: TTS pacing & telephony noise handling (Exotel 8kHz/16kHz PCM)
    tts_sentence_pause_ms: int = Field(default=450, ge=0, le=2000)
    tts_segment_max_chars: int = Field(default=160, ge=40, le=500)
    audio_noise_suppression_enabled: bool = Field(default=True)
    audio_highpass_alpha: float = Field(default=0.90, ge=0.0, le=0.99)
    audio_noise_reduction_strength: float = Field(default=0.55, ge=0.0, le=1.5)
    vad_min_rms_threshold: float = Field(default=220.0, ge=50.0, le=5000.0)
    vad_noise_multiplier: float = Field(default=2.0, ge=1.1, le=6.0)
    vad_min_speech_chunks: int = Field(default=2, ge=1, le=10)
    vad_min_speech_duration_ms: int = Field(default=300, ge=100, le=3000)
    vad_trailing_silence_chunks: int = Field(default=9, ge=3, le=30)
    vad_max_utterance_seconds: float = Field(default=10.0, ge=3.0, le=30.0)
    min_stt_confidence: float = Field(default=0.45, ge=0.0, le=1.0)

    # Gemini Conversational AI
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")

    # VaaniMarg Geographical API & Database
    geo_api_base_url: str = Field(default="")
    geo_api_key: str = Field(default="")
    geo_api_auth_header: str = Field(default="X-API-Key")
    geo_api_auth_prefix: str = Field(default="")
    geo_search_path: str = Field(default="/api/stops")
    geo_nearby_stops_path: str = Field(default="/api/stops")
    geo_routes_path: str = Field(default="/api/navigate")
    geo_fares_path: str = Field(default="/api/navigate")
    use_mock_geo_data: bool = Field(default=True)
    database_url: str = Field(default="sqlite:///./vaanimarg_dev.db")

    # Exotel Telephony
    exotel_account_sid: str = Field(default="")
    exotel_api_key: str = Field(default="")
    exotel_api_token: str = Field(default="")
    exotel_subdomain: str = Field(default="api.exotel.com")
    exotel_caller_id: str = Field(default="")
    exotel_agent_transfer_number: str = Field(default="")
    exotel_webhook_secret: str = Field(default="")
    public_base_url: str = Field(default="")

    @property
    def sarvam_configured(self) -> bool:
        """Return True when a real Sarvam API key (not placeholder) is present."""
        key = self.sarvam_api_key.strip()
        return bool(key and key != "your_sarvam_api_key")

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def geo_api_configured(self) -> bool:
        return bool(self.geo_api_base_url.strip() and self.geo_api_key.strip())

    @property
    def exotel_configured(self) -> bool:
        return bool(
            self.exotel_account_sid.strip()
            and self.exotel_api_key.strip()
            and self.exotel_api_token.strip()
        )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
