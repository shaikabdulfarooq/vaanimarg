"""Integration tests for ASR/TTS service functions."""

from __future__ import annotations

import asyncio
import unittest

from voice_assistant.speech.asr import transcribe_audio, reset_provider as reset_asr
from voice_assistant.speech.tts import synthesize_text, reset_provider as reset_tts
from voice_assistant.core.types import ASRResult


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestASRIntegration(unittest.TestCase):
    def setUp(self):
        reset_asr()
        reset_tts()

    def test_transcribe_audio_webspeech_default(self):
        # Default provider is webspeech - returns client-side marker
        result = run(transcribe_audio(b"\x00" * 100, "audio/webm", "en"))
        self.assertIsInstance(result, ASRResult)
        self.assertEqual(result.provider, "webspeech")

    def test_transcribe_audio_empty(self):
        result = run(transcribe_audio(b"", "audio/webm", "en"))
        self.assertEqual(result.text, "")
        self.assertIsNotNone(result.raw.get("error"))

    def test_transcribe_audio_telugu(self):
        result = run(transcribe_audio(b"\x00" * 100, "audio/webm", "te"))
        self.assertEqual(result.provider, "webspeech")


class TestTTSIntegration(unittest.TestCase):
    def setUp(self):
        reset_asr()
        reset_tts()

    def test_synthesize_text_webspeech_default(self):
        result = run(synthesize_text("Hello world", "en"))
        self.assertTrue(result["ok"])
        self.assertTrue(result["client_side"])
        self.assertEqual(result["provider"], "webspeech")

    def test_synthesize_text_telugu(self):
        result = run(synthesize_text("\u0c2a\u0c32\u0c3e\u0c38 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "te"))
        self.assertTrue(result["ok"])
        self.assertTrue(result["client_side"])
        self.assertEqual(result["language"], "te")

    def test_synthesize_text_empty(self):
        result = run(synthesize_text("", "en"))
        self.assertFalse(result["ok"])
        self.assertIn("Empty", result["error"])


if __name__ == "__main__":
    unittest.main()
