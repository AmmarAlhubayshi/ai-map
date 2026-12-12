import unittest

from district_agent.accessibility import (
    DestinationFacility,
    compute_composite_walkability,
    compute_hansen_accessibility,
    hansen_distance_decay,
)


class TestAccessibility(unittest.TestCase):
    def test_hansen_distance_decay(self):
        # 0 distance -> 1.0
        self.assertEqual(hansen_distance_decay(0.0), 1.0)
        # 500m distance with default beta
        w500 = hansen_distance_decay(500.0)
        self.assertGreater(w500, 0.4)
        self.assertLess(w500, 0.6)
        # 2000m distance -> significant decay
        w2000 = hansen_distance_decay(2000.0)
        self.assertLess(w2000, 0.1)

    def test_compute_hansen_accessibility(self):
        # Origin at (24.71, 46.67)
        # Add 3 facilities nearby
        facilities = [
            DestinationFacility("p1", "green_space", 24.712, 46.672, weight=1.0),
            DestinationFacility("s1", "education", 24.711, 46.671, weight=1.2),
            DestinationFacility("t1", "transit", 24.7105, 46.6705, weight=1.0),
            DestinationFacility("g1", "grocery", 24.713, 46.673, weight=0.8),
        ]
        res = compute_hansen_accessibility(24.71, 46.67, facilities)
        self.assertIn("composite_accessibility_score", res)
        self.assertIn("normalized_domains", res)
        self.assertGreater(res["composite_accessibility_score"], 0.0)
        self.assertEqual(res["total_destinations_assessed"], 4)
        self.assertGreaterEqual(res["cumulative_counts_400m"]["green_space"], 1)

    def test_compute_composite_walkability(self):
        walk = compute_composite_walkability(
            hansen_accessibility_score=85.0,
            network_connectivity_grade=75.0,
            sidewalk_coverage_pct=90.0,
            slope_penalty_pct=2.0,
        )
        self.assertIn("walkability_score", walk)
        self.assertGreaterEqual(walk["walkability_score"], 80.0)
        self.assertEqual(walk["grade"], "walker_paradise")


if __name__ == "__main__":
    unittest.main()
