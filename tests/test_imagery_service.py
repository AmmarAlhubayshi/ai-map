"""Unit tests for NeighborhoodImageryService and STAC imagery discovery."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from district_agent.imagery_service import (
    ImageryAssetType,
    ImageryStatus,
    NeighborhoodImage,
    NeighborhoodImageryService,
    calculate_eox_cloudless_url,
    calculate_eox_thumbnail_url,
    lonlat_to_tile,
    rank_and_select_image,
    tile_to_lonlat,
)


class TestNeighborhoodImageryService(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_imagery.sqlite3"
        self.service = NeighborhoodImageryService(db_path=self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_slippy_tile_math(self):
        # Al-Olaya Riyadh (lon: 46.6854, lat: 24.6972)
        x, y = lonlat_to_tile(46.6854, 24.6972, 14)
        self.assertEqual(x, 10316)
        self.assertEqual(y, 7031)

        # Reverse northwest corner should be close
        lon, lat = tile_to_lonlat(x, y, 14)
        self.assertAlmostEqual(lon, 46.6699, delta=0.03)
        self.assertAlmostEqual(lat, 24.7067, delta=0.03)

        # URL calculation format
        url = calculate_eox_cloudless_url(46.6854, 24.6972, zoom=14, year=2025)
        self.assertEqual(url, "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/g/14/7031/10316.jpg")

    def test_schema_and_serialization(self):
        img = NeighborhoodImage(
            neighborhood_id="riyadh-olaya",
            source_name="Copernicus Sentinel-2",
            source_url="https://tiles.maps.eox.at/...",
            retrieved_at="2026-10-14T12:00:00Z",
            status=ImageryStatus.AVAILABLE,
            asset_type=ImageryAssetType.SATELLITE,
            attribution="Copernicus Sentinel data",
            resolution_meters=10.0,
            license="CC BY-NC-SA 4.0",
            cloud_cover_percent=0.0,
        )
        d = img.to_dict()
        self.assertEqual(d["status"], "available")
        self.assertEqual(d["asset_type"], "satellite")
        self.assertEqual(d["resolution_meters"], 10.0)

        restored = NeighborhoodImage.from_dict(d)
        self.assertEqual(restored.status, ImageryStatus.AVAILABLE)
        self.assertEqual(restored.asset_type, ImageryAssetType.SATELLITE)

    def test_ranking_heuristic_selection(self):
        # Image 1: Cloud-free 10m Sentinel-2
        img1 = NeighborhoodImage(
            neighborhood_id="test-dist",
            source_name="Sentinel-2 2025",
            source_url="https://example.com/s2_clean.jpg",
            retrieved_at="2026-10-14T12:00:00Z",
            status=ImageryStatus.AVAILABLE,
            asset_type=ImageryAssetType.SATELLITE,
            attribution="ESA",
            resolution_meters=10.0,
            cloud_cover_percent=1.0,
            captured_at="2025-06-01T00:00:00Z",
        )

        # Image 2: Cloudy scene (55% clouds)
        img2 = NeighborhoodImage(
            neighborhood_id="test-dist",
            source_name="Sentinel-2 Cloudy",
            source_url="https://example.com/s2_cloudy.jpg",
            retrieved_at="2026-10-14T12:00:00Z",
            status=ImageryStatus.AVAILABLE,
            asset_type=ImageryAssetType.SATELLITE,
            attribution="ESA",
            resolution_meters=10.0,
            cloud_cover_percent=55.0,
            captured_at="2026-10-13T00:00:00Z",
        )

        # Image 3: Synthetic diagram (should never outrank real satellite photo!)
        img3 = NeighborhoodImage(
            neighborhood_id="test-dist",
            source_name="Synthetic Map Diagram",
            source_url="https://example.com/diagram.svg",
            retrieved_at="2026-10-14T12:00:00Z",
            status=ImageryStatus.AVAILABLE,
            asset_type=ImageryAssetType.DIAGRAM_SYNTHETIC,
            attribution="Map Gen",
            resolution_meters=1.0,
            cloud_cover_percent=0.0,
        )

        best = rank_and_select_image([img2, img3, img1])
        self.assertIsNotNone(best)
        self.assertEqual(best.source_name, "Sentinel-2 2025")

    def test_rule_d024_honest_withholding(self):
        # District with no valid coordinates
        missing = self.service.get_optimal_image("unmapped-suburb", district_center=None)
        self.assertEqual(missing.status, ImageryStatus.MISSING)
        self.assertIsNotNone(missing.withholding_reason)
        self.assertIn("D-024", missing.withholding_reason)
        self.assertEqual(missing.source_url, "")

    def test_sqlite_persistence_and_deduplication(self):
        img = NeighborhoodImage(
            neighborhood_id="riyadh-malaz",
            source_name="EOX Cloudless 2025",
            source_url="https://tiles.maps.eox.at/.../7032/10320.jpg",
            retrieved_at="2026-10-14T12:00:00Z",
            status=ImageryStatus.AVAILABLE,
            asset_type=ImageryAssetType.SATELLITE,
            attribution="EOX IT Services",
            resolution_meters=10.0,
            cloud_cover_percent=0.0,
            center=(46.735, 24.665),
        )

        self.service.register_image(img)
        # Register again with updated URL should upsert without duplicate rows
        img.source_url = "https://tiles.maps.eox.at/.../updated.jpg"
        self.service.register_image(img)

        images = self.service.get_images_for_neighborhood("riyadh-malaz")
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].source_url, "https://tiles.maps.eox.at/.../updated.jpg")

    def test_multi_source_imagery_search(self):
        bbox = (46.667, 24.679, 46.706, 24.716)
        results = self.service.search_imagery(bbox=bbox, max_cloud=20.0, limit=5)
        self.assertGreaterEqual(len(results), 3)

        types = {r.asset_type for r in results}
        self.assertIn(ImageryAssetType.SATELLITE, types)

        # Test filtering specifically for street_level
        street_results = self.service.search_imagery(bbox=bbox, asset_type="street_level")
        self.assertEqual(len(street_results), 1)
        self.assertEqual(street_results[0].asset_type, ImageryAssetType.STREET_LEVEL)


if __name__ == "__main__":
    unittest.main()
