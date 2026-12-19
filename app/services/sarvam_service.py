"""Dedicated Sarvam AI integration for Saaras ASR (STT) and Bulbul TTS.

Official REST API specifications used:
- ASR (Saaras): POST https://api.sarvam.ai/speech-to-text (multipart/form-data)
- TTS (Bulbul): POST https://api.sarvam.ai/text-to-speech (application/json)
- Auth header: `api-subscription-key: <SARVAM_API_KEY>`
"""

from __future__ import annotations

import base64
import time
from functools import lru_cache
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field

from app.config import Settings, get_settings

# Saaras v4 supports 22 scheduled Indian languages + English + 'unknown' (auto-detect)
SARVAM_ASR_LANGUAGE_MAP: dict[str, str] = {
    "auto": "unknown",
    "unknown": "unknown",
    "en": "en-IN",
    "hi": "hi-IN",
    "te": "te-IN",
    "ta": "ta-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "bn": "bn-IN",
    "mr": "mr-IN",
    "gu": "gu-IN",
    "pa": "pa-IN",
    "or": "or-IN",
    "od": "or-IN",
    "as": "as-IN",
    "ur": "ur-IN",
    "ne": "ne-IN",
    "kok": "kok-IN",
    "gom": "kok-IN",
    "ks": "ks-IN",
    "sd": "sd-IN",
    "sa": "sa-IN",
    "sat": "sat-IN",
    "mni": "mni-IN",
    "brx": "brx-IN",
    "mai": "mai-IN",
    "doi": "doi-IN",
}

# Bulbul v3 officially supports 11 languages (note Odia uses 'od-IN' in Bulbul TTS)
SARVAM_TTS_LANGUAGE_MAP: dict[str, str] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "bn": "bn-IN",
    "ta": "ta-IN",
    "te": "te-IN",
    "gu": "gu-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "mr": "mr-IN",
    "pa": "pa-IN",
    "or": "od-IN",
    "od": "od-IN",
}

VALID_TTS_SAMPLE_RATES = {8000, 16000, 22050, 24000, 32000, 44100, 48000}
BULBUL_V3_SPEAKERS = {"ritu", "priya", "neha", "shubh", "rahul", "aditya", "simran"}
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class SarvamServiceError(Exception):
    """Typed exception raised on Sarvam API configuration, auth, or network errors."""

    def __init__(
        self,
        message: str,
        code: str = "api_error",
        status_code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class SarvamASRResult(BaseModel):
    """Structured response from Sarvam Saaras Speech-to-Text."""

    transcript: str = Field(default="")
    sarvam_language_code: Optional[str] = Field(default=None)
    normalized_language_code: Optional[str] = Field(default=None)
    request_id: Optional[str] = Field(default=None)


class SarvamTTSResult(BaseModel):
    """Structured response from Sarvam Bulbul Text-to-Speech."""

    audio_bytes: bytes = Field(default=b"")
    audio_format: str = Field(default="wav")
    sample_rate_hz: int = Field(default=22050)
    sarvam_language_code: str
    speaker: str
    request_id: Optional[str] = Field(default=None)


def normalize_sarvam_code(bcp47_code: Optional[str]) -> Optional[str]:
    """Convert Sarvam BCP-47 tags like 'te-IN' or 'od-IN' back to VaaniMarg code ('te', 'or')."""
    if not bcp47_code:
        return None
    cleaned = bcp47_code.strip().lower()
    if cleaned in {"od", "od-in"}:
        return "or"
    short = cleaned.split("-")[0]
    return short or None


class SarvamService:
    """Client for Sarvam AI Saaras (ASR) and Bulbul (TTS) REST APIs."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        http_client: Optional[httpx.Client] = None,
        retry_backoff_seconds: float = 0.25,
    ) -> None:
        self._settings = settings or get_settings()
        self._http_client = http_client
        self._pooled_client: Optional[httpx.Client] = None
        self._retry_backoff = retry_backoff_seconds

    def _get_client(self, timeout: float) -> httpx.Client:
        if self._http_client is not None:
            return self._http_client
        if self._pooled_client is None or self._pooled_client.is_closed:
            self._pooled_client = httpx.Client(
                timeout=timeout,
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._pooled_client

    @property
    def is_configured(self) -> bool:
        return self._settings.sarvam_configured

    @staticmethod
    def is_asr_supported(language_code: Optional[str]) -> bool:
        if not language_code or language_code.lower() == "auto":
            return True
        short = normalize_sarvam_code(language_code) or language_code.lower()
        return short in SARVAM_ASR_LANGUAGE_MAP

    @staticmethod
    def is_tts_supported(language_code: str) -> bool:
        short = normalize_sarvam_code(language_code) or language_code.lower()
        return short in SARVAM_TTS_LANGUAGE_MAP

    @staticmethod
    def map_asr_language(language_code: Optional[str]) -> str:
        if not language_code:
            return "unknown"
        raw = language_code.strip()
        if raw.lower() in {"auto", "unknown"}:
            return "unknown"
        if "-" in raw and raw.lower() != "od-in":
            return raw
        short = normalize_sarvam_code(raw) or raw.lower()
        return SARVAM_ASR_LANGUAGE_MAP.get(short, "unknown")

    @staticmethod
    def map_tts_language(language_code: str) -> str:
        raw = language_code.strip()
        short = normalize_sarvam_code(raw) or raw.lower()
        if short not in SARVAM_TTS_LANGUAGE_MAP:
            raise SarvamServiceError(
                f"Sarvam Bulbul TTS does not support language '{language_code}'.",
                code="unsupported_language",
            )
        return SARVAM_TTS_LANGUAGE_MAP[short]

    def resolve_speaker(self, voice_id: Optional[str] = None) -> str:
        if voice_id:
            v = voice_id.strip().lower()
            if v == "male":
                return "shubh"
            if v == "female":
                return self._settings.sarvam_default_speaker
            if v in BULBUL_V3_SPEAKERS:
                return v
        return self._settings.sarvam_default_speaker

    def _auth_headers(self) -> dict[str, str]:
        if not self.is_configured:
            raise SarvamServiceError(
                "SARVAM_API_KEY is not configured in environment.",
                code="not_configured",
            )
        return {"api-subscription-key": self._settings.sarvam_api_key.strip()}

    def _request_with_retries(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        json_body: Optional[dict[str, Any]] = None,
        data: Optional[dict[str, Any]] = None,
        files: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        base = self._settings.sarvam_base_url.rstrip("/")
        url = f"{base}/{path.lstrip('/')}"
        max_retries = max(0, int(self._settings.sarvam_max_retries))
        timeout = float(self._settings.sarvam_timeout_seconds)

        last_exc: Optional[SarvamServiceError] = None
        for attempt in range(max_retries + 1):
            try:
                client = self._get_client(timeout)
                resp = client.request(
                    method,
                    url,
                    headers=headers,
                    json=json_body,
                    data=data,
                    files=files,
                    timeout=timeout,
                )

                if resp.status_code in {401, 403}:
                    raise SarvamServiceError(
                        "Sarvam API rejected the subscription key (HTTP "
                        f"{resp.status_code}). Check SARVAM_API_KEY.",
                        code="authentication_error",
                        status_code=resp.status_code,
                    )

                if resp.status_code in RETRYABLE_STATUS_CODES:
                    last_exc = SarvamServiceError(
                        f"Sarvam API temporary error (HTTP {resp.status_code}).",
                        code="api_error",
                        status_code=resp.status_code,
                    )
                    if attempt < max_retries:
                        time.sleep(self._retry_backoff * (attempt + 1))
                        continue
                    raise last_exc

                if resp.status_code >= 400:
                    detail = ""
                    try:
                        detail = resp.text[:300]
                    except Exception:
                        pass
                    raise SarvamServiceError(
                        f"Sarvam API request failed (HTTP {resp.status_code}): {detail}",
                        code="api_error",
                        status_code=resp.status_code,
                    )

                return resp.json()

            except SarvamServiceError:
                raise
            except httpx.TimeoutException as exc:
                last_exc = SarvamServiceError(
                    f"Sarvam API request timed out: {exc}",
                    code="timeout",
                )
                if attempt < max_retries:
                    time.sleep(self._retry_backoff * (attempt + 1))
                    continue
                raise last_exc from exc
            except httpx.RequestError as exc:
                last_exc = SarvamServiceError(
                    f"Sarvam API network error: {exc}",
                    code="network_error",
                )
                if attempt < max_retries:
                    time.sleep(self._retry_backoff * (attempt + 1))
                    continue
                raise last_exc from exc

        raise last_exc or SarvamServiceError("Sarvam API request failed.")

    def speech_to_text(
        self,
        audio_bytes: bytes,
        language_code: Optional[str] = None,
        mode: Optional[str] = None,
        prompt: Optional[str] = None,
        filename: str = "audio.wav",
    ) -> SarvamASRResult:
        """Transcribe audio bytes via Sarvam Saaras REST API."""
        if not audio_bytes:
            raise SarvamServiceError("Audio buffer is empty.", code="invalid_input")

        headers = self._auth_headers()
        sarvam_lang = self.map_asr_language(language_code)
        form_data: dict[str, Any] = {
            "model": self._settings.sarvam_asr_model,
            "language_code": sarvam_lang,
            "mode": mode or self._settings.sarvam_asr_mode,
        }
        if prompt:
            form_data["prompt"] = prompt

        payload = self._request_with_retries(
            "POST",
            "/speech-to-text",
            headers=headers,
            data=form_data,
            files={"file": (filename, audio_bytes, "audio/wav")},
        )

        transcript = (payload.get("transcript") or "").strip()
        detected_bcp47 = payload.get("language_code") or (
            None if sarvam_lang == "unknown" else sarvam_lang
        )
        return SarvamASRResult(
            transcript=transcript,
            sarvam_language_code=detected_bcp47,
            normalized_language_code=normalize_sarvam_code(detected_bcp47),
            request_id=payload.get("request_id"),
        )

    def text_to_speech(
        self,
        text: str,
        language_code: str = "en",
        speaker: Optional[str] = None,
        sample_rate_hz: int = 22050,
        output_audio_codec: str = "wav",
        pace: Optional[float] = None,
    ) -> SarvamTTSResult:
        """Synthesize spoken audio via Sarvam Bulbul REST API."""
        cleaned_text = (text or "").strip()
        if not cleaned_text:
            raise SarvamServiceError("Text for TTS cannot be empty.", code="invalid_input")

        sarvam_lang = self.map_tts_language(language_code)
        headers = {**self._auth_headers(), "Content-Type": "application/json"}
        resolved_speaker = self.resolve_speaker(speaker)
        rate = sample_rate_hz if sample_rate_hz in VALID_TTS_SAMPLE_RATES else 22050
        raw_pace = self._settings.sarvam_tts_pace if pace is None else pace
        resolved_pace = max(0.5, min(2.0, float(raw_pace)))

        body = {
            "text": cleaned_text[:2500],
            "target_language_code": sarvam_lang,
            "model": self._settings.sarvam_tts_model,
            "speaker": resolved_speaker,
            "speech_sample_rate": rate,
            "output_audio_codec": output_audio_codec,
            "pace": resolved_pace,
        }

        payload = self._request_with_retries(
            "POST",
            "/text-to-speech",
            headers=headers,
            json_body=body,
        )

        audios = payload.get("audios") or []
        if not audios or not audios[0]:
            raise SarvamServiceError(
                "Sarvam TTS returned an empty audio list.",
                code="api_error",
            )

        try:
            audio_bytes = base64.b64decode(audios[0])
        except Exception as exc:
            raise SarvamServiceError(
                f"Failed to decode Sarvam TTS base64 audio: {exc}",
                code="api_error",
            ) from exc

        return SarvamTTSResult(
            audio_bytes=audio_bytes,
            audio_format=output_audio_codec,
            sample_rate_hz=rate,
            sarvam_language_code=sarvam_lang,
            speaker=resolved_speaker,
            request_id=payload.get("request_id"),
        )

    def verify_connection(self) -> dict[str, Any]:
        """Run a lightweight live TTS check to verify SARVAM_API_KEY works."""
        if not self.is_configured:
            return {
                "verified": False,
                "configured": False,
                "reason": "SARVAM_API_KEY is not configured in .env.",
                "asr_supported_languages": sorted(SARVAM_ASR_LANGUAGE_MAP.keys()),
                "tts_supported_languages": sorted(SARVAM_TTS_LANGUAGE_MAP.keys()),
            }

        try:
            res = self.text_to_speech(
                text="ok",
                language_code="en",
                sample_rate_hz=8000,
                output_audio_codec="wav",
            )
            return {
                "verified": bool(res.audio_bytes),
                "configured": True,
                "asr_model": self._settings.sarvam_asr_model,
                "tts_model": self._settings.sarvam_tts_model,
                "asr_supported_languages": sorted(SARVAM_ASR_LANGUAGE_MAP.keys()),
                "tts_supported_languages": sorted(SARVAM_TTS_LANGUAGE_MAP.keys()),
            }
        except SarvamServiceError as exc:
            return {
                "verified": False,
                "configured": True,
                "error_code": exc.code,
                "reason": exc.message,
                "asr_supported_languages": sorted(SARVAM_ASR_LANGUAGE_MAP.keys()),
                "tts_supported_languages": sorted(SARVAM_TTS_LANGUAGE_MAP.keys()),
            }


@lru_cache
def get_sarvam_service() -> SarvamService:
    """Return a cached SarvamService singleton."""
    return SarvamService()
