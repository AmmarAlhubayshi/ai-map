from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class KnowledgeStore:
    """Local, append-only record of evidence runs and comparable history."""

    def __init__(self, database: str | Path | None = None):
        raw = str(database or os.getenv("DISTRICT_AGENT_DB", ".district_agent/memory.sqlite3"))
        self._uri = raw == ":memory:"
        self._keeper = None
        if self._uri:
            self.database = f"file:district_agent_{uuid.uuid4().hex}?mode=memory&cache=shared"
            self._keeper = sqlite3.connect(self.database, uri=True)
        else:
            Path(raw).expanduser().parent.mkdir(parents=True, exist_ok=True)
            self.database = str(Path(raw).expanduser())
        with self._session() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS analysis_runs (
                run_id TEXT PRIMARY KEY,
                place_key TEXT NOT NULL,
                display_name TEXT NOT NULL,
                boundary_json TEXT NOT NULL,
                source TEXT NOT NULL,
                source_timestamp TEXT NOT NULL,
                methodology_version TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                evidence_counts_json TEXT NOT NULL,
                evidence_json TEXT NOT NULL DEFAULT '[]',
                scorecard_json TEXT NOT NULL
            )""")
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(analysis_runs)")}
            if "evidence_json" not in columns:
                connection.execute(
                    "ALTER TABLE analysis_runs ADD COLUMN evidence_json TEXT NOT NULL DEFAULT '[]'"
                )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_runs_place_time ON analysis_runs(place_key, recorded_at DESC)")
            connection.execute("""CREATE TABLE IF NOT EXISTS run_reviews (
                run_id TEXT PRIMARY KEY REFERENCES analysis_runs(run_id),
                review_status TEXT NOT NULL CHECK(review_status IN ('approved', 'corrected', 'rejected')),
                reviewer_note TEXT NOT NULL DEFAULT '',
                reviewed_at TEXT NOT NULL
            )""")
            connection.execute("""CREATE TABLE IF NOT EXISTS visual_observations (
                observation_id TEXT PRIMARY KEY,
                place_key TEXT NOT NULL,
                image_sha256 TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                observation_json TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            )""")
            connection.execute("""CREATE TABLE IF NOT EXISTS visual_observation_reviews (
                observation_id TEXT PRIMARY KEY REFERENCES visual_observations(observation_id),
                review_status TEXT NOT NULL CHECK(review_status IN ('approved', 'corrected', 'rejected')),
                reviewer_note TEXT NOT NULL DEFAULT '',
                reviewed_at TEXT NOT NULL
            )""")
            connection.execute("""CREATE TABLE IF NOT EXISTS satellite_search_runs (
                search_id TEXT PRIMARY KEY,
                place_key TEXT NOT NULL,
                catalog TEXT NOT NULL,
                collection TEXT NOT NULL,
                searched_at TEXT NOT NULL,
                query_json TEXT NOT NULL,
                scenes_json TEXT NOT NULL
            )""")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_satellite_place_time "
                "ON satellite_search_runs(place_key, searched_at DESC)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, uri=self._uri)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:
        """Commit or roll back a short transaction and always close its handle."""
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def history(self, place_key: str, limit: int = 5) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                """SELECT analysis_runs.*, run_reviews.review_status, run_reviews.reviewer_note
                   FROM analysis_runs LEFT JOIN run_reviews USING(run_id)
                   WHERE place_key=? ORDER BY recorded_at DESC, analysis_runs.rowid DESC LIMIT ?""",
                (place_key, limit),
            ).fetchall()
        return [self._decode(row) for row in rows]

    def record(self, analysis, methodology_version: str, scorecard: dict[str, Any]) -> dict[str, Any]:
        boundary = json.dumps(analysis.place.bbox, separators=(",", ":"))
        source_entry = analysis.sources[0] if analysis.sources else None
        source = source_entry.source if source_entry else "unknown"
        source_timestamp = source_entry.detail if source_entry else "unknown"
        prior = self.history(analysis.place.key, limit=20)
        comparable = next((item for item in prior if (
            item["boundary_json"] == boundary
            and item["source"] == source
            and item["methodology_version"] == methodology_version
        )), None)
        run_id = str(uuid.uuid4())
        recorded_at = _now()
        counts_json = json.dumps(analysis.evidence_counts, sort_keys=True)
        evidence_json = json.dumps(
            [metric.to_dict() for metric in getattr(analysis, "metrics", [])], sort_keys=True
        )
        scorecard_json = json.dumps(scorecard, sort_keys=True)
        with self._session() as connection:
            connection.execute(
                """INSERT INTO analysis_runs (
                       run_id, place_key, display_name, boundary_json, source, source_timestamp,
                       methodology_version, recorded_at, evidence_counts_json, evidence_json, scorecard_json
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (run_id, analysis.place.key, analysis.place.display_name, boundary, source,
                 source_timestamp, methodology_version, recorded_at, counts_json, evidence_json, scorecard_json),
            )
        delta = None
        if comparable:
            previous = comparable["evidence_counts"]
            delta = {
                key: analysis.evidence_counts.get(key, 0) - previous.get(key, 0)
                for key in sorted(set(analysis.evidence_counts) | set(previous))
            }
        return {
            "run_id": run_id,
            "recorded_at": recorded_at,
            "previous_comparable_run": comparable["run_id"] if comparable else None,
            "feature_count_delta": delta,
            "prior_runs_saved": len(prior),
        }

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["evidence_counts"] = json.loads(result.pop("evidence_counts_json"))
        result["evidence"] = json.loads(result.pop("evidence_json", "[]"))
        result["scorecard"] = json.loads(result.pop("scorecard_json"))
        return result

    def mark_reviewed(self, run_id: str, status: str, note: str = "") -> None:
        if status not in {"approved", "corrected", "rejected"}:
            raise ValueError("Review status must be approved, corrected, or rejected")
        with self._session() as connection:
            exists = connection.execute("SELECT 1 FROM analysis_runs WHERE run_id=?", (run_id,)).fetchone()
            if not exists:
                raise ValueError("Unknown analysis run")
            connection.execute(
                """INSERT INTO run_reviews(run_id, review_status, reviewer_note, reviewed_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(run_id) DO UPDATE SET review_status=excluded.review_status,
                     reviewer_note=excluded.reviewer_note, reviewed_at=excluded.reviewed_at""",
                (run_id, status, note, _now()),
            )

    def record_visual_observation(self, place_key: str, observation: dict[str, Any]) -> str:
        if observation.get("scoring_eligible") is not False or observation.get("review_status") != "unreviewed":
            raise ValueError("Visual observations must be unreviewed and not scoring-eligible")
        metadata = observation.get("metadata") or {}
        image_sha256 = str(observation.get("image_sha256") or "")
        if not place_key.strip() or len(image_sha256) != 64:
            raise ValueError("A place key and SHA-256 image fingerprint are required")
        observation_id = str(uuid.uuid4())
        with self._session() as connection:
            connection.execute(
                "INSERT INTO visual_observations VALUES (?, ?, ?, ?, ?, ?)",
                (observation_id, place_key, image_sha256,
                 json.dumps(metadata, sort_keys=True),
                 json.dumps(observation, sort_keys=True), _now()),
            )
        return observation_id

    def review_visual_observation(self, observation_id: str, status: str, note: str = "") -> None:
        if status not in {"approved", "corrected", "rejected"}:
            raise ValueError("Review status must be approved, corrected, or rejected")
        with self._session() as connection:
            exists = connection.execute(
                "SELECT 1 FROM visual_observations WHERE observation_id=?", (observation_id,)
            ).fetchone()
            if not exists:
                raise ValueError("Unknown visual observation")
            connection.execute(
                """INSERT INTO visual_observation_reviews(observation_id, review_status, reviewer_note, reviewed_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(observation_id) DO UPDATE SET review_status=excluded.review_status,
                     reviewer_note=excluded.reviewer_note, reviewed_at=excluded.reviewed_at""",
                (observation_id, status, note, _now()),
            )

    def approved_visual_context(self, place_key: str, limit: int = 3) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                """SELECT visual_observations.observation_id, visual_observations.recorded_at,
                          visual_observations.image_sha256, visual_observations.observation_json,
                          visual_observation_reviews.review_status, visual_observation_reviews.reviewer_note
                   FROM visual_observations JOIN visual_observation_reviews USING(observation_id)
                   WHERE place_key=? AND review_status='approved'
                   ORDER BY recorded_at DESC LIMIT ?""",
                (place_key, limit),
            ).fetchall()
        return [{
            "observation_id": row["observation_id"],
            "recorded_at": row["recorded_at"],
            "image_sha256": row["image_sha256"],
            "observation": json.loads(row["observation_json"]),
            "review_status": row["review_status"],
            "reviewer_note": row["reviewer_note"],
        } for row in rows]

    def record_satellite_search(self, result: dict[str, Any]) -> dict[str, Any]:
        place_key = str(result.get("place_key") or "").strip()
        if not place_key or not isinstance(result.get("scenes"), list):
            raise ValueError("A place key and scene list are required to record a satellite search")
        prior = self.satellite_history(place_key, limit=100)
        search_id = str(uuid.uuid4())
        query = {
            "search_bbox_wgs84": result.get("search_bbox_wgs84"),
            "lookback_days": result.get("lookback_days"),
            "max_cloud_cover_percent": result.get("max_cloud_cover_percent"),
            "limit": result.get("limit"),
        }
        with self._session() as connection:
            connection.execute(
                "INSERT INTO satellite_search_runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                (search_id, place_key, str(result.get("catalog", "unknown")),
                 str(result.get("collection", "unknown")), str(result.get("searched_at") or _now()),
                 json.dumps(query, sort_keys=True), json.dumps(result["scenes"], sort_keys=True)),
            )
        return {
            "search_id": search_id,
            "previous_search_id": prior[0]["search_id"] if prior else None,
            "prior_searches_saved": len(prior),
        }

    def satellite_history(self, place_key: str, limit: int = 10) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                """SELECT * FROM satellite_search_runs WHERE place_key=?
                   ORDER BY searched_at DESC, rowid DESC LIMIT ?""",
                (place_key, limit),
            ).fetchall()
        return [{
            "search_id": row["search_id"],
            "place_key": row["place_key"],
            "catalog": row["catalog"],
            "collection": row["collection"],
            "searched_at": row["searched_at"],
            "query": json.loads(row["query_json"]),
            "scenes": json.loads(row["scenes_json"]),
        } for row in rows]

    def visual_history(self, place_key: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._session() as connection:
            rows = connection.execute(
                """SELECT visual_observations.observation_id, visual_observations.recorded_at,
                          visual_observations.image_sha256, visual_observations.metadata_json,
                          visual_observations.observation_json, visual_observation_reviews.review_status,
                          visual_observation_reviews.reviewer_note
                   FROM visual_observations LEFT JOIN visual_observation_reviews USING(observation_id)
                   WHERE place_key=? ORDER BY recorded_at DESC LIMIT ?""",
                (place_key, limit),
            ).fetchall()
        return [{
            "observation_id": row["observation_id"],
            "recorded_at": row["recorded_at"],
            "image_sha256": row["image_sha256"],
            "metadata": json.loads(row["metadata_json"]),
            "observation": json.loads(row["observation_json"]),
            "review_status": row["review_status"] or "unreviewed",
            "reviewer_note": row["reviewer_note"] or "",
        } for row in rows]

    def context_for_model(self, place_key: str, limit: int = 3) -> list[dict[str, Any]]:
        """Only human-approved, non-personal examples enter model context."""
        approved = [item for item in self.history(place_key, limit=limit * 5)
                    if item["review_status"] == "approved"][:limit]
        return [{
            "recorded_at": item["recorded_at"],
            "source_timestamp": item["source_timestamp"],
            "methodology_version": item["methodology_version"],
            "evidence_counts": item["evidence_counts"],
            "scorecard": item["scorecard"],
            "review_status": item["review_status"],
        } for item in approved]
