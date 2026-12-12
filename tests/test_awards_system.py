"""Unit tests for MADAR Urban Awards System (36 Badges & Digital Certificates)."""

import unittest
from district_agent.awards import (
    MadarAwardsEngine,
    BADGES_CATALOG,
    AwardTier,
    AwardStatus,
)


class TestMadarAwardsSystem(unittest.TestCase):

    def setUp(self):
        self.engine = MadarAwardsEngine()

    def test_catalog_completeness_36_badges(self):
        self.assertEqual(len(BADGES_CATALOG), 36, "Must have exactly 36 audited badges in catalog")
        badge_ids = {b.badge_id for b in BADGES_CATALOG}
        self.assertEqual(len(badge_ids), 36, "All badge IDs must be unique")

        # Verify representation across all 7 categories
        categories = {b.category_id for b in BADGES_CATALOG}
        self.assertEqual(len(categories), 7, "Must cover all 7 international award categories")

        for b in BADGES_CATALOG:
            self.assertTrue(len(b.title_ar) > 3)
            self.assertTrue(len(b.title_en) > 3)
            valid_stds = ["ISO", "SDG", "WHO", "Open Data", "Earth Observation", "UN-Habitat"]
            self.assertTrue(any(s in b.iso_standard for s in valid_stds), f"Invalid standard: {b.iso_standard}")
            self.assertGreaterEqual(b.required_min_score, 50.0)
            self.assertGreaterEqual(b.required_min_completeness, 50.0)
            self.assertIn(b.tier, list(AwardTier))

    def test_stage_1_gating_d024_rule(self):
        # District with low data completeness (30%) must have ALL badges withheld as INSUFFICIENT_DATA
        result = self.engine.evaluate_district_awards(
            district_id="SPARSE-01",
            district_name_ar="حي ناقص البيانات",
            district_name_en="Sparse District",
            city="الرياض",
            country="المملكة العربية السعودية",
            metrics={"environment_score": 95.0, "mobility_score": 95.0},
            completeness_pct=35.0,
            confidence_grade="low",
        )
        self.assertEqual(result["badges_earned_count"], 0)
        self.assertEqual(result["badges_withheld_count"], 36)
        for b_eval in result["badges_evaluated"]:
            self.assertEqual(b_eval["status"], AwardStatus.WITHHELD_INSUFFICIENT_DATA.value)
            self.assertIn("D-024", b_eval["reason_ar"])

    def test_stage_2_high_performing_district(self):
        # High performing district with complete data
        metrics = {
            "environment_score": 94.0,
            "mobility_score": 93.0,
            "resilience_score": 91.0,
            "planning_score": 89.0,
            "cleanliness_score": 93.0,
            "equity_score": 88.0,
            "data_score": 96.0,
            "green_canopy_platinum": 95.0,
            "walkable_core_platinum": 96.0,
            "zero_waste_hotspot": 94.0,
        }
        result = self.engine.evaluate_district_awards(
            district_id="TOP-01",
            district_name_ar="حي العليا المتميز",
            district_name_en="Al-Olaya Premier",
            city="الرياض",
            country="المملكة العربية السعودية",
            metrics=metrics,
            completeness_pct=95.0,
            confidence_grade="high",
        )
        self.assertGreater(result["badges_earned_count"], 25)
        self.assertGreater(len(result["certificates"]), 25)

        # Inspect certificate format
        cert = result["certificates"][0]
        self.assertTrue(cert["cert_id"].startswith("MADAR-CERT-"))
        self.assertTrue(len(cert["verification_hash"]) == 64)
        self.assertTrue(cert["verification_url"].startswith("https://madar.urban-ai.org/verify/"))
        self.assertIn("تشهد منصة مدار", cert["auditor_statement"])

    def test_certificate_cryptographic_verification(self):
        # Generate genuine certificate
        badge = BADGES_CATALOG[0]
        cert = self.engine.generate_certificate(
            district_id="DIST-VERIF",
            district_name_ar="حي الروضة",
            district_name_en="Al-Rawdah",
            city="جدة",
            country="المملكة العربية السعودية",
            badge=badge,
            score=94.5,
            evaluation_period="Q1 2026",
        )
        cert_data = cert.to_dict()

        # Authentic verification must pass
        verif_pass = self.engine.verify_certificate(cert_data)
        self.assertTrue(verif_pass["is_valid"])
        self.assertEqual(verif_pass["status"], "VERIFIED_AUTHENTIC")

        # Tampered certificate (score changed from 94.5 to 99.9) must fail
        tampered_data = dict(cert_data)
        tampered_data["score_achieved"] = 99.9
        verif_fail = self.engine.verify_certificate(tampered_data)
        self.assertFalse(verif_fail["is_valid"])
        self.assertEqual(verif_fail["status"], "HASH_MISMATCH_TAMPERED")


if __name__ == "__main__":
    unittest.main()
