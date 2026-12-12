"""Typed, validated evidence contracts shared by source adapters and reports.

The contract describes the state of evidence, not the quality of a place. It
deliberately keeps an unavailable value distinct from a measured zero.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
from math import isfinite
from urllib.parse import urlparse


# allowed: no extra condition beyond attribution; conditional: permitted with stated conditions
# (for example share-alike); restricted: not permitted; unknown: terms not reviewed.
LICENSE_TERMS = frozenset({"allowed", "conditional", "restricted", "unknown"})


class EvidenceState(StrEnum):
    AVAILABLE = "available"
    PARTIAL = "partial"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    CONFLICT = "conflict"


def _parse_iso(value: str, field_name: str, *, timezone_required: bool = False) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty ISO date or timestamp")
    normalized = value.strip()
    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.combine(date.fromisoformat(normalized), datetime.min.time())
        except ValueError as exc:
            raise ValueError(f"{field_name} must be an ISO date or timestamp") from exc
    if timezone_required and parsed.tzinfo is None:
        raise ValueError(f"{field_name} must include a timezone")
    return parsed


@dataclass(frozen=True)
class EvidenceSource:
    source_id: str
    name: str
    publisher: str
    url: str
    license: str
    attribution: str
    # Machine-readable licence terms. "unknown" is the default and is never treated as permission.
    redistribution: str = "unknown"
    commercial_use: str = "unknown"

    def __post_init__(self) -> None:
        for field_name in ("redistribution", "commercial_use"):
            if getattr(self, field_name) not in LICENSE_TERMS:
                raise ValueError(f"Evidence source {field_name} must be one of {sorted(LICENSE_TERMS)}")
        for field_name in ("source_id", "name", "publisher", "license", "attribution"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Evidence source {field_name} must not be empty")
        if not isinstance(self.url, str):
            raise ValueError("Evidence source URL must be an HTTPS URL")
        parsed_url = urlparse(self.url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            raise ValueError("Evidence source URL must use HTTPS")


@dataclass(frozen=True)
class ObservationPeriod:
    start: str | None = None
    end: str | None = None

    def __post_init__(self) -> None:
        start = _parse_iso(self.start, "period start") if self.start else None
        end = _parse_iso(self.end, "period end") if self.end else None
        if start and end:
            if (start.tzinfo is None) != (end.tzinfo is None):
                raise ValueError("Observation period endpoints must use compatible timezone forms")
            if start > end:
                raise ValueError("Observation period start must not follow its end")


@dataclass(frozen=True)
class IndicatorEvidence:
    indicator_id: str
    status: EvidenceState
    value: int | float | str | None
    unit: str
    transformation: str
    source: EvidenceSource | None = None
    retrieved_at: str | None = None
    period: ObservationPeriod | None = None
    coverage_fraction: float | None = None
    limitations: tuple[str, ...] = ()
    conflicting_source_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        try:
            state = EvidenceState(self.status)
        except ValueError as exc:
            raise ValueError(f"Unknown evidence status: {self.status}") from exc
        object.__setattr__(self, "status", state)

        for field_name in ("indicator_id", "unit", "transformation"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must not be empty")
        if self.value is not None and not isinstance(self.value, (int, float, str)):
            raise ValueError("Indicator value must be numeric, text, or unavailable")
        if isinstance(self.value, bool):
            raise ValueError("Boolean values are not valid indicator measurements")
        if isinstance(self.value, (int, float)) and not isfinite(float(self.value)):
            raise ValueError("Indicator values must be finite")
        if self.coverage_fraction is not None:
            if isinstance(self.coverage_fraction, bool) or not isfinite(self.coverage_fraction) or not 0 <= self.coverage_fraction <= 1:
                raise ValueError("coverage_fraction must be between 0 and 1")
        if self.retrieved_at is not None:
            _parse_iso(self.retrieved_at, "retrieved_at", timezone_required=True)

        if state in {EvidenceState.AVAILABLE, EvidenceState.PARTIAL, EvidenceState.STALE}:
            if self.value is None or self.source is None or self.retrieved_at is None:
                raise ValueError(f"{state.value} evidence requires a value, source, and retrieval time")
        if state is EvidenceState.UNAVAILABLE:
            if self.value is not None or self.coverage_fraction is not None:
                raise ValueError("Unavailable evidence must not carry a value or coverage")
            if self.conflicting_source_ids:
                raise ValueError("Unavailable evidence cannot declare conflicting sources")
        if state is EvidenceState.PARTIAL:
            if self.coverage_fraction is None or self.coverage_fraction >= 1:
                raise ValueError("Partial evidence requires a known coverage fraction below 1")
        if state is EvidenceState.AVAILABLE and self.coverage_fraction is not None and self.coverage_fraction < 1:
            raise ValueError("Evidence below full coverage must use partial status")
        if state is EvidenceState.CONFLICT:
            if self.value is not None:
                raise ValueError("Conflicting evidence must not publish one winning value")
            if len(set(self.conflicting_source_ids)) < 2:
                raise ValueError("Conflicting evidence requires at least two distinct source IDs")
            if any(not isinstance(source_id, str) or not source_id.strip() for source_id in self.conflicting_source_ids):
                raise ValueError("Conflicting source IDs must be non-empty strings")
            if self.retrieved_at is None:
                raise ValueError("Conflicting evidence requires a retrieval time")

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["status"] = self.status.value
        result["limitations"] = list(self.limitations)
        result["conflicting_source_ids"] = list(self.conflicting_source_ids)
        return result


class FailureKind(StrEnum):
    """Why a source gave no usable result. A failure is never evidence of absence."""

    TIMEOUT = "timeout"
    HTTP_ERROR = "http_error"
    INVALID_RESPONSE = "invalid_response"
    NETWORK_ERROR = "network_error"


def unavailable_from_failure(
    indicator_id: str, unit: str, transformation: str, kind: FailureKind | str, detail: str = ""
) -> IndicatorEvidence:
    """Evidence record for a request that failed: unavailable, no value, no coverage."""
    failure = FailureKind(kind)
    note = f"Source request failed ({failure.value}); no value was obtained."
    if detail:
        note = f"{note} {detail}"
    return IndicatorEvidence(
        indicator_id=indicator_id, status=EvidenceState.UNAVAILABLE, value=None, unit=unit,
        transformation=transformation, limitations=(note, "A failed request does not show the feature is absent."),
    )


@dataclass(frozen=True)
class FreshnessPolicy:
    """Maximum evidence age. The number is supplied by the caller; this module sets no default.

    Any value is a hypothesis until the product owner approves it (see decisions.md).
    """

    max_age_days: int

    def __post_init__(self) -> None:
        if isinstance(self.max_age_days, bool) or not isinstance(self.max_age_days, int) or self.max_age_days <= 0:
            raise ValueError("max_age_days must be a positive integer")


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def apply_freshness(evidence: IndicatorEvidence, now: datetime, policy: FreshnessPolicy) -> IndicatorEvidence:
    """Mark available/partial evidence stale when its observation (else retrieval) time is too old.

    Age is measured from the end of the observation period when present, otherwise from the
    retrieval time. Unavailable and conflicting evidence is returned unchanged.
    """
    if now.tzinfo is None:
        raise ValueError("now must include a timezone")
    if evidence.status not in {EvidenceState.AVAILABLE, EvidenceState.PARTIAL}:
        return evidence
    reference_text = (evidence.period.end if evidence.period and evidence.period.end else evidence.retrieved_at)
    reference = _as_utc(_parse_iso(reference_text, "reference time"))
    if reference > _as_utc(now):
        raise ValueError("Evidence time lies in the future")
    if _as_utc(now) - reference > timedelta(days=policy.max_age_days):
        return replace(
            evidence, status=EvidenceState.STALE,
            limitations=evidence.limitations + (f"Older than the {policy.max_age_days}-day freshness policy.",),
        )
    return evidence


def publication_blockers(evidence: IndicatorEvidence, *, redistribute: bool, commercial: bool) -> list[str]:
    """Reasons evidence may not be used as requested. Empty means no licence blocker was found.

    This reads declared terms only; it is not legal advice. "unknown" blocks, "conditional" does not
    (its conditions must be met and shown with the value).
    """
    if evidence.source is None:
        return ["no source declared"]
    blockers = []
    for wanted, name, term in (
        (redistribute, "redistribution", evidence.source.redistribution),
        (commercial, "commercial use", evidence.source.commercial_use),
    ):
        if wanted and term == "restricted":
            blockers.append(f"{name} is restricted by {evidence.source.source_id}")
        elif wanted and term == "unknown":
            blockers.append(f"{name} terms of {evidence.source.source_id} are not reviewed")
    return blockers
