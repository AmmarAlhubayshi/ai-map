"""Unit tests for Global Urban Quality & Smart City Index Engine (MADAR / VELORA Index)."""

import unittest
from district_agent.urban_index import (
    MadarUrbanIndexEngine,
    EvidenceConfidenceGrade,
    BadgeStatus,
)


class TestUrbanIndex(unittest.TestCase):

    def setUp(self):
        self.engine = MadarUrbanIndexEngine()

    def test_default_weights_sum_to_100(self):
        weights = self.engine.DEFAULT_WEIGHTS
        self.assertEqual(len(weights), 6)
        self.assertEqual(sum(weights.values()), 100.0)

    def test_six_audited_badges_registered(self):
        badges = self.engine.BADGE_REGISTRY
        badge_ids = {b.badge_id for b in badges}
        expected = {
            "velora_platinum",
            "green_core",
            "smart_grid",
            "flow_mobility",
            "resilia",
            "open_proof",
        }
        self.assertEqual(badge_ids, expected)

    def test_high_quality_district_scorecard(self):
        raw_indicators = {
            "services": {"score": 90.0},
            "environment": {"score": 88.0},
            "mobility": {"score": 92.0},
            "infrastructure": {"score": 85.0},
            "resilience": {"score": 80.0},
            "planning": {"score": 85.0},
        }
        scorecard = self.engine.compute_scorecard(
            district_id="dist-narjis-riyadh",
            district_name="حي النرجس",
            city="الرياض",
            country="المملكة العربية السعودية",
            raw_indicators=raw_indicators,
        )
        self.assertGreaterEqual(scorecard.overall_score, 85.0)
        self.assertEqual(scorecard.confidence_grade, EvidenceConfidenceGrade.HIGH)
        self.assertEqual(scorecard.data_completeness_pct, 100.0)
        self.assertIn("ريادي", scorecard.rating_tier)

        # Check Velora Platinum badge awarded
        badge_statuses = {b["badge_id"]: b["status"] for b in scorecard.badges_earned}
        self.assertEqual(badge_statuses.get("velora_platinum"), BadgeStatus.EARNED_GOLD)
        self.assertEqual(badge_statuses.get("open_proof"), BadgeStatus.EARNED_GOLD)

    def test_low_confidence_withholds_badges_insufficient_data(self):
        # District with only 1 indicator present (completeness < 50%)
        sparse_indicators = {
            "services": {"score": 95.0},
        }
        scorecard = self.engine.compute_scorecard(
            district_id="dist-sparse-01",
            district_name="حي نادر التغطية",
            city="غير محدد",
            country="دولة افتراضية",
            raw_indicators=sparse_indicators,
        )
        self.assertEqual(scorecard.confidence_grade, EvidenceConfidenceGrade.LOW)
        self.assertLess(scorecard.data_completeness_pct, 50.0)
        self.assertGreater(len(scorecard.data_gaps), 3)

        # Badges must all be withheld with INSUFFICIENT_DATA
        for b in scorecard.badges_earned:
            self.assertEqual(b["status"], BadgeStatus.INSUFFICIENT_DATA)
            self.assertIn("غير كافية", b["reason"])

    def test_d_024_missing_not_zero_compliance(self):
        # When indicators are missing, unmapped pillars are kept in data_gaps and audit_trail
        raw = {"services": {"score": 80.0}, "mobility": {"score": 75.0}}
        scorecard = self.engine.compute_scorecard(
            district_id="dist-partial",
            district_name="حي نصفي التغطية",
            city="الدمام",
            country="السعودية",
            raw_indicators=raw,
        )
        self.assertNotIn("environment_sustainability", scorecard.pillar_scores)
        self.assertIn("environment_sustainability", scorecard.audit_trail["unscored_pillars"])


if __name__ == "__main__":
    unittest.main()
