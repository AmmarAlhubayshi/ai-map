"""Hansen Gravity Accessibility Model & Multi-Modal Walkability Engine.

Inspired by:
- Walter G. Hansen (1959): "How Accessibility Shapes Land Use" (Journal of the American Institute of Planners).
- mushroomsandchai/osm (https://github.com/mushroomsandchai/osm, MIT License)
- codeblu007/walkability-analysis (https://github.com/codeblu007/walkability-analysis, MIT License)
- kcredit/Walkable-Accessibility-Score (https://github.com/kcredit/Walkable-Accessibility-Score, MIT License)
- Poseidon-t/walkability-methodology (https://github.com/Poseidon-t/walkability-methodology, MIT License)

Features:
- Hansen spatial gravity model: A_i = sum_j (O_j * exp(-beta * d_ij))
- Multi-distance cumulative opportunity counters (400m / 5 min, 800m / 10 min, 1200m / 15 min).
- Domain-specific accessibility scores (parks/green, education, healthcare, retail/food, public transit).
- Composite walkability synthesis integrating street network connectivity and sidewalk infrastructure.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from district_agent.geo_utils import haversine_distance_m


@dataclass
class DestinationFacility:
    id: str
    category: str  # "green_space", "education", "healthcare", "grocery", "transit"
    lat: float
    lon: float
    weight: float = 1.0
    name: str = ""


# Default empirical decay parameters (meters^-1)
# beta = 0.0015 corresponds to ~0.50 weight at ~460m and ~0.22 at 1000m (typical pedestrian decay)
DEFAULT_PEDESTRIAN_BETA = 0.0015


def hansen_distance_decay(distance_m: float, beta: float = DEFAULT_PEDESTRIAN_BETA, decay_type: str = "exponential") -> float:
    """Computes accessibility decay weight in range [0.0, 1.0]."""
    if distance_m <= 0.0:
        return 1.0
    if decay_type == "gaussian":
        # exp(-(d / d0)^2) where d0 ~ 800m
        d0 = 800.0
        return math.exp(-((distance_m / d0) ** 2))
    elif decay_type == "power":
        return 1.0 / (1.0 + (distance_m / 400.0) ** 2)
    else:  # exponential (Hansen standard)
        return math.exp(-beta * distance_m)


def compute_hansen_accessibility(
    origin_lat: float,
    origin_lon: float,
    destinations: List[DestinationFacility],
    beta: float = DEFAULT_PEDESTRIAN_BETA,
    decay_type: str = "exponential",
) -> Dict[str, Any]:
    """Computes Hansen accessibility score and multi-distance opportunity counts.
    
    Returns breakdown across domains, counts within 400m, 800m, 1200m,
    and normalized score out of 100.
    """
    domain_scores: Dict[str, float] = {
        "green_space": 0.0,
        "education": 0.0,
        "healthcare": 0.0,
        "grocery": 0.0,
        "transit": 0.0,
    }
    counts_400m: Dict[str, int] = {k: 0 for k in domain_scores}
    counts_800m: Dict[str, int] = {k: 0 for k in domain_scores}
    counts_1200m: Dict[str, int] = {k: 0 for k in domain_scores}

    for dest in destinations:
        cat = dest.category if dest.category in domain_scores else "grocery"
        dist_m = haversine_distance_m(origin_lat, origin_lon, dest.lat, dest.lon)

        # Decay weight
        w = hansen_distance_decay(dist_m, beta=beta, decay_type=decay_type)
        domain_scores[cat] += dest.weight * w

        if dist_m <= 400.0:
            counts_400m[cat] += 1
            counts_800m[cat] += 1
            counts_1200m[cat] += 1
        elif dist_m <= 800.0:
            counts_800m[cat] += 1
            counts_1200m[cat] += 1
        elif dist_m <= 1200.0:
            counts_1200m[cat] += 1

    # Normalize domain scores using asymptotic saturation: 100 * (1 - exp(-raw / target))
    # Target raw score of ~3.0 yields ~95 points
    normalized_domains = {}
    for cat, raw in domain_scores.items():
        saturation = 100.0 * (1.0 - math.exp(-raw / 1.5))
        normalized_domains[cat] = round(min(100.0, max(0.0, saturation)), 1)

    # Domain weights for composite accessibility:
    # 25% transit, 25% green, 20% grocery, 15% education, 15% health
    composite_access = (
        normalized_domains["transit"] * 0.25
        + normalized_domains["green_space"] * 0.25
        + normalized_domains["grocery"] * 0.20
        + normalized_domains["education"] * 0.15
        + normalized_domains["healthcare"] * 0.15
    )

    return {
        "raw_domain_scores": {k: round(v, 3) for k, v in domain_scores.items()},
        "normalized_domains": normalized_domains,
        "composite_accessibility_score": round(composite_access, 1),
        "cumulative_counts_400m": counts_400m,
        "cumulative_counts_800m": counts_800m,
        "cumulative_counts_1200m": counts_1200m,
        "total_destinations_assessed": len(destinations),
    }


def compute_composite_walkability(
    hansen_accessibility_score: float,
    network_connectivity_grade: float,
    sidewalk_coverage_pct: float = 70.0,
    slope_penalty_pct: float = 0.0,
) -> Dict[str, Any]:
    """Synthesizes overall Walkability Index [0, 100] combining:
    - Service Accessibility (Hansen gravity): 50%
    - Street Network Connectivity (Gamma & intersections): 30%
    - Sidewalk / Pedestrian Infrastructure: 20%
    - Terrain Slope Penalty: deduction up to 15 points
    """
    base_score = (
        hansen_accessibility_score * 0.50
        + network_connectivity_grade * 0.30
        + min(100.0, max(0.0, sidewalk_coverage_pct)) * 0.20
    )
    final_score = max(0.0, min(100.0, base_score - slope_penalty_pct))

    if final_score >= 80.0:
        walkability_grade = "walker_paradise"
        label_ar = "جنة للمشاة (خدمات متكاملة وشبكة عالية الاتصال)"
    elif final_score >= 65.0:
        walkability_grade = "very_walkable"
        label_ar = "حي قابل للمشي بشكل كبير"
    elif final_score >= 50.0:
        walkability_grade = "somewhat_walkable"
        label_ar = "حي متوسط المشي (يتطلب سيارة لبعض المهام)"
    else:
        walkability_grade = "car_dependent"
        label_ar = "حي معتمد على المركبات"

    return {
        "walkability_score": round(final_score, 1),
        "grade": walkability_grade,
        "label_ar": label_ar,
        "components": {
            "hansen_accessibility": round(hansen_accessibility_score, 1),
            "network_connectivity": round(network_connectivity_grade, 1),
            "sidewalk_coverage": round(sidewalk_coverage_pct, 1),
            "slope_penalty": round(slope_penalty_pct, 1),
        },
    }
