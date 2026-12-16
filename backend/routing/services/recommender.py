"""Route risk aggregation and multi-criteria recommendation engine.

Recommendation priority (per specification):
    0. Fewest No Travel miles (hard safety priority — routes with No Travel
       conditions are always flagged and never preferred over passable routes)
    1. Fewest Severe miles
    2. Fewest High miles
    3. Lowest average risk
    4. Shortest travel times
"""

from typing import Dict, List

from .risk_engine import (
    RISK_HIGH,
    RISK_LABELS,
    RISK_LOW,
    RISK_MODERATE,
    RISK_NO_TRAVEL,
    RISK_SCORES,
    RISK_SEVERE,
    SCORE_TO_RISK,
)


def summarize_route_risk(
    checkpoints: List[Dict],
    total_distance_miles: float,
    total_duration_seconds: float,
) -> Dict:
    """Aggregate checkpoint risks into route-level mileage and score metrics."""
    miles_by_level = {
        RISK_LOW: 0.0,
        RISK_MODERATE: 0.0,
        RISK_HIGH: 0.0,
        RISK_SEVERE: 0.0,
        RISK_NO_TRAVEL: 0.0,
    }
    counts_by_level = {k: 0 for k in miles_by_level}

    weighted_score_sum = 0.0
    total_segment_miles = 0.0
    max_risk_score = 1
    max_wind_mph = 0.0
    max_rain_in_hr = 0.0
    max_snow_in_hr = 0.0
    load_escalated_count = 0

    for cp in checkpoints:
        risk = cp["risk"]
        weather = cp["weather"]
        level = risk["level"]
        score = risk["score"]
        seg_miles = float(cp.get("segment_miles", 0.0))

        miles_by_level[level] += seg_miles
        counts_by_level[level] += 1
        weighted_score_sum += score * seg_miles
        total_segment_miles += seg_miles

        if score > max_risk_score:
            max_risk_score = score
        if risk.get("load_escalated"):
            load_escalated_count += 1

        max_wind_mph = max(max_wind_mph, float(weather.get("wind_mph", 0.0)))
        max_rain_in_hr = max(max_rain_in_hr, float(weather.get("rain_in_hr", 0.0)))
        max_snow_in_hr = max(max_snow_in_hr, float(weather.get("snow_in_hr", 0.0)))

    if total_segment_miles > 0:
        avg_risk = weighted_score_sum / total_segment_miles
    elif checkpoints:
        avg_risk = sum(cp["risk"]["score"] for cp in checkpoints) / len(checkpoints)
    else:
        avg_risk = 1.0

    max_level = SCORE_TO_RISK[max_risk_score]

    return {
        "total_distance_miles": round(total_distance_miles, 1),
        "total_duration_seconds": int(round(total_duration_seconds)),
        "checkpoint_count": len(checkpoints),
        "average_risk": round(avg_risk, 3),
        "max_risk_level": max_level,
        "max_risk_label": RISK_LABELS[max_level],
        "max_risk_score": max_risk_score,
        "has_no_travel": miles_by_level[RISK_NO_TRAVEL] > 0 or counts_by_level[RISK_NO_TRAVEL] > 0,
        "load_escalated_checkpoints": load_escalated_count,
        "miles_by_risk": {k: round(v, 1) for k, v in miles_by_level.items()},
        "checkpoints_by_risk": counts_by_level,
        "no_travel_miles": round(miles_by_level[RISK_NO_TRAVEL], 1),
        "severe_miles": round(miles_by_level[RISK_SEVERE], 1),
        "high_miles": round(miles_by_level[RISK_HIGH], 1),
        "moderate_miles": round(miles_by_level[RISK_MODERATE], 1),
        "low_miles": round(miles_by_level[RISK_LOW], 1),
        "peak_wind_mph": round(max_wind_mph, 1),
        "peak_rain_in_hr": round(max_rain_in_hr, 2),
        "peak_snow_in_hr": round(max_snow_in_hr, 2),
    }


def _ranking_key(route: Dict) -> tuple:
    """Sort tuple matching exact recommendation priority (lower is better)."""
    s = route["summary"]
    return (
        s["no_travel_miles"],
        s["severe_miles"],
        s["high_miles"],
        s["average_risk"],
        s["total_duration_seconds"],
    )


def _format_duration(seconds: int) -> str:
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _build_reason(best: Dict, runner_up: Dict | None) -> str:
    bs = best["summary"]
    if bs["has_no_travel"]:
        return (
            f"Safety Warning: All routes contain No Travel weather zones. "
            f"This option minimizes exposure ({bs['no_travel_miles']} No Travel mi, "
            f"{bs['severe_miles']} Severe mi), but delaying departure is strongly advised."
        )

    if not runner_up:
        return (
            f"Safest option with {bs['severe_miles']} Severe mi, {bs['high_miles']} High mi, "
            f"avg risk {bs['average_risk']:.2f}, and {_format_duration(bs['total_duration_seconds'])} travel time."
        )

    rs = runner_up["summary"]
    if rs["no_travel_miles"] > bs["no_travel_miles"]:
        return (
            f"Avoids {rs['no_travel_miles']} mi of No Travel conditions present on alternatives "
            f"(avg risk {bs['average_risk']:.2f}, {_format_duration(bs['total_duration_seconds'])})."
        )
    if rs["severe_miles"] > bs["severe_miles"]:
        return (
            f"Fewest Severe weather miles ({bs['severe_miles']} mi vs {rs['severe_miles']} mi) "
            f"with avg risk {bs['average_risk']:.2f} and {_format_duration(bs['total_duration_seconds'])} travel time."
        )
    if rs["high_miles"] > bs["high_miles"]:
        return (
            f"Tied on Severe miles ({bs['severe_miles']} mi), wins with fewest High-risk miles "
            f"({bs['high_miles']} mi vs {rs['high_miles']} mi)."
        )
    if rs["average_risk"] > bs["average_risk"]:
        return (
            f"Lowest average weather risk ({bs['average_risk']:.2f} vs {rs['average_risk']:.2f}) "
            f"with {bs['severe_miles']} Severe mi and {bs['high_miles']} High mi."
        )
    return (
        f"Matched on weather risk (avg {bs['average_risk']:.2f}), selected for shortest travel time "
        f"({_format_duration(bs['total_duration_seconds'])} vs {_format_duration(rs['total_duration_seconds'])})."
    )


def rank_and_recommend_routes(routes: List[Dict]) -> tuple[List[Dict], Dict]:
    """Rank routes from safest/best to worst and attach recommendation metadata."""
    if not routes:
        return [], {}

    ranked = sorted(routes, key=_ranking_key)
    runner_up = ranked[1] if len(ranked) > 1 else None
    reason = _build_reason(ranked[0], runner_up)

    for rank_idx, route in enumerate(ranked, start=1):
        route["rank"] = rank_idx
        route["is_recommended"] = rank_idx == 1
        if rank_idx == 1:
            route["recommendation_note"] = reason
        else:
            s = route["summary"]
            best_s = ranked[0]["summary"]
            deltas = []
            if s["no_travel_miles"] > best_s["no_travel_miles"]:
                deltas.append(f"+{round(s['no_travel_miles'] - best_s['no_travel_miles'], 1)} No Travel mi")
            if s["severe_miles"] > best_s["severe_miles"]:
                deltas.append(f"+{round(s['severe_miles'] - best_s['severe_miles'], 1)} Severe mi")
            if s["high_miles"] > best_s["high_miles"]:
                deltas.append(f"+{round(s['high_miles'] - best_s['high_miles'], 1)} High mi")
            if s["average_risk"] > best_s["average_risk"] + 0.005:
                deltas.append(f"+{s['average_risk'] - best_s['average_risk']:.2f} avg risk")
            time_diff = s["total_duration_seconds"] - best_s["total_duration_seconds"]
            if time_diff > 60:
                deltas.append(f"+{_format_duration(time_diff)} slower")
            elif time_diff < -60:
                deltas.append(f"{_format_duration(-time_diff)} faster but higher risk")
            route["recommendation_note"] = ", ".join(deltas) if deltas else "Comparable alternative"

    recommendation = {
        "recommended_route_id": ranked[0]["id"],
        "recommended_route_name": ranked[0]["name"],
        "reason": reason,
        "all_routes_no_travel": all(r["summary"]["has_no_travel"] for r in ranked),
        "criteria_order": [
            "Fewest No Travel miles",
            "Fewest Severe miles",
            "Fewest High miles",
            "Lowest average risk",
            "Shortest travel time",
        ],
    }

    return ranked, recommendation
