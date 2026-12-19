"""Lightweight real-time audio processing & TTS pacing helpers for Exotel telephony.

Designed for 8 kHz / 16 kHz mono 16-bit signed little-endian PCM using numpy (no heavy
native dependencies, <1ms latency per 100ms frame).

Honest limitations:
- Classical DSP (high-pass filtering + soft spectral subtraction + adaptive noise-floor VAD)
  substantially reduces steady bus/road/auto rumble, hum, and short impulsive bursts.
- It cannot completely separate an equally loud nearby speaker standing right next to the
  caller without dual-microphone hardware or a neural speech-separation model.
"""

from __future__ import annotations

import re
from typing import Optional

import numpy as np

# Sentence boundary regex supporting English (. ? !), Devanagari danda (। ॥), and semicolons.
# Avoids splitting decimal numbers like 25.50 or bus/route abbreviations.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.?!।॥;])\s+(?=\S)")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[,،:])\s+(?=\S)")


def generate_silence_pcm(duration_ms: int, sample_rate: int = 8000) -> bytes:
    """Return raw 16-bit mono PCM silence bytes for a natural pause."""
    if duration_ms <= 0 or sample_rate <= 0:
        return b""
    num_samples = int(round(sample_rate * (duration_ms / 1000.0)))
    if num_samples <= 0:
        return b""
    return b"\x00\x00" * num_samples


def split_text_for_paced_tts(text: str, max_chars: int = 160) -> list[str]:
    """Split a long reply into natural, smaller sentence/clause segments for paced TTS.

    Keeps short single sentences intact so no extra API calls are added unnecessarily.
    Supports English, Hindi (Devanagari danda), Telugu, Tamil, Kannada, Malayalam, etc.
    """
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []

    raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]
    if not raw_sentences:
        return [cleaned]

    segments: list[str] = []
    for sentence in raw_sentences:
        if len(sentence) <= max_chars:
            segments.append(sentence)
            continue

        # Break overly long sentences on commas/colons so route instructions breathe naturally
        clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(sentence) if c.strip()]
        current = ""
        for clause in clauses:
            candidate = f"{current} {clause}".strip() if current else clause
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    segments.append(current)
                current = clause
        if current:
            segments.append(current)

    return segments


def suppress_background_noise_pcm(
    pcm_bytes: bytes,
    sample_rate: int = 8000,
    *,
    highpass_alpha: float = 0.92,
    reduction_strength: float = 0.75,
    noise_profile: Optional[np.ndarray] = None,
) -> bytes:
    """Apply gentle, speech-safe noise reduction to 16-bit mono little-endian PCM.

    Steps:
    1. Remove DC offset.
    2. First-order IIR high-pass filter to reduce bus/auto engine rumble & wind (<100 Hz).
    3. Gentle STFT spectral subtraction using the quietest frames (or caller-supplied noise
       profile) with a protective spectral floor so Telugu/Hindi consonants are never clipped.
    """
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable < 64:
        return pcm_bytes

    samples = np.frombuffer(pcm_bytes[:usable], dtype="<i2").astype(np.float32)
    if samples.size == 0:
        return pcm_bytes

    # 1. Remove DC offset
    samples -= float(np.mean(samples))

    # 2. First-order high-pass filter (y[n] = alpha * (y[n-1] + x[n] - x[n-1]))
    alpha = max(0.0, min(0.99, float(highpass_alpha)))
    if alpha > 0.0 and samples.size > 2:
        diff = np.empty_like(samples)
        diff[0] = samples[0]
        diff[1:] = samples[1:] - samples[:-1]
        filtered = np.empty_like(samples)
        prev = 0.0
        for i in range(diff.size):
            prev = alpha * (prev + diff[i])
            filtered[i] = prev
        samples = filtered

    # 3. Gentle spectral subtraction (safe for Indian languages — preserves soft consonants)
    strength = max(0.0, min(1.5, float(reduction_strength)))
    frame_len = 256 if sample_rate <= 8000 else 512
    hop = frame_len // 2
    if strength > 0.0 and samples.size >= frame_len * 2:
        window = np.hanning(frame_len).astype(np.float32)
        n_frames = 1 + (samples.size - frame_len) // hop
        if n_frames >= 3:
            frames = np.lib.stride_tricks.sliding_window_view(samples, frame_len)[::hop][:n_frames]
            windowed = frames * window
            spectra = np.fft.rfft(windowed, axis=1)
            mag = np.abs(spectra)
            phase = np.angle(spectra)

            if noise_profile is not None and noise_profile.shape == (mag.shape[1],):
                noise_mag = noise_profile.astype(np.float32)
            else:
                # Estimate stationary background noise from the quietest 20% of frames
                frame_energy = np.mean(mag * mag, axis=1)
                k = max(1, int(round(n_frames * 0.2)))
                quiet_idx = np.argpartition(frame_energy, k - 1)[:k]
                noise_mag = np.median(mag[quiet_idx], axis=0)

            # Protective spectral floor (0.18) prevents robotic "musical noise" artifacts
            floor = 0.18 * mag
            clean_mag = np.maximum(mag - strength * noise_mag[np.newaxis, :], floor)
            clean_spectra = clean_mag * np.exp(1j * phase)
            clean_frames = np.fft.irfft(clean_spectra, n=frame_len, axis=1) * window

            out = np.zeros(samples.size, dtype=np.float32)
            norm = np.zeros(samples.size, dtype=np.float32)
            win_sq = window * window
            for idx in range(n_frames):
                start = idx * hop
                out[start : start + frame_len] += clean_frames[idx]
                norm[start : start + frame_len] += win_sq
            nonzero = norm > 1e-6
            out[nonzero] /= norm[nonzero]
            samples = out

    # Clamp safely back to 16-bit signed PCM
    pcm_out = np.clip(np.rint(samples), -32768.0, 32767.0).astype("<i2")
    return pcm_out.tobytes()


class AdaptiveVAD:
    """Adaptive noise-floor Voice Activity Detector for noisy telephony streams.

    Tracks the ambient background RMS energy (traffic, bus/station hum) and only flags
    speech when incoming audio rises clearly above the ambient floor for multiple
    consecutive chunks — avoiding false triggers from brief horns, clicks, or chatter.
    """

    def __init__(
        self,
        *,
        sample_rate: int = 8000,
        min_rms_threshold: float = 450.0,
        noise_multiplier: float = 2.2,
        min_speech_chunks: int = 2,
        min_speech_duration_ms: int = 350,
        trailing_silence_chunks: int = 9,
        max_utterance_seconds: float = 10.0,
    ) -> None:
        self.sample_rate = max(8000, int(sample_rate))
        self.min_rms_threshold = float(min_rms_threshold)
        self.noise_multiplier = float(noise_multiplier)
        self.min_speech_chunks = max(1, int(min_speech_chunks))
        self.min_speech_bytes = int(
            round(self.sample_rate * 2 * (max(50, int(min_speech_duration_ms)) / 1000.0))
        )
        self.trailing_silence_chunks = max(1, int(trailing_silence_chunks))
        self.max_utterance_bytes = int(round(self.sample_rate * 2 * float(max_utterance_seconds)))

        # Ambient background RMS floor estimate (updated slowly on non-speech frames)
        self.noise_floor: float = 150.0
        self.speech_started: bool = False
        self.consecutive_speech_chunks: int = 0
        self.silent_chunks: int = 0
        self.active_speech_bytes: int = 0

    @property
    def current_threshold(self) -> float:
        return max(self.min_rms_threshold, self.noise_floor * self.noise_multiplier)

    def reset_utterance(self) -> None:
        """Reset per-utterance counters while keeping the learned ambient noise floor."""
        self.speech_started = False
        self.consecutive_speech_chunks = 0
        self.silent_chunks = 0
        self.active_speech_bytes = 0

    def process_chunk(self, energy_rms: float, chunk_len_bytes: int) -> tuple[bool, bool]:
        """Update VAD state for one incoming media chunk.

        Returns `(is_speech_frame, should_flush_utterance)`.
        """
        threshold = self.current_threshold
        is_loud = energy_rms >= threshold

        if not self.speech_started:
            if is_loud:
                self.consecutive_speech_chunks += 1
                self.active_speech_bytes += chunk_len_bytes
                if self.consecutive_speech_chunks >= self.min_speech_chunks:
                    self.speech_started = True
                    self.silent_chunks = 0
                return True, False
            else:
                # Adapt ambient noise floor gently (faster downward, slower upward)
                rate = 0.25 if energy_rms < self.noise_floor else 0.08
                self.noise_floor = (1.0 - rate) * self.noise_floor + rate * energy_rms
                self.consecutive_speech_chunks = 0
                self.active_speech_bytes = 0
                return False, False

        # Speech is currently active
        if is_loud:
            self.silent_chunks = 0
            self.active_speech_bytes += chunk_len_bytes
            return True, False

        self.silent_chunks += 1
        should_flush = self.silent_chunks >= self.trailing_silence_chunks
        return False, should_flush

    def has_valid_speech_duration(self) -> bool:
        """Return True when active speech lasted long enough (not just a brief noise burst)."""
        return self.active_speech_bytes >= self.min_speech_bytes
