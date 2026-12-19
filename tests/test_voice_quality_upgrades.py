"""Tests for TTS pacing, sentence pauses, noise suppression, adaptive VAD, and confidence checks."""

from __future__ import annotations

import base64
import io
import json
import math
import wave

import httpx
import numpy as np
from fastapi.testclient import TestClient

from app.ai.speech_to_text import SpeechToTextProvider, STTResult, get_stt_provider
from app.ai.text_to_speech import TextToSpeechProvider, TTSResult, get_tts_provider
from app.config import Settings
from app.main import app
from app.services.sarvam_service import SarvamService
from app.telephony.audio_processing import (
    AdaptiveVAD,
    generate_silence_pcm,
    split_text_for_paced_tts,
    suppress_background_noise_pcm,
)


def _make_wav_tone(freq_hz: float, duration_ms: int = 200, sample_rate: int = 8000, amp: float = 0.4) -> bytes:
    n = int(sample_rate * (duration_ms / 1000.0))
    t = np.arange(n, dtype=np.float32) / sample_rate
    pcm = np.clip(np.rint(amp * 32767.0 * np.sin(2.0 * math.pi * freq_hz * t)), -32768, 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def test_sarvam_tts_sends_configured_pace_and_clamps_range():
    captured_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"audios": [base64.b64encode(_make_wav_tone(440, 100)).decode("ascii")]},
        )

    cfg = Settings(sarvam_api_key="test_key_valid", sarvam_tts_pace=0.85)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    svc = SarvamService(settings=cfg, http_client=client)

    svc.text_to_speech("Take bus 216 from Kakinada.", language_code="en", sample_rate_hz=8000)
    assert captured_bodies[-1]["pace"] == 0.85

    # Clamping checks against Sarvam Bulbul v3 [0.5, 2.0] range
    svc.text_to_speech("Slow", language_code="te", sample_rate_hz=8000, pace=0.1)
    assert captured_bodies[-1]["pace"] == 0.5
    svc.text_to_speech("Fast", language_code="hi", sample_rate_hz=8000, pace=5.0)
    assert captured_bodies[-1]["pace"] == 2.0


def test_split_text_for_paced_tts_multilingual():
    en = "Take bus 216 from Kakinada. Get down at Samalkot. Fare is Rs 25.50."
    assert split_text_for_paced_tts(en) == [
        "Take bus 216 from Kakinada.",
        "Get down at Samalkot.",
        "Fare is Rs 25.50.",
    ]

    hi = "कृपया बस 216 लें। सामलकोट पर उतरें। किराया 25 रुपये है।"
    hi_parts = split_text_for_paced_tts(hi)
    assert len(hi_parts) == 3

    te = "దయచేసి బస్ 216 ఎక్కండి. సామర్లకోటలో దిగండి. టికెట్ ధర 25 రూపాయలు."
    te_parts = split_text_for_paced_tts(te)
    assert len(te_parts) == 3


def test_generate_silence_pcm_exact_bytes():
    # 450 ms at 8000 Hz, 16-bit mono = 0.45 * 8000 * 2 = 7200 bytes
    silence = generate_silence_pcm(450, sample_rate=8000)
    assert len(silence) == 7200
    assert silence == b"\x00" * 7200


def test_noise_suppression_reduces_rumble_and_preserves_speech_tone():
    sr = 8000
    t = np.arange(sr, dtype=np.float32) / sr
    rumble = 0.25 * np.sin(2.0 * math.pi * 45.0 * t)  # low-frequency bus engine rumble
    speech_like = 0.35 * np.sin(2.0 * math.pi * 600.0 * t)  # mid-band vowel energy

    # Rumble alone should be significantly attenuated
    rumble_pcm = np.clip(rumble * 32767.0, -32768, 32767).astype("<i2").tobytes()
    cleaned_rumble = suppress_background_noise_pcm(rumble_pcm, sample_rate=sr)
    rumble_in_rms = float(np.sqrt(np.mean(np.frombuffer(rumble_pcm, dtype="<i2").astype(np.float32) ** 2)))
    rumble_out_rms = float(np.sqrt(np.mean(np.frombuffer(cleaned_rumble, dtype="<i2").astype(np.float32) ** 2)))
    assert rumble_out_rms < rumble_in_rms * 0.45

    # Mixed signal preserves valid length and retains mid-band speech energy
    mix_pcm = np.clip((rumble + speech_like) * 32767.0, -32768, 32767).astype("<i2").tobytes()
    cleaned_mix = suppress_background_noise_pcm(mix_pcm, sample_rate=sr)
    assert len(cleaned_mix) == len(mix_pcm)
    spec_out = np.abs(np.fft.rfft(np.frombuffer(cleaned_mix, dtype="<i2").astype(np.float32)))
    freqs = np.fft.rfftfreq(sr, d=1.0 / sr)
    speech_band_power = float(np.mean(spec_out[(freqs >= 550) & (freqs <= 650)]))
    rumble_band_power = float(np.mean(spec_out[(freqs >= 35) & (freqs <= 55)]))
    assert speech_band_power > rumble_band_power * 4.0


def test_adaptive_vad_ignores_station_hum_and_short_bursts():
    vad = AdaptiveVAD(
        sample_rate=8000,
        min_rms_threshold=450.0,
        noise_multiplier=2.2,
        min_speech_chunks=2,
        min_speech_duration_ms=350,
        trailing_silence_chunks=3,
    )

    # Steady ambient station hum (~300 RMS) adapts noise floor without triggering speech
    for _ in range(15):
        is_speech, should_flush = vad.process_chunk(300.0, 1600)
        assert not is_speech
        assert not should_flush

    # Single short horn burst should NOT start speech
    vad.process_chunk(2000.0, 1600)
    assert not vad.speech_started
    vad.process_chunk(250.0, 1600)
    assert not vad.speech_started

    # Sustained caller speech (4 chunks x 1600 bytes = 6400 bytes >= 5600 min bytes)
    for _ in range(4):
        vad.process_chunk(2200.0, 1600)
    assert vad.speech_started
    assert vad.has_valid_speech_duration()

    # Wait for trailing silence chunks before flushing endpoint
    assert vad.process_chunk(220.0, 1600) == (False, False)
    assert vad.process_chunk(220.0, 1600) == (False, False)
    assert vad.process_chunk(220.0, 1600) == (False, True)


class _RecordingWavTTS(TextToSpeechProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def synthesize(
        self,
        text: str,
        language_code: str = "en",
        voice_id: str = "female",
        sample_rate_hz: int = 8000,
    ) -> TTSResult:
        self.calls.append((text, language_code))
        return TTSResult(
            audio_bytes=_make_wav_tone(500.0, duration_ms=100, sample_rate=sample_rate_hz),
            audio_format="wav",
            sample_rate_hz=sample_rate_hz,
            language_code=language_code,
            provider="recording_wav_tts",
        )


class _LowConfidenceSTT(SpeechToTextProvider):
    def transcribe(self, audio_bytes: bytes, language_hint: str | None = None) -> STTResult:
        return STTResult(
            text="background chatter",
            detected_language=language_hint or "te",
            confidence=0.2,
            provider="mock_low_conf_stt",
        )


def test_websocket_paced_greeting_and_low_confidence_reprompt_and_dtmf():
    rec_tts = _RecordingWavTTS()
    app.dependency_overrides[get_tts_provider] = lambda: rec_tts
    app.dependency_overrides[get_stt_provider] = lambda: _LowConfidenceSTT()

    try:
        client = TestClient(app)
        with client.websocket_connect("/ws/exotel/stream") as ws:
            ws.send_text(json.dumps({"event": "connected", "protocol": "Call"}))
            ws.send_text(
                json.dumps(
                    {
                        "event": "start",
                        "stream_sid": "MZ_VOICE_Q",
                        "start": {
                            "call_sid": "CA_VOICE_Q_1",
                            "media_format": {"encoding": "raw/slin", "sample_rate": 8000, "channels": 1},
                        },
                    }
                )
            )
            # Greeting should have been synthesized in multiple segments with natural pauses
            greeting_chunk = json.loads(ws.receive_text())
            assert greeting_chunk["event"] == "media"
            assert len(rec_tts.calls) >= 2

            # Drain remaining greeting chunks
            pcm_total = len(base64.b64decode(greeting_chunk["media"]["payload"]))
            while pcm_total < 6400 * 2:
                m = json.loads(ws.receive_text())
                assert m["event"] == "media"
                pcm_total += len(base64.b64decode(m["media"]["payload"]))

            # DTMF '1' still selects Telugu
            ws.send_text(json.dumps({"event": "dtmf", "dtmf": {"digit": "1"}}))
            dtmf_reply = json.loads(ws.receive_text())
            assert dtmf_reply["event"] == "media"
            assert rec_tts.calls[-1][1] == "te"

            # Low-confidence speech triggers Telugu repeat prompt instead of route lookup
            before_count = len(rec_tts.calls)
            loud_chunk = base64.b64encode(b"\x00\x05" * 12000).decode("ascii")
            ws.send_text(
                json.dumps(
                    {
                        "event": "media",
                        "stream_sid": "MZ_VOICE_Q",
                        "media": {"track": "inbound", "payload": loud_chunk},
                    }
                )
            )
            repeat_msg = json.loads(ws.receive_text())
            assert repeat_msg["event"] == "media"
            assert len(rec_tts.calls) > before_count
            assert "దయచేసి మళ్ళీ స్పష్టంగా చెప్పండి" in rec_tts.calls[-1][0]

            ws.send_text(json.dumps({"event": "stop", "stream_sid": "MZ_VOICE_Q"}))
    finally:
        app.dependency_overrides.clear()
