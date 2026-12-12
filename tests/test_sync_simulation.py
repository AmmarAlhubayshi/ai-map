from __future__ import annotations

import json
import unittest

from district_agent.sync_simulation import SyncSimulation, SyncState


def synthetic_run(run_id: str = "synthetic-run-001", *, value: int = 12) -> dict:
    return {
        "run_id": run_id,
        "recorded_at": "2026-10-13T09:00:00+00:00",
        "methodology_version": "synthetic-v1",
        "input_fingerprint": "a" * 64,
        "review_status": "approved",
        "simulation_fixture": True,
        "sources": [{
            "source_id": "synthetic-source",
            "url": "https://example.invalid/source",
            "version": "fixture-v1",
            "period": "2026-01",
            "license": "CC0-1.0",
            "attribution": "Synthetic fixture",
            "coverage_status": "available",
        }],
        "evidence": [{
            "indicator_id": "synthetic-indicator",
            "status": "available",
            "value": value,
            "unit": "items",
            "transformation": "count fixture features",
            "source_id": "synthetic-source",
            "retrieved_at": "2026-10-13T09:00:00+00:00",
            "period": "2026-01",
            "coverage_fraction": 1.0,
            "limitations": ["synthetic only"],
        }],
    }


class SyncSimulationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sync = SyncSimulation()

    def test_repeated_enqueue_and_delivery_are_idempotent(self) -> None:
        first = self.sync.enqueue(synthetic_run())
        second = self.sync.enqueue(synthetic_run())
        self.assertIs(first, second)
        self.sync.synchronize()
        self.sync.synchronize()
        self.assertEqual(first.state, SyncState.SYNCED)
        self.assertEqual(first.attempts, 1)
        self.assertEqual(self.sync.remote_run_ids(), ("synthetic-run-001",))

    def test_transport_failure_can_retry_without_duplicate_remote_record(self) -> None:
        event = self.sync.enqueue(synthetic_run())
        self.sync.synchronize(available=False)
        self.assertEqual(event.state, SyncState.FAILED)
        self.assertEqual(event.attempts, 1)
        self.sync.synchronize()
        self.assertEqual(event.state, SyncState.SYNCED)
        self.assertEqual(event.attempts, 2)
        self.assertEqual(self.sync.remote_run_ids(), ("synthetic-run-001",))

    def test_conflicting_reuse_of_run_id_is_never_overwritten(self) -> None:
        original = self.sync.enqueue(synthetic_run(value=12))
        self.sync.synchronize()
        conflict = self.sync.enqueue(synthetic_run(value=13))
        self.assertIs(original, conflict)
        self.assertEqual(conflict.state, SyncState.CONFLICT)
        self.assertEqual(self.sync._remote[conflict.run_id][1]["evidence"][0]["value"], 12)

    def test_rollback_and_delete_remove_both_copies(self) -> None:
        event = self.sync.enqueue(synthetic_run())
        self.sync.synchronize()
        self.sync.rollback(event.event_id)
        self.assertEqual(self.sync.events, ())
        self.assertEqual(self.sync.remote_run_ids(), ())
        with self.assertRaises(KeyError):
            self.sync.delete(event.event_id)

    def test_export_contains_only_allowlisted_synthetic_payload(self) -> None:
        self.sync.enqueue(synthetic_run())
        exported = self.sync.export_json()
        parsed = json.loads(exported)
        self.assertEqual(parsed["schema_version"], 1)
        self.assertEqual(parsed["events"][0]["payload"]["run_id"], "synthetic-run-001")
        self.assertNotIn("location", exported)
        self.assertNotIn("coordinates", exported)

    def test_rejects_unapproved_and_location_bearing_payloads(self) -> None:
        unapproved = synthetic_run()
        unapproved["review_status"] = "pending"
        with self.assertRaisesRegex(ValueError, "human-approved"):
            self.sync.enqueue(unapproved)
        non_fixture = synthetic_run()
        non_fixture["simulation_fixture"] = False
        with self.assertRaisesRegex(ValueError, "synthetic fixtures only"):
            self.sync.enqueue(non_fixture)
        with_location = synthetic_run()
        with_location["coordinates"] = [46.7, 24.7]
        with self.assertRaisesRegex(ValueError, "outside the approved sync contract"):
            self.sync.enqueue(with_location)
        with_nested_location = synthetic_run()
        with_nested_location["evidence"][0]["place_name"] = "Private test place"
        with self.assertRaisesRegex(ValueError, "outside the approved sync contract"):
            self.sync.enqueue(with_nested_location)


if __name__ == "__main__":
    unittest.main()
