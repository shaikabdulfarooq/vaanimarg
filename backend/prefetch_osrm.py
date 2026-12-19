import json
import time
import requests

# Public OSRM endpoints (car/driving and foot/walking)
OSRM_ENDPOINTS = {
    "rtc_bus": "https://routing.openstreetmap.de/routed-car/route/v1/driving",
    "shared_auto": "https://routing.openstreetmap.de/routed-car/route/v1/driving",
    "walk": "https://routing.openstreetmap.de/routed-foot/route/v1/foot",
}

def fetch_osrm_polyline(lat1, lon1, lat2, lon2, mode):
    base_url = OSRM_ENDPOINTS.get(mode, OSRM_ENDPOINTS["rtc_bus"])
    url = f"{base_url}/{lon1},{lat1};{lon2},{lat2}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") == "Ok" and data.get("routes"):
            # GeoJSON returns [lon, lat]; flip to [lat, lon] for Leaflet
            geojson_coords = data["routes"][0]["geometry"]["coordinates"]
            leaflet_coords = [[lat, lon] for lon, lat in geojson_coords]
            distance_km = round(data["routes"][0]["distance"] / 1000, 2)
            return leaflet_coords, distance_km
    except Exception as e:
        print(f"  [WARN] OSRM failed ({e}); falling back to straight segment.")

    return [[lat1, lon1], [lat2, lon2]], None


def enrich_corridor(input_path="corridor_data.json", output_path="corridor_data_enriched.json", add_reverse=True):
    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    nodes = {n["id"]: n for n in data["nodes"]}
    enriched_edges = []

    for edge in data["edges"]:
        u = nodes[edge["from"]]
        v = nodes[edge["to"]]
        print(f"Fetching {edge['mode']}: {u['name']} -> {v['name']}...")

        polyline, dist_km = fetch_osrm_polyline(u["lat"], u["lon"], v["lat"], v["lon"], edge["mode"])
        edge["polyline"] = polyline
        if dist_km is not None:
            edge["distance_km"] = dist_km
        enriched_edges.append(edge)

        # Optional: automatically create return-trip edges (Aditya -> Rajahmundry)
        if add_reverse:
            rev_edge = edge.copy()
            rev_edge["from"] = edge["to"]
            rev_edge["to"] = edge["from"]
            rev_edge["polyline"] = list(reversed(polyline))
            enriched_edges.append(rev_edge)

        time.sleep(1.0)  # Respect public OSRM server rate limits

    data["edges"] = enriched_edges
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"\nSaved {len(enriched_edges)} enriched edges to {output_path}")


if __name__ == "__main__":
    enrich_corridor()