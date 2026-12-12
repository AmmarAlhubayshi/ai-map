"""Unit tests for Global Mobility Intelligence and Anomaly Engine."""

import unittest
from district_agent.mobility import (
    KinematicAnomalyEngine,
    GlobalMobilityIntelligenceCenter,
)


class TestMobilityIntelligence(unittest.TestCase):

    def setUp(self):
        self.engine = KinematicAnomalyEngine()
        self.center = GlobalMobilityIntelligenceCenter()

    def test_vessel_loitering_anomaly_detection(self):
        vessel = {
            "mmsi": 403112233,
            "vessel_name": "CARGO ALPHA",
            "longitude": 38.5,
            "latitude": 22.1,
            "is_loitering": True,
            "loitering_duration_hours": 16.5,
            "last_update_utc": "2026-10-14T00:00:00Z",
        }
        ano = self.engine.evaluate_vessel_track(vessel)
        self.assertIsNotNone(ano)
        self.assertEqual(ano.anomaly_category, "loitering")
        self.assertGreater(ano.confidence_score, 0.7)
        self.assertGreater(len(ano.alternative_explanations), 1)

    def test_aircraft_extreme_descent_detection(self):
        normal_flight = {
            "icao24": "112233",
            "callsign": "NORM1",
            "longitude": 46.7,
            "latitude": 24.7,
            "vertical_rate_mps": -5.0,
        }
        self.assertIsNone(self.engine.evaluate_aircraft_state(normal_flight))

        plunging_flight = {
            "icao24": "998877",
            "callsign": "DIVE9",
            "longitude": 46.7,
            "latitude": 24.7,
            "vertical_rate_mps": -42.0,
        }
        ano = self.engine.evaluate_aircraft_state(plunging_flight)
        self.assertIsNotNone(ano)
        self.assertEqual(ano.anomaly_category, "altitude_jump")
        self.assertEqual(ano.severity, "high")

    def test_mobility_center_summary(self):
        flights = [{"icao24": "f1", "longitude": 46.0, "latitude": 24.0, "vertical_rate_mps": -2.0}]
        vessels = [{"mmsi": 111, "longitude": 38.0, "latitude": 22.0, "is_loitering": False}]
        summary = self.center.get_mobility_summary(flights, vessels)
        self.assertEqual(summary["aircraft_count"], 1)
        self.assertEqual(summary["vessels_count"], 1)
        self.assertIn("disclaimer", summary)


if __name__ == "__main__":
    unittest.main()
