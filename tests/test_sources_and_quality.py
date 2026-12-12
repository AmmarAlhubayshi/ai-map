import io
import json
import unittest

from district_agent.models import PlaceCandidate
from district_agent.osm_quality import (
    OhsomeHistoryProvider, mapping_saturation, parse_count_response,
)
from district_agent.providers import ProviderError
from district_agent.source_registry import SourceRegistry


class SourceRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = SourceRegistry()

    def test_registry_merges_catalogs_with_unique_https_ids(self):
        ids = [row["id"] for row in self.registry.sources]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(any(i.startswith("us:") for i in ids))
        self.assertTrue(any(i.startswith("fl:") for i in ids))
        connected = {row["id"] for row in self.registry.sources if row["integration"] == "connected"}
        self.assertEqual(connected, {"osm_overpass", "osm_history_ohsome", "sentinel_2_stac"})

    def test_global_place_reports_missing_sources_as_no_source_not_zero(self):
        status = self.registry.status_for("Al Olaya, Riyadh, Saudi Arabia")
        self.assertEqual(status["regions"], ["global"])
        self.assertEqual(status["criteria"]["basic_services"]["status"], "connected_unscored")
        self.assertEqual(status["criteria"]["safety"]["status"], "no_source")
        self.assertEqual(status["criteria"]["housing_cost"]["status"], "no_source")
        self.assertEqual(set(status["criteria"]), set(self.registry.criteria))

    def test_florida_place_adds_regional_cataloged_sources_only(self):
        status = self.registry.status_for("Tampa, Florida, USA")
        self.assertEqual(status["regions"], ["global", "us", "florida"])
        safety = status["criteria"]["safety"]
        self.assertEqual(safety["status"], "cataloged_only")
        self.assertIn("fl:fdle_fibrs", safety["cataloged"])
        self.assertEqual(safety["connected"], [])


class SaturationTests(unittest.TestCase):
    def series(self, *values):
        return [(f"{2016 + i}-01-01T00:00:00Z", v) for i, v in enumerate(values)]

    def test_classifies_growth_deterministically(self):
        self.assertEqual(mapping_saturation(self.series(10, 20, 40, 41))["status"], "plateau")
        self.assertEqual(mapping_saturation(self.series(10, 20, 40, 50))["status"], "still_growing")
        self.assertEqual(mapping_saturation(self.series(10, 20, 40, 44))["status"], "slowing")
        self.assertEqual(mapping_saturation(self.series(10, 20, 40, 40))["recent_growth_ratio"], 0.0)

    def test_refuses_to_judge_short_or_tiny_series(self):
        self.assertEqual(mapping_saturation(self.series(1, 2, 3))["status"], "insufficient_history")
        self.assertEqual(mapping_saturation(self.series(0, 1, 2, 3))["status"], "too_few_features")
        self.assertEqual(mapping_saturation(self.series(0, 0, 0, 8))["status"], "still_growing")
        with self.assertRaises(ValueError):
            mapping_saturation(self.series(1, 2, -3, 4))

    def test_parses_v2_columnar_and_v1_list_responses(self):
        v2 = {"result": {"timestamp": ["2024-01-01T00:00:00Z", "2025-01-01T00:00:00Z"], "value": [3, 5]}}
        v1 = {"result": [{"timestamp": "2024-01-01T00:00:00Z", "value": 3.0}]}
        self.assertEqual(parse_count_response(v2), [("2024-01-01T00:00:00Z", 3.0), ("2025-01-01T00:00:00Z", 5.0)])
        self.assertEqual(parse_count_response(v1), [("2024-01-01T00:00:00Z", 3.0)])
        with self.assertRaises(ProviderError):
            parse_count_response({"result": {"timestamp": ["a"], "value": []}})


class OhsomeProviderTests(unittest.TestCase):
    place = PlaceCandidate("relation", 7, "Test", "suburb", bbox=(10.0, 20.0, 10.02, 20.02), has_boundary=True)

    def test_requires_key_from_environment_not_files(self):
        with self.assertRaisesRegex(ProviderError, "OHSOME_API_KEY"):
            OhsomeHistoryProvider(api_key="").history(self.place)

    def test_sends_bounded_authorized_requests_per_category(self):
        requests = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def opener(request, timeout):
            requests.append(request)
            body = {"result": {"timestamp": [f"{y}-01-01T00:00:00Z" for y in range(2022, 2026)], "value": [5, 8, 9, 9]}}
            return Response(json.dumps(body).encode())

        result = OhsomeHistoryProvider(api_key="test-key", opener=opener).history(self.place, end="2026-01-01")
        self.assertEqual(len(requests), 4)
        for request in requests:
            self.assertEqual(request.get_header("Authorization"), "test-key")
            body = json.loads(request.data)
            self.assertEqual(body["aoi"], [10.0, 20.0, 10.02, 20.02])
            self.assertEqual(body["time"]["interval"], "P1Y")
        self.assertEqual(result["categories"]["parks"]["status"], "plateau")
        self.assertNotIn("test-key", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
