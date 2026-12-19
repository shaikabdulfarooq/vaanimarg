"""Route & transfer calculation using the Geographical API and NetworkX."""

from __future__ import annotations

from typing import Optional

import networkx as nx

from app.automation.fare_calculator import FareCalculator
from app.automation.location_finder import LocationFinder
from app.models.transport import (
    GeoLocation,
    RouteOption,
    RoutePlanResponse,
    TransportLeg,
)
from app.services.geographical_api import GeographicalAPIService, get_geographical_api_service


class RouteFinder:
    """Calculates public transport routes and bus/shared-auto transfers."""

    def __init__(
        self,
        geo_service: Optional[GeographicalAPIService] = None,
        location_finder: Optional[LocationFinder] = None,
        fare_calculator: Optional[FareCalculator] = None,
    ) -> None:
        self._geo = geo_service or get_geographical_api_service()
        self._location_finder = location_finder or LocationFinder(self._geo)
        self._fare_calculator = fare_calculator or FareCalculator()

    def _build_graph(self, preferred_transport: str) -> nx.DiGraph:
        graph = nx.DiGraph()
        edges = self._geo.get_transit_edges()
        for edge in edges:
            mode = edge.get("mode", "bus")
            base_duration = float(edge.get("duration_minutes") or 15.0)
            # Apply soft preference weight so preferred mode wins when alternatives exist
            weight = base_duration
            if preferred_transport in {"bus", "shared_auto"} and mode != preferred_transport:
                weight += 12.0

            graph.add_edge(
                edge["from_id"],
                edge["to_id"],
                weight=weight,
                edge_data=edge,
            )
        return graph

    def _route_via_networkx(
        self,
        origin: GeoLocation,
        destination: GeoLocation,
        preferred_transport: str,
    ) -> list[RouteOption]:
        graph = self._build_graph(preferred_transport)
        if origin.location_id not in graph or destination.location_id not in graph:
            return []

        try:
            node_path = nx.shortest_path(
                graph,
                source=origin.location_id,
                target=destination.location_id,
                weight="weight",
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

        legs: list[TransportLeg] = []
        transfer_points: list[str] = []
        total_duration = 0

        for idx in range(len(node_path) - 1):
            u, v = node_path[idx], node_path[idx + 1]
            edge = graph[u][v]["edge_data"]
            from_loc = self._geo.get_location_by_id(u)
            to_loc = self._geo.get_location_by_id(v)
            from_name = from_loc.name if from_loc else u
            to_name = to_loc.name if to_loc else v

            if idx > 0:
                transfer_points.append(from_name)

            dur = edge.get("duration_minutes")
            if isinstance(dur, int):
                total_duration += dur

            legs.append(
                TransportLeg(
                    mode=edge.get("mode", "bus"),
                    from_stop=from_name,
                    to_stop=to_name,
                    route_name=edge.get("route_name"),
                    duration_minutes=dur,
                    distance_km=edge.get("distance_km"),
                    fare_inr=edge.get("fare_inr"),
                    fare_available=bool(edge.get("fare_available", False)),
                    timing_note=edge.get("timing_note"),
                )
            )

        step_descriptions = [
            f"Take {leg.mode.replace('_', ' ')} from {leg.from_stop} to {leg.to_stop}"
            for leg in legs
        ]
        raw_option = RouteOption(
            option_id=f"nx_{origin.location_id}_{destination.location_id}",
            summary=". ".join(step_descriptions) + ".",
            legs=legs,
            total_duration_minutes=total_duration or None,
            transfer_points=transfer_points,
            source="mock_dev_dataset" if origin.is_mock_data else "networkx_verified_graph",
            is_mock_data=origin.is_mock_data or destination.is_mock_data,
        )
        return [self._fare_calculator.enrich_route_option(raw_option)]

    def find_routes(
        self,
        origin_query: str,
        destination_query: str,
        preferred_transport: str = "easiest",
        origin_gps: Optional[tuple[float, float]] = None,
        language_code: str = "te",
    ) -> RoutePlanResponse:
        """Resolve origin/destination and return verified routes and fares."""
        try:
            origin_loc: Optional[GeoLocation] = None
            if origin_gps and not origin_query.strip():
                gps_stops = self._location_finder.resolve_gps_stops(
                    origin_gps[0], origin_gps[1]
                )
                if gps_stops:
                    origin_loc = gps_stops[0]

            origin_unresolved_msg: Optional[str] = None
            dest_unresolved_msg: Optional[str] = None

            if origin_loc is None:
                origin_match = self._location_finder.resolve_spoken_location(origin_query)
                if origin_match.matched and origin_match.selected_location is not None:
                    origin_loc = origin_match.selected_location
                elif not self._geo.is_live_configured:
                    return RoutePlanResponse(
                        found=False,
                        preferred_transport=preferred_transport,
                        explanation_text=origin_match.message,
                        is_mock_data=origin_match.is_mock_data,
                        error="Origin location needs clarification or was not found.",
                    )
                else:
                    origin_unresolved_msg = origin_match.message

            dest_loc: Optional[GeoLocation] = None
            dest_match = self._location_finder.resolve_spoken_location(destination_query)
            if dest_match.matched and dest_match.selected_location is not None:
                dest_loc = dest_match.selected_location
            elif not self._geo.is_live_configured:
                return RoutePlanResponse(
                    found=False,
                    origin=origin_loc,
                    preferred_transport=preferred_transport,
                    explanation_text=dest_match.message,
                    is_mock_data=dest_match.is_mock_data,
                    error="Destination location needs clarification or was not found.",
                )
            else:
                dest_unresolved_msg = dest_match.message

            # 1. Try direct routes from the live Geographical API (`POST /api/navigate`)
            options = self._geo.get_direct_routes(
                origin_id=origin_loc.location_id if origin_loc else origin_query,
                destination_id=dest_loc.location_id if dest_loc else destination_query,
                preferred_transport=preferred_transport,
                origin_name=origin_loc.name if origin_loc else origin_query,
                destination_name=dest_loc.name if dest_loc else destination_query,
                language=language_code,
            )
            options = [
                self._fare_calculator.enrich_route_option(opt)
                if opt.legs
                else opt
                for opt in options
            ]

            if not options and (origin_loc is None or dest_loc is None):
                return RoutePlanResponse(
                    found=False,
                    origin=origin_loc,
                    destination=dest_loc,
                    preferred_transport=preferred_transport,
                    explanation_text=origin_unresolved_msg or dest_unresolved_msg or "Location could not be resolved.",
                    is_mock_data=False,
                    error="Origin or destination could not be resolved.",
                )

            # 2. Fall back to NetworkX multi-hop routing over verified graph edges (dev mock)
            if not options and origin_loc is not None and dest_loc is not None:
                options = self._route_via_networkx(
                    origin=origin_loc,
                    destination=dest_loc,
                    preferred_transport=preferred_transport,
                )
        except ValueError as exc:
            return RoutePlanResponse(
                found=False,
                preferred_transport=preferred_transport,
                explanation_text=str(exc),
                is_mock_data=False,
                error=str(exc),
            )
        except Exception as exc:
            return RoutePlanResponse(
                found=False,
                preferred_transport=preferred_transport,
                explanation_text=(
                    "Unable to fetch verified routes from the Geographical API right now. "
                    "Please check API credentials or try again later."
                ),
                is_mock_data=False,
                error=f"Geographical API error: {exc}",
            )

        if not options:
            return RoutePlanResponse(
                found=False,
                origin=origin_loc,
                destination=dest_loc,
                preferred_transport=preferred_transport,
                explanation_text=(
                    f"Sorry, no verified public transport route is currently available "
                    f"between {origin_loc.name} and {dest_loc.name}. "
                    "I can connect you to a human support agent for further help."
                ),
                is_mock_data=origin_loc.is_mock_data or dest_loc.is_mock_data,
                error="No route found between verified stops.",
            )

        best = options[0]
        return RoutePlanResponse(
            found=True,
            origin=origin_loc,
            destination=dest_loc,
            preferred_transport=preferred_transport,
            options=options,
            best_option=best,
            explanation_text=best.summary,
            is_mock_data=best.is_mock_data,
        )
