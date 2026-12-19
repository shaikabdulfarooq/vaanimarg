# R2 APSRTC ETA Accuracy Report (HWA26-L43L)

- **Method:** Leave-one-out empirical GTFS stop-pair duration estimator (East Godavari APSRTC GTFS)
- **Within ±5 Minutes:** **8/10** (Target: >= 8/10)
- **Mean Absolute Error (MAE):** **5.4 minutes**
- **Verdict:** **PASS (>= 8/10 within ±5 min)**

| # | Route | Stop Pair | Actual (min) | Predicted ETA (min) | Abs Error (min) | Result |
|---|---|---|---:|---:|---:|---|
| 1 | `9505` | Rajanagaram -> Rajamahendravaram | 35 | 33 | ±2 | PASS |
| 2 | `9505` | Rajamahendravaram -> Rajanagaram | 20 | 33 | ±13 | FAIL |
| 3 | `B001` | Kakinada -> Peddapuram | 40 | 45.0 | ±5.0 | PASS |
| 4 | `B001` | Peddapuram -> Kakinada | 40 | 45 | ±5 | PASS |
| 5 | `B001` | Kakinada -> Peddapuram | 40 | 45.0 | ±5.0 | PASS |
| 6 | `B001` | Rajamahendravaram -> Peddapuram | 60 | 74 | ±14 | FAIL |
| 7 | `B001` | Kakinada -> Peddapuram | 45 | 45.0 | ±0.0 | PASS |
| 8 | `B001` | Peddapuram -> Kakinada | 40 | 45 | ±5 | PASS |
| 9 | `B001` | Kakinada -> Peddapuram | 45 | 45.0 | ±0.0 | PASS |
| 10 | `B001` | Peddapuram -> Kakinada | 40 | 45 | ±5 | PASS |