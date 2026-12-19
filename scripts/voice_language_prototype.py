"""Phase 2 Prototype: Voice-based language selection using the laptop microphone.

Run from the project root:
    python scripts/voice_language_prototype.py

Use `--text` if you want to test the same conversation flow by typing instead
of using a microphone:
    python scripts/voice_language_prototype.py --text
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import tempfile
import time
import wave
from pathlib import Path

# Allow running directly via `python scripts/voice_language_prototype.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.speech_to_text import get_stt_provider
from app.ai.text_to_speech import TTSResult, get_tts_provider
from app.telephony.call_session import (
    OPENING_GREETING,
    SessionManager,
    SessionStage,
)

SAMPLE_RATE_HZ = 16000


def record_wav_from_mic(seconds: float = 4.5, sample_rate: int = SAMPLE_RATE_HZ) -> bytes:
    """Record mono 16-bit PCM WAV audio from the default laptop microphone."""
    import numpy as np
    import sounddevice as sd

    print(f"\n[MIC] Listening for {seconds:.1f} seconds... Speak now!")
    recording = sd.rec(
        int(seconds * sample_rate),
        samplerate=sample_rate,
        channels=1,
        dtype="int16",
    )
    sd.wait()
    print("[MIC] Recording finished. Processing...")

    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(np.asarray(recording, dtype=np.int16).tobytes())
    return wav_buf.getvalue()


def play_tts_audio(tts_result: TTSResult) -> None:
    """Play synthesized MP3 or WAV bytes through the laptop speakers."""
    if not tts_result.audio_bytes:
        if tts_result.error:
            print(f"[TTS Note] {tts_result.error}")
        return

    tmp_path = ""
    try:
        import pygame

        if not pygame.mixer.get_init():
            pygame.mixer.init()

        suffix = f".{tts_result.audio_format}"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(tts_result.audio_bytes)
            tmp_path = tmp.name

        pygame.mixer.music.load(tmp_path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.1)
        pygame.mixer.music.unload()
    except Exception as exc:
        print(f"[Speaker playback skipped: {exc}]")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def speak_and_print(
    tts,
    text: str,
    language_code: str,
    mute: bool = False,
) -> None:
    print(f"\nVaaniMarg AI [{language_code}]: {text}")
    if mute:
        return
    result = tts.synthesize(text=text, language_code=language_code)
    play_tts_audio(result)


def run_prototype(text_only: bool = False, seconds: float = 4.5, mute: bool = False) -> None:
    """Run the interactive Phase 2-4 voice language + travel conversation loop."""
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    manager = SessionManager()
    stt = get_stt_provider()
    tts = get_tts_provider()

    channel = "simulated_text" if text_only else "laptop_mic"
    session = manager.create_session(channel=channel)

    print("=" * 66)
    print(" VaaniMarg Prototype — Voice Language Selection & Travel NLU")
    print(f" Session ID: {session.session_id} | Mode: {channel}")
    print(" Say or type 'exit' / 'quit' at any time to end the call.")
    print("=" * 66)

    speak_and_print(tts, OPENING_GREETING, language_code="en", mute=mute)

    while True:
        current = manager.get_session(session.session_id)
        active_lang = current.effective_voice_language if current else None

        if text_only:
            try:
                utterance = input("\nCaller (type speech): ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nCall ended.")
                break
        else:
            try:
                cmd = input(
                    "\nPress ENTER to speak into the microphone (or type 'q' to quit): "
                ).strip()
            except (EOFError, KeyboardInterrupt):
                print("\nCall ended.")
                break

            if cmd.lower() in {"q", "quit", "exit"}:
                print("Call ended.")
                break

            audio_bytes = record_wav_from_mic(seconds=seconds)
            stt_result = stt.transcribe(audio_bytes, language_hint=active_lang)
            if stt_result.error and not stt_result.has_speech:
                print(f"[ASR] {stt_result.error}")
            utterance = stt_result.text
            print(f"Caller (transcribed [{active_lang or 'auto'}]): {utterance or '<silence/unclear>'}")

        if utterance.lower() in {"q", "quit", "exit", "bye"}:
            print("Call ended. Thank you for calling VaaniMarg!")
            break

        turn = manager.process_turn(session.session_id, utterance)
        speak_and_print(tts, turn.ai_reply, language_code=turn.tts_language_code, mute=mute)

        print(
            f"[Session State] stage={turn.stage.value} | "
            f"selected={turn.selected_language_code} | "
            f"voice_lang={turn.effective_voice_language} | "
            f"ai={turn.ai_provider or 'language_router'}"
        )
        slots = turn.travel_slots
        if slots.starting_location or slots.destination or slots.preferred_transport.value != "unknown":
            print(
                f"[Travel Slots] start={slots.starting_location} | "
                f"dest={slots.destination} | "
                f"mode={slots.preferred_transport.value} | "
                f"ready_for_geo={turn.ready_for_route_lookup}"
            )

        if turn.stage == SessionStage.NEEDS_HUMAN_HELP:
            print("[Prototype Notice] Session marked for human customer-care handoff (Phase 7).")
            break


def main() -> None:
    parser = argparse.ArgumentParser(
        description="VaaniMarg Phase 2 laptop microphone language-selection prototype."
    )
    parser.add_argument(
        "--text",
        action="store_true",
        help="Run in keyboard text simulation mode instead of recording microphone audio.",
    )
    parser.add_argument(
        "--seconds",
        type=float,
        default=4.5,
        help="Recording window duration in seconds per turn (default: 4.5).",
    )
    parser.add_argument(
        "--mute",
        action="store_true",
        help="Disable speaker playback and only print AI responses.",
    )
    args = parser.parse_args()
    run_prototype(text_only=args.text, seconds=args.seconds, mute=args.mute)


if __name__ == "__main__":
    main()
