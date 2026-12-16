# Spotter — Weather-Aware Truck Routing

A full-stack **React + TypeScript + Django REST Framework** web application that helps truck drivers and dispatchers select the safest highway route based on **real-time hourly weather forecasts, load weight escalation rules, and travel time**.

Zero paid API keys are required out of the box — the backend integrates with **OSRM** (routing), **Open-Meteo** (batched hourly weather forecasts), and **Photon / Nominatim** (geocoding & autocomplete), paired with a GPU-accelerated **MapLibre GL JS** map and 60fps **0–48 hour corridor weather heatmap**.

---

## Core Capabilities

- **3 Distinct Highway Route Options**: Queries OSRM with `alternatives=3` and automatically generates perpendicular corridor via-waypoint alternatives in parallel whenever fewer than 3 distinct highway routes are returned.
- **ETA-Synced Checkpoint Sampling (10 / 25 / 50 miles)**: Uses Haversine geodesic interpolation along route geometry and piecewise-linear OSRM step timing to compute the truck's exact **estimated arrival time (ETA)** at every checkpoint, then interpolates hourly weather at that exact timestamp.
- **Exact Risk & Load Weight Engine**:
  - Classifies Wind (`mph`), Rain (`in/hr`), and Snow (`in/hr`) into `Low`, `Moderate`, `High`, `Severe`, and `No Travel`.
  - Applies heavy-load wind escalation rules (`>30,000 lb` and `>40,000 lb`) and flags escalated checkpoints clearly in the UI and map popups.
- **Multi-Criteria Route Recommendation**:
  1. Avoids **No Travel** miles first (with explicit alert banner if all routes contain No Travel zones)
  2. Fewest **Severe** miles
  3. Fewest **High** miles
  4. Lowest distance-weighted **average risk**
  5. Shortest **travel time**
- **60fps WebGL Map & 0–48h Corridor Heatmap**:
  - Pre-fetches the entire 49-hour (`T+0h` to `T+48h`) weather grid along the trip corridor in parallel batched Open-Meteo calls.
  - Scrubbing the 0–48h slider or animating playback updates the MapLibre WebGL heatmap in memory with **zero additional API calls**, while showing the truck's interpolated highway position at that forecast hour.
  - Switch heatmap layers between **Combined Risk**, **Wind**, **Rain**, and **Snow**.

---

## Weather Risk & Load Rules

### Base Checkpoint Thresholds

| Condition | Low (1) | Moderate (2) | High (3) | Severe (4) | No Travel (5) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Wind** | `< 25 mph` | `25–34 mph` | `35–44 mph` | `45–54 mph` | `≥ 55 mph` |
| **Rain** | `< 0.10 in/hr` | `0.10–0.25` | `0.25–0.50` | `0.50–1.00` | `> 1.00 in/hr` |
| **Snow** | `< 0.5 in/hr` | `0.5–1.0` | `1.0–2.0` | `2.0–3.0` | `> 3.0 in/hr` |

### Load Weight Escalation Rules

- **≥ 55 mph** → **No Travel** for any load
- **45–54 mph + > 30,000 lb** → **No Travel**
- **35–44 mph + > 40,000 lb** → **Severe**

---

## Architecture Overview

```text
React + TypeScript + Tailwind + MapLibre GL JS (WebGL)
        │
        ├── GET  /api/geocode/?q=...        → Photon (Nominatim fallback) + cache
        └── POST /api/plan-route/           → Django Trip Planner Orchestrator
                                               ├── routing_api.py  (OSRM 3 distinct routes)
                                               ├── sampler.py      (10/25/50 mi + ETA + Voronoi miles)
                                               ├── weather.py      (Batched Open-Meteo + 0–48h grid)
                                               ├── risk_engine.py  (Thresholds + Load weight rules)
                                               └── recommender.py  (Priority ranking + rationale)
```

### Project Layout

```text
├── backend/
│   ├── config/                  # Django settings, URLs, WSGI
│   ├── routing/
│   │   ├── services/
│   │   │   ├── geocoding.py     # Photon + Nominatim with MD5-hashed cache keys
│   │   │   ├── routing_api.py   # OSRM + perpendicular corridor fallback for 3 routes
│   │   │   ├── sampler.py       # Haversine sampling, ETA interpolation, risk polyline slicing
│   │   │   ├── weather.py       # Batched Open-Meteo + defensive unit scaling + 0–48h grid
│   │   │   ├── risk_engine.py   # Exact PDF risk & load weight classification
│   │   │   ├── recommender.py   # Multi-criteria route ranking & comparison notes
│   │   │   └── trip_planner.py  # Concurrent pipeline orchestrator
│   │   ├── serializers.py
│   │   ├── views.py
│   │   └── tests/               # Unit & API tests covering all rules & tie-breakers
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/client.ts
│   │   ├── components/
│   │   │   ├── TripPlannerForm.tsx
│   │   │   ├── RouteSummaryList.tsx
│   │   │   ├── CheckpointTimeline.tsx
│   │   │   ├── RouteMap.tsx
│   │   │   ├── HeatmapControls.tsx
│   │   │   └── RiskRulesModal.tsx
│   │   ├── types/routing.ts
│   │   └── utils/formatters.ts
│   └── Dockerfile
├── docker-compose.yml
├── render.yaml
└── .env.example
```

---

## Local Development Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**

### 1. Start the Django Backend

```bash
cd backend
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python manage.py runserver 8000
```

Verify health check: `http://127.0.0.1:8000/api/health/`

### 2. Start the React Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite automatically proxies `/api/*` requests to `http://127.0.0.1:8000`.

### 3. Run Backend Tests & Frontend Build

```bash
# Django unit & API tests
cd backend
python manage.py test routing --verbosity=2

# TypeScript strict check + production bundle
cd frontend
npm run build
```

---

## API Reference

### `GET /api/geocode/?q=Denver&limit=6`
Returns matching locations `{ label, short_name, lat, lon }`.

### `POST /api/plan-route/`
Request body:
```json
{
  "origin": "Denver, CO",
  "destination": "Kansas City, MO",
  "departure_time": "2026-12-16T15:00:00Z",
  "load_weight_lbs": 45000,
  "sample_interval_miles": 25
}
```
Returns:
- `trip`: canonical origin, destination, departure, weight, interval
- `recommendation`: winning route ID, explanation, and No Travel alert flag
- `routes`: 3 ranked routes with GeoJSON geometry, risk-colored polyline segments, route risk summary, and ETA-synced checkpoints
- `heatmap`: 49 hourly timestamps (`0..48h`) and corridor grid points with precomputed `risk`, `wind`, `rain`, and `snow` arrays

---

## Hosting / Deployment

### Option A: Render Blueprint (Recommended for Free Hosting)
1. Push this repository to GitHub.
2. In Render, click **New → Blueprint** and select the repo (`render.yaml` deploys both the Django Gunicorn web service and the React static site automatically).

### Option B: Docker Compose
```bash
docker compose up --build
```
Frontend runs on `http://localhost:3000` (with Nginx proxying `/api/` to Django on port `8000`).

---

## Suggested 5–10 Minute Loom Walkthrough Outline

1. **Product Demo (2–3 min)**:
   - Select a corridor (e.g., Denver → Kansas City or Seattle → Salt Lake City), set departure time, load weight (`45,000 lb`), and switch sampling intervals (`10 / 25 / 50 mi`).
   - Show the 3 generated highway options, the recommended route banner, proportional risk bars, and click between routes both on cards and directly on the map.
   - Click checkpoints on the map and in the Checkpoints tab to inspect exact ETAs, wind/rain/snow readings, and load-escalation flags.
   - Scrub and animate the **0–48h corridor heatmap**, switching between Risk / Wind / Rain / Snow and pointing out the animated truck position marker synced to the forecast hour.
2. **Risk, Load & Recommendation Logic Walkthrough (2–3 min)**:
   - Open `backend/routing/services/risk_engine.py`, `sampler.py`, and `recommender.py` to walk through exact thresholds, Voronoi segment mileage attribution, and the priority tie-breaker tuple.
   - Run `python manage.py test routing --verbosity=2` live to demonstrate threshold & load-escalation test coverage.
3. **Performance & Architecture Highlights (1–2 min)**:
   - Show how Open-Meteo requests are batched + parallelized via `ThreadPoolExecutor` and cached.
   - Show how the 49-hour corridor grid is returned once and rendered on MapLibre's GPU heatmap layer for lag-free 60fps scrubbing.
