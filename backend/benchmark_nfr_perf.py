import time
from fastapi.testclient import TestClient
from main import app
from r3_offline import build_offline_bundle
from router import CorridorRouter

client = TestClient(app)


def run_perf():
    # 1. Online route latency (< 3.0s)
    t0 = time.perf_counter()
    res = client.get("/route?origin=rjy_rtc&dest=aditya_uni")
    online_route_s = time.perf_counter() - t0
    assert res.status_code == 200

    # 2. Online GTFS next-bus latency (< 3.0s)
    t0 = time.perf_counter()
    res_bus = client.get("/gtfs/next-bus?origin=Rajamahendravaram&dest=Gandepalli")
    online_gtfs_s = time.perf_counter() - t0
    assert res_bus.status_code == 200

    # 3. Offline bundle + local routing latency (< 5.0s)
    t0 = time.perf_counter()
    bundle = build_offline_bundle()
    r = CorridorRouter("corridor_data_enriched.json")
    r.find_route("rajanagaram", "aditya_uni")
    offline_s = time.perf_counter() - t0

    print("\n=== NFR Performance Benchmark ===")
    print(f"Online /route latency       : {online_route_s:.3f}s (Target < 3.0s) -> {'PASS' if online_route_s < 3 else 'FAIL'}")
    print(f"Online /gtfs/next-bus       : {online_gtfs_s:.3f}s (Target < 3.0s) -> {'PASS' if online_gtfs_s < 3 else 'FAIL'}")
    print(f"Offline bundle + route      : {offline_s:.3f}s (Target < 5.0s) -> {'PASS' if offline_s < 5 else 'FAIL'}")
    print(f"Offline bundle routes       : {bundle['gtfs_route_count']}")


if __name__ == "__main__":
    run_perf()