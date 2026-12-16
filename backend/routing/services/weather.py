"""Open-Meteo batched hourly weather fetcher & 0-48h corridor heatmap generator."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import math
from typing import Dict, List, Tuple

import requests
from django.conf import settings
from django.core.cache import cache

from .risk_engine import compute_heatmap_intensity, evaluate_checkpoint_risk
from .sampler import haversine_miles

USER_AGENT = "SpotterWeatherTruckRouting/1.0"
OPEN_METEO_BATCH_SIZE = 40

WMO_WEATHER_CODES: Dict[int, str] = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Freezing Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    55: "Dense Drizzle",
    56: "Light Freezing Drizzle",
    57: "Heavy Freezing Drizzle",
    61: "Light Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    66: "Light Freezing Rain",
    67: "Heavy Freezing Rain",
    71: "Light Snow",
    73: "Moderate Snow",
    75: "Heavy Snow",
    77: "Snow Grains",
    80: "Light Rain Showers",
    81: "Moderate Rain Showers",
    82: "Violent Rain Showers",
    85: "Light Snow Showers",
    86: "Heavy Snow Showers",
    95: "Thunderstorm",
    96: "Thunderstorm w/ Hail",
    99: "Severe Thunderstorm",
}


class WeatherServiceError(Exception):
    """Raised when weather data cannot be fetched."""


def _parse_open_meteo_time(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _unit_scale(unit_str: str, target: str) -> float:
    """Defensive unit normalization in case upstream unit defaults differ."""
    u = (unit_str or "").lower().strip()
    if target == "mph":
        if "km" in u:
            return 0.621371
        if "m/s" in u:
            return 2.236936
        if "kn" in u:
            return 1.150779
        return 1.0
    if target == "inch":
        if u == "cm":
            return 1.0 / 2.54
        if u == "mm":
            return 1.0 / 25.4
        return 1.0
    return 1.0


def _fetch_open_meteo_chunk(
    points: List[Tuple[float, float]],
    start_date: str,
    end_date: str,
) -> List[Dict]:
    """Fetch hourly forecast arrays for up to ~40 coordinates in one HTTP call."""
    if not points:
        return []

    lats = ",".join(f"{lat:.4f}" for lat, _ in points)
    lons = ",".join(f"{lon:.4f}" for _, lon in points)
    params = {
        "latitude": lats,
        "longitude": lons,
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall,temperature_2m,weather_code",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "temperature_unit": "fahrenheit",
        "timezone": "UTC",
        "start_date": start_date,
        "end_date": end_date,
    }

    resp = requests.get(
        settings.OPEN_METEO_URL,
        params=params,
        headers={"User-Agent": USER_AGENT},
        timeout=settings.HTTP_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    data = resp.json()

    # Open-Meteo returns a single dict when len(points) == 1, or a list when len(points) > 1
    if isinstance(data, dict):
        if data.get("error"):
            raise WeatherServiceError(data.get("reason", "Open-Meteo returned an error"))
        return [data]
    return data


def _extract_hourly_series(raw_loc: Dict) -> Dict:
    """Normalize a single Open-Meteo location payload into hourly lookup arrays."""
    hourly = raw_loc.get("hourly", {})
    units = raw_loc.get("hourly_units", {})

    wind_scale = _unit_scale(units.get("wind_speed_10m", "mp/h"), "mph")
    gust_scale = _unit_scale(units.get("wind_gusts_10m", "mp/h"), "mph")
    rain_scale = _unit_scale(units.get("rain", "inch"), "inch")
    shower_scale = _unit_scale(units.get("showers", "inch"), "inch")
    snow_scale = _unit_scale(units.get("snowfall", "inch"), "inch")

    times = [_parse_open_meteo_time(t) for t in hourly.get("time", [])]
    winds = hourly.get("wind_speed_10m", [])
    gusts = hourly.get("wind_gusts_10m", [])
    rains = hourly.get("rain", [])
    showers = hourly.get("showers", [])
    snows = hourly.get("snowfall", [])
    temps = hourly.get("temperature_2m", [])
    codes = hourly.get("weather_code", [])

    n = len(times)
    series_wind: List[float] = []
    series_gust: List[float] = []
    series_rain: List[float] = []
    series_snow: List[float] = []
    series_temp: List[float] = []
    series_code: List[int] = []

    for i in range(n):
        w = max(0.0, float(winds[i] or 0.0) * wind_scale) if i < len(winds) else 0.0
        g = max(0.0, float(gusts[i] or 0.0) * gust_scale) if i < len(gusts) else w
        r_strat = max(0.0, float(rains[i] or 0.0) * rain_scale) if i < len(rains) else 0.0
        r_conv = max(0.0, float(showers[i] or 0.0) * shower_scale) if i < len(showers) else 0.0
        s = max(0.0, float(snows[i] or 0.0) * snow_scale) if i < len(snows) else 0.0
        t = float(temps[i]) if i < len(temps) and temps[i] is not None else 55.0
        c = int(codes[i]) if i < len(codes) and codes[i] is not None else 0

        series_wind.append(w)
        series_gust.append(g)
        series_rain.append(r_strat + r_conv)
        series_snow.append(s)
        series_temp.append(t)
        series_code.append(c)

    return {
        "times": times,
        "wind": series_wind,
        "gust": series_gust,
        "rain": series_rain,
        "snow": series_snow,
        "temp": series_temp,
        "code": series_code,
    }


def fetch_hourly_series_for_points(
    points: List[Tuple[float, float]],
    start_dt: datetime,
    end_dt: datetime,
) -> List[Dict]:
    """Fetch normalized hourly weather series for a list of (lat, lon) points with caching."""
    if not points:
        return []

    start_utc = start_dt.astimezone(timezone.utc)
    end_utc = end_dt.astimezone(timezone.utc)
    start_date = (start_utc - timedelta(hours=2)).strftime("%Y-%m-%d")
    end_date = (end_utc + timedelta(hours=2)).strftime("%Y-%m-%d")

    # Round coordinates to ~2.5 miles for deduplication & caching
    results: List[Dict | None] = [None] * len(points)
    missing_keys: Dict[Tuple[float, float], List[int]] = {}

    for idx, (lat, lon) in enumerate(points):
        rlat, rlon = round(lat, 2), round(lon, 2)
        ckey = f"om:{rlat:.2f},{rlon:.2f}:{start_date}:{end_date}"
        cached = cache.get(ckey)
        if cached is not None:
            results[idx] = cached
        else:
            missing_keys.setdefault((rlat, rlon), []).append(idx)

    unique_missing = list(missing_keys.keys())
    if unique_missing:
        chunks = [
            unique_missing[i : i + OPEN_METEO_BATCH_SIZE]
            for i in range(0, len(unique_missing), OPEN_METEO_BATCH_SIZE)
        ]

        try:
            with ThreadPoolExecutor(max_workers=min(6, len(chunks))) as pool:
                chunk_results = list(
                    pool.map(lambda ch: _fetch_open_meteo_chunk(ch, start_date, end_date), chunks)
                )
        except Exception as exc:
            raise WeatherServiceError(f"Unable to fetch weather forecast from Open-Meteo: {exc}") from exc

        flat_payloads: List[Dict] = []
        for batch in chunk_results:
            flat_payloads.extend(batch)

        for coord, raw_loc in zip(unique_missing, flat_payloads):
            series = _extract_hourly_series(raw_loc)
            ckey = f"om:{coord[0]:.2f},{coord[1]:.2f}:{start_date}:{end_date}"
            cache.set(ckey, series, timeout=600)
            for orig_idx in missing_keys[coord]:
                results[orig_idx] = series

    return [r for r in results if r is not None]


def interpolate_weather_at_time(series: Dict, target_dt: datetime) -> Dict:
    """Linearly interpolate hourly weather values at the truck's exact ETA."""
    times: List[datetime] = series.get("times", [])
    if not times:
        return {
            "wind_mph": 0.0,
            "wind_gust_mph": 0.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
            "temperature_f": 55.0,
            "weather_code": 0,
            "condition": "Clear Sky",
        }

    t_utc = target_dt.astimezone(timezone.utc)
    if t_utc <= times[0]:
        i0, i1, frac = 0, 0, 0.0
    elif t_utc >= times[-1]:
        last = len(times) - 1
        i0, i1, frac = last, last, 0.0
    else:
        offset_hours = (t_utc - times[0]).total_seconds() / 3600.0
        i0 = max(0, min(len(times) - 2, int(math.floor(offset_hours))))
        i1 = i0 + 1
        frac = max(0.0, min(1.0, offset_hours - i0))

    def lerp(arr: List[float]) -> float:
        return arr[i0] + frac * (arr[i1] - arr[i0])

    code = series["code"][i0 if frac < 0.5 else i1]
    return {
        "wind_mph": round(lerp(series["wind"]), 1),
        "wind_gust_mph": round(lerp(series["gust"]), 1),
        "rain_in_hr": round(lerp(series["rain"]), 2),
        "snow_in_hr": round(lerp(series["snow"]), 2),
        "temperature_f": round(lerp(series["temp"]), 1),
        "weather_code": code,
        "condition": WMO_WEATHER_CODES.get(code, "Mixed Weather"),
    }


def build_corridor_heatmap(
    routes: List[Dict],
    departure_dt: datetime,
    load_weight_lbs: float,
    horizon_hours: int = 48,
) -> Dict:
    """Build a 0-48h hourly weather & risk grid spanning the entire trip corridor.

    Generates an adaptive grid hugging the 3-route corridor (~60-85 points),
    fetches 49 hourly frames (T+0 .. T+48) in 2 parallel batched Open-Meteo calls,
    and returns compact arrays so the frontend slider scrubs at 60fps with zero
    additional API requests.
    """
    all_coords: List[Tuple[float, float]] = []
    for route in routes:
        coords = route.get("coordinates", [])
        step = max(1, len(coords) // 40)
        for c in coords[::step]:
            all_coords.append((c[1], c[0]))  # (lat, lon)
        if coords:
            all_coords.append((coords[-1][1], coords[-1][0]))

    if not all_coords:
        return {"hours": [], "bounds": None, "points": []}

    lats = [p[0] for p in all_coords]
    lons = [p[1] for p in all_coords]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)

    span_lat = max(0.3, max_lat - min_lat)
    span_lon = max(0.3, max_lon - min_lon)

    # Pad corridor bounding box nicely around the routes
    pad_lat = max(0.35, min(1.8, span_lat * 0.25))
    pad_lon = max(0.45, min(2.2, span_lon * 0.25))

    b_min_lat = max(-85.0, min_lat - pad_lat)
    b_max_lat = min(85.0, max_lat + pad_lat)
    b_min_lon = max(-179.5, min_lon - pad_lon)
    b_max_lon = min(179.5, max_lon + pad_lon)

    # Choose aspect-aware grid dimensions targeting ~75-96 candidate cells, then keep corridor points
    aspect = (b_max_lon - b_min_lon) / max(0.1, b_max_lat - b_min_lat)
    cols = max(7, min(13, int(round(math.sqrt(96 * aspect)))))
    rows = max(6, min(11, int(round(96 / cols))))

    # Maximum distance from any route vertex to include in corridor heatmap
    trip_diag_miles = haversine_miles(min_lat, min_lon, max_lat, max_lon)
    corridor_half_width = max(45.0, min(220.0, trip_diag_miles * 0.30))

    grid_points: List[Tuple[float, float]] = []
    for r in range(rows):
        lat = b_min_lat + (b_max_lat - b_min_lat) * (r / max(1, rows - 1))
        for c in range(cols):
            lon = b_min_lon + (b_max_lon - b_min_lon) * (c / max(1, cols - 1))
            # Check proximity to sampled corridor vertices
            min_dist = min(haversine_miles(lat, lon, rlat, rlon) for rlat, rlon in all_coords)
            if min_dist <= corridor_half_width:
                grid_points.append((round(lat, 4), round(lon, 4)))

    # Ensure we always have enough coverage even on very short/unusual routes
    if len(grid_points) < 25:
        grid_points = []
        for r in range(rows):
            lat = b_min_lat + (b_max_lat - b_min_lat) * (r / max(1, rows - 1))
            for c in range(cols):
                lon = b_min_lon + (b_max_lon - b_min_lon) * (c / max(1, cols - 1))
                grid_points.append((round(lat, 4), round(lon, 4)))

    # Cap at 80 points (= 2 Open-Meteo batch requests in parallel -> ~0.5s!)
    if len(grid_points) > 80:
        stride = len(grid_points) / 80.0
        grid_points = [grid_points[int(i * stride)] for i in range(80)]

    dep_utc = departure_dt.astimezone(timezone.utc)
    # Snap base frame to departure hour
    base_hour_dt = dep_utc.replace(minute=0, second=0, microsecond=0)
    hour_dts = [base_hour_dt + timedelta(hours=h) for h in range(horizon_hours + 1)]

    series_list = fetch_hourly_series_for_points(grid_points, hour_dts[0], hour_dts[-1])

    heatmap_points: List[Dict] = []
    for (lat, lon), series in zip(grid_points, series_list):
        times = series.get("times", [])
        if not times:
            continue

        time_to_idx = {t: i for i, t in enumerate(times)}
        wind_arr: List[float] = []
        rain_arr: List[float] = []
        snow_arr: List[float] = []
        risk_arr: List[float] = []
        score_arr: List[int] = []

        for hdt in hour_dts:
            idx = time_to_idx.get(hdt)
            if idx is None:
                # Fallback nearest index
                idx = min(
                    range(len(times)),
                    key=lambda k: abs((times[k] - hdt).total_seconds()),
                )
            w = round(series["wind"][idx], 1)
            r = round(series["rain"][idx], 2)
            s = round(series["snow"][idx], 2)
            res = evaluate_checkpoint_risk(w, r, s, load_weight_lbs)
            intensity = compute_heatmap_intensity(w, r, s, load_weight_lbs)

            wind_arr.append(w)
            rain_arr.append(r)
            snow_arr.append(s)
            risk_arr.append(intensity)
            score_arr.append(res.risk_score)

        heatmap_points.append(
            {
                "lat": lat,
                "lon": lon,
                "wind": wind_arr,
                "rain": rain_arr,
                "snow": snow_arr,
                "risk": risk_arr,
                "score": score_arr,
            }
        )

    return {
        "horizon_hours": horizon_hours,
        "hours": [hdt.isoformat() for hdt in hour_dts],
        "bounds": {
            "min_lat": round(b_min_lat, 4),
            "max_lat": round(b_max_lat, 4),
            "min_lon": round(b_min_lon, 4),
            "max_lon": round(b_max_lon, 4),
        },
        "point_count": len(heatmap_points),
        "points": heatmap_points,
    }
