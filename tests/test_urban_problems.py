"""Unit tests for Comprehensive 7-Domain Urban Problem Detection Engine."""

import unittest
from district_agent.urban_problems import (
    UrbanProblemDetector,
    ProblemObservation,
    DOMAINS_TAXONOMY,
)


class TestUrbanProblemDetection(unittest.TestCase):

    def setUp(self):
        self.detector = UrbanProblemDetector()

    def test_taxonomy_completeness(self):
        self.assertEqual(len(DOMAINS_TAXONOMY), 7)
        expected_keys = [
            "roads_mobility",
            "environment_pollution",
            "buildings_expansion",
            "infrastructure_services",
            "safety_hazards",
            "cleanliness_realm",
            "equity_quality_of_life",
        ]
        for k in expected_keys:
            self.assertIn(k, DOMAINS_TAXONOMY)
            self.assertIn("name_ar", DOMAINS_TAXONOMY[k])
            self.assertIn("description_ar", DOMAINS_TAXONOMY[k])

    def test_district_detection_all_triggers(self):
        sample_obs = self.detector.generate_benchmark_sample("TEST-DIST-01")
        self.assertGreater(len(sample_obs), 8)

        # Check domain coverage
        domains_found = {obs.domain for obs in sample_obs}
        self.assertEqual(len(domains_found), 7, "Sample must cover all 7 urban domains")

        for obs in sample_obs:
            self.assertTrue(obs.problem_id.startswith("PRB-"))
            self.assertGreaterEqual(obs.confidence_score, 0.0)
            self.assertLessEqual(obs.confidence_score, 1.0)
            self.assertGreaterEqual(obs.severity_score, 1)
            self.assertLessEqual(obs.severity_score, 5)
            self.assertGreaterEqual(obs.priority_score, 1)
            self.assertLessEqual(obs.priority_score, 5)
            self.assertIn("Level", obs.evidence_level)
            self.assertTrue(len(obs.recommended_action_ar) > 10)

    def test_clean_district_no_spurious_problems(self):
        ideal_district = {
            "district_id": "CLEAN-01",
            "district_name_ar": "حي واحة النقاء",
            "latitude": 24.7,
            "longitude": 46.7,
            "walkability_score": 92.0,
            "pavement_defect_rate": 0.01,
            "school_zone_safety": 95.0,
            "heat_island_intensity_c": 0.5,
            "vegetation_loss_pct": 0.0,
            "unlicensed_sprawl_detected": False,
            "fifteen_min_city_score": 90.0,
            "emergency_reach_minutes": 4.5,
            "flood_plain_exposure": False,
            "waste_hotspot_density": 0.0,
            "park_maintenance_score": 95.0,
            "green_sqm_per_capita": 18.0,
            "noise_level_dba": 48.0,
        }
        obs = self.detector.evaluate_district(ideal_district)
        self.assertEqual(len(obs), 0, "Ideal district should not trigger false positive problems")

    def test_filter_and_index_calculation(self):
        sample_obs = self.detector.generate_benchmark_sample("FILTER-TEST")

        # Test filtering by domain
        env_problems = self.detector.filter_problems(sample_obs, domain="environment_pollution")
        self.assertTrue(all(p.domain == "environment_pollution" for p in env_problems))

        # Test filtering by minimum severity
        severe = self.detector.filter_problems(sample_obs, min_severity=4)
        self.assertTrue(all(p.severity_score >= 4 for p in severe))

        # Test problem index calculation
        idx = self.detector.calculate_problem_index(sample_obs)
        self.assertIn("total_problems", idx)
        self.assertEqual(idx["total_problems"], len(sample_obs))
        self.assertIn("critical_high_count", idx)
        self.assertIn("domain_breakdown", idx)
        self.assertEqual(len(idx["domain_breakdown"]), 7)
        self.assertIn("top_urgent_problems", idx)
        self.assertLessEqual(len(idx["top_urgent_problems"]), 5)


if __name__ == "__main__":
    unittest.main()
