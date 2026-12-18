"""Validated action registry.

Every action is an allowlisted function with validated parameters. No arbitrary
Python/SQL/API execution is permitted. The navigation adapter is injected and
defaults to a mock so the assistant runs independently of the VaaniMarg backend.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from ..core.types import ActionResult, ConversationState
from ..integration.nav_adapter import NavigationAdapter, get_adapter
from .phrases import phrase




@dataclass
class ActionContext:
    session_id: str
    language: str
    text: str
    intent_action: str
    conversation: ConversationState
    origin_lat: float | None = None
    origin_lon: float | None = None
    route_mode: str = "transit"
    clarification_prompt: str | None = None


ActionHandler = Callable[[ActionContext, dict[str, Any]], Awaitable[ActionResult]]


def _tt(te: str, hi: str, en: str, language: str) -> str:
    if language == "te":
        return te
    if language == "hi":
        return hi
    return en


def _say(language: str, key: str, te: str, hi: str, en: str, **kwargs: Any) -> str:
    """Localized response: original te/hi/en strings, phrase table for mr+."""
    if language == "te":
        return te
    if language == "hi":
        # Backend route narration for Hindi is English-only; substitute the
        # native Devanagari template when the supplied Hindi string has no
        # Devanagari characters (keeps the original Hinglish strings otherwise).
        if key in ("route_ready", "located") and not any(0x0900 <= ord(c) <= 0x097F for c in hi):
            return phrase("hi", key, **kwargs)
        return hi
    if language == "en":
        return en
    return phrase(language, key, **kwargs) or en


async def _navigate_to_destination(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    adapter = get_adapter()
    dest = entities.get("destination") or ""
    origin = entities.get("origin") or None
    if not dest:
        return ActionResult(
            action="navigate_to_destination",
            ok=False,
            language=ctx.language,
            tts_text=_say(
                ctx.language, "dest_missing",
                "Gamyanam perunu cheppandi.", "Kripaya gamyam bataiye.",
                "Please tell me the destination.",
            ),
            tts_text_en="Please tell me the destination.",
        )
    def _err_data(**extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {"destination_query": dest}
        if origin:
            payload["origin_query"] = origin
        payload.update(extra)
        return payload

    try:
        route = await adapter.resolve_and_route(
            destination=dest,
            origin=origin,
            origin_lat=ctx.origin_lat,
            origin_lon=ctx.origin_lon,
            language=ctx.language,
            route_mode=ctx.route_mode,
            utterance=ctx.text,
        )
    except Exception as exc:
        return ActionResult(
            action="navigate_to_destination",
            ok=False,
            language=ctx.language,
            tts_text=_say(
                ctx.language, "route_not_found",
                f"'{dest}' ku margam kanugonaledu.",
                f"'{dest}' ka marg nahi mila.",
                f"Could not find a route to '{dest}'.",
                dest=dest,
            ),
            tts_text_en=f"Could not find a route to '{dest}'.",
            message=str(exc),
            data=_err_data(),
        )
    if not route.get("ok") or not route.get("destination"):
        error_type = route.get("error_type") or ""
        backend_msg = route.get("message") or ""
        if route.get("needs_origin") or error_type == "needs_origin":
            en_msg = f"Where are you starting from? Please tell me your starting location for '{dest}'."
            return ActionResult(
                action="navigate_to_destination",
                ok=False,
                language=ctx.language,
                tts_text=_say(
                    ctx.language, "needs_origin",
                    f"'{dest}' ku velladaniki meeru ekkada nundi start avuthunnaro cheppandi.",
                    f"'{dest}' jaane ke liye aap kahan se shuru kar rahe hain, batayein.",
                    en_msg,
                    dest=dest,
                ),
                tts_text_en=en_msg,
                message=backend_msg or "Origin required.",
                data=_err_data(needs_origin=True, error_type="needs_origin"),
            )
        if error_type == "timeout":
            en_msg = "The navigation service timed out. Please try again."
            return ActionResult(
                action="navigate_to_destination",
                ok=False,
                language=ctx.language,
                tts_text=_say(
                    ctx.language, "timeout",
                    "Navigation service samayam mugisindi. Dayachesi maro sari prayatninchandi.",
                    "Navigation service timeout ho gayi. Kripaya dobara koshish karein.",
                    en_msg,
                ),
                tts_text_en=en_msg,
                message=backend_msg or en_msg,
                data=_err_data(error_type="timeout"),
            )
        if error_type in ("network_error", "backend_unavailable"):
            en_msg = "The navigation service is currently unavailable. Please try again shortly."
            return ActionResult(
                action="navigate_to_destination",
                ok=False,
                language=ctx.language,
                tts_text=_say(
                    ctx.language, "unavailable",
                    "Navigation service prastutam andubatulo ledu. Dayachesi konchem sepu taruvata prayatninchandi.",
                    "Navigation service abhi uplabdh nahi hai. Kripaya thodi der baad koshish karein.",
                    en_msg,
                ),
                tts_text_en=en_msg,
                message=backend_msg or en_msg,
                data=_err_data(error_type=error_type),
            )
        if error_type in ("validation_error", "http_error", "invalid_response"):
            en_msg = backend_msg or f"Could not get a route to '{dest}'. Please try again."
            return ActionResult(
                action="navigate_to_destination",
                ok=False,
                language=ctx.language,
                tts_text=_say(
                    ctx.language, "generic_fail",
                    f"'{dest}' ku margam pondadam sadhyam kaledu. Dayachesi maro sari prayatninchandi.",
                    f"'{dest}' ka marg nahi mil saka. Kripaya phir se koshish karein.",
                    en_msg,
                    dest=dest,
                ),
                tts_text_en=en_msg,
                message=backend_msg or en_msg,
                data=_err_data(error_type=error_type),
            )
        return ActionResult(
            action="navigate_to_destination",
            ok=False,
            language=ctx.language,
            tts_text=_say(
                ctx.language, "not_identified",
                f"'{dest}' gurthu teliyaledu. Maro sari cheppandi.",
                f"'{dest}' pehchana nahi gaya. Kripaya phir se kahan.",
                f"Could not identify '{dest}'. Please say it again.",
                dest=dest,
            ),
            tts_text_en=f"Could not identify '{dest}'. Please say it again.",
            message=backend_msg or "destination not resolved",
            data=_err_data(error_type=error_type or "not_found"),
        )
    dest_place = route["destination"]
    origin_place = route.get("origin")
    raw_route = route.get("route") if isinstance(route.get("route"), dict) else {}
    te = route.get("spoken_instruction_te") or f"{dest_place['name']} ku margam siddham."
    hi = route.get("spoken_instruction_hi") or f"{dest_place['name']} taka marg."
    en = route.get("spoken_instruction_en") or f"Route to {dest_place['name']} is ready."
    legs = route.get("legs") if isinstance(route.get("legs"), list) else (
        raw_route.get("legs") if isinstance(raw_route.get("legs"), list) else []
    )
    geometry = route.get("geometry") if isinstance(route.get("geometry"), dict) else (
        raw_route.get("geometry") if isinstance(raw_route.get("geometry"), dict) else None
    )
    normalized_route: dict[str, Any] = {
        "distance_km": route.get("distance_km"),
        "duration_mins": route.get("duration_mins"),
        "total_duration_text": route.get("total_duration_text") or raw_route.get("total_duration_text"),
        "route_mode": route.get("route_mode") or raw_route.get("route_mode") or ctx.route_mode,
        "mode": raw_route.get("mode"),
        "legs": legs,
        "geometry": geometry,
        "geometry_source": route.get("geometry_source") or raw_route.get("geometry_source"),
        "boarding_point": route.get("boarding_point") or raw_route.get("boarding_point"),
        "transfer_hub": route.get("transfer_hub") if route.get("transfer_hub") is not None else raw_route.get("transfer_hub"),
        "dropping_point": route.get("dropping_point") or raw_route.get("dropping_point"),
        "intermediate_stops": route.get("intermediate_stops") or raw_route.get("intermediate_stops") or [],
        "total_fare_inr": route.get("total_fare_inr") if route.get("total_fare_inr") is not None else raw_route.get("total_fare_inr"),
        "fare_breakdown": route.get("fare_breakdown") or raw_route.get("fare_breakdown"),
        "alternatives": route.get("alternatives") if isinstance(route.get("alternatives"), list) else (
            raw_route.get("alternatives") if isinstance(raw_route.get("alternatives"), list) else []
        ),
        "spoken_instruction_en": en,
        "spoken_instruction_te": te,
        "spoken_instruction_hi": hi,
        "data_source": route.get("data_source") or raw_route.get("data_source"),
        "is_single_point": bool(route.get("is_single_point")),
    }
    if raw_route.get("note"):
        normalized_route["note"] = raw_route["note"]
    summary_msg = f"Located {dest_place['name']}." if route.get("is_single_point") else f"Route to {dest_place['name']}."
    return ActionResult(
        action="navigate_to_destination",
        ok=True,
        language=ctx.language,
        message=summary_msg,
        tts_text=_say(
            ctx.language,
            "located" if route.get("is_single_point") else "route_ready",
            te, hi, en,
            dest=dest_place["name"],
        ),
        tts_text_en=en,
        data={
            "origin": origin_place,
            "destination": dest_place,
            "origin_name": origin_place.get("name") if isinstance(origin_place, dict) else None,
            "destination_name": dest_place.get("name"),
            "route": normalized_route,
            "legs": legs,
            "geometry": geometry,
            "distance_km": route.get("distance_km"),
            "duration_mins": route.get("duration_mins"),
            "data_source": route.get("data_source"),
            "is_single_point": bool(route.get("is_single_point")),
        },
    )


async def _route_preference(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    if entities.get("avoid_tolls") and not entities.get("route_preference"):
        return await _avoid_tolls(ctx, entities)
    pref = entities.get("route_preference") or ""
    last_route = ctx.conversation.last_route or {}
    if not last_route and not ctx.conversation.last_destination:
        return ActionResult(
            action="route_preference",
            ok=False,
            language=ctx.language,
            tts_text=_tt(
                "Mundu mariyu navvu margam lekunda. Dayachesi modati sari gamyanam cheppandi.",
                "Pehle koi gamyam batayein, phir marg chunein.",
                "No previous route. Please specify a destination first.",
                ctx.language,
            ),
            tts_text_en="No previous route. Please specify a destination first.",
        )
    preference_map = {
        "shortest": "shortest",
        "request_shortest_route": "shortest",
        "fastest": "fastest",
        "request_fastest_route": "fastest",
        "alternative": "alternative",
        "request_alternative_route": "alternative",
    }
    resolved = preference_map.get(pref, "shortest")
    updated = dict(last_route)
    updated["route_preference"] = resolved

    backend_route = last_route.get("route") if isinstance(last_route.get("route"), dict) else last_route
    alternatives = backend_route.get("alternatives") if isinstance(backend_route, dict) else None
    if isinstance(alternatives, list) and alternatives:
        chosen: dict[str, Any] | None = None
        if resolved == "shortest":
            numeric = [a for a in alternatives if isinstance(a, dict) and isinstance(a.get("distance_km"), (int, float))]
            if numeric:
                chosen = min(numeric, key=lambda a: float(a["distance_km"]))
        elif resolved == "fastest":
            numeric = [a for a in alternatives if isinstance(a, dict) and isinstance(a.get("total_duration_mins"), (int, float))]
            if numeric:
                chosen = min(numeric, key=lambda a: float(a["total_duration_mins"]))
        elif resolved == "alternative" and len(alternatives) > 1:
            chosen = alternatives[1] if isinstance(alternatives[1], dict) else None

        if chosen is not None:
            updated["selected_alternative"] = chosen
            updated["distance_km"] = chosen.get("distance_km", updated.get("distance_km"))
            updated["duration_mins"] = chosen.get("total_duration_mins", updated.get("duration_mins"))
            updated["preference_applied"] = True
            updated["recalculated"] = False
            label = chosen.get("label") or resolved
            en_text = chosen.get("spoken_instruction_en") or f"Selected {resolved} option ({label})."
            te_text = chosen.get("spoken_instruction_te") or f"{resolved} margam ({label}) enchukunnamu."
            hi_text = en_text
            return ActionResult(
                action="route_preference",
                ok=True,
                language=ctx.language,
                message=f"Selected {resolved} option: {label}.",
                tts_text=_tt(te_text, hi_text, en_text, ctx.language),
                tts_text_en=en_text,
                data={
                    "origin": ctx.conversation.last_origin,
                    "destination": ctx.conversation.last_destination,
                    "route": updated,
                    "distance_km": updated.get("distance_km"),
                    "duration_mins": updated.get("duration_mins"),
                    "preference": resolved,
                    "recalculated": False,
                },
            )

    updated["preference_applied"] = False
    updated["recalculated"] = False
    en_msg = f"Noted {resolved} preference; backend recalculation is not available for the current route."
    return ActionResult(
        action="route_preference",
        ok=True,
        language=ctx.language,
        message=en_msg,
        tts_text=_tt(
            f"{resolved} abhiprayam gurthinchabadindi, kani margam punah-ganana cheyabadaledu.",
            f"{resolved} pasand note ki gayi hai, lekin marg dobara calculate nahi kiya gaya.",
            en_msg,
            ctx.language,
        ),
        tts_text_en=en_msg,
        data={
            "origin": ctx.conversation.last_origin,
            "destination": ctx.conversation.last_destination,
            "route": updated,
            "distance_km": updated.get("distance_km"),
            "duration_mins": updated.get("duration_mins"),
            "preference": resolved,
            "recalculated": False,
        },
    )


async def _search_nearby_place(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    adapter = get_adapter()
    place_type = entities.get("place_type") or "hospital"
    lat: float | None = ctx.origin_lat
    lon: float | None = ctx.origin_lon
    if lat is None or lon is None:
        origin = ctx.conversation.last_origin or ctx.conversation.last_destination
        if origin and origin.get("lat") is not None and origin.get("lon") is not None:
            lat = float(origin["lat"])
            lon = float(origin["lon"])
        elif ctx.conversation.last_origin_lat is not None and ctx.conversation.last_origin_lon is not None:
            lat = ctx.conversation.last_origin_lat
            lon = ctx.conversation.last_origin_lon
    if lat is None or lon is None:
        return ActionResult(
            action="search_nearby_place",
            ok=False,
            language=ctx.language,
            tts_text=_tt(
                "Ninu ekkada undi cheppandi, tarvatha samipamlo unna chota vetthanu.",
                "Pehle batayein ki aap kahan hain, phir paas ki jagah dhundhunga.",
                "Please tell me your location first, then I will search nearby.",
                ctx.language,
            ),
            tts_text_en="Please tell me your location first, then I will search nearby.",
        )
    try:
        places = await adapter.search_nearby(lat=lat, lon=lon, category=place_type, limit=5)
    except Exception as exc:
        return ActionResult(
            action="search_nearby_place",
            ok=False,
            language=ctx.language,
            tts_text=_tt(
                f"{place_type} vetukovadam ledu.",
                f"{place_type} nahi mila.",
                f"Could not search for {place_type}.",
                ctx.language,
            ),
            tts_text_en=f"Could not search for {place_type}.",
            message=str(exc),
        )
    if not places:
        return ActionResult(
            action="search_nearby_place",
            ok=False,
            language=ctx.language,
            tts_text=_tt(
                f"Samipamlo {place_type} ledhu.",
                f"Paas mein koi {place_type} nahi mila.",
                f"No {place_type} found nearby.",
                ctx.language,
            ),
            tts_text_en=f"No {place_type} found nearby.",
            data={"places": [], "place_type": place_type},
        )
    names = ", ".join(p["name"] for p in places[:3])
    return ActionResult(
        action="search_nearby_place",
        ok=True,
        language=ctx.language,
        message=f"Nearby {place_type}: {names}.",
        tts_text=_tt(
            f"Samipamlo unna {place_type}: {names}.",
            f"Paas ke {place_type}: {names}.",
            f"Nearby {place_type}: {names}.",
            ctx.language,
        ),
        tts_text_en=f"Nearby {place_type}: {names}.",
        data={"places": places, "place_type": place_type},
    )


async def _repeat_last_instruction(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    last_route = ctx.conversation.last_route or {}
    text = last_route.get("spoken_instruction_en") or last_route.get("spoken_instruction_te") or ""
    if not text:
        return ActionResult(
            action="repeat_last_instruction",
            ok=False,
            language=ctx.language,
            tts_text=_say(
                ctx.language, "no_previous_instruction",
                "Mundu suchana ledhu.",
                "Pehle koi suchana nahi.",
                "No previous instruction.",
            ),
            tts_text_en="No previous instruction.",
        )
    return ActionResult(
        action="repeat_last_instruction",
        ok=True,
        language=ctx.language,
        message="Repeating last instruction.",
        tts_text=text,
        tts_text_en=text,
        data={"route": last_route},
    )


async def _change_response_language(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    target = entities.get("target_language") or "en"
    allowed = {"te", "hi", "en"}
    if target not in allowed:
        target = "en"
    return ActionResult(
        action="change_response_language",
        ok=True,
        language=target,
        message=f"Response language changed to {target}.",
        tts_text=_say(
            target, "language_changed",
            "Prathirodaku bhasha marinta undi.",
            "Javab ki bhasha badal di gayi hai.",
            "Response language changed.",
        ),
        tts_text_en="Response language changed.",
        data={"language": target},
    )


async def _stop_navigation(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    return ActionResult(
        action="stop_navigation",
        ok=True,
        language=ctx.language,
        message="Navigation stopped.",
        tts_text=_say(
            ctx.language, "navigation_stopped",
            "Margam nillisaridi.",
            "Marg rok diya gaya hai.",
            "Navigation stopped.",
        ),
        tts_text_en="Navigation stopped.",
        data={},
    )


async def _search_place_along_route(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    route = ctx.conversation.last_route or {}
    if not route:
        return ActionResult(
            action="search_place_along_route",
            ok=False,
            language=ctx.language,
            tts_text=_tt(
                "Mundu margam lekunda. Dayachesi modalu gamyanam cheppandi.",
                "Pehle marg batayein, phir route ke saath jagah dhundhein.",
                "No active route. Please specify a destination first.",
                ctx.language,
            ),
            tts_text_en="No active route. Please specify a destination first.",
        )
    place_type = entities.get("place_type") or "petrol"
    intermediate = route.get("intermediate_stops") or []
    matched = [s for s in intermediate if place_type.lower() in s.get("stop_name", "").lower()][:3]
    names = ", ".join(s["stop_name"] for s in matched) if matched else "none"
    return ActionResult(
        action="search_place_along_route",
        ok=bool(matched),
        language=ctx.language,
        message=f"{place_type} along route: {names}.",
        tts_text=_tt(
            f"Margamlo {place_type}: {names}.",
            f"Marg par {place_type}: {names}.",
            f"{place_type} along route: {names}.",
            ctx.language,
        ),
        tts_text_en=f"{place_type} along route: {names}.",
        data={"matches": matched, "place_type": place_type},
    )


async def _avoid_tolls(ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    route = ctx.conversation.last_route or {}
    if not route and not ctx.conversation.last_destination:
        return ActionResult(
            action="avoid_tolls",
            ok=False,
            language=ctx.language,
            tts_text=_tt(
                "Mundu margam lekunda.",
                "Pehle marg batayein.",
                "No active route.",
                ctx.language,
            ),
            tts_text_en="No active route.",
        )
    updated = dict(route)
    updated["avoid_tolls_requested"] = True
    updated["avoid_tolls_confirmed"] = False
    updated["recalculated"] = False
    en_msg = "Toll avoidance is not supported by the navigation backend, so the route was not recalculated."
    return ActionResult(
        action="avoid_tolls",
        ok=False,
        language=ctx.language,
        message=en_msg,
        tts_text=_tt(
            "Toll roads nivarinchadam backend support cheyadam ledu, margam marpulu cheyabadaledu.",
            "Toll se bachne ki suvidha backend mein uplabdh nahi hai, isliye marg badla nahi gaya.",
            en_msg,
            ctx.language,
        ),
        tts_text_en=en_msg,
        data={"route": updated, "recalculated": False, "supported": False},
    )


ACTION_REGISTRY: dict[str, ActionHandler] = {
    "navigate_to_destination": _navigate_to_destination,
    "route_preference": _route_preference,
    "search_nearby_place": _search_nearby_place,
    "search_place_along_route": _search_place_along_route,
    "request_alternative_route": _route_preference,
    "request_shortest_route": _route_preference,
    "request_fastest_route": _route_preference,
    "avoid_tolls": _avoid_tolls,
    "repeat_last_instruction": _repeat_last_instruction,
    "change_response_language": _change_response_language,
    "stop_navigation": _stop_navigation,
    "ask_for_clarification": lambda ctx, entities: _clarification_result(ctx),
}


async def _clarification_result(ctx: ActionContext) -> ActionResult:
    prompt = ctx.clarification_prompt or _say(
        ctx.language, "clarification",
        "Dayachesi maraka cheppandi. Nenu artham chesaledu.",
        "Kripaya phir se kahan. Maine samajh nahi paya.",
        "I did not understand that. Please say it again.",
    )
    return ActionResult(
        action="ask_for_clarification",
        ok=True,
        language=ctx.language,
        message=prompt,
        tts_text=prompt,
        tts_text_en=prompt,
        data={},
    )


async def run_action(action: str, ctx: ActionContext, entities: dict[str, Any]) -> ActionResult:
    if action not in ACTION_REGISTRY:
        return ActionResult(
            action=action,
            ok=False,
            language=ctx.language,
            tts_text=_say(
                ctx.language, "cannot_do",
                "Koddi cheyaledu.", "Yeh possible nahi.", "Cannot do that.",
            ),
            tts_text_en="Cannot do that.",
        )
    handler = ACTION_REGISTRY[action]
    try:
        return await handler(ctx, entities)
    except Exception as exc:
        return ActionResult(
            action=action,
            ok=False,
            language=ctx.language,
            tts_text=_tt(
                "Kshaminchandi, enduku ayithe teliyadu.",
                "Kshama kijiye, koi galti hui.",
                "Sorry, something went wrong.",
                ctx.language,
            ),
            tts_text_en="Sorry, something went wrong.",
            message=str(exc),
        )
