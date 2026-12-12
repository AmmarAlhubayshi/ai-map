"""Unit tests for Satellite Intelligence and Orbit Tracking."""

import unittest
from district_agent.satellite_intelligence import (
    SatelliteIntelligenceCenter,
    SatelliteOrbitTracker,
)


class TestSatelliteIntelligence(unittest.TestCase):

    def setUp(self):
        self.center = SatelliteIntelligenceCenter()
        self.tracker = SatelliteOrbitTracker()

    def test_search_scenes_with_cloud_filter(self):
        bbox = [46.6, 24.6, 46.8, 24.8]
        scenes = self.center.search_scenes(
            bbox=bbox,
            start_date="2026-10-01",
            end_date="2026-10-14",
            max_cloud=10,
        )
        self.assertGreater(len(scenes), 0)
        for s in scenes:
            self.assertLessEqual(s.cloud_cover_percent, 10.0)
            self.assertIn(s.sensor_name, ["Sentinel-2B", "Sentinel-1A SAR", "Sentinel-2A"])
            self.assertGreater(s.spatial_resolution_m, 0.0)

    def test_compare_scenes(self):
        delta = self.center.compare_scenes("S2_SCENE_A", "S2_SCENE_B")
        self.assertTrue(delta["vegetation_change_detected"])
        self.assertIn("confidence_score", delta)
        self.assertIn("limitations", delta)

    def test_orbit_tracker_pass_prediction(self):
        target = [46.6854, 24.6972]  # Riyadh
        pred = self.tracker.predict_next_pass("Sentinel-2A", target)
        self.assertEqual(pred.satellite_name, "Sentinel-2A")
        self.assertEqual(pred.norad_id, 40697)
        self.assertGreater(len(pred.ground_track_coordinates), 5)
        self.assertIn("مسار القمر المحسوب هو توقع رياضي", pred.disclaimer)


if __name__ == "__main__":
    unittest.main()
