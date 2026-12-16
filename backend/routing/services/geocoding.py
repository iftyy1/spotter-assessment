"""Location geocoding and autocomplete using Photon (Komoot) with Nominatim fallback."""

import hashlib
import re
from typing import Dict, List, Optional

import requests
from django.conf import settings
from django.core.cache import cache

USER_AGENT = "SpotterWeatherTruckRouting/1.0 (https://spotter.ai)"
COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def _format_photon_label(props: Dict) -> str:
    parts: List[str] = []
    name = props.get("name")
    city = props.get("city") or props.get("town") or props.get("village")
    state = props.get("state")
    country = props.get("country")

    if name:
        parts.append(name)
    if city and city != name:
        parts.append(city)
    if state and state not in parts:
        parts.append(state)
    if country and country not in parts:
        parts.append(country)
    return ", ".join(parts) if parts else "Unknown location"


def search_locations(query: str, limit: int = 6) -> List[Dict]:
    """Return geocoding suggestions for a free-text query or 'lat, lon' coordinate string."""
    cleaned = (query or "").strip()
    if len(cleaned) < 2:
        return []

    # Direct coordinate input support (e.g. "41.8781, -87.6298")
    coord_match = COORD_RE.match(cleaned)
    if coord_match:
        lat = float(coord_match.group(1))
        lon = float(coord_match.group(2))
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return [
                {
                    "label": f"{lat:.4f}, {lon:.4f}",
                    "short_name": f"{lat:.3f}, {lon:.3f}",
                    "lat": round(lat, 5),
                    "lon": round(lon, 5),
                }
            ]

    query_hash = hashlib.md5(cleaned.lower().encode("utf-8")).hexdigest()[:16]
    cache_key = f"geocode:{query_hash}:{limit}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    results = _search_photon(cleaned, limit)
    if not results:
        results = _search_nominatim(cleaned, limit)

    if results:
        cache.set(cache_key, results, timeout=3600)
    return results


def _search_photon(query: str, limit: int) -> List[Dict]:
    try:
        resp = requests.get(
            settings.PHOTON_URL,
            params={"q": query, "limit": limit, "lang": "en"},
            headers={"User-Agent": USER_AGENT},
            timeout=min(settings.HTTP_TIMEOUT_SECONDS, 8),
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    seen = set()
    results: List[Dict] = []
    for feat in data.get("features", []):
        coords = feat.get("geometry", {}).get("coordinates", [])
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        props = feat.get("properties", {})
        label = _format_photon_label(props)
        short = props.get("name") or props.get("city") or label.split(",")[0]
        dedup_key = (label.lower(), round(lat, 2), round(lon, 2))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        results.append(
            {
                "label": label,
                "short_name": short,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
            }
        )
    return results


def _search_nominatim(query: str, limit: int) -> List[Dict]:
    try:
        resp = requests.get(
            settings.NOMINATIM_URL,
            params={"q": query, "format": "json", "limit": limit, "addressdetails": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=min(settings.HTTP_TIMEOUT_SECONDS, 10),
        )
        resp.raise_for_status()
        rows = resp.json()
    except Exception:
        return []

    results: List[Dict] = []
    for row in rows:
        try:
            lat = float(row["lat"])
            lon = float(row["lon"])
        except (KeyError, ValueError, TypeError):
            continue
        label = row.get("display_name", f"{lat:.4f}, {lon:.4f}")
        parts = [p.strip() for p in label.split(",")]
        short = parts[0] if parts else label
        compact_label = ", ".join(parts[:3]) if len(parts) > 3 else label
        results.append(
            {
                "label": compact_label,
                "short_name": short,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
            }
        )
    return results


def resolve_location(query: str, lat: Optional[float] = None, lon: Optional[float] = None) -> Dict:
    """Resolve an origin/destination payload into a canonical {label, lat, lon} dict."""
    if lat is not None and lon is not None:
        return {
            "label": (query or f"{lat:.4f}, {lon:.4f}").strip(),
            "lat": round(float(lat), 5),
            "lon": round(float(lon), 5),
        }

    matches = search_locations(query, limit=1)
    if not matches:
        raise ValueError(f"Could not geocode location: '{query}'")
    return {
        "label": matches[0]["label"],
        "lat": matches[0]["lat"],
        "lon": matches[0]["lon"],
    }
