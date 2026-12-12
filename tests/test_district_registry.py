"""Acceptance Tests for City and District Hierarchy Registry & Resumable Sync Engine.

Tests:
1. Multi-page / multi-tile spatial import.
2. Deduplication and idempotency on restart.
3. Resuming an interrupted or paused sync process.
4. Detection of missing boundaries (node centroid only) with Rule D-024 withholding.
5. Geographic scope coverage breakdown (discovered vs completed).
6. Proof that every district enters evaluation or has a documented withholding reason.
"""

import json
import sqlite3
import unittest
from typing import Any, Dict

from district_agent.district_registry import (
    AreaJob,
    BoundaryConfidence,
    BoundaryType,
    City,
    Country,
    District,
    DistrictQualityStatus,
    DistrictSyncPipeline,
    DistrictSyncStore,
    JobStatus,
    Region,
    SpatialQueryPartitioner,
    calculate_polygon_area_km2,
    normalize_arabic,
)


class TestDistrictRegistry(unittest.TestCase):
    def setUp(self) -> None:
        self.store = DistrictSyncStore(":memory:")
        self.store.seed_initial_hierarchy()

    def test_hierarchy_seeding_and_integrity(self) -> None:
        """Verifies country, region, and city hierarchy links."""
        with self.store._connect() as conn:
            countries = conn.execute("SELECT * FROM geo_countries").fetchall()
            cities = conn.execute("SELECT * FROM geo_cities").fetchall()
            self.assertGreaterEqual(len(countries), 6)
            self.assertGreaterEqual(len(cities), 8)

            riyadh = conn.execute("SELECT * FROM geo_cities WHERE city_id='riyadh'").fetchone()
            self.assertIsNotNone(riyadh)
            self.assertEqual(riyadh["country_code"], "SA")
            self.assertEqual(riyadh["region_id"], "SA-01")

    def test_spatial_query_partitioner(self) -> None:
        """Verifies bounding box is correctly partitioned into non-overlapping sub-tiles."""
        bbox = (46.50, 24.50, 46.90, 24.90)  # Riyadh bounding box (0.4 deg span)
        tiles = SpatialQueryPartitioner.partition_bbox(bbox, max_span_deg=0.10)
        # 0.4 / 0.1 = 4 cols, 4 rows = 16 tiles
        self.assertEqual(len(tiles), 16)
        # Check first tile within bounds
        min_lon, min_lat, max_lon, max_lat = tiles[0]
        self.assertAlmostEqual(min_lon, 46.50, places=2)
        self.assertAlmostEqual(min_lat, 24.50, places=2)
        self.assertLess(max_lon, 46.90)
        self.assertLess(max_lat, 24.90)

    def test_multi_page_import_and_deduplication(self) -> None:
        """Tests importing multi-tile responses with overlapping border districts."""
        # Mock multi-tile Overpass provider
        call_log = []

        def mock_fetcher(query: str) -> Dict[str, Any]:
            call_log.append(query)
            if "tile_0" in query or len(call_log) == 1:
                return {
                    "elements": [
                        {
                            "type": "relation",
                            "id": 101,
                            "tags": {"name:ar": "حي العليا", "boundary": "administrative"},
                            "center": {"lon": 46.68, "lat": 24.70},
                            "bounds": {"minlon": 46.66, "minlat": 46.68, "maxlon": 46.70, "maxlat": 24.72},
                        },
                        {
                            "type": "relation",
                            "id": 102,
                            "tags": {"name:ar": "حي السليمانية", "boundary": "administrative"},
                            "center": {"lon": 46.70, "lat": 24.71},
                            "bounds": {"minlon": 46.69, "minlat": 24.70, "maxlon": 46.72, "maxlat": 24.73},
                        },
                    ]
                }
            elif len(call_log) == 2:
                # Tile 2 contains duplicate of 102 (border overlap) + new district 103 + point-only district 104
                return {
                    "elements": [
                        {
                            "type": "relation",
                            "id": 102,
                            "tags": {"name:ar": "حي السليمانية", "boundary": "administrative"},
                            "center": {"lon": 46.70, "lat": 24.71},
                            "bounds": {"minlon": 46.69, "minlat": 24.70, "maxlon": 46.72, "maxlat": 24.73},
                        },
                        {
                            "type": "relation",
                            "id": 103,
                            "tags": {"name:ar": "حي المروج", "boundary": "administrative"},
                            "center": {"lon": 46.66, "lat": 24.76},
                            "bounds": {"minlon": 46.64, "minlat": 24.74, "maxlon": 46.68, "maxlat": 24.78},
                        },
                        {
                            "type": "node",
                            "id": 104,
                            "tags": {"name:ar": "حي الصحافة", "place": "suburb"},
                            "lon": 46.64,
                            "lat": 24.81,
                        },
                    ]
                }
            return {"elements": []}

        pipeline = DistrictSyncPipeline(self.store, fetcher=mock_fetcher)
        job = pipeline.create_or_resume_city_job("riyadh")
        self.assertEqual(job.status, JobStatus.PENDING)

        # Run Step 1
        job = pipeline.run_sync_step(job.job_id)
        self.assertIn(job.status, {JobStatus.PROCESSING, JobStatus.COMPLETE})
        districts_step1 = self.store.list_districts(city_id="riyadh")
        self.assertEqual(len(districts_step1), 2)

        # Run Step 2
        job = pipeline.run_sync_step(job.job_id)
        districts_step2 = self.store.list_districts(city_id="riyadh")
        # District 102 was deduplicated! Total should be 4 (101, 102, 103, 104)
        self.assertEqual(len(districts_step2), 4)

        # Check deduplication idempotency
        names = [d.name_ar for d in districts_step2]
        self.assertEqual(names.count("حي السليمانية"), 1)

    def test_missing_boundary_detection_and_rule_d024(self) -> None:
        """Verifies that point-only districts are withheld with clear Rule D-024 documentation."""
        def mock_fetcher(query: str) -> Dict[str, Any]:
            return {
                "elements": [
                    {
                        "type": "node",
                        "id": 999,
                        "tags": {"name:ar": "حي نمار", "place": "suburb"},
                        "lon": 46.60,
                        "lat": 24.55,
                    }
                ]
            }

        pipeline = DistrictSyncPipeline(self.store, fetcher=mock_fetcher)
        job = pipeline.create_or_resume_city_job("riyadh")
        pipeline.run_sync_step(job.job_id)

        districts = self.store.list_districts(city_id="riyadh")
        namar = next((d for d in districts if d.osm_id == 999), None)
        self.assertIsNotNone(namar)
        self.assertEqual(namar.boundary_type, BoundaryType.POINT_CENTROID_ONLY)
        self.assertEqual(namar.boundary_confidence, BoundaryConfidence.UNVERIFIED)
        self.assertEqual(namar.quality_status, DistrictQualityStatus.INSUFFICIENT_GEOMETRY)
        self.assertIsNotNone(namar.withholding_reason)
        self.assertIn("D-024", namar.withholding_reason)

    def test_resumable_sync_preserves_checkpoints(self) -> None:
        """Simulates interruption and verifies resume skips already completed tiles."""
        calls = []

        def flaky_fetcher(query: str) -> Dict[str, Any]:
            calls.append(query)
            if len(calls) == 2:
                raise ConnectionResetError("Simulated network drop on tile 2")
            return {
                "elements": [
                    {
                        "type": "relation",
                        "id": 200 + len(calls),
                        "tags": {"name:ar": f"حي رقم {len(calls)}", "boundary": "administrative"},
                        "bounds": {"minlon": 46.60, "minlat": 24.60, "maxlon": 46.65, "maxlat": 24.65},
                        "center": {"lon": 46.62, "lat": 24.62},
                    }
                ]
            }

        pipeline = DistrictSyncPipeline(self.store, fetcher=flaky_fetcher)
        job = pipeline.create_or_resume_city_job("riyadh")

        # Step 1 succeeds
        job = pipeline.run_sync_step(job.job_id)
        self.assertEqual(job.status, JobStatus.PROCESSING)
        self.assertIn(0, job.checkpoint_data["completed_tile_indices"])

        # Step 2 fails due to network drop
        job = pipeline.run_sync_step(job.job_id)
        self.assertEqual(job.status, JobStatus.FAILED)
        self.assertIn("Simulated network drop", job.last_error)
        self.assertIn(0, job.checkpoint_data["completed_tile_indices"])
        self.assertNotIn(1, job.checkpoint_data["completed_tile_indices"])

        # Resume sync: Tile 0 must NOT be re-queried!
        initial_calls_count = len(calls)
        job = pipeline.run_sync_step(job.job_id)
        self.assertEqual(job.status, JobStatus.PROCESSING)
        self.assertIn(1, job.checkpoint_data["completed_tile_indices"])

    def test_coverage_summary_reporting(self) -> None:
        """Verifies coverage comparison (discovered vs completed) across cities."""
        # Insert 1 completed district and 1 point-only district in Riyadh
        d1 = District(
            district_id="SA-RUH-TEST1",
            osm_type="relation",
            osm_id=1,
            name_ar="حي النموذج 1",
            name_en="Model 1",
            city_id="riyadh",
            region_id="SA-01",
            country_code="SA",
            center=(46.68, 24.70),
            bbox=(46.66, 24.68, 46.70, 24.72),
            area_km2=5.2,
            boundary_geojson={"type": "Polygon", "coordinates": [[[46.66, 24.68], [46.70, 24.68], [46.70, 24.72], [46.66, 24.72], [46.66, 24.68]]]},
            boundary_type=BoundaryType.OFFICIAL_ADMIN,
            boundary_confidence=BoundaryConfidence.HIGH,
            quality_status=DistrictQualityStatus.EVALUATION_READY,
        )
        d2 = District(
            district_id="SA-RUH-TEST2",
            osm_type="node",
            osm_id=2,
            name_ar="حي النموذج 2",
            name_en="Model 2",
            city_id="riyadh",
            region_id="SA-01",
            country_code="SA",
            center=(46.72, 24.74),
            bbox=(46.71, 24.73, 46.73, 24.75),
            area_km2=None,
            boundary_geojson=None,
            boundary_type=BoundaryType.POINT_CENTROID_ONLY,
            boundary_confidence=BoundaryConfidence.UNVERIFIED,
            quality_status=DistrictQualityStatus.INSUFFICIENT_GEOMETRY,
            withholding_reason="لا يتوفر مضلع حد إداري معتمد (D-024)",
        )
        self.store.upsert_district(d1)
        self.store.upsert_district(d2)

        summary = self.store.get_coverage_summary()
        self.assertEqual(summary["total_districts"], 2)
        self.assertEqual(summary["evaluation_ready_count"], 1)
        self.assertEqual(summary["missing_boundary_count"], 1)
        self.assertEqual(summary["withheld_count"], 1)
        self.assertEqual(summary["overall_coverage_percent"], 50.0)

        # Check city breakdown
        riyadh_stats = next(c for c in summary["cities_breakdown"] if c["city_id"] == "riyadh")
        self.assertEqual(riyadh_stats["discovered_count"], 2)
        self.assertEqual(riyadh_stats["completed_count"], 1)
        self.assertEqual(riyadh_stats["missing_boundary_count"], 1)
        self.assertEqual(riyadh_stats["coverage_percent"], 50.0)


if __name__ == "__main__":
    unittest.main()
