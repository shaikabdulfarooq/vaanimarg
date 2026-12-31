<div align="center">

<h1>VaaniMarg</h1>

<h3>Your Journey. Your Language. Your Route.</h3>

A voice-first, vernacular navigation platform designed for public transport and last-mile connectivity in Tier-2, Tier-3 and rural India.

[![Live Website](https://img.shields.io/badge/Live_Website-VaaniMarg-000000?style=for-the-badge&logo=googlechrome&logoColor=white)](https://vaanimarg-frontend.vercel.app)

</div>

---

## About VaaniMarg

VaaniMarg is an AI-assisted navigation platform built to make everyday travel easier for students, commuters, tourists and people living in smaller towns and rural communities.

It brings together local bus routes, auto-rickshaw connections, railway station discovery, landmarks, estimated travel costs and multilingual voice guidance in a single interactive map.

Unlike navigation experiences focused primarily on private vehicles and major cities, VaaniMarg places special emphasis on regional public transport, first-mile and last-mile connections, and travel in the user's preferred language.

## How VaaniMarg Works

```text
          Open VaaniMarg
                 |
                 v
       Search or Speak a Query
                 |
                 v
       Select Origin and Destination
                 |
                 v
          Choose Travel Mode
                 |
                 v
        Analyze Available Routes
                 |
                 v
     Estimate Fare, Distance and Time
                 |
                 v
        Display Route on the Map
                 |
                 v
       Start GPS / Voice Guidance
                 |
                 v
           Arrival Notification
```

---

## 1. Explore the Interactive Map

The homepage provides a map-based interface for discovering destinations, nearby services and transport infrastructure.

Users can search for:

- Bus stops and bus stations
- Auto-rickshaw stands
- Railway stations
- Villages, towns and cities
- Colleges and educational institutions
- Hospitals and medical facilities
- Markets and local landmarks

Category filters help users focus on the places relevant to their journey.

Users can select map markers to explore available location details, nearby facilities, distances, connecting routes and other information supported by the data source.

## 2. Search and Plan a Journey

Planning a journey involves a few simple steps:

1. Open the Directions panel.
2. Enter a starting point or use your current GPS location.
3. Search for and select a destination.
4. Choose the preferred travel mode.
5. Select **Get Directions** to view the available route information.

VaaniMarg displays the route on the map with estimated travel time, distance, fare information where applicable, and available journey instructions.

### Supported Travel Modes

| Mode | Purpose |
| --- | --- |
| Bus + Auto | Public transport with last-mile connections where available. |
| Private Auto | Travel using a private auto-rickshaw. |
| Cab | Taxi or cab route planning. |
| Car | Road directions for private vehicles. |
| Bike | Two-wheeler route planning. |
| Walking | Pedestrian directions. |

## 3. Multimodal Public Transport

VaaniMarg is designed to support journeys that require multiple transport connections, particularly when a destination cannot be reached directly by bus.

```text
     Starting Point
            |
            v
    Auto / Walking Connector
            |
            v
     Bus Stop or Transit Hub
            |
            v
        Bus Journey
            |
            v
      Alighting Point
            |
            v
    Auto / Walking Connector
            |
            v
       Final Destination
```

The routing system attempts to match journeys against curated transport routes and available regional datasets. Where verified connections are unavailable, it may provide estimated connectors or road-based alternatives.

## 4. Fare Estimation

The platform estimates travel costs before the journey begins, helping users compare available options and understand potential expenses.

For applicable routes, the fare breakdown can show:

- Estimated RTC bus fares
- Shared auto-rickshaw charges
- Private auto-rickshaw charges
- Cab or taxi charges
- Individual journey-leg costs
- Estimated total fare

Available operator-verified information is distinguished from system-generated estimates.

> Fares, journey durations, service cutoffs and feeder connections may be estimates. Actual fares, service availability and travel times should be confirmed with local operators.

## 5. AI Voice Assistant

**Ask VaaniMarg** allows users to interact with the navigation system using natural-language voice or text queries.

Example queries:

- "How do I travel from Samalkot railway station to Aditya College?"
- "Find the nearest bus stand."
- "Show auto stands near me."
- "How can I reach Rajahmundry from Surampalem?"
- "What is the estimated fare for this journey?"

The assistant can interpret place names, identify travel intent, request clarification, search for relevant destinations, plan routes and explain available transport options.

```text
          Voice or Text Input
                   |
                   v
       Speech / Language Recognition
                   |
                   v
          Travel Intent Detection
                   |
                   v
            Location Resolution
                   |
                   v
       Route and Fare Information
                   |
                   v
       Text Response / Spoken Guidance
```

Voice and conversational features use configured speech and AI providers, with browser-based speech or local processing fallbacks for supported operations.

## 6. Multilingual Navigation

VaaniMarg is designed to reduce language barriers by offering a language selector containing 23 languages, including English and regional Indian languages such as Telugu, Hindi, Tamil, Kannada, Malayalam, Marathi, Bengali, Gujarati and Punjabi.

Depending on the selected language and available providers, users can access localized interface labels, voice input and spoken travel guidance.

Language coverage and speech quality may vary by browser, device and provider configuration.

## 7. GPS Navigation and Arrival Alerts

After calculating a route, users can start navigation to follow their current position along the displayed journey.

With location permission and available GPS data, the website can:

- Track the user's position and route progress
- Provide navigation guidance
- Recalculate supported road routes when the user deviates
- Alert the user when they approach the destination

The arrival-alert logic is designed to trigger within approximately 500 metres of the destination.

## 8. Map Layers and Location Details

VaaniMarg provides additional map views and exploration tools, depending on data availability.

| Feature | Description |
| --- | --- |
| Default Map | Explore roads, local places and public transport locations. |
| Satellite View | View available satellite imagery. |
| Terrain | Explore available terrain information. |
| Street View Photos | Discover available geotagged ground-level images. |
| Traffic Signals | Display mapped traffic signal locations when available. |
| Air Quality | View available air-quality information. |
| Distance Measurement | Measure distances directly on the map. |

Street-level photographs and mapped infrastructure depend on local coverage. Traffic-signal positions do not represent live red or green signal states.

## 9. Offline Assistance

VaaniMarg includes an offline-map and data-caching mechanism designed for areas with unreliable internet connectivity.

Supported offline packs can cache selected map tiles, stop information, route data and voice prompts for later use.

Download and availability depend on the deployed service and region. Live GPS-based rerouting, AI services, external map layers and current transport information may still require internet access.

---

## Community Contributions

VaaniMarg includes a role-based contribution system that allows local knowledge to improve map and transport data.

| Role | Responsibilities |
| --- | --- |
| Traveller | Explore the map, search destinations, plan journeys and use personal travel features. |
| Contributor | Submit supported local map corrections and road or transport reports after approval. |
| Administrator | Review contributor applications, evaluate reports and maintain moderation records. |

Contributors can report missing auto stands, map corrections, new road suggestions, damaged roads, potholes, roadblocks and diversions.

```text
       Traveller Account
              |
              v
     Contributor Application
              |
              v
         Admin Review
              |
              v
     Approved Contributor
              |
              v
       Submit Local Report
              |
              v
        Review Decision
              |
              v
    Approved / Rejected / Flagged
```

The review workflow helps distinguish community submissions from accepted information rather than treating every new submission as verified transport data.

---

## Regional Focus and Data Coverage

VaaniMarg has an initial focus on the Andhra Pradesh corridor around Rajahmundry, Samalkot, Kakinada, Peddapuram and Surampalem, with broader India-wide search and data integration designed into the platform.

The repository's [dataset report](data/india_master/README_DATA.md) documents an India-wide data ingestion pipeline, including:

| Dataset | Reported Size |
| --- | ---: |
| RTC agencies | 101 |
| RTC routes | 68,081 |
| GTFS bus stops | 176,154 |
| Auto/taxi stands | 2,217 |
| Estimated feeder links | 191,803 |

These are ingestion-report figures, not a guarantee that every record is bundled, deployed, current or reachable through the public website.

---

## Problems VaaniMarg Addresses

| Common Travel Challenge | VaaniMarg's Approach |
| --- | --- |
| Difficulty finding rural bus stops | Local place and transport discovery |
| Missing last-mile connections | Bus and auto feeder planning |
| Language barriers | Regional-language interface and voice assistance |
| Uncertain travel costs | Transparent fare estimates |
| Missing local landmarks | Map search and community contributions |
| Weak connectivity | Selected offline map and data caching |
| Unfamiliar drop-off locations | GPS guidance and arrival alerts |

## Key Features

- Voice-first regional-language navigation
- Interactive maps and location discovery
- Six travel modes and multimodal transit planning
- Fare, travel-time and distance estimates
- GPS-based navigation and arrival alerts
- Map layers, location details and street-level imagery
- Offline-map caching
- Saved routes, recent searches and account features
- Community reporting and administrative review

---

## Explore VaaniMarg

[Open the live website](https://vaanimarg-frontend.vercel.app)

[View the GitHub repository](https://github.com/shaikabdulfarooq/vaanimarg)

<div align="center">

<h2>VaaniMarg</h2>

<strong>Making navigation more accessible, one journey at a time.</strong>

<br/>

Developed by <a href="https://github.com/shaikabdulfarooq">Shaik Abdul Farooq</a>

</div>
