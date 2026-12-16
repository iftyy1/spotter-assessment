"""Geodesic route checkpoint sampling and truck ETA interpolation."""

import math
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in statute miles between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def _build_cumulative_profile(coordinates: List[List[float]]) -> List[float]:
    """Return cumulative distance in miles for each [lon, lat] vertex."""
    if not coordinates:
        return []
    cum = [0.0]
    for i in range(1, len(coordinates)):
        lon1, lat1 = coordinates[i - 1]
        lon2, lat2 = coordinates[i]
        cum.append(cum[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return cum


def _build_step_time_profile(steps: List[Dict], total_distance_miles: float, total_duration_seconds: float) -> List[Tuple[float, float]]:
    """Build piecewise-linear (cumulative_miles, cumulative_seconds) table from OSRM steps."""
    if not steps or total_distance_miles <= 0:
        return [(0.0, 0.0), (max(total_distance_miles, 0.001), total_duration_seconds)]

    raw_dist = 0.0
    raw_dur = 0.0
    points = [(0.0, 0.0)]
    for step in steps:
        d_miles = float(step.get("distance", 0.0)) / METERS_PER_MILE
        dur_sec = float(step.get("duration", 0.0))
        if d_miles > 0 or dur_sec > 0:
            raw_dist += d_miles
            raw_dur += dur_sec
            points.append((raw_dist, raw_dur))

    if raw_dist <= 0 or raw_dur <= 0:
        return [(0.0, 0.0), (total_distance_miles, total_duration_seconds)]

    # Normalize to exact route distance & duration to prevent drift
    dist_scale = total_distance_miles / raw_dist
    dur_scale = total_duration_seconds / raw_dur
    return [(d * dist_scale, t * dur_scale) for d, t in points]


def _interpolate_eta_seconds(distance_miles: float, time_profile: List[Tuple[float, float]]) -> float:
    """Interpolate elapsed travel seconds at a given cumulative distance along the route."""
    if distance_miles <= 0.0:
        return 0.0
    if distance_miles >= time_profile[-1][0]:
        return time_profile[-1][1]

    # Binary search
    lo, hi = 0, len(time_profile) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if time_profile[mid][0] <= distance_miles:
            lo = mid
        else:
            hi = mid

    d0, t0 = time_profile[lo]
    d1, t1 = time_profile[hi]
    if d1 <= d0:
        return t1
    frac = (distance_miles - d0) / (d1 - d0)
    return t0 + frac * (t1 - t0)


def sample_route_checkpoints(
    coordinates: List[List[float]],
    total_distance_miles: float,
    total_duration_seconds: float,
    departure_dt: datetime,
    interval_miles: int,
    steps: List[Dict] | None = None,
) -> List[Dict]:
    """Sample checkpoints along a route every `interval_miles` (10, 25, or 50).

    Always includes the origin (mile 0.0) and destination (total_distance_miles).
    Each checkpoint also gets `segment_miles` computed via Voronoi midpoint
    attribution so the sum of `segment_miles` across all checkpoints equals
    `total_distance_miles` exactly.
    """
    if not coordinates or len(coordinates) < 2:
        return []

    cum_geom = _build_cumulative_profile(coordinates)
    geom_total = cum_geom[-1]
    if geom_total <= 0:
        lon, lat = coordinates[0]
        return [
            {
                "index": 0,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "distance_miles": 0.0,
                "segment_miles": 0.0,
                "eta_offset_seconds": 0,
                "eta_iso": departure_dt.isoformat(),
                "coord_index": 0,
            }
        ]

    # Scale geometry cumulative distance to match authoritative routing distance
    scale = (total_distance_miles / geom_total) if total_distance_miles > 0 else 1.0
    scaled_cum = [d * scale for d in cum_geom]
    route_miles = total_distance_miles if total_distance_miles > 0 else geom_total

    # Target sample distances: 0, interval, 2*interval, ..., and route_miles
    targets: List[float] = [0.0]
    d = float(interval_miles)
    while d < route_miles - (interval_miles * 0.15):
        targets.append(d)
        d += float(interval_miles)
    if route_miles > 0.0:
        targets.append(route_miles)

    time_profile = _build_step_time_profile(steps or [], route_miles, total_duration_seconds)

    checkpoints: List[Dict] = []
    seg_idx = 0
    num_coords = len(coordinates)

    for idx, target_d in enumerate(targets):
        while seg_idx < num_coords - 2 and scaled_cum[seg_idx + 1] < target_d:
            seg_idx += 1

        d0 = scaled_cum[seg_idx]
        d1 = scaled_cum[seg_idx + 1]
        lon0, lat0 = coordinates[seg_idx]
        lon1, lat1 = coordinates[seg_idx + 1]

        if d1 > d0:
            frac = max(0.0, min(1.0, (target_d - d0) / (d1 - d0)))
        else:
            frac = 0.0

        lat = lat0 + frac * (lat1 - lat0)
        lon = lon0 + frac * (lon1 - lon0)
        eta_sec = int(round(_interpolate_eta_seconds(target_d, time_profile)))
        eta_dt = departure_dt + timedelta(seconds=eta_sec)

        checkpoints.append(
            {
                "index": idx,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "distance_miles": round(target_d, 1),
                "segment_miles": 0.0,  # filled in below
                "eta_offset_seconds": eta_sec,
                "eta_iso": eta_dt.isoformat(),
                "coord_index": seg_idx,
            }
        )

    # Compute exact midpoint Voronoi segment_miles so sum == route_miles
    n = len(checkpoints)
    for i in range(n):
        left = 0.0 if i == 0 else (targets[i - 1] + targets[i]) / 2.0
        right = route_miles if i == n - 1 else (targets[i] + targets[i + 1]) / 2.0
        checkpoints[i]["segment_miles"] = round(max(0.0, right - left), 2)

    return checkpoints


def build_risk_segments(
    coordinates: List[List[float]],
    checkpoints: List[Dict],
) -> List[Dict]:
    """Slice the route polyline into GeoJSON segments colored by checkpoint risk.

    Enables smooth risk-colored polylines on the map without losing road curvature.
    """
    if not coordinates or not checkpoints:
        return []

    n_coords = len(coordinates)
    n_cp = len(checkpoints)
    if n_cp == 1:
        return [
            {
                "risk_level": checkpoints[0]["risk"]["level"],
                "coordinates": coordinates,
            }
        ]

    # Map each coordinate vertex to nearest checkpoint index by coord_index midpoint
    boundaries = [0]
    for i in range(n_cp - 1):
        mid = (checkpoints[i]["coord_index"] + checkpoints[i + 1]["coord_index"]) // 2
        boundaries.append(max(boundaries[-1], min(n_coords - 1, mid)))
    boundaries.append(n_coords - 1)

    raw_segments: List[Dict] = []
    for i in range(n_cp):
        start_i = boundaries[i]
        end_i = boundaries[i + 1]
        if end_i <= start_i and i < n_cp - 1:
            end_i = min(n_coords - 1, start_i + 1)
        slice_coords = coordinates[start_i : end_i + 1]
        if len(slice_coords) < 2:
            continue
        level = checkpoints[i]["risk"]["level"]
        # Merge adjacent segments that share the same risk level for lean GeoJSON
        if raw_segments and raw_segments[-1]["risk_level"] == level:
            raw_segments[-1]["coordinates"].extend(slice_coords[1:])
        else:
            raw_segments.append(
                {
                    "risk_level": level,
                    "coordinates": list(slice_coords),
                }
            )

    return raw_segments
