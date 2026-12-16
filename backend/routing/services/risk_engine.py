"""Weather and load-weight risk classification engine.

Implements the exact risk thresholds and load weight escalation rules from the
Weather-Aware Truck Routing specification.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

RISK_LOW = "low"
RISK_MODERATE = "moderate"
RISK_HIGH = "high"
RISK_SEVERE = "severe"
RISK_NO_TRAVEL = "no_travel"

RISK_SCORES: Dict[str, int] = {
    RISK_LOW: 1,
    RISK_MODERATE: 2,
    RISK_HIGH: 3,
    RISK_SEVERE: 4,
    RISK_NO_TRAVEL: 5,
}

RISK_LABELS: Dict[str, str] = {
    RISK_LOW: "Low",
    RISK_MODERATE: "Moderate",
    RISK_HIGH: "High",
    RISK_SEVERE: "Severe",
    RISK_NO_TRAVEL: "No Travel",
}

SCORE_TO_RISK: Dict[int, str] = {v: k for k, v in RISK_SCORES.items()}


@dataclass(frozen=True)
class CheckpointRiskResult:
    overall_level: str
    overall_label: str
    risk_score: int
    wind_level: str
    rain_level: str
    snow_level: str
    base_wind_level: str
    load_escalated: bool
    escalation_reason: Optional[str]
    primary_factors: List[str]

    def to_dict(self) -> Dict:
        return {
            "level": self.overall_level,
            "label": self.overall_label,
            "score": self.risk_score,
            "wind_level": self.wind_level,
            "base_wind_level": self.base_wind_level,
            "rain_level": self.rain_level,
            "snow_level": self.snow_level,
            "load_escalated": self.load_escalated,
            "escalation_reason": self.escalation_reason,
            "primary_factors": self.primary_factors,
        }


def classify_wind(wind_mph: float, load_weight_lbs: float) -> tuple[str, str, bool, Optional[str]]:
    """Classify wind speed (mph) applying load weight escalation rules.

    Base thresholds:
        < 25 mph     -> Low
        25 - 34 mph  -> Moderate  (continuous: 25 <= w < 35)
        35 - 44 mph  -> High      (continuous: 35 <= w < 45)
        45 - 54 mph  -> Severe    (continuous: 45 <= w < 55)
        >= 55 mph    -> No Travel (for any load)

    Load escalation rules:
        >= 55 mph                  -> No Travel (any load)
        45 - 54 mph + > 30,000 lb  -> No Travel
        35 - 44 mph + > 40,000 lb  -> Severe
    """
    w = max(0.0, float(wind_mph))
    weight = max(0.0, float(load_weight_lbs))

    if w >= 55.0:
        return RISK_NO_TRAVEL, RISK_NO_TRAVEL, False, None

    if w >= 45.0:
        base = RISK_SEVERE
        if weight > 30_000.0:
            return (
                RISK_NO_TRAVEL,
                base,
                True,
                f"Wind {w:.1f} mph with load {int(weight):,} lb (>30,000 lb) escalated to No Travel",
            )
        return base, base, False, None

    if w >= 35.0:
        base = RISK_HIGH
        if weight > 40_000.0:
            return (
                RISK_SEVERE,
                base,
                True,
                f"Wind {w:.1f} mph with load {int(weight):,} lb (>40,000 lb) escalated to Severe",
            )
        return base, base, False, None

    if w >= 25.0:
        return RISK_MODERATE, RISK_MODERATE, False, None

    return RISK_LOW, RISK_LOW, False, None


def classify_rain(rain_in_hr: float) -> str:
    """Classify rain rate (in/hr).

    Thresholds:
        < 0.10 in/hr     -> Low
        0.10 - 0.25      -> Moderate (0.10 <= r < 0.25)
        0.25 - 0.50      -> High     (0.25 <= r < 0.50)
        0.50 - 1.00      -> Severe   (0.50 <= r <= 1.00)
        > 1.00           -> No Travel
    """
    r = max(0.0, float(rain_in_hr))
    if r > 1.00:
        return RISK_NO_TRAVEL
    if r >= 0.50:
        return RISK_SEVERE
    if r >= 0.25:
        return RISK_HIGH
    if r >= 0.10:
        return RISK_MODERATE
    return RISK_LOW


def classify_snow(snow_in_hr: float) -> str:
    """Classify snowfall rate (in/hr).

    Thresholds:
        < 0.5 in/hr   -> Low
        0.5 - 1.0     -> Moderate (0.5 <= s < 1.0)
        1.0 - 2.0     -> High     (1.0 <= s < 2.0)
        2.0 - 3.0     -> Severe   (2.0 <= s <= 3.0)
        > 3.0         -> No Travel
    """
    s = max(0.0, float(snow_in_hr))
    if s > 3.0:
        return RISK_NO_TRAVEL
    if s >= 2.0:
        return RISK_SEVERE
    if s >= 1.0:
        return RISK_HIGH
    if s >= 0.5:
        return RISK_MODERATE
    return RISK_LOW


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lbs: float,
) -> CheckpointRiskResult:
    """Evaluate combined weather & load risk at a single checkpoint."""
    wind_level, base_wind_level, load_escalated, escalation_reason = classify_wind(
        wind_mph, load_weight_lbs
    )
    rain_level = classify_rain(rain_in_hr)
    snow_level = classify_snow(snow_in_hr)

    scores = {
        "wind": RISK_SCORES[wind_level],
        "rain": RISK_SCORES[rain_level],
        "snow": RISK_SCORES[snow_level],
    }
    max_score = max(scores.values())
    overall_level = SCORE_TO_RISK[max_score]

    if max_score == RISK_SCORES[RISK_LOW]:
        primary_factors = ["Clear / Low Risk"]
    else:
        primary_factors = []
        if scores["wind"] == max_score:
            primary_factors.append("Wind (Load Escalated)" if load_escalated else "Wind")
        if scores["rain"] == max_score:
            primary_factors.append("Rain")
        if scores["snow"] == max_score:
            primary_factors.append("Snow")

    return CheckpointRiskResult(
        overall_level=overall_level,
        overall_label=RISK_LABELS[overall_level],
        risk_score=max_score,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        base_wind_level=base_wind_level,
        load_escalated=load_escalated,
        escalation_reason=escalation_reason,
        primary_factors=primary_factors,
    )


def compute_heatmap_intensity(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lbs: float,
) -> float:
    """Compute a continuous [0.0, 1.0] risk intensity for smooth WebGL heatmap rendering.

    Blends discrete risk tier with continuous sub-tier progress so the corridor
    heatmap renders smooth weather gradients rather than harsh flat steps.
    """
    res = evaluate_checkpoint_risk(wind_mph, rain_in_hr, snow_in_hr, load_weight_lbs)
    base_tier = (res.risk_score - 1) / 4.0  # 0.0, 0.25, 0.50, 0.75, 1.0

    # Add smooth continuous contribution even within Low tier (0.0 -> 0.24)
    wind_ratio = min(1.0, max(0.0, wind_mph) / 55.0)
    rain_ratio = min(1.0, max(0.0, rain_in_hr) / 1.0)
    snow_ratio = min(1.0, max(0.0, snow_in_hr) / 3.0)
    cont_max = max(wind_ratio, rain_ratio, snow_ratio)

    intensity = max(base_tier, min(1.0, base_tier + cont_max * 0.22))
    return round(min(1.0, max(0.0, intensity)), 3)
