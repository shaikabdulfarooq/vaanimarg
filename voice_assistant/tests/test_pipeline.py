"""Unit tests for the voice assistant pipeline (mock adapter, offline)."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path

import httpx

from voice_assistant.core.pipeline import VoicePipeline
from voice_assistant.core.conversation import ConversationManager
from voice_assistant.config.settings import Settings, load_voice_env
from voice_assistant.language.identification import identify_language
from voice_assistant.intelligence.intent import classify_intent
from voice_assistant.integration.nav_adapter import (
    MockNavigationAdapter,
    RealNavigationAdapter,
    get_adapter,
    set_adapter,
)


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestLanguageIdentification(unittest.TestCase):
    def test_telugu_script(self):
        h = identify_language("కాకినాడకు వెళ్ళాలి")
        self.assertEqual(h.code, "te")
        self.assertGreater(h.confidence, 0)

    def test_hindi_script(self):
        h = identify_language("मुझे काकीनाडा ले चलें")
        self.assertEqual(h.code, "hi")
        self.assertGreater(h.confidence, 0)

    def test_english(self):
        h = identify_language("Take me to Kakinada")
        self.assertEqual(h.code, "en")

    def test_code_mixed(self):
        h = identify_language("Take me to కాకినాడ")
        self.assertIn(h.code, ("te", "en"))

    def test_empty(self):
        h = identify_language("")
        self.assertEqual(h.code, "en")


class TestIntentClassification(unittest.TestCase):
    def test_navigate(self):
        r = classify_intent("take me to kakinada", "en")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "kakinada")
        self.assertFalse(r.needs_clarification)

    def test_nearby(self):
        r = classify_intent("find the nearest hospital", "en")
        self.assertEqual(r.action, "search_nearby_place")
        self.assertEqual(r.entities.get("place_type"), "hospital")

    def test_avoid_tolls(self):
        r = classify_intent("avoid tolls", "en")
        self.assertEqual(r.action, "avoid_tolls")

    def test_unclear(self):
        r = classify_intent("asdf qwer zxcv", "en")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_change_language(self):
        r = classify_intent("repeat that in telugu", "en")
        self.assertEqual(r.action, "repeat_last_instruction")
        r2 = classify_intent("change response language to hindi", "en")
        self.assertEqual(r2.action, "change_response_language")
        self.assertEqual(r2.entities.get("target_language"), "hi")

    def test_telugu_extract_destination(self):
        r = classify_intent("\u0c2a\u0c32\u0c3e\u0c38 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "te")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "\u0c2a\u0c32\u0c3e\u0c38")
        self.assertFalse(r.needs_clarification)

    def test_telugu_extract_with_case_marker(self):
        r = classify_intent("\u0c2a\u0c32\u0c3e\u0c38\u0c15\u0c41 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "te")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "\u0c2a\u0c32\u0c3e\u0c38")
        self.assertFalse(r.needs_clarification)

    def test_telugu_extract_kakinada(self):
        r = classify_intent("\u0c15\u0c3e\u0c15\u0c3e\u0c28\u0c3e\u0c26\u0c41\u0c32\u0c47\u0c26\u0c4d\u0c30 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "te")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "\u0c15\u0c3e\u0c15\u0c3e\u0c28\u0c3e\u0c26\u0c41\u0c32\u0c47\u0c26\u0c4d\u0c30")
        self.assertFalse(r.needs_clarification)

    def test_telugu_extract_rajahmundry(self):
        r = classify_intent("\u0c30\u0c3e\u0c2e\u0c3e\u0c17\u0c3f\u0c28\u0c3f\u0c15\u0c41 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "te")
        self.assertEqual(r.action, "navigate_to_destination")
        # Case marker 'కు' is stripped from the destination
        self.assertEqual(r.entities.get("destination"), "\u0c30\u0c3e\u0c2e\u0c3e\u0c17\u0c3f\u0c28\u0c3f")
        self.assertFalse(r.needs_clarification)

    def test_telugu_with_subject(self):
        r = classify_intent("\u0c28\u0c3e\u0c15\u0c41 \u0c15\u0c3e\u0c15\u0c3e\u0c28\u0c3e\u0c26\u0c41\u0c32\u0c47\u0c26\u0c4d\u0c30\u0c15\u0c41 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "te")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "\u0c15\u0c3e\u0c15\u0c3e\u0c28\u0c3e\u0c26\u0c41\u0c32\u0c47\u0c26\u0c4d\u0c30")
        self.assertFalse(r.needs_clarification)

    def test_telugu_unknown(self):
        r = classify_intent("asdf qwer zxcv", "te")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_hindi_navigate(self):
        r = classify_intent("मुंबई ले चलें", "hi")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "मुंबई")
        self.assertFalse(r.needs_clarification)

    def test_hindi_destination_only(self):
        r = classify_intent("मुंबई", "hi")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "मुंबई")
        self.assertFalse(r.needs_clarification)

    def test_hindi_destination_with_suffix(self):
        r = classify_intent("मुंबई को", "hi")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "मुंबई")
        self.assertFalse(r.needs_clarification)

    def test_telugu_destination_only(self):
        palasa_te = "\u0c2a\u0c32\u0c3e\u0c38"
        r = classify_intent(palasa_te, "te")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), palasa_te)
        self.assertFalse(r.needs_clarification)

    def test_telugu_destination_with_case_marker(self):
        palasa_te = "\u0c2a\u0c32\u0c3e\u0c38"
        r = classify_intent(palasa_te + "\u0c15\u0c41", "te")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), palasa_te)
        self.assertFalse(r.needs_clarification)

    def test_telugu_destination_with_ki_suffix(self):
        palasa_te = "\u0c2a\u0c32\u0c3e\u0c38"
        r = classify_intent(palasa_te + " ki", "te")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), palasa_te)
        self.assertFalse(r.needs_clarification)

    def test_english_destination_only_no_fallback(self):
        # English single-word destination should NOT trigger the te/hi fallback.
        r = classify_intent("Mumbai", "en")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_telugu_question_where_is_not_navigation(self):
        # Telugu place name + question word: not destination-only, no nav verb.
        palasa_te = "\u0c2a\u0c32\u0c3e\u0c38"
        r = classify_intent(palasa_te + " \u0c0f\u0c15\u0c3e\u0c26\u0c40", "te")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_telugu_statement_not_navigation(self):
        # Telugu place name + unrelated word: not destination-only, no nav verb.
        palasa_te = "\u0c2a\u0c32\u0c3e\u0c38"
        r = classify_intent(palasa_te + " \u0c28\u0c3f\u0c35\u0c3e\u0c38", "te")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_english_statement_with_place_not_navigation(self):
        # English statement containing a place name: not navigation.
        r = classify_intent("I live in Mumbai", "en")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_english_question_with_place_not_navigation(self):
        # English question containing a place name: not navigation.
        r = classify_intent("Where is Palasa?", "en")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_hindi_origin_destination_se(self):
        # Exact utterance from the bug report: "मुंबई से पुणे जाना है।"
        r = classify_intent("मुंबई से पुणे जाना है", "hi")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("origin"), "मुंबई")
        self.assertEqual(r.entities.get("destination"), "पुणे")
        self.assertFalse(r.needs_clarification)

    def test_hindi_origin_destination_se_trailing_period(self):
        r = classify_intent("मुंबई से पुणे जाना है।", "hi")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("origin"), "मुंबई")
        self.assertEqual(r.entities.get("destination"), "पुणे")
        self.assertFalse(r.needs_clarification)

    def test_hindi_origin_destination_delhi_to_mumbai(self):
        r = classify_intent("दिल्ली से मुंबई जाना है", "hi")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("origin"), "दिल्ली")
        self.assertEqual(r.entities.get("destination"), "मुंबई")
        self.assertFalse(r.needs_clarification)

    def test_hindi_statement_with_place_not_navigation(self):
        # Hindi statement containing place names: not navigation (no navigation verb).
        r = classify_intent("मुंबई में रहना", "hi")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)


    def test_marathi_lid(self):
        h = identify_language("मुंबईला जायचे")
        self.assertEqual(h.code, "mr")
        h2 = identify_language("मुंबईको जाना")
        self.assertEqual(h2.code, "hi")

    def test_marathi_navigate(self):
        r = classify_intent("मुंबईला जायचे", "mr")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertFalse(r.needs_clarification)

    def test_marathi_destination_only(self):
        r = classify_intent("मुंबई", "mr")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertEqual(r.entities.get("destination"), "मुंबई")
        self.assertFalse(r.needs_clarification)

    def test_marathi_destination_with_la_suffix(self):
        r = classify_intent("मुंबईला", "mr")
        self.assertEqual(r.action, "navigate_to_destination")
        # The Marathi dative suffix "ला" is stripped so the place name resolves
        # against local_name in the places database.
        self.assertEqual(r.entities.get("destination"), "मुंबई")
        self.assertFalse(r.needs_clarification)

    def test_marathi_origin_destination(self):
        r = classify_intent("पुणे पासून मुंबई", "mr")
        self.assertEqual(r.action, "navigate_to_destination")
        self.assertFalse(r.needs_clarification)

    def test_marathi_statement_not_navigation(self):
        # Marathi statement with place name: not destination-only, no nav verb.
        r = classify_intent("मुंबई वातावरण", "mr")
        self.assertEqual(r.action, "ask_for_clarification")
        self.assertTrue(r.needs_clarification)

    def test_hindi_still_works(self):
        # Hindi must not be broken by Marathi changes.
        r = classify_intent("मुंबई ले चलें", "hi")
        self.assertEqual(r.action, "navigate_to_destination")
        r2 = classify_intent("मुंबई", "hi")
        self.assertEqual(r2.action, "navigate_to_destination")
        r3 = classify_intent("मुंबई वातावरण", "hi")
        self.assertEqual(r3.action, "ask_for_clarification")


class TestConversationFollowup(unittest.TestCase):
    def test_shortest_after_navigation(self):
        mgr = ConversationManager(default_language="en")
        mgr.record_intent("s1", type("I", (), {"action": "navigate_to_destination"})())
        mgr.set_last_route("s1", {"destination": {"name": "Kakinada"}})
        mgr.set_last_destination("s1", {"name": "Kakinada"})
        f = mgr.resolve_followup("s1", "shortest")
        self.assertEqual(f["action"], "route_preference")
        self.assertEqual(f["entities"].get("route_preference"), "shortest")
        self.assertFalse(f["needs_clarification"])

    def test_repeat_after_navigation(self):
        mgr = ConversationManager(default_language="en")
        mgr.record_intent("s1", type("I", (), {"action": "navigate_to_destination"})())
        mgr.set_last_route("s1", {"spoken_instruction_en": "Route to Kakinada."})
        f = mgr.resolve_followup("s1", "repeat")
        self.assertEqual(f["action"], "repeat_last_instruction")


class TestMockAdapter(unittest.TestCase):
    def test_resolve_known(self):
        adapter = MockNavigationAdapter()
        result = run(adapter.resolve_and_route("kakinada", language="en"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["destination"]["name"], "Kakinada")

    def test_resolve_unknown(self):
        adapter = MockNavigationAdapter()
        result = run(adapter.resolve_and_route("nowhereville xyz", language="en"))
        self.assertFalse(result["ok"])
        self.assertIsNone(result["destination"])

    def test_search_nearby(self):
        adapter = MockNavigationAdapter()
        places = run(adapter.search_nearby(17.02, 82.12, category="hospital", limit=3))
        self.assertEqual(len(places), 2)
        self.assertTrue(all("source" in p for p in places))

    def test_resolve_palasa(self):
        adapter = MockNavigationAdapter()
        result = run(adapter.resolve_and_route("palasa", language="en"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["destination"]["name"], "Palasa")
        self.assertEqual(result["destination"]["district"], "Srikakulam")
        self.assertEqual(result["destination"]["state"], "Andhra Pradesh")

    def test_resolve_palasa_telugu(self):
        adapter = MockNavigationAdapter()
        palasa_te = "\u0c2a\u0c32\u0c3e\u0c38"
        result = run(adapter.resolve_and_route(palasa_te, language="te"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["destination"]["name"], "Palasa")

    def test_resolve_palasa_odisha(self):
        adapter = MockNavigationAdapter()
        result = run(adapter.resolve_and_route("palasa_odisha", language="en"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["destination"]["district"], "Jagatsinghapur")
        self.assertEqual(result["destination"]["state"], "Odisha")

    def test_resolve_unknown_telugu(self):
        adapter = MockNavigationAdapter()
        result = run(adapter.resolve_and_route("\u0c06\u0c28\u0c41\u0c28\u0c3f \u0c2c\u0c41\u0c2e\u0c35\u0c3e", language="te"))
        self.assertFalse(result["ok"])
        self.assertIsNone(result["destination"])


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.p = VoicePipeline()

    def tearDown(self):
        self.loop.close()

    def test_navigation(self):
        r = self.loop.run_until_complete(self.p.handle_text("take me to samalkot", "t1", "en"))
        self.assertTrue(r["ok"])
        self.assertEqual(r["intent"], "navigate_to_destination")
        self.assertEqual(r["language"], "en")

    def test_followup_route_preference(self):
        self.loop.run_until_complete(self.p.handle_text("take me to peddapuram", "t2", "en"))
        r = self.loop.run_until_complete(self.p.handle_text("shortest", "t2", "en"))
        self.assertTrue(r["ok"])
        self.assertEqual(r["action"], "route_preference")

    def test_unclear(self):
        r = self.loop.run_until_complete(self.p.handle_text("qwerty blah", "t3", "en"))
        self.assertEqual(r["action"], "ask_for_clarification")
        self.assertTrue(r["needs_clarification"])

    def test_telugu_detection(self):
        r = self.loop.run_until_complete(self.p.handle_text("\u0c15\u0c3e\u0c15\u0c3e\u0c28\u0c3e\u0c26\u0c41\u0c32\u0c47\u0c26\u0c4d\u0c30 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "t4", "te"))
        self.assertEqual(r["detected_language"], "te")
        self.assertEqual(r["language"], "te")

    def test_telugu_navigation_pipeline(self):
        r = self.loop.run_until_complete(self.p.handle_text("\u0c2a\u0c32\u0c3e\u0c38 \u0c35\u0c47\u0c32\u0c3e\u0c32\u0c40", "t5", "te"))
        self.assertEqual(r["intent"], "navigate_to_destination")
        self.assertEqual(r["language"], "te")
        # Destination should be resolved (Palasa is in mock adapter)
        self.assertTrue(r["ok"])
        self.assertEqual(r["data"]["destination"]["name"], "Palasa")


class TestRealNavigationAdapter(unittest.TestCase):
    def test_client_getter_not_shadowed_and_consecutive_requests(self):
        seen_payloads = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "origin": {"name": "Samalkot", "lat": 17.05, "lon": 82.16},
                    "destination": {"name": "Kakinada", "lat": 16.98, "lon": 82.24},
                    "legs": [{"mode": "rtc_bus"}],
                    "distance_km": 14.5,
                    "total_duration_mins": 28.0,
                    "spoken_instruction_en": "Take bus to Kakinada.",
                    "spoken_instruction_te": "Kakinada bus ekkandi.",
                },
            )

        adapter = RealNavigationAdapter(
            "http://test.local",
            api_key="test-key",
            transport=httpx.MockTransport(handler),
        )
        self.assertTrue(callable(adapter._client))

        async def two_calls_same_loop():
            r1 = await adapter.resolve_and_route("Kakinada", origin="Samalkot")
            c1 = adapter._http_client
            r2 = await adapter.resolve_and_route("Kakinada", origin="Samalkot")
            c2 = adapter._http_client
            await adapter.aclose()
            return r1, r2, c1, c2

        r1, r2, c1, c2 = run(two_calls_same_loop())
        self.assertTrue(r1["ok"])
        self.assertTrue(r2["ok"])
        self.assertIs(c1, c2)

        # Also verify consecutive calls across separate event loops
        r3 = run(adapter.resolve_and_route("Kakinada", origin="Samalkot"))
        self.assertTrue(r3["ok"])
        self.assertEqual(len(seen_payloads), 3)

    def test_payload_and_response_shapes(self):
        captured = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            captured.append(body)
            if "origin_lat" in body or " to " in body["utterance"]:
                return httpx.Response(
                    200,
                    json={
                        "status": "ok",
                        "data_source": "india_places.db+osrm",
                        "origin": {"name": "Origin", "lat": 17.02, "lon": 82.12},
                        "destination": {"name": "Kakinada", "lat": 16.9891, "lon": 82.2475},
                        "legs": [{"mode": "rtc_bus"}],
                        "intermediate_stops": [{"stop_name": "Sarpavaram"}],
                        "distance_km": 12.4,
                        "total_duration_mins": 25.0,
                        "spoken_instruction_te": "Kakinada margam.",
                        "spoken_instruction_en": "Route to Kakinada.",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "data_source": "stops.json",
                    "origin": None,
                    "destination": {"name": "Kakinada", "lat": 16.9891, "lon": 82.2475},
                    "legs": [],
                    "total_duration_mins": 0,
                    "geometry": {"type": "Point", "coordinates": [82.2475, 16.9891]},
                    "geometry_source": "point",
                    "spoken_instruction_te": "Kakinada గుర్తించబడింది.",
                    "spoken_instruction_en": "Located Kakinada.",
                },
            )

        adapter = RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler))

        # 1. Explicit origin + destination
        full = run(adapter.resolve_and_route("Kakinada", origin="Samalkot", language="en"))
        self.assertEqual(captured[0]["utterance"], "Samalkot to Kakinada")
        self.assertNotIn("origin_lat", captured[0])
        self.assertTrue(full["ok"])
        self.assertFalse(full["is_single_point"])
        self.assertEqual(full["distance_km"], 12.4)
        self.assertEqual(full["duration_mins"], 25.0)
        self.assertEqual(full["intermediate_stops"], [{"stop_name": "Sarpavaram"}])

        # 2. Absent origin + coordinates
        gps = run(adapter.resolve_and_route("Kakinada", origin=None, origin_lat=17.02, origin_lon=82.12))
        self.assertEqual(captured[1]["utterance"], "Kakinada")
        self.assertFalse(captured[1]["utterance"].startswith("to "))
        self.assertEqual(captured[1]["origin_lat"], 17.02)
        self.assertEqual(captured[1]["origin_lon"], 82.12)
        self.assertTrue(gps["ok"])
        self.assertFalse(gps["is_single_point"])

        # 3. Absent origin + no coordinates -> single-point response
        point = run(adapter.resolve_and_route("Kakinada"))
        self.assertEqual(captured[2]["utterance"], "Kakinada")
        self.assertTrue(point["ok"])
        self.assertTrue(point["is_single_point"])
        self.assertIsNone(point["origin"])
        self.assertEqual(point["destination"]["name"], "Kakinada")
        self.assertIsNone(point["distance_km"])
        self.assertEqual(point["duration_mins"], 0)
        self.assertEqual(point["spoken_instruction_en"], "Located Kakinada.")

    def test_http_errors_and_invalid_json(self):
        def make_adapter(status_code: int, body: object) -> RealNavigationAdapter:
            def handler(_: httpx.Request) -> httpx.Response:
                if isinstance(body, str):
                    return httpx.Response(status_code, text=body)
                return httpx.Response(status_code, json=body)

            return RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler))

        r404 = run(make_adapter(404, {"detail": "Not found"}).resolve_and_route("Nowhere"))
        self.assertFalse(r404["ok"])
        self.assertIsNone(r404["destination"])

        r422 = run(make_adapter(422, {"detail": "Origin could not be resolved."}).resolve_and_route("Kakinada", origin="??"))
        self.assertFalse(r422["ok"])
        self.assertTrue(r422["needs_origin"])

        r500 = run(make_adapter(500, {"detail": "Internal error"}).resolve_and_route("Kakinada"))
        self.assertFalse(r500["ok"])
        self.assertIn("500", r500["message"])

        rbad = run(make_adapter(200, "not-json").resolve_and_route("Kakinada"))
        self.assertFalse(rbad["ok"])
        self.assertIsNone(rbad["destination"])

    def test_timeout_and_network_failures(self):
        def timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        def network_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused", request=request)

        t_adapter = RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(timeout_handler))
        res_t = run(t_adapter.resolve_and_route("Kakinada"))
        self.assertFalse(res_t["ok"])
        self.assertIn("timed out", res_t["message"])

        n_adapter = RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(network_handler))
        res_n = run(n_adapter.resolve_and_route("Kakinada"))
        self.assertFalse(res_n["ok"])
        self.assertIn("unreachable", res_n["message"])

    def test_search_nearby_and_default_mock_adapter(self):
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"pois": [{"name": "GGH"}, {"name": "Care"}]})

        adapter = RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler))
        pois = run(adapter.search_nearby(16.98, 82.24, category="hospital", limit=1))
        self.assertEqual(pois, [{"name": "GGH"}])

        def err_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down", request=request)

        err_adapter = RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(err_handler))
        self.assertEqual(run(err_adapter.search_nearby(16.98, 82.24)), [])

        # Default adapter remains MockNavigationAdapter
        set_adapter(None)
        self.assertIsInstance(get_adapter(), MockNavigationAdapter)


class TestSettingsDotenv(unittest.TestCase):
    def test_load_voice_env_preserves_existing_env(self):
        keys = ("VAANIMARG_BASE_URL", "VAANI_NAV_ADAPTER_MODE")
        saved = {k: os.environ.get(k) for k in keys}
        try:
            os.environ["VAANIMARG_BASE_URL"] = "http://override.example:9000"
            os.environ.pop("VAANI_NAV_ADAPTER_MODE", None)
            with tempfile.TemporaryDirectory() as tmpdir:
                env_file = Path(tmpdir) / ".env"
                env_file.write_text(
                    "VAANIMARG_BASE_URL=http://from-dotenv.example:8000\n"
                    "VAANI_NAV_ADAPTER_MODE=real\n",
                    encoding="utf-8",
                )
                loaded = load_voice_env(env_file)
                self.assertTrue(loaded)
                s = Settings()
                self.assertEqual(s.vaanimarg_base_url, "http://override.example:9000")
                self.assertEqual(s.nav_adapter_mode, "real")
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_nav_timeout_defaults_and_env_override(self):
        saved = os.environ.get("VAANI_NAV_TIMEOUT")
        try:
            os.environ.pop("VAANI_NAV_TIMEOUT", None)
            self.assertGreaterEqual(Settings().nav_timeout_seconds, 45.0)
            os.environ["VAANI_NAV_TIMEOUT"] = "60"
            self.assertEqual(Settings().nav_timeout_seconds, 60.0)
        finally:
            if saved is None:
                os.environ.pop("VAANI_NAV_TIMEOUT", None)
            else:
                os.environ["VAANI_NAV_TIMEOUT"] = saved


class TestStage2NavigationIntentAndPropagation(unittest.TestCase):
    def tearDown(self):
        set_adapter(None)

    def test_origin_and_destination_six_examples(self):
        # 1. Navigate to Palasa
        r1 = classify_intent("Navigate to Palasa", "en")
        self.assertEqual(r1.action, "navigate_to_destination")
        self.assertIsNone(r1.entities.get("origin"))
        self.assertEqual(r1.entities.get("destination"), "Palasa")

        # 2. Kakinada to Palasa
        r2 = classify_intent("Kakinada to Palasa", "en")
        self.assertEqual(r2.action, "navigate_to_destination")
        self.assertEqual(r2.entities.get("origin"), "Kakinada")
        self.assertEqual(r2.entities.get("destination"), "Palasa")

        # 3. Kakinada nundi Palasa vellali
        r3 = classify_intent("Kakinada nundi Palasa vellali", "en")
        self.assertEqual(r3.action, "navigate_to_destination")
        self.assertEqual(r3.entities.get("origin"), "Kakinada")
        self.assertEqual(r3.entities.get("destination"), "Palasa")

        # 4. Take me from Rajahmundry to Visakhapatnam
        r4 = classify_intent("Take me from Rajahmundry to Visakhapatnam", "en")
        self.assertEqual(r4.action, "navigate_to_destination")
        self.assertEqual(r4.entities.get("origin"), "Rajahmundry")
        self.assertEqual(r4.entities.get("destination"), "Visakhapatnam")

        # 5. కాకినాడ నుండి పలాసకు వెళ్ళాలి
        r5 = classify_intent("కాకినాడ నుండి పలాసకు వెళ్ళాలి", "te")
        self.assertEqual(r5.action, "navigate_to_destination")
        self.assertEqual(r5.entities.get("origin"), "కాకినాడ")
        self.assertEqual(r5.entities.get("destination"), "పలాస")

        # 6. రాజమండ్రి నుండి విశాఖపట్నం వెళ్లాలి
        r6 = classify_intent("రాజమండ్రి నుండి విశాఖపట్నం వెళ్లాలి", "te")
        self.assertEqual(r6.action, "navigate_to_destination")
        self.assertEqual(r6.entities.get("origin"), "రాజమండ్రి")
        self.assertEqual(r6.entities.get("destination"), "విశాఖపట్నం")

    def test_stop_disambiguation_and_multiword_places(self):
        r_bus_stop = classify_intent("Navigate to Gokavaram bus stop", "en")
        self.assertEqual(r_bus_stop.action, "navigate_to_destination")
        self.assertEqual(r_bus_stop.entities.get("destination"), "Gokavaram bus stop")

        r_bandar = classify_intent("Take me to Bandar", "en")
        self.assertEqual(r_bandar.action, "navigate_to_destination")
        self.assertEqual(r_bandar.entities.get("destination"), "Bandar")

        r_stop = classify_intent("Stop navigation", "en")
        self.assertEqual(r_stop.action, "stop_navigation")

        r_cancel = classify_intent("Cancel navigation", "en")
        self.assertEqual(r_cancel.action, "stop_navigation")

    def test_nearby_search_intents(self):
        r1 = classify_intent("Find a petrol pump near me", "en")
        self.assertEqual(r1.action, "search_nearby_place")
        self.assertEqual(r1.entities.get("place_type"), "petrol pump")

        r2 = classify_intent("Find the nearest hospital", "en")
        self.assertEqual(r2.action, "search_nearby_place")
        self.assertEqual(r2.entities.get("place_type"), "hospital")

        r3 = classify_intent("Search for a restaurant nearby", "en")
        self.assertEqual(r3.action, "search_nearby_place")
        self.assertEqual(r3.entities.get("place_type"), "restaurant")

    def test_followups_and_new_navigation_override_protection(self):
        p = VoicePipeline()
        # Start navigation
        r_nav = run(p.handle_text("take me to peddapuram", "s_follow", "en"))
        self.assertTrue(r_nav["ok"])

        # Avoid tolls after navigation must NOT select shortest
        r_tolls = run(p.handle_text("Avoid tolls", "s_follow", "en"))
        self.assertEqual(r_tolls["action"], "avoid_tolls")
        self.assertFalse(r_tolls["ok"])
        self.assertNotIn("shortest", r_tolls["tts_text_en"].lower())
        self.assertIn("not supported", r_tolls["tts_text_en"].lower())

        # Shortest and fastest follow-ups still work in sequence
        r_short = run(p.handle_text("Take the shortest route", "s_follow", "en"))
        self.assertTrue(r_short["ok"])
        self.assertEqual(r_short["action"], "route_preference")
        self.assertEqual(r_short["data"]["preference"], "shortest")

        r_fast = run(p.handle_text("Take the fastest route", "s_follow", "en"))
        self.assertTrue(r_fast["ok"])
        self.assertEqual(r_fast["action"], "route_preference")
        self.assertEqual(r_fast["data"]["preference"], "fastest")

        # New navigation containing "bus stop" or "Bandar" must NOT be overridden by old context
        r_bus = run(p.handle_text("Navigate to Gokavaram bus stop", "s_follow", "en"))
        self.assertEqual(r_bus["intent"], "navigate_to_destination")
        self.assertEqual(r_bus["action"], "navigate_to_destination")

        r_bandar = run(p.handle_text("Take me to Bandar", "s_follow", "en"))
        self.assertEqual(r_bandar["intent"], "navigate_to_destination")
        self.assertEqual(r_bandar["action"], "navigate_to_destination")

        # New nearby search must NOT be overridden by old context
        r_near = run(p.handle_text("Find a petrol pump near me", "s_follow", "en"))
        self.assertEqual(r_near["intent"], "search_nearby_place")
        self.assertEqual(r_near["action"], "search_nearby_place")

    def test_coordinate_and_route_mode_propagation_via_api_and_pipeline(self):
        from fastapi.testclient import TestClient
        from voice_assistant.api.server import app

        captured_payloads = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            captured_payloads.append(body)
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "origin": {"name": "Selected Location", "lat": 17.02, "lon": 82.12},
                    "destination": {"name": "Palasa", "lat": 18.7726, "lon": 84.4101},
                    "legs": [{"mode": "cab_taxi"}],
                    "distance_km": 280.0,
                    "total_duration_mins": 300.0,
                    "alternatives": [
                        {"id": "public_transit", "label": "Bus + Auto", "distance_km": 290.0, "total_duration_mins": 360.0, "spoken_instruction_en": "Bus route."},
                        {"id": "cab_taxi", "label": "Cab", "distance_km": 280.0, "total_duration_mins": 260.0, "spoken_instruction_en": "Fastest cab route."},
                    ],
                    "spoken_instruction_en": "Driving route to Palasa.",
                    "spoken_instruction_te": "Palasa driving route.",
                },
            )

        real = RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler))
        set_adapter(real)

        client = TestClient(app)
        resp = client.post(
            "/api/voice/text",
            json={
                "text": "Navigate to Palasa",
                "session_id": "api_s1",
                "language": "en",
                "origin_lat": 17.02,
                "origin_lon": 82.12,
                "route_mode": "driving",
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["ok"])
        self.assertEqual(captured_payloads[0]["utterance"], "Palasa")
        self.assertEqual(captured_payloads[0]["origin_lat"], 17.02)
        self.assertEqual(captured_payloads[0]["origin_lon"], 82.12)
        self.assertEqual(captured_payloads[0]["route_mode"], "driving")

        # Invalid latitude returns 422
        bad_lat = client.post(
            "/api/voice/text",
            json={"text": "Navigate to Palasa", "origin_lat": 120.0, "origin_lon": 82.0},
        )
        self.assertEqual(bad_lat.status_code, 422)

        # Follow-up fastest selects fastest alternative from backend response
        r_fast = client.post("/api/voice/text", json={"text": "Take the fastest route", "session_id": "api_s1"})
        self.assertEqual(r_fast.status_code, 200)
        self.assertTrue(r_fast.json()["ok"])
        self.assertIn("Fastest cab route", r_fast.json()["tts_text_en"])

    def test_backend_422_and_503_handling_in_pipeline(self):
        def handler_422(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            if "Samalkot to" in body["utterance"]:
                return httpx.Response(
                    200,
                    json={
                        "status": "ok",
                        "origin": {"name": "Samalkot", "lat": 17.05, "lon": 82.16},
                        "destination": {"name": "Palasa", "lat": 18.77, "lon": 84.41},
                        "legs": [{"mode": "rtc_bus"}],
                        "distance_km": 270.0,
                        "total_duration_mins": 320.0,
                        "spoken_instruction_en": "Route from Samalkot to Palasa.",
                    },
                )
            return httpx.Response(422, json={"detail": "Origin could not be resolved. Please specify a clearer starting point."})

        set_adapter(RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler_422)))
        p = VoicePipeline()
        r1 = run(p.handle_text("Navigate to Palasa", "s_422", "en"))
        self.assertFalse(r1["ok"])
        self.assertTrue(r1["needs_clarification"])
        self.assertTrue(r1["data"].get("needs_origin"))
        self.assertIn("starting", r1["tts_text_en"].lower())

        # User replies with starting location on next turn
        r2 = run(p.handle_text("Samalkot", "s_422", "en"))
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["data"]["origin"]["name"], "Samalkot")
        self.assertEqual(r2["data"]["destination"]["name"], "Palasa")

        # HTTP 503 returns unavailable message, not "destination not resolved"
        def handler_503(_: httpx.Request) -> httpx.Response:
            return httpx.Response(503, json={"detail": "Service temporarily unavailable"})

        set_adapter(RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler_503)))
        r_503 = run(p.handle_text("Kakinada to Palasa", "s_503", "en"))
        self.assertFalse(r_503["ok"])
        self.assertEqual(r_503["data"].get("error_type"), "backend_unavailable")
        self.assertIn("unavailable", r_503["tts_text_en"].lower())
        self.assertNotEqual(r_503["message"], "destination not resolved")

    def test_voice_response_mapping_populates_origin_destination_and_route(self):
        from fastapi.testclient import TestClient
        from voice_assistant.api.server import app

        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "data_source": "india_places.db+osrm",
                    "origin": {
                        "name": "Kakinada RTC Complex",
                        "lat": 16.9891,
                        "lon": 82.2475,
                        "resolved_from": "stops.json",
                        "category": "bus_station",
                    },
                    "destination": {
                        "name": "PALASA",
                        "lat": 18.756782,
                        "lon": 84.422091,
                        "resolved_from": "india_places.db",
                        "category": "railway_station",
                    },
                    "boarding_point": {"name": "Kakinada RTC Complex", "lat": 16.9891, "lon": 82.2475},
                    "transfer_hub": None,
                    "dropping_point": {"name": "PALASA", "lat": 18.756782, "lon": 84.422091},
                    "intermediate_stops": [{"stop_name": "Annavaram"}],
                    "legs": [
                        {
                            "mode": "rtc_bus",
                            "from": {"name": "Kakinada RTC Complex", "lat": 16.9891, "lon": 82.2475},
                            "to": {"name": "PALASA", "lat": 18.756782, "lon": 84.422091},
                            "distance_km": 336.59,
                            "duration_mins": 287.1,
                        }
                    ],
                    "distance_km": 336.59,
                    "total_duration_mins": 287.1,
                    "total_duration_text": "4h 47m",
                    "total_fare_inr": 689,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[82.2475, 16.9891], [84.422091, 18.756782]],
                    },
                    "geometry_source": "osrm",
                    "route_mode": "transit",
                    "alternatives": [
                        {
                            "id": "public_transit",
                            "label": "Bus + Auto",
                            "distance_km": 336.59,
                            "total_duration_mins": 287.1,
                            "spoken_instruction_en": "Take RTC bus to PALASA.",
                        }
                    ],
                    "spoken_instruction_te": "PALASA ku bus ekkandi.",
                    "spoken_instruction_en": "Take RTC bus from Kakinada to PALASA.",
                },
            )

        set_adapter(RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler)))
        client = TestClient(app)
        resp = client.post(
            "/api/voice/text",
            json={"text": "Kakinada to Palasa", "session_id": "map_s1", "language": "en"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["ok"])
        data = body["data"]
        self.assertEqual(data["origin"]["name"], "Kakinada RTC Complex")
        self.assertEqual(data["destination"]["name"], "PALASA")
        self.assertEqual(data["origin_name"], "Kakinada RTC Complex")
        self.assertEqual(data["destination_name"], "PALASA")
        self.assertEqual(data["distance_km"], 336.59)
        self.assertEqual(data["duration_mins"], 287.1)
        self.assertEqual(len(data["legs"]), 1)
        self.assertEqual(data["geometry"]["type"], "LineString")
        self.assertEqual(data["route"]["distance_km"], 336.59)
        self.assertEqual(data["route"]["duration_mins"], 287.1)
        self.assertEqual(data["route"]["geometry_source"], "osrm")
        self.assertEqual(data["route"]["total_fare_inr"], 689)
        self.assertEqual(data["route"]["boarding_point"]["name"], "Kakinada RTC Complex")
        self.assertEqual(data["route"]["dropping_point"]["name"], "PALASA")
        self.assertNotIn("route", data["route"])

        # Follow-up keeps origin & destination populated
        r_short = client.post(
            "/api/voice/text",
            json={"text": "Take the shortest route", "session_id": "map_s1"},
        )
        self.assertEqual(r_short.status_code, 200)
        s_data = r_short.json()["data"]
        self.assertEqual(s_data["origin"]["name"], "Kakinada RTC Complex")
        self.assertEqual(s_data["destination"]["name"], "PALASA")

    def test_resolved_fallback_in_real_adapter_mapping(self):
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "origin": {},
                    "destination": None,
                    "resolved": {
                        "origin": {"name": "Kakinada RTC Complex", "lat": 16.9891, "lon": 82.2475},
                        "destination": {"name": "PALASA", "lat": 18.756782, "lon": 84.422091},
                    },
                    "legs": [{"mode": "rtc_bus"}],
                    "distance_km": 336.59,
                    "total_duration_mins": 287.1,
                    "geometry": {"type": "LineString", "coordinates": [[82.2475, 16.9891], [84.422091, 18.756782]]},
                    "spoken_instruction_en": "Route to PALASA.",
                },
            )

        adapter = RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(handler))
        res = run(adapter.resolve_and_route("Palasa", origin="Kakinada"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["origin"]["name"], "Kakinada RTC Complex")
        self.assertEqual(res["destination"]["name"], "PALASA")
        self.assertEqual(res["distance_km"], 336.59)
        self.assertEqual(res["duration_mins"], 287.1)

    def test_utf8_charset_header_and_origin_query_on_error(self):
        from fastapi.testclient import TestClient
        from voice_assistant.api.server import app

        def err_handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(404, json={"detail": "Could not resolve both origin and destination."})

        set_adapter(RealNavigationAdapter("http://test.local", transport=httpx.MockTransport(err_handler)))
        client = TestClient(app)
        resp = client.post(
            "/api/voice/text",
            json={"text": "కాకినాడ నుంచి పలాస వెళ్లాలి", "language": "te", "session_id": "utf8_s1"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("content-type"), "application/json; charset=utf-8")
        body = resp.json()
        self.assertFalse(body["ok"])
        self.assertEqual(body["data"].get("origin_query"), "కాకినాడ")
        self.assertEqual(body["data"].get("destination_query"), "పలాస")

        # Validation error JSON also declares charset=utf-8
        bad = client.post("/api/voice/text", json={"text": ""})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(bad.headers.get("content-type"), "application/json; charset=utf-8")


class TestMultilingualIndicLanguages(unittest.TestCase):
    """Regression tests for Marathi, Tamil, Kannada, Malayalam, Bengali,
    Gujarati, Punjabi and Odia (plus existing English/Telugu/Hindi)."""

    NAV_CASES = {
        "hi": ("मुंबई से पुणे जाना है।", "मुंबई", "पुणे"),
        "mr": ("मुंबई पासून पुणे ला जायचे आहे", "मुंबई", "पुणे"),
        "te": ("కాకినాడ నుండి పలాసకు వెళ్ళాలి", "కాకినాడ", "పలాస"),
        "ta": ("மும்பையிலிருந்து புனேவுக்கு செல்ல வேண்டும்", "மும்பை", "புனே"),
        "kn": ("ಮುಂಬೈನಿಂದ ಪುಣೆಗೆ ಹೋಗಬೇಕು", "ಮುಂಬೈ", "ಪುಣೆ"),
        "ml": ("മുംബൈയിൽ നിന്ന് പൂണെയിലേക്ക് പോകണം", "മുംബൈ", "പൂണെ"),
        "bn": ("মুম্বই থেকে পুনে পর্যন্ত যেতে হবে", "মুম্বই", "পুনে"),
        "gu": ("મુંબઈ થી પુના જવું છે", "મુંબઈ", "પુના"),
        "pa": ("ਦਿੱਲੀ ਤੋਂ ਪੁਣੇ ਨੂੰ ਜਾਣਾ ਹੈ", "ਦਿੱਲੀ", "ਪੁਣੇ"),
        "or": ("ଦିଲ୍ଲୀ ରୁ ପୁଣେ କୁ ଯିବା", "ଦିଲ୍ଲୀ", "ପୁଣେ"),
    }

    DEST_ONLY_CASES = {
        "hi": ("मुंबई", "मुंबई"),
        "mr": ("मुंबईला", "मुंबई"),
        "te": ("పలాసకు", "పలాస"),
        "ta": ("புனேவுக்கு", "புனே"),
        "kn": ("ಪುಣೆಗೆ", "ಪುಣೆ"),
        "ml": ("പൂണെയിലേക്ക്", "പൂണെ"),
        "bn": ("পুনে", "পুনে"),
        "gu": ("પુના", "પુના"),
        "pa": ("ਪੁਣੇ ਨੂੰ", "ਪੁਣੇ"),
        "or": ("ପୁଣେ କୁ", "ପୁଣେ"),
    }

    LID_CASES = {
        "ta": "மும்பையிலிருந்து புனேவுக்கு செல்ல வேண்டும்",
        "kn": "ಮುಂಬೈನಿಂದ ಪುಣೆಗೆ ಹೋಗಬೇಕು",
        "ml": "മുംബൈയിൽ നിന്ന് പൂണെയിലേക്ക് പോകണം",
        "bn": "মুম্বই থেকে পুনে পর্যন্ত যেতে হবে",
        "gu": "મુંબઈ થી પુના જવું છે",
        "pa": "ਦਿੱਲੀ ਤੋਂ ਪੁਣੇ ਨੂੰ ਜਾਣਾ ਹੈ",
        "or": "ଦିଲ୍ଲୀ ରୁ ପୁଣେ କୁ ଯିବା",
        "mr": "मुंबई पासून पुणे ला जायचे आहे",
    }

    def test_lid_native_scripts(self):
        for code, text in self.LID_CASES.items():
            with self.subTest(code=code):
                self.assertEqual(identify_language(text).code, code)

    def test_intent_origin_destination_extraction(self):
        for code, (text, exp_origin, exp_dest) in self.NAV_CASES.items():
            with self.subTest(code=code):
                r = classify_intent(text, code)
                self.assertEqual(r.action, "navigate_to_destination")
                self.assertEqual(r.entities.get("origin"), exp_origin)
                self.assertEqual(r.entities.get("destination"), exp_dest)
                self.assertFalse(r.needs_clarification)

    def test_destination_only_extraction(self):
        for code, (text, exp_dest) in self.DEST_ONLY_CASES.items():
            with self.subTest(code=code):
                r = classify_intent(text, code)
                self.assertEqual(r.action, "navigate_to_destination")
                self.assertEqual(r.entities.get("destination"), exp_dest)
                self.assertFalse(r.needs_clarification)

    def test_gibberish_still_clarifies_with_localized_prompt(self):
        for code in ("mr", "ta", "kn", "ml", "bn", "gu", "pa", "or"):
            with self.subTest(code=code):
                r = classify_intent("qwerty zxcv", code)
                self.assertEqual(r.action, "ask_for_clarification")
                self.assertTrue(r.needs_clarification)
                self.assertTrue(
                    any(0x0900 <= ord(c) <= 0x0D7F for c in (r.clarification_prompt or "")),
                    f"expected native-script clarification prompt for {code}",
                )

    def test_localized_response_phrases_native_script(self):
        from voice_assistant.intelligence.phrases import phrase

        keys = (
            "route_ready", "located", "dest_missing", "route_not_found", "needs_origin",
            "timeout", "unavailable", "generic_fail", "not_identified", "no_previous_route",
            "no_active_route", "navigation_stopped", "language_changed",
            "no_previous_instruction", "cannot_do", "nearby_found", "nearby_none",
            "clarification",
        )
        for code in ("mr", "ta", "kn", "ml", "bn", "gu", "pa", "or"):
            for key in keys:
                with self.subTest(code=code, key=key):
                    txt = phrase(code, key, dest="Pune", place_type="hospital", names="A")
                    self.assertTrue(
                        any(0x0900 <= ord(c) <= 0x0D7F for c in txt),
                        f"{code}/{key} not localized: {txt!r}",
                    )

    def test_pipeline_localized_stop_navigation(self):
        p = VoicePipeline(ConversationManager(default_language="en"))
        set_adapter(MockNavigationAdapter())
        try:
            for code, stop_text in {
                "ta": "நிறுத்து",
                "kn": "ನಿಲ್ಲಿಸಿ",
                "ml": "നിർത്തുക",
                "bn": "থামুন",
                "gu": "બંધ કરો",
                "pa": "ਰੋਕੋ",
                "or": "ବନ୍ଦ କରନ୍ତୁ",
                "mr": "थांबवा",
            }.items():
                r = run(p.handle_text(stop_text, f"stop_{code}", code))
                self.assertTrue(r["ok"], (code, r))
                self.assertTrue(
                    any(0x0900 <= ord(c) <= 0x0D7F for c in r["tts_text"]),
                    (code, r["tts_text"]),
                )
        finally:
            set_adapter(None)

    def test_localized_repeat_navigation(self):
        for code, repeat_text in {
            "ta": "மீண்டும்",
            "kn": "ಮತ್ತೆ",
            "ml": "വീണ്ടും",
            "bn": "আবার",
            "gu": "ફરી",
            "pa": "ਦੁਬਾਰਾ",
            "or": "ପୁଣି",
            "mr": "पुन्हा",
        }.items():
            with self.subTest(code=code):
                r = classify_intent(repeat_text, code)
                self.assertEqual(r.action, "repeat_last_instruction")

    def test_hindi_route_ready_uses_native_devanagari_when_backend_has_none(self):
        from voice_assistant.intelligence.actions import _say

        txt = _say("hi", "route_ready", "", "Route to Pune.", "Route to Pune.", dest="Pune")
        self.assertTrue(any(0x0900 <= ord(c) <= 0x097F for c in txt), txt)
        # Existing Hinglish strings that are not in the Hindi override table stay untouched.
        self.assertEqual(_say("hi", "not_identified", "", "Pune pehchana nahi gaya.", "x", dest="Pune"), "Pune pehchana nahi gaya.")


if __name__ == "__main__":
    unittest.main()
