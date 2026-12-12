from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Any


class EvaluationEngine:
    """Versioned weighted scoring rules; refuses uncalibrated criterion scores."""

    def __init__(self, rubric_path: Path | None = None):
        self.rubric_path = rubric_path or Path(__file__).with_name("rubric_v2.json")
        self.rubric = json.loads(self.rubric_path.read_text(encoding="utf-8"))

    @property
    def version(self) -> str:
        return str(self.rubric["version"])

    @property
    def version_key(self) -> str:
        stable = json.dumps(self.rubric, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return f"{self.version}:{hashlib.sha256(stable).hexdigest()[:12]}"

    def evaluate(self, criterion_scores: dict[str, float] | None = None) -> dict[str, Any]:
        supplied = criterion_scores or {}
        criteria = self.rubric["criteria"]
        eligible: list[tuple[float, float]] = []
        pending: list[str] = []
        for criterion in criteria:
            key = criterion["id"]
            score = supplied.get(key)
            if criterion["status"] != "calibrated" or score is None:
                pending.append(key)
                continue
            if not 0 <= float(score) <= 100:
                raise ValueError(f"Score for {key} must be between 0 and 100")
            eligible.append((float(criterion["weight"]), float(score)))

        total_weight = sum(float(item["weight"]) for item in criteria)
        eligible_weight = sum(weight for weight, _ in eligible)
        coverage = eligible_weight / total_weight * 100 if total_weight else 0.0
        score = (
            sum(weight * value for weight, value in eligible) / eligible_weight
            if eligible_weight and coverage >= self.rubric["publish_threshold_percent"]
            else None
        )
        return {
            "methodology_version": self.version,
            "methodology_key": self.version_key,
            "score": round(score, 1) if score is not None else None,
            "evidence_coverage_percent": round(coverage, 1),
            "publish_threshold_percent": self.rubric["publish_threshold_percent"],
            "eligible_criteria": [
                criterion["id"] for criterion in criteria
                if criterion["status"] == "calibrated" and criterion["id"] in supplied
            ],
            "unscored_criteria": pending,
            "criteria": [
                {
                    "id": criterion["id"],
                    "label": criterion.get("label", criterion["id"]),
                    "weight": float(criterion["weight"]),
                    "status": criterion["status"],
                }
                for criterion in criteria
            ],
            "quality_of_life_profile": {
                "status": "profile_only_not_aggregated",
                "aggregate_score": None,
                "dimensions": self.rubric.get("quality_of_life_profile", {}).get("dimensions", []),
            },
            "reason": (
                "insufficient_calibrated_evidence"
                if score is None else "score_available_within_methodology_version"
            ),
        }
