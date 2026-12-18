"""Voice assistant configuration.

All values read from environment variables with safe defaults.
No secrets are hardcoded. Copy config.example.toml to voice_assistant/.env
and fill in values ONLY when a hosted provider is approved and credentials
obtained. Never commit real API keys to version control.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def load_voice_env(env_path: Path | None = None) -> bool:
    """Load voice_assistant/.env without overriding existing environment variables."""
    if load_dotenv is None:
        return False
    target = env_path or _ENV_PATH
    if not target.is_file():
        return False
    return bool(load_dotenv(dotenv_path=target, override=False))


load_voice_env()


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes", "on")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_list(name: str, default: str) -> List[str]:
    raw = os.getenv(name, default)
    return [x.strip() for x in raw.split(",") if x.strip()]


class Settings:
    def __init__(self) -> None:
        self.reload()

    def reload(self) -> None:
        self.host: str = _env("VAANI_VOICE_HOST", "127.0.0.1")
        self.port: int = _env_int("VAANI_VOICE_PORT", 8001)
        self.debug: bool = _env_bool("VAANI_VOICE_DEBUG", False)

        self.vaanimarg_base_url: str = _env("VAANIMARG_BASE_URL", "http://127.0.0.1:8000")
        self.vaanimarg_api_key: str | None = _env("VAANIMARG_API_KEY", "") or None
        self.nav_adapter_mode: str = _env("VAANI_NAV_ADAPTER_MODE", "mock")
        # Long inter-city routes (e.g. Delhi -> Pune via live OSRM) can take
        # ~20-25s on the real VaaniMarg backend, so keep headroom above that.
        self.nav_timeout_seconds: float = _env_float("VAANI_NAV_TIMEOUT", 45.0)

        self.asr_provider: str = _env("VAANI_ASR_PROVIDER", "webspeech")
        self.bhashini_asr_url: str | None = _env("BHASHINI_ASR_URL", "") or None
        self.bhashini_asr_key: str | None = _env("BHASHINI_ASR_KEY", "") or None
        self.ai4bharat_asr_url: str | None = _env("AI4BHARAT_ASR_URL", "") or None
        self.ai4bharat_asr_key: str | None = _env("AI4BHARAT_ASR_KEY", "") or None
        self.asr_timeout_seconds: float = _env_float("VAANI_ASR_TIMEOUT", 20.0)
        self.indicconformer_model_dir: str | None = _env("VAANI_INDICCONFORMER_MODEL_DIR", "") or None

        self.tts_provider: str = _env("VAANI_TTS_PROVIDER", "webspeech")
        self.bhashini_tts_url: str | None = _env("BHASHINI_TTS_URL", "") or None
        self.bhashini_tts_key: str | None = _env("BHASHINI_TTS_KEY", "") or None
        self.ai4bharat_tts_url: str | None = _env("AI4BHARAT_TTS_URL", "") or None
        self.ai4bharat_tts_key: str | None = _env("AI4BHARAT_TTS_KEY", "") or None
        self.tts_timeout_seconds: float = _env_float("VAANI_TTS_TIMEOUT", 20.0)
        self.indic_tts_model_dir: str | None = _env("VAANI_INDIC_TTS_MODEL_DIR", "") or None

        self.default_language: str = _env("VAANI_DEFAULT_LANGUAGE", "en")
        self.supported_languages: List[str] = _env_list("VAANI_SUPPORTED_LANGUAGES", "te,hi,en")
        self.asr_languages: List[str] = _env_list("VAANI_ASR_LANGUAGES", "")
        self.tts_languages: List[str] = _env_list("VAANI_TTS_LANGUAGES", "")


settings = Settings()
