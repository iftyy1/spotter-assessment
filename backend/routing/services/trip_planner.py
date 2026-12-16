"""End-to-end trip planning orchestrator.

Combines geocoding, 3-route generation, checkpoint sampling (10/25/50 mi),
parallel ETA-aware weather fetching, corridor 0-48h heatmap generation,
load-aware risk scoring, and multi-criteria route recommendation.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from .geocoding import resolve_location
from .recommender import rank_and_recommend_routes, summarize_route_risk
from .risk_engine import evaluate_checkpoint_risk
from .routing_api import fetch_three_routes
from .sampler import build_risk_segments, sample_route_checkpoints
from .weather import (
    build_corridor_heatmap,
    fetch_hourly_series_for_points,
    interpolate_weather_at_time,
)


def plan_weather_aware_trip(
    origin_query: str,
    destination_query: str,
    departure_dt: datetime,
    load_weight_lbs: float,
    sample_interval_miles: int = 25,
    origin_coords: Optional[Tuple[float, float]] = None,
    destination_coords: Optional[Tuple[float, float]] = None,
) -> Dict:
    """Execute the full weather-aware truck route planning pipeline."""
    if departure_dt.tzinfo is None:
        departure_dt = departure_dt.replace(tzinfo=timezone.utc)
    else:
        departure_dt = departure_dt.astimezone(timezone.utc)

    # 1. Resolve origin & destination concurrently
    with ThreadPoolExecutor(max_workers=2) as pool:
        orig_fut = pool.submit(
            resolve_location,
            origin_query,
            origin_coords[0] if origin_coords else None,
            origin_coords[1] if origin_coords else None,
        )
        dest_fut = pool.submit(
            resolve_location,
            destination_query,
            destination_coords[0] if destination_coords else None,
            destination_coords[1] if destination_coords else None,
        )
        origin = orig_fut.result()
        destination = dest_fut.result()

    # 2. Generate 3 distinct route options
    raw_routes = fetch_three_routes(
        (origin["lat"], origin["lon"]),
        (destination["lat"], destination["lon"]),
    )

    # 3. Sample checkpoints every 10 / 25 / 50 miles with truck ETAs
    sampled_per_route: List[List[Dict]] = []
    all_cp_coords: List[Tuple[float, float]] = []
    max_eta_dt = departure_dt

    for route in raw_routes:
        cps = sample_route_checkpoints(
            coordinates=route["coordinates"],
            total_distance_miles=route["distance_miles"],
            total_duration_seconds=route["duration_seconds"],
            departure_dt=departure_dt,
            interval_miles=sample_interval_miles,
            steps=route["steps"],
        )
        sampled_per_route.append(cps)
        for cp in cps:
            all_cp_coords.append((cp["lat"], cp["lon"]))
        if cps:
            route_end_dt = departure_dt + timedelta(seconds=cps[-1]["eta_offset_seconds"])
            if route_end_dt > max_eta_dt:
                max_eta_dt = route_end_dt

    # 4. Fetch checkpoint weather + 0-48h corridor heatmap concurrently!
    with ThreadPoolExecutor(max_workers=2) as pool:
        cp_weather_fut = pool.submit(
            fetch_hourly_series_for_points,
            all_cp_coords,
            departure_dt,
            max_eta_dt,
        )
        heatmap_fut = pool.submit(
            build_corridor_heatmap,
            raw_routes,
            departure_dt,
            load_weight_lbs,
            48,
        )
        all_cp_series = cp_weather_fut.result()
        heatmap = heatmap_fut.result()

    # 5. Evaluate risk at every checkpoint and aggregate per-route summaries
    evaluated_routes: List[Dict] = []
    series_cursor = 0

    for route, cps in zip(raw_routes, sampled_per_route):
        enriched_cps: List[Dict] = []
        for cp in cps:
            series = all_cp_series[series_cursor]
            series_cursor += 1
            eta_dt = departure_dt + timedelta(seconds=cp["eta_offset_seconds"])
            weather = interpolate_weather_at_time(series, eta_dt)
            risk = evaluate_checkpoint_risk(
                wind_mph=weather["wind_mph"],
                rain_in_hr=weather["rain_in_hr"],
                snow_in_hr=weather["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            enriched_cps.append(
                {
                    "index": cp["index"],
                    "lat": cp["lat"],
                    "lon": cp["lon"],
                    "distance_miles": cp["distance_miles"],
                    "segment_miles": cp["segment_miles"],
                    "eta_offset_seconds": cp["eta_offset_seconds"],
                    "eta_iso": cp["eta_iso"],
                    "coord_index": cp["coord_index"],
                    "weather": weather,
                    "risk": risk.to_dict(),
                }
            )

        risk_segments = build_risk_segments(route["coordinates"], enriched_cps)
        summary = summarize_route_risk(
            checkpoints=enriched_cps,
            total_distance_miles=route["distance_miles"],
            total_duration_seconds=route["duration_seconds"],
        )

        # Strip internal coord_index from serialized checkpoints
        public_cps = [
            {k: v for k, v in cp.items() if k != "coord_index"}
            for cp in enriched_cps
        ]

        arrival_dt = departure_dt + timedelta(seconds=int(round(route["duration_seconds"])))

        evaluated_routes.append(
            {
                "id": route["id"],
                "name": route["name"],
                "via_label": route["via_label"],
                "arrival_iso": arrival_dt.isoformat(),
                "summary": summary,
                "geometry": {
                    "type": "LineString",
                    "coordinates": route["coordinates"],
                },
                "risk_segments": risk_segments,
                "checkpoints": public_cps,
            }
        )

    # 6. Rank and recommend the best route
    ranked_routes, recommendation = rank_and_recommend_routes(evaluated_routes)

    return {
        "trip": {
            "origin": origin,
            "destination": destination,
            "departure_iso": departure_dt.isoformat(),
            "load_weight_lbs": round(float(load_weight_lbs), 1),
            "sample_interval_miles": sample_interval_miles,
        },
        "recommendation": recommendation,
        "routes": ranked_routes,
        "heatmap": heatmap,
    }
