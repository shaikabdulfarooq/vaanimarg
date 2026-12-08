# VaaniMarg — `data/india_master/` Dataset Report

Generated: `2026-12-06 11:50 UTC`

## Output Files

| File | Size | Description |
| --- | --- | --- |
| `india_places.db` | 156.04 MB | SQLite + FTS5 (`places_fts`) + spatial index (`idx_lat_lon`) with **688,974** places |
| `railways_india.json` | 1.62 MB | Cleaned Indian Railways stations & codes (DataMeet) |
| `apsrtc_corridor.json` | 412.75 KB | East & West Godavari APSRTC stops & routes slice (GTFS) |
| `pincodes_india.csv` | 7.93 MB | Normalized All-India PIN codes with lat/lon |

## Row Counts by Category

| Category | Row Count |
| --- | ---: |
| `village` | 180,627 |
| `locality` | 159,270 |
| `hamlet` | 97,170 |
| `hospital` | 76,473 |
| `temple` | 54,082 |
| `bus_stop` | 37,344 |
| `atm` | 34,109 |
| `railway_station` | 17,615 |
| `college` | 9,954 |
| `suburb` | 7,198 |
| `marketplace` | 5,265 |
| `bus_station` | 4,921 |
| `town` | 4,372 |
| `city` | 574 |

## Row Counts by Source

| Source | Row Count |
| --- | ---: |
| `osm_geofabrik` | 515,747 |
| `geonames_pincode` | 153,505 |
| `apsrtc_gtfs` | 11,052 |
| `datameet_railways` | 8,670 |

## Sample Query Benchmarks

| Query | Scope | Latency (ms) | Top Match |
| --- | --- | ---: | --- |
| `Surampalem` | Rural / Local (AP) | 1.50 ms | Surampalem (village, 17.022877, 80.802005, osm_geofabrik) |
| `Polavaram` | Rural / Local (AP) | 0.15 ms | Polavaram (village, 16.450271, 81.757932, osm_geofabrik) |
| `Samalkot` | Rural / Local (AP) | 0.07 ms | Samalkot Junction (railway_station, 17.045316, 82.168989, osm_geofabrik) |
| `Peddapuram` | Rural / Local (AP) | 0.08 ms | Peddapuram (village, 17.098851, 81.571505, osm_geofabrik) |
| `Secunderabad` | Pan-India | 0.11 ms | Secunderabad centre Mall (marketplace, 17.481036, 78.535228, osm_geofabrik) |
| `Varanasi` | Pan-India | 0.49 ms | Varanasi (suburb, 18.855059, 83.869953, osm_geofabrik) |
| `Coimbatore` | Pan-India | 0.82 ms | Coimbatore North (railway_station, 11.020223, 76.954615, osm_geofabrik) |

- Spatial bounding-box query (`idx_lat_lon`, ~5.5 km around Surampalem): **0.15 ms** (61 nearby places).

<!-- RTC_SECTION_START -->

## All-India RTC Bus Networks (India_GTFS)

- **Agencies ingested:** 101
- **Total RTC routes:** 68,081
- **Total GTFS bus stops:** 176,154

### Cross-State Query Benchmarks (FTS5)

| Query | Stop hits | Stop latency | Route hits | Route latency |
| --- | ---: | ---: | ---: | ---: |
| `Polavaram` | 43 | 0.27 ms | 5 | 0.14 ms |
| `Vijayawada` | 43 | 0.21 ms | 406 | 0.11 ms |
| `Bengaluru` | 1,506 | 0.21 ms | 458 | 0.10 ms |
| `Pune` | 1,923 | 0.28 ms | 789 | 0.12 ms |
| `Delhi` | 8,278 | 0.70 ms | 2,798 | 0.24 ms |

### Top RTC Agencies by Routes

| Agency | State | Routes |
| --- | --- | ---: |
| `KSRTC` | Kerala | 15,845 |
| `TGSRTC` | Telangana | 8,912 |
| `UPSRTC` | Uttar Pradesh | 7,232 |
| `APSRTC` | Andhra Pradesh | 5,426 |
| `BMTC` | Karnataka | 5,359 |
| `MSRTC` | Maharashtra | 2,800 |
| `GSRTC` | Gujarat | 2,258 |
| `RSRTC` | Rajasthan | 1,964 |
| `DTC` | Delhi | 1,619 |
| `MTC` | Tamil Nadu | 1,135 |
| `KMRL` | Kerala | 999 |
| `BES` | Maharashtra | 937 |
| `D` | Delhi | 935 |
| `NMPL` | Maharashtra | 900 |
| `RBK` | West Bengal | 885 |
| `WBTC` | West Bengal | 805 |
| `AM` | Gujarat | 804 |
| `PMPML` | Maharashtra | 689 |
| `ASTC` | Assam | 648 |
| `HDRTSC` | Karnataka | 632 |

Agency summary JSON: `india_rtc_agencies.json`.

<!-- RTC_SECTION_END -->

<!-- FEEDER_SECTION_START -->

## Auto Stands & Last-Mile Feeder Links

- **Auto/taxi stands (`auto_stand`):** 2,217 (2,217 from OSM PBF)
- **Feeder links:** 191,803
- **Places total:** 867,345
- **Feeder distance:** 7.2 km avg (range 2.0–15.0 km)
- **Assumptions:** shared auto @ 25 km/h, default cutoff 19:30, `verified=0`, `is_estimated=1`

### Fare Distribution

| Fare | Links |
| ---: | ---: |
| ₹10 | 47,503 |
| ₹15 | 70,173 |
| ₹20 | 47,126 |
| ₹30 | 27,001 |

### Links by Target Type

| Target | Links |
| --- | ---: |
| `railway_station` | 104,752 |
| `bus_station` | 75,180 |
| `auto_stand` | 11,871 |

<!-- FEEDER_SECTION_END -->
