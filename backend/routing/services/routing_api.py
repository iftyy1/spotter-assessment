"""Routing service generating 3 distinct drivable routes via OSRM.

Calls OSRM with alternatives=3 first. Whenever OSRM returns fewer than 3
alternatives, computes perpendicular corridor via-waypoints on both sides of
the trip and queries OSRM in parallel so the driver reliably receives 3 real,
distinct road routes.
"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import math
from typing import Dict, List, Optional, Tuple

import requests
from django.conf import settings
from django.core.cache import cache

from .sampler import METERS_PER_MILE, haversine_miles

USER_AGENT = "SpotterWeatherTruckRouting/1.0"


class RoutingError(Exception):
    """Raised when route generation fails."""


def _call_osrm(waypoints: List[Tuple[float, float]], alternatives: int = 3) -> List[Dict]:
    """Query OSRM driving route API for a list of (lat, lon) waypoints."""
    coord_str = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in waypoints)
    url = f"{settings.OSRM_BASE_URL.rstrip('/')}/route/v1/driving/{coord_str}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "true",
        "alternatives": str(alternatives) if len(waypoints) == 2 else "false",
    }

    resp = requests.get(
        url,
        params=params,
        headers={"User-Agent": USER_AGENT},
        timeout=settings.HTTP_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != "Ok":
        raise RoutingError(payload.get("message") or f"OSRM error: {payload.get('code')}")
    return payload.get("routes", [])


def _extract_highway_label(osrm_route: Dict, fallback_idx: int) -> str:
    """Derive a concise driver-friendly route name from dominant highway refs/names."""
    road_miles: Counter = Counter()
    for leg in osrm_route.get("legs", []):
        for step in leg.get("steps", []):
            dist = float(step.get("distance", 0.0))
            if dist < 1500:
                continue
            ref = (step.get("ref") or "").split(";")[0].strip()
            name = (step.get("name") or "").strip()
            label = ref or name
            if label:
                road_miles[label] += dist

    top = [road for road, _ in road_miles.most_common(2)]
    if top:
        return f"via {' / '.join(top)}"
    return f"Corridor Option {fallback_idx}"


def _flatten_steps(osrm_route: Dict) -> List[Dict]:
    steps: List[Dict] = []
    for leg in osrm_route.get("legs", []):
        for step in leg.get("steps", []):
            steps.append(
                {
                    "distance": float(step.get("distance", 0.0)),
                    "duration": float(step.get("duration", 0.0)),
                }
            )
    return steps


def _route_signature_points(coordinates: List[List[float]], num_samples: int = 9) -> List[Tuple[float, float]]:
    """Sample evenly spaced interior points along a route polyline for similarity comparison."""
    n = len(coordinates)
    if n < 3:
        return [(c[1], c[0]) for c in coordinates]
    pts = []
    for k in range(1, num_samples + 1):
        idx = int(round((n - 1) * k / (num_samples + 1)))
        lon, lat = coordinates[idx]
        pts.append((lat, lon))
    return pts


def _routes_are_distinct(coords_a: List[List[float]], coords_b: List[List[float]], trip_miles: float) -> bool:
    """Return True if two routes diverge meaningfully across their interior corridor."""
    sig_a = _route_signature_points(coords_a)
    sig_b = _route_signature_points(coords_b)
    if not sig_a or not sig_b:
        return True

    # Minimum distance from each interior point of A to B
    avg_sep = sum(
        min(haversine_miles(lat_a, lon_a, lat_b, lon_b) for lat_b, lon_b in sig_b)
        for lat_a, lon_a in sig_a
    ) / len(sig_a)

    # Require at least 3% of straight-line trip distance (min 2 miles, max 25 miles) average separation
    threshold = max(2.0, min(25.0, trip_miles * 0.03))
    return avg_sep >= threshold


def _perpendicular_waypoint(
    origin: Tuple[float, float],
    dest: Tuple[float, float],
    along_frac: float,
    offset_frac: float,
) -> Tuple[float, float]:
    """Compute a lat/lon waypoint offset perpendicularly from the origin->dest chord."""
    lat1, lon1 = origin
    lat2, lon2 = dest
    mid_lat = lat1 + (lat2 - lat1) * along_frac
    mid_lon = lon1 + (lon2 - lon1) * along_frac

    cos_lat = max(0.2, math.cos(math.radians(mid_lat)))
    dx = (lon2 - lon1) * cos_lat
    dy = lat2 - lat1

    # Perpendicular vector (-dy, dx)
    px = -dy * offset_frac
    py = dx * offset_frac

    new_lat = max(-85.0, min(85.0, mid_lat + py))
    new_lon = max(-179.9, min(179.9, mid_lon + (px / cos_lat)))
    return (round(new_lat, 5), round(new_lon, 5))


def _normalize_osrm_route(osrm_route: Dict, idx: int) -> Dict:
    coords = osrm_route.get("geometry", {}).get("coordinates", [])
    dist_miles = float(osrm_route.get("distance", 0.0)) / METERS_PER_MILE
    dur_sec = float(osrm_route.get("duration", 0.0))
    return {
        "coordinates": coords,
        "distance_miles": round(dist_miles, 2),
        "duration_seconds": round(dur_sec, 1),
        "steps": _flatten_steps(osrm_route),
        "via_label": _extract_highway_label(osrm_route, idx),
    }


def fetch_three_routes(
    origin: Tuple[float, float],
    destination: Tuple[float, float],
) -> List[Dict]:
    """Return up to 3 distinct drivable routes between origin and destination."""
    cache_key = (
        f"routes3:{origin[0]:.4f},{origin[1]:.4f}:"
        f"{destination[0]:.4f},{destination[1]:.4f}"
    )
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    straight_miles = max(1.0, haversine_miles(origin[0], origin[1], destination[0], destination[1]))

    try:
        primary_raw = _call_osrm([origin, destination], alternatives=3)
    except Exception as exc:
        raise RoutingError(f"Unable to compute routes from routing API: {exc}") from exc

    if not primary_raw:
        raise RoutingError("No drivable route found between the specified origin and destination.")

    accepted: List[Dict] = []
    for i, raw in enumerate(primary_raw):
        norm = _normalize_osrm_route(raw, i + 1)
        if not norm["coordinates"]:
            continue
        if all(_routes_are_distinct(norm["coordinates"], ex["coordinates"], straight_miles) for ex in accepted):
            accepted.append(norm)
        if len(accepted) == 3:
            break

    # If OSRM returned fewer than 3 distinct routes, synthesize corridor alternatives via offset waypoints
    if len(accepted) < 3:
        base_dist = accepted[0]["distance_miles"]
        candidate_offsets = [
            (0.50, 0.16),
            (0.50, -0.16),
            (0.45, 0.28),
            (0.55, -0.28),
        ]
        via_points = [_perpendicular_waypoint(origin, destination, a, o) for a, o in candidate_offsets]

        candidates: List[Dict] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {
                pool.submit(_call_osrm, [origin, vp, destination], 1): idx
                for idx, vp in enumerate(via_points)
            }
            for fut in as_completed(futures):
                try:
                    rows = fut.result()
                    if rows:
                        norm = _normalize_osrm_route(rows[0], len(candidates) + 2)
                        # Reject absurd detours (> 1.75x primary distance)
                        if norm["coordinates"] and norm["distance_miles"] <= base_dist * 1.75:
                            candidates.append(norm)
                except Exception:
                    continue

        # Sort synthetic candidates by duration so we pick realistic highway alternatives first
        candidates.sort(key=lambda r: r["duration_seconds"])
        for cand in candidates:
            if len(accepted) >= 3:
                break
            if all(_routes_are_distinct(cand["coordinates"], ex["coordinates"], straight_miles) for ex in accepted):
                accepted.append(cand)

        # Last-resort fallback if geography only has narrow corridors: relax distinctiveness check
        if len(accepted) < 3:
            for cand in candidates:
                if len(accepted) >= 3:
                    break
                if all(abs(cand["distance_miles"] - ex["distance_miles"]) > 0.5 for ex in accepted):
                    accepted.append(cand)

    # Assign stable IDs & clean labels
    result: List[Dict] = []
    used_labels = set()
    for idx, route in enumerate(accepted[:3], start=1):
        via = route["via_label"]
        if via in used_labels:
            via = f"{via} (Alt {idx})"
        used_labels.add(via)
        result.append(
            {
                "id": f"route-{idx}",
                "name": f"Route {idx}",
                "via_label": via,
                "coordinates": route["coordinates"],
                "distance_miles": route["distance_miles"],
                "duration_seconds": route["duration_seconds"],
                "steps": route["steps"],
            }
        )

    cache.set(cache_key, result, timeout=1800)
    return result
