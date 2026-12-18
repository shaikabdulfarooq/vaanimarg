"""Unit tests for audio validation utilities."""

from __future__ import annotations

import unittest

from voice_assistant.speech.audio_utils import (
    validate_audio,
    MAX_AUDIO_BYTES,
    MAX_AUDIO_SECONDS,
    SUPPORTED_MIME_TYPES,
    estimate_duration_seconds,
)


class TestAudioValidation(unittest.TestCase):
    def test_valid_webm(self):
        result = validate_audio(b"\x1a\x45\xdf\xa3" + b"\x00" * 100, "audio/webm")
        self.assertTrue(result.ok)
        self.assertIsNone(result.error)
        self.assertEqual(result.size_bytes, 104)
        self.assertEqual(result.mime_type, "audio/webm")

    def test_valid_wav(self):
        # Minimal valid WAV header (44 bytes) + some data
        wav = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
        wav += b"\x44\xac\x00\x00\x88\x58\x01\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
        result = validate_audio(wav, "audio/wav")
        self.assertTrue(result.ok)

    def test_empty_audio(self):
        result = validate_audio(b"", "audio/webm")
        self.assertFalse(result.ok)
        self.assertIsNotNone(result.error)
        self.assertEqual(result.size_bytes, 0)

    def test_unsupported_mime(self):
        result = validate_audio(b"\x00" * 100, "audio/flac")
        self.assertFalse(result.ok)
        self.assertIn("Unsupported", result.error)

    def test_missing_mime(self):
        result = validate_audio(b"\x00" * 100, "")
        self.assertFalse(result.ok)
        self.assertIn("Unsupported", result.error)

    def test_too_large(self):
        big = b"\x00" * (MAX_AUDIO_BYTES + 1)
        result = validate_audio(big, "audio/webm")
        self.assertFalse(result.ok)
        self.assertIn("too large", result.error)

    def test_supported_mime_types(self):
        self.assertIn("audio/webm", SUPPORTED_MIME_TYPES)
        self.assertIn("audio/wav", SUPPORTED_MIME_TYPES)
        self.assertIn("audio/ogg", SUPPORTED_MIME_TYPES)

    def test_estimate_duration_non_wav(self):
        # Non-WAV formats can't estimate duration without decoding
        result = estimate_duration_seconds(b"\x00" * 100, "audio/webm")
        self.assertIsNone(result)

    def test_estimate_duration_invalid_wav(self):
        result = estimate_duration_seconds(b"notwav", "audio/wav")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
