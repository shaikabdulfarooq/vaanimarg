"""Fare calculation strictly from verified Geographical API / dataset values."""

from __future__ import annotations

from typing import Optional

from app.models.transport import RouteOption, TransportLeg


class FareCalculator:
    """Computes total fares honestly without ever inventing missing prices."""

    @staticmethod
    def summarize_fares(legs: list[TransportLeg]) -> tuple[Optional[float], str]:
        if not legs:
            return None, "unavailable"

        known_fares = [
            leg.fare_inr for leg in legs if leg.fare_available and leg.fare_inr is not None
        ]
        if not known_fares:
            return None, "unavailable"

        total = round(sum(known_fares), 2)
        if len(known_fares) < len(legs):
            return total, "partial"
        return total, "available"

    def enrich_route_option(self, option: RouteOption) -> RouteOption:
        total, status = self.summarize_fares(option.legs)
        return option.model_copy(
            update={"total_fare_inr": total, "fare_status": status}
        )
