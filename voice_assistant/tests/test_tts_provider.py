"""Unit tests for TTS providers."""

from __future__ import annotations

import asyncio
import unittest

from voice_assistant.speech.providers.base import TTSResult
from voice_assistant.speech.providers.browser_fallback import WebSpeechTTS
from voice_assistant.speech.providers.indic_tts import IndicTTS
from voice_assistant.speech.tts import reset_provider


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestWebSpeechTTS(unittest.TestCase):
    def setUp(self):
        reset_provider()
        self.provider = WebSpeechTTS()

    def test_is_available(self):
        self.assertTrue(self.provider.is_available())

    def test_supported_language(self):
        self.assertTrue(self.provider.supported_language("en"))
        self.assertTrue(self.provider.supported_language("te"))
        self.assertTrue(self.provider.supported_language("hi"))
        self.assertTrue(self.provider.supported_language("bn"))

    def test_synthesize_returns_empty_marker(self):
        result = run(self.provider.synthesize("Hello world", "en"))
        self.assertIsInstance(result, TTSResult)
        self.assertTrue(result.ok)
        self.assertTrue(result.client_side)
        self.assertEqual(result.audio, b"")
        self.assertEqual(result.format, "client")

    def test_synthesize_telugu(self):
        result = run(self.provider.synthesize("\u0c2a\u0c32\u0c3e\u0c38 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "te"))
        self.assertTrue(result.ok)
        self.assertTrue(result.client_side)
        self.assertEqual(result.raw.get("language"), "te")

    def test_synthesize_empty_text(self):
        result = run(self.provider.synthesize("", "en"))
        self.assertFalse(result.ok)
        self.assertIn("Empty", result.error)


class TestIndicTTS(unittest.TestCase):
    def setUp(self):
        reset_provider()
        self.provider = IndicTTS()

    def test_not_available_without_torch(self):
        self.assertFalse(self.provider.is_available())

    def test_supported_languages(self):
        self.assertTrue(self.provider.supported_language("te"))
        self.assertTrue(self.provider.supported_language("hi"))

    def test_synthesize_unavailable(self):
        result = run(self.provider.synthesize("Hello", "en"))
        self.assertFalse(result.ok)
        self.assertIsNotNone(result.error)
        self.assertEqual(result.provider, "indic_tts")


if __name__ == "__main__":
    unittest.main()
