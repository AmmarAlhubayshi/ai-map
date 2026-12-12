"""Vendor-neutral, in-memory simulation of privacy-minimized sync.

This module is deliberately not connected to a cloud provider. It accepts only
approved synthetic run summaries, so retry, idempotency, conflict, rollback,
export, and deletion behavior can be exercised before a storage decision.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class SyncState(StrEnum):
    PENDING = "pending"
    SYNCED = "synced"
    FAILED = "failed"
    CONFLICT = "conflict"


_RUN_FIELDS = frozenset({
    "run_id", "recorded_at", "methodology_version", "input_fingerprint",
    "review_status", "sources", "evidence", "simulation_fixture",
})
_SOURCE_FIELDS = frozenset({
    "source_id", "url", "version", "period", "license", "attribution",
    "coverage_status",
})
_EVIDENCE_FIELDS = frozenset({
    "indicator_id", "status", "value", "unit", "transformation",
    "source_id", "retrieved_at", "period", "coverage_fraction",
    "limitations",
})


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("A run payload must be an object")
    unexpected = set(payload) - _RUN_FIELDS
    if unexpected:
        raise ValueError(f"Run payload contains fields outside the approved sync contract: {sorted(unexpected)}")
    required = {"run_id", "recorded_at", "methodology_version", "input_fingerprint", "review_status", "sources", "evidence", "simulation_fixture"}
    missing = required - set(payload)
    if missing:
        raise ValueError(f"Run payload is missing required fields: {sorted(missing)}")
    for name in ("run_id", "recorded_at", "methodology_version", "input_fingerprint"):
        value = payload[name]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    if payload["review_status"] != "approved":
        raise ValueError("Only human-approved run summaries can enter the sync simulation")
    if payload["simulation_fixture"] is not True:
        raise ValueError("The sync simulation accepts synthetic fixtures only")
    for key, allowed in (("sources", _SOURCE_FIELDS), ("evidence", _EVIDENCE_FIELDS)):
        records = payload[key]
        if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
            raise ValueError(f"{key} must be a list of objects")
        for index, item in enumerate(records):
            unexpected_nested = set(item) - allowed
            if unexpected_nested:
                raise ValueError(f"{key}[{index}] contains fields outside the approved sync contract: {sorted(unexpected_nested)}")
    # Round-trip to detach caller-owned objects and reject non-JSON values.
    try:
        return json.loads(_canonical(payload))
    except (TypeError, ValueError) as exc:
        raise ValueError("Run payload must contain finite JSON values only") from exc


@dataclass
class SyncEvent:
    event_id: str
    run_id: str
    payload: dict[str, Any]
    payload_hash: str
    state: SyncState = SyncState.PENDING
    attempts: int = 0
    last_error: str | None = None


class SyncSimulation:
    """In-memory local/remote pair used only with synthetic test records."""

    def __init__(self) -> None:
        self._events: dict[str, SyncEvent] = {}
        self._by_run: dict[str, str] = {}
        self._remote: dict[str, tuple[str, dict[str, Any]]] = {}

    @property
    def events(self) -> tuple[SyncEvent, ...]:
        return tuple(self._events.values())

    def enqueue(self, payload: dict[str, Any]) -> SyncEvent:
        safe_payload = _validate_payload(payload)
        run_id = safe_payload["run_id"]
        digest = hashlib.sha256(_canonical(safe_payload).encode("utf-8")).hexdigest()
        existing_id = self._by_run.get(run_id)
        if existing_id:
            existing = self._events[existing_id]
            if existing.payload_hash == digest:
                return existing
            existing.state = SyncState.CONFLICT
            existing.last_error = "A different payload already exists for this run_id"
            return existing
        event_id = hashlib.sha256(f"district-sync-v1:{run_id}".encode("utf-8")).hexdigest()
        event = SyncEvent(event_id, run_id, safe_payload, digest)
        self._events[event_id] = event
        self._by_run[run_id] = event_id
        return event

    def synchronize(self, *, available: bool = True) -> tuple[SyncEvent, ...]:
        """Deliver pending/failed events once; repeated delivery is idempotent."""
        for event in self._events.values():
            if event.state not in {SyncState.PENDING, SyncState.FAILED}:
                continue
            event.attempts += 1
            if not available:
                event.state = SyncState.FAILED
                event.last_error = "Synthetic transport unavailable"
                continue
            remote = self._remote.get(event.run_id)
            if remote and remote[0] != event.payload_hash:
                event.state = SyncState.CONFLICT
                event.last_error = "Remote run_id already has a different payload"
                continue
            self._remote.setdefault(event.run_id, (event.payload_hash, event.payload))
            event.state = SyncState.SYNCED
            event.last_error = None
        return self.events

    def rollback(self, event_id: str) -> None:
        """Remove one simulated event and its matching remote copy atomically."""
        event = self._events.get(event_id)
        if event is None:
            raise KeyError(event_id)
        remote = self._remote.get(event.run_id)
        if remote and remote[0] != event.payload_hash:
            raise RuntimeError("Refusing rollback because the remote payload has changed")
        self._remote.pop(event.run_id, None)
        self._events.pop(event_id)
        self._by_run.pop(event.run_id, None)

    def export_json(self) -> str:
        """Export simulated state for inspection; contains only allowlisted fields."""
        document = {
            "schema_version": 1,
            "events": [
                {
                    "event_id": event.event_id,
                    "run_id": event.run_id,
                    "payload": event.payload,
                    "payload_hash": event.payload_hash,
                    "state": event.state.value,
                    "attempts": event.attempts,
                    "last_error": event.last_error,
                }
                for event in self._events.values()
            ],
        }
        return json.dumps(document, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)

    def delete(self, event_id: str) -> None:
        """Exercise deletion across the local queue and simulated remote store."""
        self.rollback(event_id)

    def remote_run_ids(self) -> tuple[str, ...]:
        return tuple(self._remote)
