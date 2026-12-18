"""Unit tests for the language capability registry."""

from __future__ import annotations

import unittest

from voice_assistant.speech.language_registry import registry, LanguageCapability


class TestLanguageRegistry(unittest.TestCase):
    def test_total_languages(self):
        codes = registry.supported_codes()
        self.assertEqual(len(codes), 23)
        self.assertIn("en", codes)
        self.assertIn("te", codes)
        self.assertIn("hi", codes)
        self.assertIn("bn", codes)
        self.assertIn("sat", codes)

    def test_verified_languages(self):
        verified = registry.verified_languages()
        self.assertIn("en", verified)
        self.assertIn("te", verified)
        self.assertIn("hi", verified)
        # Santali (Ol Chiki script) should not be verified
        self.assertNotIn("sat", verified)

    def test_get_known_language(self):
        cap = registry.get("te")
        self.assertIsNotNone(cap)
        self.assertEqual(cap.code, "te")
        self.assertEqual(cap.name, "Telugu")
        self.assertEqual(cap.native_name, "తెలుగు")
        self.assertEqual(cap.script, "Telugu")
        self.assertTrue(cap.asr_available)
        self.assertTrue(cap.tts_available)
        self.assertTrue(cap.asr_verified)
        self.assertTrue(cap.tts_verified)
        self.assertTrue(cap.verified)

    def test_get_unknown_language(self):
        self.assertIsNone(registry.get("xx"))
        self.assertIsNone(registry.get(""))

    def test_asr_languages(self):
        asr_langs = registry.asr_languages()
        self.assertIn("en", asr_langs)
        self.assertIn("te", asr_langs)
        self.assertIn("hi", asr_langs)
        # Santali has asr_available=False
        self.assertNotIn("sat", asr_langs)

    def test_tts_languages(self):
        tts_langs = registry.tts_languages()
        self.assertIn("en", tts_langs)
        self.assertIn("te", tts_langs)
        # Santali has tts_available=False
        self.assertNotIn("sat", tts_langs)

    def test_to_public_dict(self):
        d = registry.to_public_dict()
        self.assertEqual(d["total"], 23)
        self.assertEqual(d["verified_count"], 3)
        self.assertEqual(len(d["languages"]), 23)
        self.assertIn("asr_languages", d)
        self.assertIn("tts_languages", d)
        self.assertIn("verified_languages", d)

    def test_update_asr(self):
        # Update Bengali ASR as verified
        registry.update_asr(
            "bn", available=True, provider="webspeech", verified=True,
            notes="Test update",
        )
        cap = registry.get("bn")
        self.assertTrue(cap.asr_verified)
        self.assertEqual(cap.asr_provider, "webspeech")
        self.assertEqual(cap.notes, "Test update")

    def test_update_tts(self):
        registry.update_tts(
            "bn", available=True, provider="webspeech", verified=True,
            notes="TTS test",
        )
        cap = registry.get("bn")
        self.assertTrue(cap.tts_verified)
        self.assertEqual(cap.tts_provider, "webspeech")

    def test_case_insensitive_lookup(self):
        cap = registry.get("TE")
        self.assertIsNotNone(cap)
        cap = registry.get("Te")
        self.assertIsNotNone(cap)

    def test_new_indic_languages_lid_verified_but_asr_tts_not_overclaimed(self):
        # Script LID (and word-based LID for Marathi) is verified; ASR/TTS are
        # browser-dependent so the language must NOT be reported as fully verified.
        for code in ("mr", "ta", "kn", "ml", "bn", "gu", "pa", "or"):
            with self.subTest(code=code):
                cap = registry.get(code)
                self.assertIsNotNone(cap)
                self.assertTrue(cap.lid_available)
                self.assertTrue(cap.lid_verified)
                self.assertFalse(cap.verified)
                self.assertEqual(cap.asr_provider, "webspeech")
                self.assertEqual(cap.tts_provider, "webspeech")
                self.assertIn("browser", cap.notes.lower())


if __name__ == "__main__":
    unittest.main()
