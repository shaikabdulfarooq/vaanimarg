"""Audio validation utilities for the voice assistant.

Validates MIME types, file size, duration, and format before ASR processing.
No audio is logged or persisted beyond the temporary processing window.
"""

from __future__ import annotations

import wave
from dataclasses import dataclass
from typing import Final

# Maximum upload size: 5 MB
MAX_AUDIO_BYTES: Final[int] = 5 * 1024 * 1024

# Maximum recording duration: 60 seconds
MAX_AUDIO_SECONDS: Final[int] = 60

# Supported MIME types for browser MediaRecorder output
SUPPORTED_MIME_TYPES: Final[frozenset[str]] = frozenset({
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/aac",
    "audio/webm;codecs=opus",
    "audio/ogg;codecs=opus",
})


@dataclass(frozen=True)
class AudioValidationResult:
    ok: bool
    error: str | None = None
    size_bytes: int = 0
    duration_seconds: float | None = None
    content_type: str | None = None
    mime_type: str | None = None


def validate_audio(
    audio_bytes: bytes,
    content_type: str,
    max_bytes: int = MAX_AUDIO_BYTES,
    max_seconds: int = MAX_AUDIO_SECONDS,
) -> AudioValidationResult:
    """Validate an uploaded audio blob.

    Checks:
    - MIME type is supported
    - Size is within limit
    - WAV files: duration is within limit and format is readable
    """
    mime = content_type.split(";")[0].strip().lower() if content_type else ""
    if mime not in SUPPORTED_MIME_TYPES:
        return AudioValidationResult(
            ok=False,
            error=f"Unsupported audio MIME type: {content_type or '(missing)'}",
            size_bytes=len(audio_bytes),
            content_type=content_type,
            mime_type=mime or None,
        )

    if len(audio_bytes) == 0:
        return AudioValidationResult(
            ok=False,
            error="Empty audio file.",
            size_bytes=0,
            content_type=content_type,
            mime_type=mime or None,
        )

    if len(audio_bytes) > max_bytes:
        return AudioValidationResult(
            ok=False,
            error=f"Audio file too large: {len(audio_bytes)} bytes (max {max_bytes}).",
            size_bytes=len(audio_bytes),
            content_type=content_type,
            mime_type=mime or None,
        )

    duration = None
    if mime in ("audio/wav", "audio/x-wav"):
        try:
            duration = _wav_duration_seconds(audio_bytes)
        except Exception:
            # If we can't parse the WAV header, don't reject; the ASR
            # provider may still handle it.
            duration = None
        if duration is not None and duration > max_seconds:
            return AudioValidationResult(
                ok=False,
                error=f"Audio duration {duration:.1f}s exceeds {max_seconds}s limit.",
                size_bytes=len(audio_bytes),
                duration_seconds=duration,
                content_type=content_type,
                mime_type=mime,
            )

    return AudioValidationResult(
        ok=True,
        size_bytes=len(audio_bytes),
        duration_seconds=duration,
        content_type=content_type,
        mime_type=mime or None,
    )


def _wav_duration_seconds(data: bytes) -> float | None:
    """Estimate WAV duration from header without decoding audio."""
    if len(data) < 44:
        return None
    if data[0:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    # Find data chunk
    pos = 12
    while pos + 8 <= len(data):
        chunk_id = data[pos:pos + 4]
        chunk_size = int.from_bytes(data[pos + 4:pos + 8], "little")
        if chunk_id == b"data":
            # byte_rate is at offset 28-31 in fmt chunk
            if len(data) >= 32:
                byte_rate = int.from_bytes(data[28:32], "little")
                if byte_rate > 0:
                    return chunk_size / byte_rate
            return None
        pos += 8 + chunk_size
        if pos % 2:
            pos += 1
    return None


def estimate_duration_seconds(audio_bytes: bytes, content_type: str) -> float | None:
    """Best-effort duration estimate; returns None if unknown."""
    mime = content_type.split(";")[0].strip().lower() if content_type else ""
    if mime in ("audio/wav", "audio/x-wav"):
        return _wav_duration_seconds(audio_bytes)
    # For compressed formats we cannot know duration without decoding.
    return None
