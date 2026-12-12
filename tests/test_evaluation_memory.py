import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from district_agent.evaluation import EvaluationEngine
from district_agent.evidence import EvidenceSource, EvidenceState, IndicatorEvidence
from district_agent.florida_sources import FloridaSourceCatalog
from district_agent.la_catalog import LosAngelesNeighborhoodCatalog
from district_agent.memory import KnowledgeStore
from district_agent.models import PlaceAnalysis, PlaceCandidate, SourceStatus


def make_analysis(counts, *, bbox=(0.0, 0.0, 0.01, 0.01), timestamp="2026-10-12T00:00:00Z"):
    place = PlaceCandidate("relation", 50, "Example District", "suburb", bbox=bbox, has_boundary=True)
    return PlaceAnalysis(
        place=place,
        evidence_counts=counts,
        total_features=sum(counts.values()),
        evidence_note="OSM evidence",
        sources=[SourceStatus("OSM", "ok", timestamp, "ODbL", "OSM contributors", timestamp)],
    )


class EvaluationTests(unittest.TestCase):
    def test_current_unvalidated_rubric_never_emits_a_score(self):
        result = EvaluationEngine().evaluate({"basic_services": 90})
        self.assertIsNone(result["score"])
        self.assertEqual(result["evidence_coverage_percent"], 0)
        self.assertEqual(result["reason"], "insufficient_calibrated_evidence")
        self.assertIn("safety", result["unscored_criteria"])
        self.assertEqual(len(result["criteria"]), 7)
        self.assertEqual(sum(item["weight"] for item in result["criteria"]), 100)
        self.assertTrue(all(item["status"] == "not_calibrated" for item in result["criteria"]))
        self.assertIsNone(result["quality_of_life_profile"]["aggregate_score"])

    def test_formula_is_weighted_and_requires_coverage_gate(self):
        source = Path(__file__).parents[1] / "src" / "district_agent" / "rubric_v2.json"
        rubric = json.loads(source.read_text(encoding="utf-8"))
        for criterion in rubric["criteria"]:
            criterion["status"] = "calibrated" if criterion["id"] != "housing_cost" else "not_calibrated"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "rubric.json"
            path.write_text(json.dumps(rubric), encoding="utf-8")
            result = EvaluationEngine(path).evaluate({
                "basic_services": 70,
                "mobility": 70,
                "environment_green": 70,
                "safety": 70,
                "daily_comfort": 70,
                "urban_planning": 70,
            })
        self.assertEqual(result["evidence_coverage_percent"], 90)
        self.assertEqual(result["score"], 70.0)

    def test_rejects_out_of_range_calibrated_score(self):
        source = Path(__file__).parents[1] / "src" / "district_agent" / "rubric_v2.json"
        rubric = json.loads(source.read_text(encoding="utf-8"))
        for criterion in rubric["criteria"]:
            criterion["status"] = "calibrated"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "rubric.json"
            path.write_text(json.dumps(rubric), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "between 0 and 100"):
                EvaluationEngine(path).evaluate({"basic_services": 101})

    def test_original_weights_sum_to_100_and_qol_is_not_a_scored_criterion(self):
        engine = EvaluationEngine()
        weights = {item["id"]: item["weight"] for item in engine.rubric["criteria"]}
        self.assertEqual(weights, {
            "basic_services": 20, "mobility": 20, "environment_green": 15,
            "safety": 15, "daily_comfort": 10, "housing_cost": 10,
            "urban_planning": 10,
        })
        self.assertEqual(sum(weights.values()), 100)
        self.assertNotIn("quality_of_life", weights)


class KnowledgeStoreTests(unittest.TestCase):
    def test_persists_history_and_compares_only_same_boundary_and_method(self):
        store = KnowledgeStore(":memory:")
        first = store.record(make_analysis({"health": 2}), "rubric-v1", {"score": None})
        second = store.record(
            make_analysis({"health": 5}, timestamp="2026-10-13T00:00:00Z"),
            "rubric-v1", {"score": None},
        )
        self.assertIsNone(first["feature_count_delta"])
        self.assertEqual(second["feature_count_delta"]["health"], 3)
        store.mark_reviewed(second["run_id"], "approved", "checked against source")
        history = store.history("relation/50")
        self.assertEqual(history[0]["review_status"], "approved")
        changed_method = store.record(make_analysis({"health": 6}), "rubric-v2", {"score": None})
        self.assertIsNone(changed_method["feature_count_delta"])

    def test_review_status_is_restricted(self):
        store = KnowledgeStore(":memory:")
        with self.assertRaisesRegex(ValueError, "Review status"):
            store.mark_reviewed("missing", "train")

    def test_persists_source_linked_evidence_contract(self):
        source = EvidenceSource(
            "osm_overpass", "OpenStreetMap via Overpass API", "OpenStreetMap contributors",
            "https://www.openstreetmap.org/copyright", "ODbL 1.0", "© OpenStreetMap contributors",
        )
        metric = IndicatorEvidence(
            indicator_id="osm_mapped_features.health", status=EvidenceState.AVAILABLE,
            value=0, unit="mapped_feature", transformation="Count returned mapped OSM elements.",
            source=source, retrieved_at="2026-10-12T12:00:00Z",
            limitations=("A mapped zero does not prove real-world absence.",),
        )
        analysis = make_analysis({"health": 0})
        analysis.metrics = [metric]
        store = KnowledgeStore(":memory:")
        store.record(analysis, "rubric-v1", {"score": None})
        saved = store.history("relation/50")[0]["evidence"][0]
        self.assertEqual(saved["status"], "available")
        self.assertEqual(saved["value"], 0)
        self.assertEqual(saved["source"]["license"], "ODbL 1.0")

    def test_migrates_legacy_run_table_without_losing_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy.sqlite3"
            connection = sqlite3.connect(path)
            try:
                with connection:
                    connection.execute("""CREATE TABLE analysis_runs (
                        run_id TEXT PRIMARY KEY, place_key TEXT NOT NULL, display_name TEXT NOT NULL,
                        boundary_json TEXT NOT NULL, source TEXT NOT NULL, source_timestamp TEXT NOT NULL,
                        methodology_version TEXT NOT NULL, recorded_at TEXT NOT NULL,
                        evidence_counts_json TEXT NOT NULL, scorecard_json TEXT NOT NULL
                    )""")
                    connection.execute(
                        "INSERT INTO analysis_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        ("old-run", "relation/50", "Example", "[0,0,1,1]", "OSM", "old",
                         "rubric-v1", "2026-01-01T00:00:00Z", '{"health": 3}', '{"score": null}'),
                    )
            finally:
                connection.close()
            store = KnowledgeStore(path)
            saved = store.history("relation/50")[0]
            self.assertEqual(saved["run_id"], "old-run")
            self.assertEqual(saved["evidence_counts"], {"health": 3})
            self.assertEqual(saved["evidence"], [])
            connection = sqlite3.connect(path)
            try:
                columns = {row[1] for row in connection.execute("PRAGMA table_info(analysis_runs)")}
            finally:
                connection.close()
            self.assertIn("evidence_json", columns)

    def test_only_approved_history_is_sent_back_to_the_model(self):
        store = KnowledgeStore(":memory:")
        saved = store.record(make_analysis({"health": 3}), "rubric-v1", {"score": None})
        self.assertEqual(store.context_for_model("relation/50"), [])
        store.mark_reviewed(saved["run_id"], "approved")
        context = store.context_for_model("relation/50")
        self.assertEqual(len(context), 1)
        self.assertEqual(context[0]["review_status"], "approved")

    def test_satellite_searches_are_kept_separately_from_scored_runs(self):
        store = KnowledgeStore(":memory:")
        result = {
            "place_key": "relation/50", "catalog": "Copernicus STAC",
            "collection": "sentinel-2-l2a", "searched_at": "2026-10-12T00:00:00Z",
            "search_bbox_wgs84": [0, 0, 1, 1], "lookback_days": 120,
            "max_cloud_cover_percent": 80, "limit": 5,
            "scenes": [{"id": "scene-1", "acquired_on": "2026-10-11"}],
        }
        first = store.record_satellite_search(result)
        second = store.record_satellite_search(result)
        history = store.satellite_history("relation/50")
        self.assertIsNone(first["previous_search_id"])
        self.assertEqual(second["previous_search_id"], first["search_id"])
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["scenes"][0]["id"], "scene-1")


class LosAngelesCatalogTests(unittest.TestCase):
    def test_official_catalog_has_99_named_areas_and_discloses_scope(self):
        catalog = LosAngelesNeighborhoodCatalog()
        self.assertEqual(len(catalog.records), 99)
        context = catalog.context_for("Hollywood, Los Angeles, California")
        self.assertIsNotNone(context)
        self.assertEqual(context["boundary_count"], 99)
        self.assertIn("not a complete canonical list", context["limitation"])


class FloridaSourceCatalogTests(unittest.TestCase):
    def test_florida_context_is_source_guidance_and_refuses_unearned_ranking(self):
        catalog = FloridaSourceCatalog()
        self.assertIsNone(catalog.context_for("Los Angeles"))
        context = catalog.context_for("best neighborhoods in Florida")
        self.assertIsNotNone(context)
        self.assertEqual(len(context["source_registry"]), 10)
        self.assertEqual(context["scoring_readiness"]["calibrated_criteria"], [])
        self.assertIn("do not rank", context["instruction"])
        self.assertIn("never rename it a neighborhood", context["geography_policy"])


if __name__ == "__main__":
    unittest.main()
