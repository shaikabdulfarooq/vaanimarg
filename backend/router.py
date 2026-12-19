import json
import networkx as nx

MODE_PENALTY = {
    "rtc_bus": 1.0,
    "shared_auto": 1.25,  # Slight preference for RTC bus on long stretches
    "walk": 1.8           # Penalize long walks
}

class CorridorRouter:
    def __init__(self, json_path: str):
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.nodes = {n["id"]: n for n in data["nodes"]}
        self.graph = nx.DiGraph()

        for n in data["nodes"]:
            self.graph.add_node(n["id"], **n)

        for e in data["edges"]:
            weight = e["time_min"] * MODE_PENALTY.get(e["mode"], 1.0)
            self.graph.add_edge(e["from"], e["to"], weight=weight, **e)

    def find_route(self, origin_id: str, dest_id: str):
        path = nx.shortest_path(self.graph, source=origin_id, target=dest_id, weight="weight")

        legs = []
        for i in range(len(path) - 1):
            u, v = path[i], path[i + 1]
            edge = self.graph[u][v]

            edge_poly = edge.get("polyline", [
                [self.nodes[u]["lat"], self.nodes[u]["lon"]],
                [self.nodes[v]["lat"], self.nodes[v]["lon"]],
            ])

            # Merge consecutive edges of the same mode & route_label
            if legs and legs[-1]["mode"] == edge["mode"] and legs[-1]["route_label"] == edge["route_label"]:
                legs[-1]["to"] = self.nodes[v]["name"]
                legs[-1]["stops"].append(self.nodes[v]["name"])
                # Skip index 0 on merge to avoid duplicating the shared stop coordinate
                legs[-1]["coords"].extend(edge_poly[1:])
                legs[-1]["time_min"] += edge["time_min"]
                legs[-1]["fare_inr"] += edge["fare_inr"]
            else:
                legs.append({
                    "mode": edge["mode"],
                    "route_label": edge["route_label"],
                    "from": self.nodes[u]["name"],
                    "to": self.nodes[v]["name"],
                    "stops": [self.nodes[u]["name"], self.nodes[v]["name"]],
                    "coords": list(edge_poly),
                    "time_min": edge["time_min"],
                    "fare_inr": edge["fare_inr"],
                })

        return {
            "total_time_min": sum(leg["time_min"] for leg in legs),
            "total_fare_inr": sum(leg["fare_inr"] for leg in legs),
            "legs": legs
        }


if __name__ == "__main__":
    router = CorridorRouter("corridor_data.json")
    result = router.find_route("rjy_rtc", "aditya_uni")
    print(json.dumps(result, indent=2))