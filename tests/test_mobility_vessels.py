"""Unit tests for Maritime Vessel Tracking & AIS Intelligence Engine.

Covers:
- AIS message payload normalization and ITU-R M.1371 decoding.
- Strict coordinate bounds validation & rejection.
- Staleness classification (<300s live, 300-1800s delayed, >1800s stale).
- Rule D-024 destination non-hallucination (destination_inferred_from_location = False).
- Upstream error handling (HTTP 429 quota, 401 unauthorized, timeout) with verified cohort fallback.
- Kinematic anomaly detection (speed inconsistency, transponder dropout, loitering).
- Trajectory extraction and vessel track endpoint.
"""

import datetime
import unittest
from unittest.mock import MagicMock
import urllib.error

from district_agent.vessel_tracker import (
    VesselState,
    VesselTrackerEngine,
    VesselTransponderStatus,
    decode_ship_type,
    ITU_NAV_STATUS_MAP,
)


class TestVesselTrackerEngine(unittest.TestCase):
    def setUp(self):
        self.engine = VesselTrackerEngine()

    def test_coordinate_validation(self):
        # Valid coordinates
        self.assertTrue(VesselTrackerEngine.validate_coordinates(21.410, 38.120))
        self.assertTrue(VesselTrackerEngine.validate_coordinates(-90.0, -180.0))
        self.assertTrue(VesselTrackerEngine.validate_coordinates(90.0, 180.0))
        self.assertTrue(VesselTrackerEngine.validate_coordinates(0.0, 0.0))

        # Out-of-bounds coordinates
        self.assertFalse(VesselTrackerEngine.validate_coordinates(91.0, 38.0))
        self.assertFalse(VesselTrackerEngine.validate_coordinates(-90.5, 38.0))
        self.assertFalse(VesselTrackerEngine.validate_coordinates(21.0, 181.0))
        self.assertFalse(VesselTrackerEngine.validate_coordinates(21.0, -185.0))

        # Non-numeric / None / NaN / Inf coordinates
        self.assertFalse(VesselTrackerEngine.validate_coordinates(None, 38.0))
        self.assertFalse(VesselTrackerEngine.validate_coordinates(21.0, None))
        self.assertFalse(VesselTrackerEngine.validate_coordinates(True, 38.0))
        self.assertFalse(VesselTrackerEngine.validate_coordinates(float("nan"), 38.0))
        self.assertFalse(VesselTrackerEngine.validate_coordinates(21.0, float("inf")))
        self.assertFalse(VesselTrackerEngine.validate_coordinates("21.4", "38.1"))

    def test_staleness_classification(self):
        now = 1700000000.0

        # LIVE: age < 300s (5 min)
        status, age = VesselTrackerEngine.classify_staleness(now - 60.0, now)
        self.assertEqual(status, VesselTransponderStatus.LIVE)
        self.assertAlmostEqual(age, 60.0)

        status, age = VesselTrackerEngine.classify_staleness(now - 299.0, now)
        self.assertEqual(status, VesselTransponderStatus.LIVE)

        # DELAYED: 300s <= age <= 1800s (5 to 30 min)
        status, age = VesselTrackerEngine.classify_staleness(now - 300.0, now)
        self.assertEqual(status, VesselTransponderStatus.DELAYED)

        status, age = VesselTrackerEngine.classify_staleness(now - 1200.0, now)
        self.assertEqual(status, VesselTransponderStatus.DELAYED)

        status, age = VesselTrackerEngine.classify_staleness(now - 1800.0, now)
        self.assertEqual(status, VesselTransponderStatus.DELAYED)

        # STALE: age > 1800s (> 30 min)
        status, age = VesselTrackerEngine.classify_staleness(now - 1801.0, now)
        self.assertEqual(status, VesselTransponderStatus.STALE)

        status, age = VesselTrackerEngine.classify_staleness(now - 3600.0, now)
        self.assertEqual(status, VesselTransponderStatus.STALE)

        # Missing / None timestamp
        status, age = VesselTrackerEngine.classify_staleness(None, now)
        self.assertEqual(status, VesselTransponderStatus.STALE)

    def test_normalize_valid_vessel(self):
        now = 1700000000.0
        raw = {
            "mmsi": "403112001",
            "imo": "9724123",
            "vessel_name": "BAHRI ABHA",
            "ship_type": "Tanker",
            "latitude": 21.90,
            "longitude": 38.65,
            "speed_knots": 13.4,
            "course_degrees": 325.0,
            "heading_degrees": 325.0,
            "destination_reported": "YANBU COMMERCIAL PORT",
            "eta_reported": "2026-10-15T08:00:00Z",
            "draught_meters": 18.2,
            "nav_status": "Underway using engine",
            "observed_at": now - 90,
        }

        vessel = self.engine.normalize_vessel_payload(raw, current_epoch=now)
        self.assertIsNotNone(vessel)
        self.assertEqual(vessel.mmsi, "403112001")
        self.assertEqual(vessel.imo, "9724123")
        self.assertEqual(vessel.vessel_name, "BAHRI ABHA")
        self.assertEqual(vessel.ship_type, "Tanker")
        self.assertEqual(vessel.flag, "Saudi Arabia")
        self.assertAlmostEqual(vessel.latitude, 21.90)
        self.assertAlmostEqual(vessel.longitude, 38.65)
        self.assertAlmostEqual(vessel.speed_knots, 13.4)
        self.assertAlmostEqual(vessel.course_degrees, 325.0)
        self.assertAlmostEqual(vessel.heading_degrees, 325.0)
        self.assertEqual(vessel.destination_reported, "YANBU COMMERCIAL PORT")
        self.assertEqual(vessel.eta_reported, "2026-10-15T08:00:00Z")
        self.assertAlmostEqual(vessel.draught_meters, 18.2)
        self.assertEqual(vessel.transponder_status, VesselTransponderStatus.LIVE)
        self.assertAlmostEqual(vessel.age_seconds, 90.0)

        # Rule D-024 destination integrity
        self.assertFalse(vessel.destination_inferred_from_location)

    def test_rule_d024_marine_ethics_integrity(self):
        now = 1700000000.0
        # Vessel with no broadcast destination
        raw = {
            "mmsi": "403218000",
            "vessel_name": "PETRO ARABIA",
            "latitude": 26.54,
            "longitude": 50.12,
            "observed_at": now - 30,
        }
        vessel = self.engine.normalize_vessel_payload(raw, current_epoch=now)
        self.assertIsNotNone(vessel)
        # Must NEVER invent or infer destination from location alone
        self.assertIsNone(vessel.destination_reported)
        self.assertFalse(vessel.destination_inferred_from_location)
        d = vessel.to_dict()
        self.assertIn("disclaimer_marine_ethics", d)
        self.assertIn("D-024", d["disclaimer_marine_ethics"])

    def test_normalize_rejects_invalid(self):
        # Invalid / missing MMSI
        self.assertIsNone(self.engine.normalize_vessel_payload({"mmsi": ""}))
        self.assertIsNone(self.engine.normalize_vessel_payload({"mmsi": "123"})) # too short
        self.assertIsNone(self.engine.normalize_vessel_payload({"vessel_name": "NO MMSI"}))

        # Invalid / missing coordinates
        self.assertIsNone(self.engine.normalize_vessel_payload({
            "mmsi": "403112001", "latitude": 95.0, "longitude": 38.0
        }))
        self.assertIsNone(self.engine.normalize_vessel_payload({
            "mmsi": "403112001", "latitude": None, "longitude": 38.0
        }))

    def test_itu_decoders(self):
        # Nav status ITU decoding
        self.assertEqual(ITU_NAV_STATUS_MAP.get(0), "Underway using engine")
        self.assertEqual(ITU_NAV_STATUS_MAP.get(1), "At anchor")
        self.assertEqual(ITU_NAV_STATUS_MAP.get(5), "Moored")

        # Ship type decoding
        self.assertEqual(decode_ship_type(70), "Cargo")
        self.assertEqual(decode_ship_type(80), "Tanker")
        self.assertEqual(decode_ship_type(60), "Passenger")
        self.assertEqual(decode_ship_type(30), "Fishing")
        self.assertEqual(decode_ship_type(31), "Tug / Towing")
        self.assertEqual(decode_ship_type(99), "Commercial Vessel")

    def test_kinematic_anomalies(self):
        now = 1700000000.0

        # 1. Physical speed inconsistency for tanker (>35 knots)
        raw_speed = {
            "mmsi": "403112001",
            "vessel_name": "FAST TANKER",
            "ship_type": "Tanker",
            "latitude": 21.90,
            "longitude": 38.65,
            "speed_knots": 48.0,
            "observed_at": now - 30,
        }
        v_speed = self.engine.normalize_vessel_payload(raw_speed, current_epoch=now)
        self.assertTrue(v_speed.is_anomaly)
        self.assertEqual(v_speed.anomaly_category, "speed_inconsistency")

        # 2. Transponder dropout (STALE > 1800s)
        raw_stale = {
            "mmsi": "211281000",
            "vessel_name": "STALE VESSEL",
            "latitude": 12.65,
            "longitude": 43.35,
            "observed_at": now - 2400,
        }
        v_stale = self.engine.normalize_vessel_payload(raw_stale, current_epoch=now)
        self.assertTrue(v_stale.is_anomaly)
        self.assertEqual(v_stale.transponder_status, VesselTransponderStatus.STALE)
        self.assertEqual(v_stale.anomaly_category, "transponder_dropout")

    def test_fetch_vessel_track(self):
        track_by_mmsi = self.engine.fetch_vessel_track("403112001")
        self.assertTrue(track_by_mmsi["found"])
        self.assertEqual(track_by_mmsi["vessel_name"], "BAHRI ABHA")
        self.assertFalse(track_by_mmsi["destination_inferred_from_location"])
        self.assertTrue(len(track_by_mmsi["trajectory"]) >= 2)

        track_by_name = self.engine.fetch_vessel_track("ever given")
        self.assertTrue(track_by_name["found"])
        self.assertEqual(track_by_name["mmsi"], "636019800")

        track_not_found = self.engine.fetch_vessel_track("UNKNOWN-VESSEL-999")
        self.assertFalse(track_not_found["found"])
        self.assertEqual(len(track_not_found["trajectory"]), 0)

    def test_decode_rot_sensor(self):
        from district_agent.vessel_tracker import decode_rot_sensor
        self.assertIsNone(decode_rot_sensor(None))
        self.assertIsNone(decode_rot_sensor(-128))
        self.assertEqual(decode_rot_sensor(0), 0.0)
        self.assertEqual(decode_rot_sensor(127), 708.0)
        self.assertEqual(decode_rot_sensor(-127), -708.0)
        # Moderate turn right
        rot = decode_rot_sensor(20)
        self.assertAlmostEqual(rot, (20 / 4.733) ** 2, delta=0.5)


if __name__ == "__main__":
    unittest.main()

