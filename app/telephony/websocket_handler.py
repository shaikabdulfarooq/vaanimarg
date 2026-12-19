"""Exotel AgentStream bidirectional WebSocket handler (8kHz/16kHz PCM audio + VAD)."""

from __future__ import annotations

import array
import asyncio
import base64
import io
import json
import logging
import math
import re
import time
import wave
from typing import Optional

from fastapi import WebSocket, WebSocketDisconnect

from app.ai.speech_to_text import SpeechToTextProvider
from app.ai.text_to_speech import TextToSpeechProvider, get_tts_provider
from app.config import get_settings
from app.telephony.audio_processing import (
    AdaptiveVAD,
    generate_silence_pcm,
    split_text_for_paced_tts,
    suppress_background_noise_pcm,
)
from app.telephony.call_session import (
    OPENING_GREETING,
    SessionManager,
    SessionStage,
)

logger = logging.getLogger("vaanimarg.exotel.ws")

# Exotel recommends outgoing media chunks between 3.2 KB and 100 KB (multiples of 320 bytes)
OUTBOUND_CHUNK_BYTES = 6400
PCM_FRAME_ALIGNMENT = 320
# Fallback flush size for single-packet synthetic tests (~1.5s of 8kHz 16-bit PCM)
DEFAULT_UTTERANCE_BUFFER_BYTES = 24000
# Real-time telephony VAD settings (8kHz 16-bit mono PCM: 16,000 bytes/sec)
SILENCE_RMS_THRESHOLD = 220.0
TRAILING_SILENCE_CHUNKS = 9  # ~900ms at 100ms per Exotel media chunk
PRE_SPEECH_MAX_BYTES = 9600  # keep up to ~600ms pre-roll at 8kHz so first syllable is never clipped
MAX_UTTERANCE_BYTES = 160000  # hard cap (~10s) so slow networks still flush

# In-memory cache for static opening greeting PCM keyed by provider class + pacing + sample rate
# (Using type name instead of id(tts) ensures cache hits across every call!)
_GREETING_AUDIO_CACHE: dict[tuple[str, float, int, int], bytes] = {}


def _greeting_cache_key(tts: TextToSpeechProvider, sample_rate: int) -> tuple[str, float, int, int]:
    cfg = get_settings()
    return (
        type(tts).__name__,
        float(cfg.sarvam_tts_pace),
        int(cfg.tts_sentence_pause_ms),
        int(sample_rate),
    )


async def _synthesize_paced_audio(
    tts: TextToSpeechProvider,
    text: str,
    language_code: str,
    sample_rate: int,
    *,
    session_id: Optional[str] = None,
) -> bytes:
    """Synthesize text segments concurrently with natural silence pauses between sentences."""
    cfg = get_settings()
    segments = split_text_for_paced_tts(text, max_chars=cfg.tts_segment_max_chars)
    if not segments:
        return b""

    results = await asyncio.gather(
        *[
            asyncio.to_thread(
                tts.synthesize,
                text=segment,
                language_code=language_code,
                sample_rate_hz=sample_rate,
            )
            for segment in segments
        ]
    )

    pause_pcm = generate_silence_pcm(cfg.tts_sentence_pause_ms, sample_rate=sample_rate)
    combined = bytearray()
    any_wav = False

    for idx, tts_res in enumerate(results):
        if tts_res.error:
            logger.warning(
                "TTS warning for session=%s lang=%s provider=%s: %s",
                session_id,
                language_code,
                tts_res.provider,
                tts_res.error,
            )
        if not tts_res.audio_bytes:
            logger.warning(
                "TTS returned empty audio for session=%s lang=%s provider=%s",
                session_id,
                language_code,
                tts_res.provider,
            )
            continue
        if (tts_res.audio_format or "").lower() not in {"wav", "pcm", "slin", "raw"}:
            logger.warning(
                "Skipping incompatible TTS audio format '%s' from provider=%s on Exotel stream (expected wav/pcm).",
                tts_res.audio_format,
                tts_res.provider,
            )
            continue

        is_wav = tts_res.audio_bytes.startswith(b"RIFF")
        if is_wav:
            any_wav = True
            combined.extend(extract_pcm_from_wav(tts_res.audio_bytes))
        else:
            combined.extend(tts_res.audio_bytes)

        if idx < len(results) - 1 and pause_pcm and (is_wav or any_wav):
            combined.extend(pause_pcm)

    return bytes(combined)


async def prewarm_opening_greeting(sample_rate: int = 8000) -> bool:
    """Pre-generate and cache the 8kHz Exotel opening greeting at server startup."""
    tts = get_tts_provider()
    cache_key = _greeting_cache_key(tts, sample_rate)
    if cache_key in _GREETING_AUDIO_CACHE:
        return True
    t0 = time.perf_counter()
    try:
        audio = await _synthesize_paced_audio(
            tts=tts,
            text=OPENING_GREETING,
            language_code="en",
            sample_rate=sample_rate,
            session_id="startup_prewarm",
        )
        if audio:
            _GREETING_AUDIO_CACHE[cache_key] = audio
            logger.info(
                "Pre-warmed opening greeting cache (%d bytes, sample_rate=%d) in %.0fms",
                len(audio),
                sample_rate,
                (time.perf_counter() - t0) * 1000.0,
            )
            return True
    except Exception:
        logger.exception("Failed to pre-warm opening greeting cache")
    return False

# Optional keypad fallback mapping when a caller presses a digit during language selection
DTMF_LANGUAGE_SHORTCUTS: dict[str, str] = {
    "1": "Telugu",
    "2": "Hindi",
    "3": "English",
    "4": "Tamil",
    "5": "Kannada",
    "6": "Malayalam",
    "7": "Bengali",
    "8": "Marathi",
    "9": "Gujarati",
}


def _is_meaningful_transcript(text: str) -> bool:
    """Filter out single-character ASR noise/hallucinations on silence (e.g., 'ఆ.')."""
    letters = re.sub(r"[^\w\u0900-\u0DFF\u1C50-\u1C7F\uABC0-\uABFF]", "", (text or "").strip())
    return len(letters) >= 2


def pcm_rms(pcm_bytes: bytes) -> float:
    """Compute root-mean-square amplitude of 16-bit signed little-endian PCM."""
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable <= 0:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:usable])
    if not samples:
        return 0.0
    mean_sq = sum(s * s for s in samples) / len(samples)
    return math.sqrt(mean_sq)


def pcm_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 8000) -> bytes:
    """Wrap raw 16-bit mono little-endian PCM bytes in a WAV container for ASR."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def extract_pcm_from_wav(wav_bytes: bytes) -> bytes:
    """Extract raw PCM frames from WAV bytes (passes through if not a WAV header)."""
    if not wav_bytes.startswith(b"RIFF"):
        return wav_bytes
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            return wf.readframes(wf.getnframes())
    except Exception:
        return wav_bytes


async def send_pcm_chunks(
    websocket: WebSocket, stream_sid: str, raw_pcm_or_wav: bytes
) -> None:
    """Stream audio back to Exotel using the AgentStream `media` JSON event."""
    pcm = extract_pcm_from_wav(raw_pcm_or_wav)
    if not pcm:
        return

    # Exotel AgentStream requires outbound PCM chunks to be multiples of 320 bytes
    remainder = len(pcm) % PCM_FRAME_ALIGNMENT
    if remainder:
        pcm = pcm + (b"\x00" * (PCM_FRAME_ALIGNMENT - remainder))

    for idx in range(0, len(pcm), OUTBOUND_CHUNK_BYTES):
        chunk = pcm[idx : idx + OUTBOUND_CHUNK_BYTES]
        payload_b64 = base64.b64encode(chunk).decode("ascii")
        await websocket.send_text(
            json.dumps(
                {
                    "event": "media",
                    "stream_sid": stream_sid,
                    "media": {"payload": payload_b64},
                }
            )
        )


async def handle_exotel_websocket(
    websocket: WebSocket,
    manager: SessionManager,
    stt: SpeechToTextProvider,
    tts: TextToSpeechProvider,
    utterance_threshold_bytes: int = DEFAULT_UTTERANCE_BUFFER_BYTES,
) -> None:
    """Handle Exotel Voicebot bidirectional WebSocket (`connected`, `start`, `media`, `dtmf`, `stop`)."""
    t_ws_accepted = time.perf_counter()
    await websocket.accept()
    logger.info("Exotel WebSocket accepted")

    cfg = get_settings()
    stream_sid = ""
    call_sid = ""
    sample_rate = 8000
    session_id: Optional[str] = None
    inbound_pcm_buffer = bytearray()
    vad = AdaptiveVAD(
        sample_rate=sample_rate,
        min_rms_threshold=cfg.vad_min_rms_threshold,
        noise_multiplier=cfg.vad_noise_multiplier,
        min_speech_chunks=cfg.vad_min_speech_chunks,
        min_speech_duration_ms=cfg.vad_min_speech_duration_ms,
        trailing_silence_chunks=cfg.vad_trailing_silence_chunks,
        max_utterance_seconds=cfg.vad_max_utterance_seconds,
    )

    async def _speak_and_send(text: str, language_code: str) -> float:
        t_tts_start = time.perf_counter()
        is_opening = text == OPENING_GREETING and language_code == "en"
        cache_key = _greeting_cache_key(tts, sample_rate)
        if is_opening and cache_key in _GREETING_AUDIO_CACHE:
            cached_audio = _GREETING_AUDIO_CACHE[cache_key]
            if cached_audio and stream_sid:
                await send_pcm_chunks(websocket, stream_sid, cached_audio)
            elapsed = (time.perf_counter() - t_tts_start) * 1000.0
            logger.info(
                "Opening greeting sent (cache_hit=True, bytes=%d, send=%.1fms)",
                len(cached_audio),
                elapsed,
            )
            return elapsed

        final_audio = await _synthesize_paced_audio(
            tts=tts,
            text=text,
            language_code=language_code,
            sample_rate=sample_rate,
            session_id=session_id,
        )
        if not final_audio:
            return (time.perf_counter() - t_tts_start) * 1000.0
        if is_opening:
            _GREETING_AUDIO_CACHE[cache_key] = final_audio
        if stream_sid:
            await send_pcm_chunks(websocket, stream_sid, final_audio)
        elapsed = (time.perf_counter() - t_tts_start) * 1000.0
        if is_opening:
            logger.info(
                "Opening greeting sent (cache_hit=False, bytes=%d, tts+send=%.0fms)",
                len(final_audio),
                elapsed,
            )
        return elapsed

    async def _flush_buffer(*, bypass_min_duration: bool = False) -> bool:
        """Process buffered inbound caller audio; return True if human handoff needed."""
        if not inbound_pcm_buffer or session_id is None:
            return False

        t_turn_start = time.perf_counter()
        raw_pcm = bytes(inbound_pcm_buffer)
        raw_len = len(raw_pcm)
        has_valid_duration = bypass_min_duration or vad.has_valid_speech_duration()
        inbound_pcm_buffer.clear()
        vad.reset_utterance()

        if not has_valid_duration:
            logger.info(
                "Ignoring short noise burst (%d bytes) for session=%s",
                raw_len,
                session_id,
            )
            return False

        dsp_ms = 0.0
        if cfg.audio_noise_suppression_enabled:
            t_dsp = time.perf_counter()
            raw_pcm = await asyncio.to_thread(
                suppress_background_noise_pcm,
                raw_pcm,
                sample_rate,
                highpass_alpha=cfg.audio_highpass_alpha,
                reduction_strength=cfg.audio_noise_reduction_strength,
            )
            dsp_ms = (time.perf_counter() - t_dsp) * 1000.0

        wav_bytes = pcm_to_wav_bytes(raw_pcm, sample_rate=sample_rate)

        try:
            current_session = manager.get_session(session_id)
            lang_hint = current_session.effective_voice_language if current_session else None
            t_asr = time.perf_counter()
            stt_res = await asyncio.to_thread(
                stt.transcribe, wav_bytes, language_hint=lang_hint
            )
            asr_ms = (time.perf_counter() - t_asr) * 1000.0

            low_confidence = (
                stt_res.confidence > 0.0 and stt_res.confidence < cfg.min_stt_confidence
            )
            if not _is_meaningful_transcript(stt_res.text) or low_confidence:
                logger.info(
                    "Unclear/empty transcript (session=%s bytes=%d dsp=%.1fms asr=%.0fms conf=%.2f err=%r text=%r)",
                    session_id,
                    raw_len,
                    dsp_ms,
                    asr_ms,
                    stt_res.confidence,
                    stt_res.error,
                    stt_res.text,
                )
                if current_session and current_session.stage != SessionStage.AWAITING_LANGUAGE:
                    repeat_msg = (
                        "దయచేసి మళ్ళీ స్పష్టంగా చెప్పండి."
                        if lang_hint == "te"
                        else "कृपया दोबारा स्पष्ट बोलें।"
                        if lang_hint == "hi"
                        else "Could you please repeat that clearly?"
                    )
                    tts_ms = await _speak_and_send(repeat_msg, lang_hint or "en")
                    total_ms = (time.perf_counter() - t_turn_start) * 1000.0
                    logger.info(
                        "Latency reprompt (session=%s): dsp=%.1fms asr=%.0fms tts=%.0fms total=%.0fms",
                        session_id, dsp_ms, asr_ms, tts_ms, total_ms,
                    )
                    return False
                transcript_for_turn = ""
            else:
                transcript_for_turn = stt_res.text

            t_nlu = time.perf_counter()
            turn = await asyncio.to_thread(
                manager.process_turn, session_id, transcript_for_turn
            )
            nlu_ms = (time.perf_counter() - t_nlu) * 1000.0
            tts_ms = await _speak_and_send(turn.ai_reply, turn.tts_language_code)
            total_ms = (time.perf_counter() - t_turn_start) * 1000.0
            logger.info(
                "Turn latency (session=%s bytes=%d lang=%s->%s text=%r): dsp=%.1fms asr=%.0fms nlu_route=%.0fms tts=%.0fms total=%.0fms",
                session_id,
                raw_len,
                lang_hint or "unknown",
                turn.tts_language_code,
                transcript_for_turn,
                dsp_ms,
                asr_ms,
                nlu_ms,
                tts_ms,
                total_ms,
            )
            return turn.stage == SessionStage.NEEDS_HUMAN_HELP
        except Exception:
            logger.exception("Error processing Exotel audio turn for session=%s", session_id)
            await _speak_and_send(
                "Sorry, there was a temporary problem. Connecting you to human support.",
                "en",
            )
            return False

    try:
        while True:
            raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except json.JSONDecodeError:
                logger.warning("Ignoring malformed JSON frame on Exotel WebSocket")
                continue

            event = msg.get("event")

            if event in {"connected", "mark"}:
                continue

            if event == "clear":
                inbound_pcm_buffer.clear()
                vad.reset_utterance()
                continue

            if event == "start":
                t_start_event = time.perf_counter()
                stream_sid = msg.get("stream_sid") or (msg.get("start") or {}).get("stream_sid", "")
                start_meta = msg.get("start") or {}
                call_sid = start_meta.get("call_sid", "")
                media_fmt = start_meta.get("media_format") or {}
                sample_rate = int(media_fmt.get("sample_rate") or 8000)
                vad = AdaptiveVAD(
                    sample_rate=sample_rate,
                    min_rms_threshold=cfg.vad_min_rms_threshold,
                    noise_multiplier=cfg.vad_noise_multiplier,
                    min_speech_chunks=cfg.vad_min_speech_chunks,
                    min_speech_duration_ms=cfg.vad_min_speech_duration_ms,
                    trailing_silence_chunks=cfg.vad_trailing_silence_chunks,
                    max_utterance_seconds=cfg.vad_max_utterance_seconds,
                )

                # Send the cached opening greeting IMMEDIATELY without blocking on SQLite.
                await _speak_and_send(OPENING_GREETING, "en")
                greeting_elapsed_ms = (time.perf_counter() - t_start_event) * 1000.0

                session = await asyncio.to_thread(
                    manager.create_session, channel="exotel", call_sid=call_sid
                )
                session_id = session.session_id
                logger.info(
                    "Exotel stream started call_sid=%s session=%s sample_rate=%s ws_to_start=%.0fms start_to_greeting=%.1fms",
                    call_sid,
                    session_id,
                    sample_rate,
                    (t_start_event - t_ws_accepted) * 1000.0,
                    greeting_elapsed_ms,
                )

            elif event == "dtmf":
                digit = str((msg.get("dtmf") or {}).get("digit") or "").strip()
                if session_id is None:
                    continue

                if digit == "0":
                    inbound_pcm_buffer.clear()
                    turn = await asyncio.to_thread(
                        manager.escalate_via_dtmf, session_id, digit=digit
                    )
                    if turn is not None:
                        await _speak_and_send(turn.ai_reply, turn.tts_language_code)
                    await websocket.close()
                    break

                current_session = manager.get_session(session_id)
                if (
                    current_session is not None
                    and current_session.stage == SessionStage.AWAITING_LANGUAGE
                    and digit in DTMF_LANGUAGE_SHORTCUTS
                ):
                    inbound_pcm_buffer.clear()
                    vad.reset_utterance()
                    turn = await asyncio.to_thread(
                        manager.process_turn, session_id, DTMF_LANGUAGE_SHORTCUTS[digit]
                    )
                    await _speak_and_send(turn.ai_reply, turn.tts_language_code)
                else:
                    lang_hint = (
                        current_session.effective_voice_language
                        if current_session
                        else None
                    ) or "en"
                    invalid_msg = (
                        "చెల్లని కీప్యాడ్ ఎంపిక. దయచేసి మీ భాష పేరు లేదా గమ్యస్థానం మాట్లాడండి, లేదా సహాయం కోసం 0 నొక్కండి."
                        if lang_hint == "te"
                        else "अमान्य कीपैड विकल्प। कृपया अपनी भाषा या गंतव्य बोलकर बताएं, या सहायता के लिए 0 दबाएं।"
                        if lang_hint == "hi"
                        else "Invalid keypad input. Please speak your preferred language or destination, or press 0 for human support."
                    )
                    await _speak_and_send(invalid_msg, lang_hint)

            elif event == "media":
                media = msg.get("media") or {}
                payload_b64 = media.get("payload") or ""
                if not payload_b64:
                    continue

                try:
                    chunk = base64.b64decode(payload_b64)
                except Exception:
                    continue
                if not chunk:
                    continue

                if len(chunk) >= utterance_threshold_bytes:
                    inbound_pcm_buffer.extend(chunk)
                    if await _flush_buffer(bypass_min_duration=True):
                        await websocket.close()
                        break
                    continue

                energy = pcm_rms(chunk)
                was_speech_started = vad.speech_started
                is_speech_frame, vad_should_flush = vad.process_chunk(energy, len(chunk))

                if was_speech_started or vad.speech_started or is_speech_frame:
                    inbound_pcm_buffer.extend(chunk)
                else:
                    inbound_pcm_buffer.extend(chunk)
                    if len(inbound_pcm_buffer) > PRE_SPEECH_MAX_BYTES:
                        del inbound_pcm_buffer[: len(inbound_pcm_buffer) - PRE_SPEECH_MAX_BYTES]

                should_flush = vad_should_flush or len(inbound_pcm_buffer) >= vad.max_utterance_bytes
                if should_flush:
                    if await _flush_buffer():
                        await websocket.close()
                        break

            elif event == "stop":
                if vad.speech_started or len(inbound_pcm_buffer) >= utterance_threshold_bytes:
                    await _flush_buffer(
                        bypass_min_duration=len(inbound_pcm_buffer) >= utterance_threshold_bytes
                    )
                logger.info("Exotel stream stopped call_sid=%s session=%s", call_sid, session_id)
                break

    except WebSocketDisconnect:
        logger.info("Exotel WebSocket disconnected call_sid=%s session=%s", call_sid, session_id)
