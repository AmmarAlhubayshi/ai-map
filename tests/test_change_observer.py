"""Unit tests for Global Change & Compliance Observer."""

import unittest
from district_agent.change_observer import (
    GlobalChangeObserver,
    ChangeObservationCard,
    ChangeCategory,
    EvidenceClassification,
)


class TestChangeObserver(unittest.TestCase):

    def setUp(self):
        self.observer = GlobalChangeObserver()

    def test_ten_change_categories_defined(self):
        expected_categories = {
            "building_footprints",
            "urban_expansion",
            "land_use_shift",
            "vegetation_loss",
            "water_coastline",
            "earthworks_excavation",
            "protected_area_encroachment",
            "waste_dumping",
            "infrastructure_roads",
            "industrial_construction",
        }
        actual_categories = {c.value for c in ChangeCategory}
        self.assertEqual(expected_categories, actual_categories)
        self.assertEqual(len(ChangeCategory), 10)

    def test_four_evidence_classifications(self):
        expected_classifications = {
            "visual_change",
            "unusual_pattern",
            "regulatory_conflict_review",
            "verified_infraction",
        }
        actual_classifications = {e.value for e in EvidenceClassification}
        self.assertEqual(expected_classifications, actual_classifications)

    def test_list_observations_filtering(self):
        all_obs = self.observer.list_observations(min_confidence=0.0)
        self.assertGreaterEqual(len(all_obs), 3)

        buildings_only = self.observer.list_observations(
            category=ChangeCategory.BUILDING_FOOTPRINTS,
            min_confidence=0.5,
        )
        self.assertTrue(all(o.category == ChangeCategory.BUILDING_FOOTPRINTS for o in buildings_only))
        self.assertGreaterEqual(len(buildings_only), 1)

    def test_get_observation_by_id(self):
        obs = self.observer.get_observation("chg-sa-2026-001")
        self.assertIsNotNone(obs)
        self.assertEqual(obs.observation_id, "chg-sa-2026-001")
        self.assertIn("الرياض", obs.district_name)
        self.assertEqual(obs.classification, EvidenceClassification.C_REGULATORY_CONFLICT)
        # Verify strict non-accusatory legal boundaries
        self.assertGreater(len(obs.unverified_limitations), 0)
        self.assertIn("بلدي", " ".join(obs.unverified_limitations))

    def test_unverified_limitations_integrity(self):
        all_obs = self.observer.list_observations(min_confidence=0.0)
        for card in all_obs:
            self.assertIsInstance(card.unverified_limitations, list)
            self.assertGreater(len(card.unverified_limitations), 0, f"Card {card.observation_id} must have limitations")


if __name__ == "__main__":
    unittest.main()
