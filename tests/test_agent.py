import unittest
import io
import json
from unittest.mock import patch

from district_agent.agent import NeighborhoodAgent
from district_agent.models import PlaceCandidate
from district_agent.memory import KnowledgeStore
from district_agent.providers import OverpassEvidenceProvider
from district_agent.providers import NominatimGeocoder


class FakeModel:
    def __init__(self, calls):
        self.calls = iter(calls)

    def chat(self, messages, tools):
        return next(self.calls)


class FakeGeocoder:
    def search(self, query):
        return []


class FakeEvidenceProvider:
    def analyze(self, candidate):
        raise AssertionError("not expected")


class AgentSafetyTests(unittest.TestCase):
    def setUp(self):
        self.place = PlaceCandidate("relation", 123, "Example", "suburb", has_boundary=True)

    def test_refuses_to_answer_without_tool_evidence(self):
        agent = NeighborhoodAgent(FakeModel([{"content": "The area is excellent."}]), FakeGeocoder(), FakeEvidenceProvider(), KnowledgeStore(":memory:"))
        with self.assertRaisesRegex(RuntimeError, "من دون أدلة"):
            agent.answer("حلل", self.place)

    def test_formats_tool_result_without_using_model_narration(self):
        from district_agent.models import PlaceAnalysis

        class Evidence:
            def analyze(self, candidate):
                return PlaceAnalysis(
                    place=candidate,
                    evidence_counts={"health": 2, "education": 0},
                    total_features=2,
                    evidence_note="counts are incomplete",
                )

        model = FakeModel([
            {"tool_calls": [{"function": {"name": "analyze_place", "arguments": {"candidate_key": "relation/123"}}}]}
        ])
        agent = NeighborhoodAgent(model, FakeGeocoder(), Evidence(), KnowledgeStore(":memory:"))
        answer = agent.answer("حلل", self.place)
        self.assertIn("الصحة: 2", answer)
        self.assertIn("التعليم: 0", answer)
        self.assertNotIn("excellent", answer)
        self.assertIn("الدرجة الكلية: غير متاحة", answer)
        self.assertIn("حُفظ التشغيل", answer)

    def test_rejects_unselected_place(self):
        agent = NeighborhoodAgent(FakeModel([{
            "tool_calls": [{"function": {"name": "analyze_place", "arguments": {"candidate_key": "relation/999"}}}]
        }]), FakeGeocoder(), FakeEvidenceProvider(), KnowledgeStore(":memory:"))
        with self.assertRaisesRegex(RuntimeError, "لم يختره المستخدم"):
            agent.answer("حلل", self.place)

    def test_accepts_json_encoded_tool_arguments(self):
        from district_agent.models import PlaceAnalysis

        class Evidence:
            def analyze(self, candidate):
                return PlaceAnalysis(candidate, {"health": 1}, 1, "OSM counts")

        model = FakeModel([{
            "tool_calls": [{"function": {
                "name": "analyze_place",
                "arguments": '{"candidate_key":"relation/123"}',
            }}]
        }])
        agent = NeighborhoodAgent(model, FakeGeocoder(), Evidence(), KnowledgeStore(":memory:"))
        self.assertIn("الصحة: 1", agent.answer("حلل", self.place))

    def test_rejects_multiple_tool_calls_in_one_turn(self):
        agent = NeighborhoodAgent(FakeModel([{
            "tool_calls": [
                {"function": {"name": "analyze_place", "arguments": {"candidate_key": "relation/123"}}},
                {"function": {"name": "analyze_place", "arguments": {"candidate_key": "relation/123"}}},
            ]
        }]), FakeGeocoder(), FakeEvidenceProvider(), KnowledgeStore(":memory:"))
        with self.assertRaisesRegex(RuntimeError, "أداة تحليل واحدة"):
            agent.answer("حلل", self.place)

    def test_routes_satellite_request_to_catalog_without_scoring(self):
        class SatelliteCatalog:
            def search(self, place, **kwargs):
                return {
                    "catalog": "Copernicus STAC", "collection": "sentinel-2-l2a",
                    "place_key": place.key, "place_name": place.display_name,
                    "searched_at": "now", "scenes": [],
                    "lookback_days": kwargs["lookback_days"],
                    "max_cloud_cover_percent": kwargs["max_cloud_cover"],
                    "scenes": [], "limitations": [], "attribution": "Copernicus",
                }

        model = FakeModel([{
            "tool_calls": [{"function": {
                "name": "search_satellite_scenes",
                "arguments": {"candidate_key": "relation/123", "lookback_days": 60},
            }}]
        }])
        agent = NeighborhoodAgent(
            model, FakeGeocoder(), FakeEvidenceProvider(), KnowledgeStore(":memory:"),
            satellite_catalog=SatelliteCatalog(),
        )
        answer = agent.answer("أريد أحدث صور الأقمار الصناعية للحي", self.place)
        self.assertIn("Sentinel-2", answer)
        self.assertIn("لا يعني غياب الصور", answer)


class OverpassProviderTests(unittest.TestCase):
    def test_way_area_uses_map_to_area(self):
        place = PlaceCandidate("way", 1_300_000_000, "Example", "suburb", has_boundary=True)
        self.assertEqual(OverpassEvidenceProvider._area_statement(place), "way(1300000000);map_to_area->.searchArea;")

    def test_node_cannot_be_analyzed_as_area(self):
        place = PlaceCandidate("node", 42, "Example", "city", has_boundary=False)
        with self.assertRaisesRegex(ValueError, "حدوداً مكانية"):
            OverpassEvidenceProvider._area_statement(place)

    def test_only_place_areas_can_be_selected_as_neighborhood_boundaries(self):
        self.assertTrue(NominatimGeocoder._is_area_boundary("relation", "suburb"))
        self.assertTrue(NominatimGeocoder._is_area_boundary("relation", "administrative"))
        self.assertTrue(NominatimGeocoder._is_area_boundary("way", "administrative"))
        self.assertFalse(NominatimGeocoder._is_area_boundary("way", "residential"))
        self.assertFalse(NominatimGeocoder._is_area_boundary("node", "suburb"))

    def test_rejects_missing_or_oversized_bounds_before_network_call(self):
        provider = OverpassEvidenceProvider()
        missing = PlaceCandidate("relation", 4, "Example", "suburb", has_boundary=True)
        with self.assertRaisesRegex(ValueError, "لم يعطِ حدوداً"):
            provider.analyze(missing)
        oversized = PlaceCandidate(
            "relation", 5, "Example", "district", bbox=(-1, -1, 1, 1), has_boundary=True
        )
        with self.assertRaisesRegex(ValueError, "أوسع من نطاق حي"):
            provider.analyze(oversized)
        invalid = PlaceCandidate(
            "relation", 6, "Invalid bounds", "neighbourhood",
            bbox=(float("nan"), 34.0, -118.0, 35.0), has_boundary=True,
        )
        with self.assertRaisesRegex(ValueError, "إحداثيات غير صالحة"):
            provider.analyze(invalid)

    def test_successful_empty_response_is_a_measured_zero_with_source_contract(self):
        place = PlaceCandidate(
            "relation", 7, "Example", "suburb", bbox=(-118.25, 34.05, -118.24, 34.06), has_boundary=True
        )

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        body = {"elements": [], "osm3s": {"timestamp_osm_base": "2026-10-12T11:30:00Z"}}
        with patch("district_agent.providers.urlopen", return_value=Response(json.dumps(body).encode())):
            result = OverpassEvidenceProvider().analyze(place)

        self.assertEqual(result.evidence_counts["health"], 0)
        self.assertEqual(len(result.metrics), len(result.evidence_counts))
        self.assertTrue(all(metric.status.value == "available" and metric.value == 0 for metric in result.metrics))
        self.assertTrue(all(metric.source.source_id == "osm_overpass" for metric in result.metrics))
        self.assertTrue(all(metric.period.end == body["osm3s"]["timestamp_osm_base"] for metric in result.metrics))


if __name__ == "__main__":
    unittest.main()
