"""Fuzzy landmark, village, and bus-stop matching using RapidFuzz."""

from __future__ import annotations

from rapidfuzz import fuzz

from app.models.transport import GeoLocation


class LandmarkMatcher:
    """Ranks candidate GeoLocations against a caller's spoken landmark description."""

    @staticmethod
    def score_location(query: str, location: GeoLocation) -> float:
        q = query.strip().lower()
        if not q:
            return 0.0

        terms = [
            location.name,
            location.mandal or "",
            location.district or "",
            *location.aliases,
        ]
        best = 0.0
        for raw_term in terms:
            term = raw_term.strip().lower()
            if not term:
                continue
            if q == term:
                return 100.0
            if q in term and len(q) >= 4:
                best = max(best, 92.0)
            ratio = fuzz.WRatio(q, term)
            best = max(best, float(ratio))
        return best

    def rank_matches(
        self, query: str, candidates: list[GeoLocation], min_score: float = 65.0
    ) -> list[tuple[float, GeoLocation]]:
        scored: list[tuple[float, GeoLocation]] = []
        for loc in candidates:
            score = self.score_location(query, loc)
            if score >= min_score:
                scored.append((score, loc))
        scored.sort(key=lambda item: item[0], reverse=True)
        return scored
