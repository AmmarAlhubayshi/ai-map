"""Unit tests for Advanced Kinematic Anomaly Engine & Multi-modal Mobility."""

import unittest
from district_agent.mobility import (
    KinematicAnomalyEngine,
    GlobalMobilityIntelligenceCenter,
)


class TestMobilityAdvanced(unittest.TestCase):

    def setUp(self):
        self.engine = KinematicAnomalyEngine()
        self.center = GlobalMobilityIntelligenceCenter()

    def test_emergency_squawk_detection(self):
        flight_7700 = {
            "icao24": "ABC123",
            "callsign": "SV991",
            "longitude": 39.2,
            "latitude": 21.5,
            "squawk": "7700",
            "vertical_rate_mps": -5.0,
        }
        anomalies = self.engine.evaluate_aircraft_anomalies(flight_7700)
        self.assertTrue(any(a.anomaly_category == "emergency_squawk" for a in anomalies))
        sq_ano = [a for a in anomalies if a.anomaly_category == "emergency_squawk"][0]
        self.assertEqual(sq_ano.severity, "high")
        self.assertIn("7700", sq_ano.observed_value)
        self.assertGreater(len(sq_ano.alternative_explanations), 1)

    def test_aircraft_turn_rate_anomaly(self):
        sharp_turn_flight = {
            "icao24": "A00112",
            "callsign": "TURBO1",
            "longitude": 46.5,
            "latitude": 24.6,
            "turn_rate_deg_per_sec": 7.5,
            "ground_speed_mps": 180.0,
        }
        anomalies = self.engine.evaluate_aircraft_anomalies(sharp_turn_flight)
        self.assertTrue(any(a.anomaly_category == "turn_rate_anomaly" for a in anomalies))

    def test_aircraft_route_deviation(self):
        diverted_flight = {
            "icao24": "DEF456",
            "callsign": "AIR77",
            "longitude": 45.0,
            "latitude": 23.0,
            "route_deviation_km": 42.0,
        }
        anomalies = self.engine.evaluate_aircraft_anomalies(diverted_flight)
        self.assertTrue(any(a.anomaly_category == "route_deviation" for a in anomalies))

    def test_vessel_speed_spoofing_jump(self):
        teleporting_vessel = {
            "mmsi": 999111222,
            "vessel_name": "GHOST RIDER",
            "longitude": 38.0,
            "latitude": 20.0,
            "speed_knots": 75.0,
            "vessel_type": "cargo",
        }
        anomalies = self.engine.evaluate_vessel_anomalies(teleporting_vessel)
        self.assertTrue(any(a.anomaly_category == "speed_inconsistency" for a in anomalies))
        ano = [a for a in anomalies if a.anomaly_category == "speed_inconsistency"][0]
        self.assertEqual(ano.severity, "high")

    def test_vessel_rendezvous_detection(self):
        vessel1 = {
            "mmsi": 111222333,
            "vessel_name": "VESSEL A",
            "longitude": 38.5000,
            "latitude": 22.1000,
            "speed_knots": 1.2,
        }
        vessel2 = {
            "mmsi": 444555666,
            "vessel_name": "VESSEL B",
            "longitude": 38.5020,
            "latitude": 22.1010,
            "speed_knots": 1.5,
        }
        rndz = self.engine.evaluate_vessel_rendezvous(vessel1, vessel2)
        self.assertIsNotNone(rndz)
        self.assertEqual(rndz.anomaly_category, "rendezvous")
        self.assertIn("111222333", rndz.target_identifier)
        self.assertIn("444555666", rndz.target_identifier)

    def test_land_logistics_dwell_and_choke(self):
        logistics_trip = {
            "vehicle_id": "TRK-9812",
            "longitude": 46.8,
            "latitude": 24.8,
            "dwell_time_hours": 14.5,
            "threshold_dwell_hours": 6.0,
            "choke_point_delay_minutes": 150.0,
            "congestion_index": 0.92,
            "corridor_name": "Southern Ring Highway Terminal",
        }
        anomalies = self.engine.evaluate_land_logistics_anomalies(logistics_trip)
        categories = [a.anomaly_category for a in anomalies]
        self.assertIn("excessive_dwell", categories)
        self.assertIn("choke_point", categories)

    def test_comprehensive_mobility_center_summary(self):
        flights = [
            {"icao24": "F1", "longitude": 46.0, "latitude": 24.0, "squawk": "7700"},
            {"icao24": "F2", "longitude": 46.1, "latitude": 24.1, "vertical_rate_mps": -5.0},
        ]
        vessels = [
            {"mmsi": 101, "longitude": 38.500, "latitude": 22.000, "speed_knots": 1.0},
            {"mmsi": 102, "longitude": 38.501, "latitude": 22.001, "speed_knots": 1.2},
        ]
        trips = [
            {"vehicle_id": "TRK-01", "longitude": 46.7, "latitude": 24.7, "dwell_time_hours": 10.0},
        ]
        summary = self.center.get_mobility_summary(flights, vessels, trips)
        self.assertEqual(summary["aircraft_count"], 2)
        self.assertEqual(summary["vessels_count"], 2)
        self.assertEqual(summary["land_trips_count"], 1)
        self.assertGreater(summary["anomalies_detected"], 0)


if __name__ == "__main__":
    unittest.main()
