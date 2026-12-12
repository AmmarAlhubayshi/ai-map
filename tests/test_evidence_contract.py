import json
import unittest

from district_agent.agent import render_analysis
from district_agent.evidence import (
    EvidenceSource,
    EvidenceState,
    IndicatorEvidence,
    ObservationPeriod,
)
from district_agent.models import PlaceAnalysis, PlaceCandidate


SOURCE = EvidenceSource(
    source_id="osm_overpass",
    name="OpenStreetMap via Overpass API",
    publisher="OpenStreetMap contributors",
    url="https://www.openstreetmap.org/copyright",
    license="ODbL 1.0",
    attribution="© OpenStreetMap contributors",
)
RETRIEVED = "2026-10-12T12:00:00Z"


class EvidenceContractTests(unittest.TestCase):
    def evidence(self, **overrides):
        values = {
            "indicator_id": "osm_mapped_features.health",
            "status": EvidenceState.AVAILABLE,
            "value": 0,
            "unit": "mapped_feature",
            "transformation": "Count returned mapped features in the selected boundary.",
            "source": SOURCE,
            "retrieved_at": RETRIEVED,
            "period": ObservationPeriod(end="2026-10-12T11:30:00Z"),
            "limitations": ("Source completeness is unknown.",),
        }
        values.update(overrides)
        return IndicatorEvidence(**values)

    def test_measured_zero_is_distinct_from_unavailable_and_serializes_metadata(self):
        record = self.evidence()
        payload = record.to_dict()
        self.assertEqual(payload["status"], "available")
        self.assertEqual(payload["value"], 0)
        self.assertEqual(payload["source"]["license"], "ODbL 1.0")
        self.assertEqual(payload["period"]["end"], "2026-10-12T11:30:00Z")
        json.dumps(payload)

    def test_unavailable_evidence_cannot_be_encoded_as_zero(self):
        record = self.evidence(
            status="unavailable", value=None, source=None, retrieved_at=None,
            period=None, limitations=("The source did not return a usable result.",),
        )
        self.assertEqual(record.to_dict()["status"], "unavailable")
        with self.assertRaisesRegex(ValueError, "must not carry a value"):
            self.evidence(status="unavailable")

    def test_partial_evidence_requires_known_subcomplete_coverage(self):
        record = self.evidence(status="partial", coverage_fraction=0.6)
        self.assertEqual(record.coverage_fraction, 0.6)
        with self.assertRaisesRegex(ValueError, "known coverage fraction"):
            self.evidence(status="partial")
        with self.assertRaisesRegex(ValueError, "below full coverage"):
            self.evidence(coverage_fraction=0.6)

    def test_stale_evidence_keeps_its_value_but_marks_freshness(self):
        record = self.evidence(status="stale", value=12)
        self.assertEqual(record.status, EvidenceState.STALE)
        self.assertEqual(record.value, 12)

    def test_conflicts_never_publish_a_winning_value(self):
        record = self.evidence(
            status="conflict", value=None, conflicting_source_ids=("official", "osm"),
        )
        self.assertEqual(record.to_dict()["conflicting_source_ids"], ["official", "osm"])
        with self.assertRaisesRegex(ValueError, "two distinct"):
            self.evidence(status="conflict", value=None, conflicting_source_ids=("osm", "osm"))
        with self.assertRaisesRegex(ValueError, "must not publish"):
            self.evidence(status="conflict", conflicting_source_ids=("official", "osm"))

    def test_rejects_invalid_source_period_timestamp_and_numeric_values(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            EvidenceSource("x", "X", "Publisher", "http://example.com", "unknown", "X")
        with self.assertRaisesRegex(ValueError, "must include a timezone"):
            self.evidence(retrieved_at="2026-10-12T12:00:00")
        with self.assertRaisesRegex(ValueError, "must not follow"):
            ObservationPeriod(start="2026-10-13", end="2026-10-12")
        with self.assertRaisesRegex(ValueError, "finite"):
            self.evidence(value=float("nan"))
        with self.assertRaisesRegex(ValueError, "Boolean"):
            self.evidence(value=True)

    def test_contract_is_attached_to_analysis_and_rendered_with_provenance(self):
        candidate = PlaceCandidate("relation", 7, "Example", "suburb")
        analysis = PlaceAnalysis(
            candidate, {"health": 0}, 0, "OSM counts only.", metrics=[self.evidence()]
        )
        payload = analysis.to_dict()
        self.assertEqual(payload["metrics"][0]["indicator_id"], "osm_mapped_features.health")
        text = render_analysis(analysis)
        self.assertIn("التغطية غير مقاسة", text)
        self.assertIn("الترخيص ODbL 1.0", text)
        self.assertIn("Source completeness is unknown", text)


if __name__ == "__main__":
    unittest.main()
