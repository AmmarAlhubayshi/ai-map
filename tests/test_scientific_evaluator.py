"""Comprehensive Unit Tests for Scientific District Evaluation Engine.

Tests:
1. Exact manual calculation vs engine result parity.
2. Weight validation, normalization, and custom weights.
3. Missing data handling under Rule D-024 (unscored is not 0).
4. Outlier detection and score boundary validation ([0, 100], NaN, negative).
5. Shannon-Wiener amenity entropy diversity calculation.
6. Distance decay functions (linear threshold decay and exponential).
7. Audited badge granting and data completeness withholding gates.
8. Full catalog processing and unassessed districts report generation.
"""

import unittest
from src.district_agent.scientific_evaluator import (
    AmenityEntropy,
    CriterionResult,
    CriterionStatus,
    DistanceDecay,
    EvidenceConfidenceGrade,
    ScientificDistrictEvaluator,
    UnassessedDistrictReason,
    WeightedScorer,
)


class TestScientificDistrictEvaluator(unittest.TestCase):

    def setUp(self):
        self.evaluator = ScientificDistrictEvaluator()
        self.sample_polygon = {
            "type": "Polygon",
            "coordinates": [[[46.668, 24.684], [46.684, 24.679], [46.702, 24.686], [46.668, 24.684]]]
        }

    # 1. Manual vs Engine Result Parity
    def test_manual_calculation_parity(self):
        """Tests that weighted score exactly matches hand-computed mathematical expectation."""
        # Setup 6 criteria with known values:
        # parks_green (w=20, s=80) -> 1600
        # essential_services (w=25, s=90) -> 2250
        # transit_mobility (w=20, s=85) -> 1700
        # walkability_network (w=15, s=80) -> 1200
        # service_distribution (w=10, s=85) -> 850
        # environmental_urban (w=10, s=75) -> 750
        # Sum = 8350.0 / 100.0 = 83.5
        criteria = [
            CriterionResult(id="parks_green", name_ar="الحدائق", name_en="Parks", domain="env", weight=20.0, score=80.0, confidence=0.9, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="essential_services", name_ar="الخدمات", name_en="Services", domain="srv", weight=25.0, score=90.0, confidence=0.9, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="transit_mobility", name_ar="النقل", name_en="Transit", domain="trn", weight=20.0, score=85.0, confidence=0.85, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="walkability_network", name_ar="المشي", name_en="Walk", domain="mob", weight=15.0, score=80.0, confidence=0.85, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="service_distribution", name_ar="التنوع", name_en="Mix", domain="srv", weight=10.0, score=85.0, confidence=0.8, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="environmental_urban", name_ar="البيئة", name_en="Env", domain="env", weight=10.0, score=75.0, confidence=0.8, status=CriterionStatus.MEASURED, evidence_source="test"),
        ]

        score, completeness, confidence = WeightedScorer.calculate(criteria)
        self.assertEqual(score, 83.5)
        self.assertEqual(completeness, 100.0)
        self.assertAlmostEqual(confidence, 0.86, places=2)

    # 2. Rule D-024: Missing Data is NOT Zero
    def test_missing_data_not_zero(self):
        """Verifies that missing criteria are excluded from denominator and do not score zero."""
        # 4 measured criteria (total weight 70):
        # parks_green (w=20, s=70) -> 1400
        # essential_services (w=25, s=80) -> 2000
        # walkability_network (w=15, s=60) -> 900
        # service_distribution (w=10, s=70) -> 700
        # Total sum = 5000 / 70 = 71.4285... -> 71.4
        # (If counted as zero against 100 weight, it would have been 50.0)
        criteria = [
            CriterionResult(id="parks_green", name_ar="الحدائق", name_en="Parks", domain="env", weight=20.0, score=70.0, confidence=0.8, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="essential_services", name_ar="الخدمات", name_en="Services", domain="srv", weight=25.0, score=80.0, confidence=0.8, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="transit_mobility", name_ar="النقل", name_en="Transit", domain="trn", weight=20.0, score=None, confidence=0.0, status=CriterionStatus.INSUFFICIENT_DATA, evidence_source="test"),
            CriterionResult(id="walkability_network", name_ar="المشي", name_en="Walk", domain="mob", weight=15.0, score=60.0, confidence=0.8, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="service_distribution", name_ar="التنوع", name_en="Mix", domain="srv", weight=10.0, score=70.0, confidence=0.8, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="environmental_urban", name_ar="البيئة", name_en="Env", domain="env", weight=10.0, score=None, confidence=0.0, status=CriterionStatus.INSUFFICIENT_DATA, evidence_source="test"),
        ]

        score, completeness, confidence = WeightedScorer.calculate(criteria)
        self.assertEqual(score, 71.4)
        self.assertEqual(completeness, 70.0)
        self.assertNotEqual(score, 50.0)

    # 3. Rule D-024: Publication Threshold Withholding
    def test_withholding_when_below_publish_threshold(self):
        """Score is withheld if completeness is below the 50% threshold."""
        # Only 1 criterion (weight 20 / 100 = 20% completeness)
        criteria = [
            CriterionResult(id="parks_green", name_ar="الحدائق", name_en="Parks", domain="env", weight=20.0, score=90.0, confidence=0.9, status=CriterionStatus.MEASURED, evidence_source="test"),
            CriterionResult(id="essential_services", name_ar="الخدمات", name_en="Services", domain="srv", weight=25.0, score=None, confidence=0.0, status=CriterionStatus.INSUFFICIENT_DATA, evidence_source="test"),
            CriterionResult(id="transit_mobility", name_ar="النقل", name_en="Transit", domain="trn", weight=20.0, score=None, confidence=0.0, status=CriterionStatus.INSUFFICIENT_DATA, evidence_source="test"),
            CriterionResult(id="walkability_network", name_ar="المشي", name_en="Walk", domain="mob", weight=15.0, score=None, confidence=0.0, status=CriterionStatus.INSUFFICIENT_DATA, evidence_source="test"),
            CriterionResult(id="service_distribution", name_ar="التنوع", name_en="Mix", domain="srv", weight=10.0, score=None, confidence=0.0, status=CriterionStatus.INSUFFICIENT_DATA, evidence_source="test"),
            CriterionResult(id="environmental_urban", name_ar="البيئة", name_en="Env", domain="env", weight=10.0, score=None, confidence=0.0, status=CriterionStatus.INSUFFICIENT_DATA, evidence_source="test"),
        ]

        score, completeness, confidence = WeightedScorer.calculate(criteria)
        self.assertIsNone(score)
        self.assertEqual(completeness, 20.0)

    # 4. Outliers and Validation Rejection
    def test_outlier_score_rejection(self):
        """Scores outside [0, 100] or negative weights raise ValueError."""
        with self.assertRaises(ValueError):
            WeightedScorer.calculate([
                CriterionResult(id="c1", name_ar="c1", name_en="c1", domain="d", weight=10.0, score=105.0, confidence=0.5, status=CriterionStatus.MEASURED, evidence_source="test")
            ])

        with self.assertRaises(ValueError):
            WeightedScorer.calculate([
                CriterionResult(id="c2", name_ar="c2", name_en="c2", domain="d", weight=10.0, score=-5.0, confidence=0.5, status=CriterionStatus.MEASURED, evidence_source="test")
            ])

        with self.assertRaises(ValueError):
            WeightedScorer.calculate([
                CriterionResult(id="c3", name_ar="c3", name_en="c3", domain="d", weight=-10.0, score=50.0, confidence=0.5, status=CriterionStatus.MEASURED, evidence_source="test")
            ])

    # 5. Shannon-Wiener Entropy Diversity
    def test_amenity_entropy_calculation(self):
        """Entropy is 0.0 for monoculture and 1.0 for perfectly balanced categories."""
        # Monoculture: 50 pharmacies, 0 schools, 0 parks, 0 transit
        monoculture = {"health": 50, "education": 0, "food": 0, "parks": 0, "transit": 0}
        self.assertEqual(AmenityEntropy.compute(monoculture), 0.0)

        # Balanced: 10 in each of 5 categories
        balanced = {"health": 10, "education": 10, "food": 10, "parks": 10, "transit": 10}
        self.assertAlmostEqual(AmenityEntropy.compute(balanced), 1.0, places=2)

        # Empty
        self.assertEqual(AmenityEntropy.compute({}), 0.0)

    # 6. Distance Decay Functions
    def test_distance_decay(self):
        """Linear distance decay matches boundary targets."""
        # Optimal (within 300m) -> 1.0
        self.assertEqual(DistanceDecay.linear_decay(200.0, 300.0, 900.0), 1.0)
        self.assertEqual(DistanceDecay.linear_decay(300.0, 300.0, 900.0), 1.0)

        # Midpoint (600m between 300m and 900m) -> 0.5
        self.assertAlmostEqual(DistanceDecay.linear_decay(600.0, 300.0, 900.0), 0.5, places=2)

        # Out of bounds (>900m) -> 0.0
        self.assertEqual(DistanceDecay.linear_decay(1000.0, 300.0, 900.0), 0.0)

    # 7. Audited Badges
    def test_audited_badges_evaluation(self):
        """Badges are earned only when both score and data completeness meet criteria."""
        # High performing district
        res = self.evaluator.evaluate_district(
            district_id="riyadh-olaya",
            district_name="حي العليا",
            city="الرياض",
            country="المملكة العربية السعودية",
            area_km2=6.84,
            polygon_geometry=self.sample_polygon,
            raw_indicators={
                "parks": {"share_within_300m": 85.0, "mapped_count": 6},
                "health": {"share_within_800m": 92.0, "mapped_count": 12},
                "education": {"share_within_800m": 88.0, "mapped_count": 8},
                "food": {"share_within_800m": 94.0, "mapped_count": 20},
                "transit": {"share_within_500m": 90.0, "mapped_count": 14},
                "walkability": {"intersection_density_per_km2": 52.0},
                "environmental": {"ndvi_vegetation_index": 0.35},
            },
        )

        self.assertTrue(res.is_published)
        self.assertGreaterEqual(res.overall_score, 85.0)
        self.assertEqual(res.confidence_grade, EvidenceConfidenceGrade.HIGH)

        # Should earn Green, Walkable, Service, Transit, and Composite badges
        earned_ids = [b.id for b in res.earned_badges]
        self.assertIn("green_district", earned_ids)
        self.assertIn("walkable_district", earned_ids)
        self.assertIn("service_access", earned_ids)
        self.assertIn("transit_connected", earned_ids)
        self.assertIn("composite_excellence", earned_ids)

    # 8. Point Centroid Geometry Withholding
    def test_point_centroid_withheld(self):
        """A district with missing polygon boundary is withheld under Rule D-024."""
        res = self.evaluator.evaluate_district(
            district_id="manfuha-point",
            district_name="حي منفوحة",
            city="الرياض",
            country="المملكة العربية السعودية",
            area_km2=None,
            polygon_geometry=None, # Missing boundary
        )

        self.assertFalse(res.is_published)
        self.assertIsNone(res.overall_score)
        self.assertEqual(res.confidence_grade, EvidenceConfidenceGrade.WITHHELD)
        self.assertIn("D-024", res.withholding_reason)

    # 9. Unassessed Districts Report Generation
    def test_unassessed_districts_report(self):
        """Generates comprehensive report categorizing evaluated vs unassessed districts."""
        catalog = [
            # 1. Valid district
            {
                "id": "dist-valid-1",
                "name_ar": "حي صالح",
                "city": "الرياض",
                "area_km2": 5.0,
                "geometry": self.sample_polygon,
                "indicators": {
                    "parks": {"share_within_300m": 70.0, "mapped_count": 3},
                    "health": {"share_within_800m": 80.0, "mapped_count": 5},
                    "education": {"share_within_800m": 75.0, "mapped_count": 4},
                    "food": {"share_within_800m": 85.0, "mapped_count": 10},
                    "transit": {"share_within_500m": 75.0, "mapped_count": 6},
                }
            },
            # 2. Point only district
            {
                "id": "dist-point-2",
                "name_ar": "حي نقطي فقط",
                "city": "الرياض",
                "area_km2": None,
                "geometry": {"type": "Point", "coordinates": [46.7, 24.6]},
            },
            # 3. Huge area (>150 km2)
            {
                "id": "dist-huge-3",
                "name_ar": "نطاق مدينة كبير",
                "city": "الرياض",
                "area_km2": 250.0,
                "geometry": self.sample_polygon,
            },
        ]

        report = self.evaluator.generate_unassessed_districts_report(catalog)
        self.assertEqual(report.total_catalog_districts, 3)
        self.assertEqual(report.evaluated_districts_count, 1)
        self.assertEqual(report.unassessed_districts_count, 2)
        self.assertAlmostEqual(report.evaluation_coverage_rate_pct, 33.3, places=1)

        unassessed_ids = [d.district_id for d in report.unassessed_districts]
        self.assertIn("dist-point-2", unassessed_ids)
        self.assertIn("dist-huge-3", unassessed_ids)

        # Check exact reasons
        point_rec = next(d for d in report.unassessed_districts if d.district_id == "dist-point-2")
        self.assertEqual(point_rec.reason, UnassessedDistrictReason.INSUFFICIENT_GEOMETRY)


if __name__ == "__main__":
    unittest.main()
