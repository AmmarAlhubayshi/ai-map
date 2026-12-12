from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .evidence import IndicatorEvidence


@dataclass(frozen=True)
class PlaceCandidate:
    osm_type: str
    osm_id: int
    display_name: str
    category: str
    bbox: tuple[float, float, float, float] | None = None
    has_boundary: bool = False

    @property
    def key(self) -> str:
        return f"{self.osm_type}/{self.osm_id}"

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["key"] = self.key
        return value


@dataclass
class SourceStatus:
    source: str
    status: str
    retrieved_at: str
    license: str
    attribution: str
    detail: str = ""


@dataclass
class PlaceAnalysis:
    place: PlaceCandidate
    evidence_counts: dict[str, int]
    total_features: int
    evidence_note: str
    sources: list[SourceStatus] = field(default_factory=list)
    metrics: list[IndicatorEvidence] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    scorecard: dict[str, Any] = field(default_factory=dict)
    memory_record: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "place": self.place.to_dict(),
            "evidence_counts": self.evidence_counts,
            "total_features": self.total_features,
            "evidence_note": self.evidence_note,
            "sources": [asdict(source) for source in self.sources],
            "metrics": [metric.to_dict() for metric in self.metrics],
            "warnings": self.warnings,
            "scorecard": self.scorecard,
            "memory_record": self.memory_record,
        }
