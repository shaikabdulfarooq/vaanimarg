from __future__ import annotations

import math
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
ROAD_TORTUOSITY_FACTOR = 1.28

PRICING_DISCLAIMER = (
    "Estimated using real road distance and Andhra Pradesh regional transport tariffs; "
    "actual operator/meter fares may vary."
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def estimate_road_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    osrm_distance_km: float | None = None,
) -> float:
    if osrm_distance_km is not None and osrm_distance_km > 0:
        return round(float(osrm_distance_km), 2)
    return round(haversine_km(lat1, lon1, lat2, lon2) * ROAD_TORTUOSITY_FACTOR, 2)


def is_night_hours_ist(now: datetime | None = None) -> bool:
    dt = now or datetime.now(IST)
    return dt.hour >= 22 or dt.hour < 5


def _round_nearest_5(val: float) -> int:
    return int(round(val / 5.0) * 5)


def calculate_leg_fare(
    mode: str,
    distance_km: float,
    duration_mins: float = 0.0,
    from_name: str = "",
    to_name: str = "",
    leg_number: int = 1,
    verified_fare_inr: int | None = None,
    night_override: bool | None = None,
) -> dict[str, Any]:
    """Compute transparent, mode-aware regional fare breakdown for a single leg."""
    d = max(0.0, float(distance_km))
    mins = max(0.0, float(duration_mins))
    night = is_night_hours_ist() if night_override is None else night_override

    if verified_fare_inr is not None and verified_fare_inr > 0:
        return {
            "leg_number": leg_number,
            "mode": mode,
            "mode_label": _mode_label(mode, d),
            "from_name": from_name,
            "to_name": to_name,
            "distance_km": round(d, 2),
            "duration_mins": round(mins, 1),
            "base_fare_inr": int(verified_fare_inr),
            "distance_charge_inr": 0,
            "extra_charges_inr": 0,
            "subtotal_inr": int(verified_fare_inr),
            "rate_card_note": "Verified operator/corridor tariff.",
            "is_verified": True,
        }

    if mode == "walk":
        return {
            "leg_number": leg_number,
            "mode": "walk",
            "mode_label": "Walking",
            "from_name": from_name,
            "to_name": to_name,
            "distance_km": round(d, 2),
            "duration_mins": round(mins or (d / 4.5 * 60.0), 1),
            "base_fare_inr": 0,
            "distance_charge_inr": 0,
            "extra_charges_inr": 0,
            "subtotal_inr": 0,
            "rate_card_note": "Pedestrian access (₹0).",
            "is_verified": False,
        }

    if mode in ("rtc_bus", "bus"):
        is_express = d > 25.0
        base = 10.0
        billable_km = max(0.0, d - 5.0)
        rate = 1.75 if is_express else 1.35
        dist_charge = billable_km * rate
        extra = 10.0 if (is_express and d > 40.0) else 0.0
        subtotal = max(10, int(round(base + dist_charge + extra)))
        service_type = "Express" if is_express else "Ordinary / Palle Velugu"
        note = f"APSRTC {service_type}: ₹10 min (first 5 km) + ₹{rate:.2f}/km"
        if extra > 0:
            note += f" + ₹{int(extra)} express/toll surcharge (>40 km)"
        return {
            "leg_number": leg_number,
            "mode": "rtc_bus",
            "mode_label": f"RTC {service_type} Bus",
            "from_name": from_name,
            "to_name": to_name,
            "distance_km": round(d, 2),
            "duration_mins": round(mins, 1),
            "base_fare_inr": int(base),
            "distance_charge_inr": int(round(dist_charge)),
            "extra_charges_inr": int(extra),
            "subtotal_inr": subtotal,
            "rate_card_note": note,
            "is_verified": False,
        }

    if mode == "shared_auto":
        base = 10.0
        if d <= 3.0:
            dist_charge = 0.0
        elif d <= 15.0:
            dist_charge = (d - 3.0) * 2.20
        else:
            dist_charge = (12.0 * 2.20) + ((d - 15.0) * 2.50)
        subtotal = max(10, _round_nearest_5(base + dist_charge))
        return {
            "leg_number": leg_number,
            "mode": "shared_auto",
            "mode_label": "7-Seater Shared Auto",
            "from_name": from_name,
            "to_name": to_name,
            "distance_km": round(d, 2),
            "duration_mins": round(mins, 1),
            "base_fare_inr": int(base),
            "distance_charge_inr": max(0, subtotal - int(base)),
            "extra_charges_inr": 0,
            "subtotal_inr": subtotal,
            "rate_card_note": "Shared Auto: ₹10 min (up to 3 km) + ₹2.20/km (3–15 km) / ₹2.50/km (>15 km), ₹5 slab",
            "is_verified": False,
        }

    if mode == "private_auto":
        base = 30.0
        billable_km = max(0.0, d - 2.0)
        dist_charge = billable_km * 15.0
        # Estimate traffic waiting time (~25% of trip duration, capped at 25 mins) at ₹1.50/min
        est_wait_mins = min(25.0, round(mins * 0.25, 1)) if mins > 0 else min(20.0, round(d * 0.4, 1))
        wait_charge = est_wait_mins * 1.50
        raw_sub = base + dist_charge + wait_charge
        night_charge = (raw_sub * 0.25) if night else 0.0
        extra = wait_charge + night_charge
        subtotal = max(30, int(round(raw_sub + night_charge)))
        note = f"Private Auto: ₹30 (first 2 km) + ₹15/km + ₹1.50/min traffic wait (~{int(round(est_wait_mins))} min)"
        if night:
            note += " + 25% night surcharge (22:00–05:00 IST)"
        return {
            "leg_number": leg_number,
            "mode": "private_auto",
            "mode_label": "Private Auto-Rickshaw",
            "from_name": from_name,
            "to_name": to_name,
            "distance_km": round(d, 2),
            "duration_mins": round(mins, 1),
            "base_fare_inr": int(base),
            "distance_charge_inr": int(round(dist_charge)),
            "extra_charges_inr": int(round(extra)),
            "subtotal_inr": subtotal,
            "rate_card_note": note,
            "is_verified": False,
        }

    # cab_taxi / direct_road
    base = 120.0
    if d <= 4.0:
        dist_charge = 0.0
    elif d <= 50.0:
        dist_charge = (d - 4.0) * 16.0
    else:
        dist_charge = (46.0 * 16.0) + ((d - 50.0) * 14.0)
    driver_allowance = 250.0 if d > 80.0 else 0.0
    subtotal = max(120, int(round(base + dist_charge + driver_allowance)))
    note = "Tourist Cab / Sedan: ₹120 (first 4 km) + ₹16/km (4–50 km) / ₹14/km (>50 km)"
    if driver_allowance > 0:
        note += " + ₹250 outstation driver allowance (>80 km)"
    return {
        "leg_number": leg_number,
        "mode": "cab_taxi",
        "mode_label": "Tourist Cab / Taxi",
        "from_name": from_name,
        "to_name": to_name,
        "distance_km": round(d, 2),
        "duration_mins": round(mins, 1),
        "base_fare_inr": int(base),
        "distance_charge_inr": int(round(dist_charge)),
        "extra_charges_inr": int(driver_allowance),
        "subtotal_inr": subtotal,
        "rate_card_note": note,
        "is_verified": False,
    }


def _mode_label(mode: str, distance_km: float = 0.0) -> str:
    if mode in ("rtc_bus", "bus"):
        return "RTC Express Bus" if distance_km > 25.0 else "RTC Ordinary Bus"
    if mode == "shared_auto":
        return "7-Seater Shared Auto"
    if mode == "private_auto":
        return "Private Auto-Rickshaw"
    if mode in ("cab_taxi", "direct_road"):
        return "Tourist Cab / Taxi"
    if mode == "walk":
        return "Walking"
    return mode.replace("_", " ").title()


def build_fare_breakdown(legs: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-leg fare breakdowns into the standard route fare_breakdown payload."""
    legs_breakdown: list[dict[str, Any]] = []
    total = 0
    all_verified = bool(legs)

    for idx, leg in enumerate(legs, start=1):
        mode = leg.get("mode", "rtc_bus")
        dist_km = float(leg.get("distance_km") or 0.0)
        dur_mins = float(leg.get("duration_mins") or 0.0)
        from_name = (leg.get("from") or {}).get("name", "")
        to_name = (leg.get("to") or {}).get("name", "")
        verified_fare = int(leg["fare_inr"]) if leg.get("verified") and leg.get("fare_inr") is not None else None

        bd = calculate_leg_fare(
            mode=mode,
            distance_km=dist_km,
            duration_mins=dur_mins,
            from_name=from_name,
            to_name=to_name,
            leg_number=idx,
            verified_fare_inr=verified_fare,
        )
        if not bd["is_verified"]:
            all_verified = False
        leg["fare_inr"] = bd["subtotal_inr"]
        leg["is_estimated"] = not bd["is_verified"]
        legs_breakdown.append(bd)
        total += bd["subtotal_inr"]

    return {
        "total_estimated_fare_inr": total,
        "fare_type": "operator_verified" if all_verified else "system_estimated_distance_based",
        "pricing_disclaimer": PRICING_DISCLAIMER,
        "legs_breakdown": legs_breakdown,
    }
