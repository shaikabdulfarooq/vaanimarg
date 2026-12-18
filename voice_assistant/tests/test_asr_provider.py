"""Unit tests for ASR providers."""

from __future__ import annotations

import asyncio
import unittest

from voice_assistant.speech.providers.base import ASRResult
from voice_assistant.speech.providers.browser_fallback import WebSpeechASR
from voice_assistant.speech.providers.indicconformer import IndicConformerASR
from voice_assistant.speech.asr import reset_provider


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestWebSpeechASR(unittest.TestCase):
    def setUp(self):
        reset_provider()
        self.provider = WebSpeechASR()

    def test_is_available(self):
        self.assertTrue(self.provider.is_available())

    def test_supported_language(self):
        self.assertTrue(self.provider.supported_language("en"))
        self.assertTrue(self.provider.supported_language("te"))
        self.assertTrue(self.provider.supported_language("hi"))
        self.assertTrue(self.provider.supported_language("bn"))

    def test_transcribe_returns_empty(self):
        result = run(self.provider.transcribe(b"\x00" * 100, "audio/webm", "en"))
        self.assertIsInstance(result, ASRResult)
        self.assertTrue(result.ok)
        self.assertEqual(result.text, "")
        self.assertTrue(result.raw.get("client_side"))

    def test_transcribe_invalid_audio(self):
        result = run(self.provider.transcribe(b"", "audio/webm", "en"))
        self.assertFalse(result.ok)
        self.assertIsNotNone(result.error)


class TestIndicConformerASR(unittest.TestCase):
    def setUp(self):
        reset_provider()
        self.provider = IndicConformerASR()

    def test_not_available_without_torch(self):
        # torch is not installed in this environment
        self.assertFalse(self.provider.is_available())

    def test_supported_languages(self):
        self.assertTrue(self.provider.supported_language("te"))
        self.assertTrue(self.provider.supported_language("hi"))
        self.assertTrue(self.provider.supported_language("en"))
        self.assertTrue(self.provider.supported_language("bn"))

    def test_transcribe_unavailable(self):
        result = run(self.provider.transcribe(b"\x00" * 100, "audio/webm", "te"))
        self.assertFalse(result.ok)
        self.assertIsNotNone(result.error)
        self.assertEqual(result.provider, "indicconformer")


if __name__ == "__main__":
    unittest.main()
