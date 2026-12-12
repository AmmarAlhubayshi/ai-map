import json
import unittest
from unittest.mock import MagicMock, patch

from district_agent.models import PlaceCandidate
from district_agent.satellite import CopernicusSatelliteCatalog
from district_agent.cli import _candidate_from_bbox


class CopernicusSatelliteCatalogTests(unittest.TestCase):
    def setUp(self):
        self.place = PlaceCandidate(
            "relation", 42, "Example Neighborhood", "administrative",
            bbox=(-122.7, 45.5, -122.6, 45.6), has_boundary=True,
        )

    def test_search_requests_bounded_recent_low_cloud_scene_metadata(self):
        payload = {
            "features": [{
                "id": "sentinel-scene-1",
                "collection": "sentinel-2-l2a",
                "bbox": [-123, 45, -122, 46],
                "properties": {
                    "datetime": "2026-10-11T19:13:29Z", "published": "2026-10-11T21:55:05Z",
                    "platform": "sentinel-2b", "gsd": 10, "eo:cloud_cover": 3.95,
                },
                "links": [{"rel": "self", "href": "https://stac.example/item/1"}],
                "assets": {
                    "B04_10m": {
                        "href": "s3://opaque",
                        "alternate": {"https": {"href": "https://download.example/red.jp2"}},
                        "type": "image/jp2", "roles": ["data"],
                    },
                    "thumbnail": {"href": "https://preview.example/scene.jpg", "type": "image/jpeg"},
                },
            }],
        }
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        with patch("district_agent.satellite.urlopen", return_value=response) as open_url:
            result = CopernicusSatelliteCatalog().search(self.place, lookback_days=90, max_cloud_cover=35)

        request = open_url.call_args.args[0]
        body = json.loads(request.data.decode())
        self.assertEqual(body["collections"], ["sentinel-2-l2a"])
        self.assertEqual(body["bbox"], list(self.place.bbox))
        self.assertEqual(body["query"]["eo:cloud_cover"]["lte"], 35.0)
        self.assertEqual(body["limit"], 5)
        self.assertEqual(result["scenes"][0]["id"], "sentinel-scene-1")
        self.assertEqual(result["scenes"][0]["ground_sample_distance_m"], 10)
        self.assertEqual(result["scenes"][0]["search_bbox_coverage_by_scene_percent_approx"], 100.0)
        self.assertEqual(result["scenes"][0]["scene_bbox_overlap_percent_approx"], 1.0)
        self.assertEqual(result["scenes"][0]["assets"]["B04_10m"]["href"], "https://download.example/red.jp2")

    def test_rejects_invalid_query_bounds_and_missing_geometry(self):
        catalog = CopernicusSatelliteCatalog()
        with self.assertRaisesRegex(ValueError, "بين يوم واحد و730"):
            catalog.search(self.place, lookback_days=0)
        with self.assertRaisesRegex(ValueError, "بين 0 و100"):
            catalog.search(self.place, max_cloud_cover=101)
        with self.assertRaisesRegex(ValueError, "بين 1 و20"):
            catalog.search(self.place, limit=21)
        no_boundary = PlaceCandidate("relation", 1, "Missing bounds", "suburb", has_boundary=True)
        with self.assertRaisesRegex(ValueError, "حد جغرافي صالح"):
            catalog.search(no_boundary)
    def test_satellite_search_has_no_neighborhood_area_cap(self):
        global_area = PlaceCandidate(
            "relation", 999, "World", "administrative",
            bbox=(-180, -90, 180, 90), has_boundary=True,
        )
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({"features": []}).encode()
        with patch("district_agent.satellite.urlopen", return_value=response) as open_url:
            result = CopernicusSatelliteCatalog().search(global_area)
        body = json.loads(open_url.call_args.args[0].data.decode())
        self.assertEqual(body["bbox"], [-180, -90, 180, 90])
        self.assertEqual(result["spatial_scope"], "arbitrary_valid_wgs84_bbox")
        self.assertEqual(result["returned_count"], 0)

    def test_cli_custom_bbox_can_represent_the_entire_planet(self):
        candidate = _candidate_from_bbox((-180.0, -90.0, 180.0, 90.0))
        self.assertTrue(candidate.has_boundary)
        self.assertEqual(candidate.category, "custom_bbox")
        self.assertEqual(candidate.bbox, (-180.0, -90.0, 180.0, 90.0))
        self.assertEqual(candidate.key, _candidate_from_bbox((-180.0, -90.0, 180.0, 90.0)).key)


if __name__ == "__main__":
    unittest.main()
