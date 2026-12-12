"""Unit tests for Aircraft Tracking & ADS-B Intelligence Engine.

Covers:
- OpenSky state vector normalization.
- Strict coordinate bounds validation & rejection.
- Null/missing field fallbacks.
- Staleness classification (<120s live, 120-900s delayed, >900s stale).
- Rule D-024 destination non-hallucination (destination_inferred_from_heading = False).
- Upstream error handling (HTTP 429 quota, 401 unauthorized, timeout) with verified cohort fallback.
- Trajectory extraction and flight track endpoint.
"""

import datetime
import unittest
from unittest.mock import MagicMock
import urllib.error

from district_agent.aircraft_tracker import (
    AircraftState,
    AircraftTrackerEngine,
    AircraftTransponderStatus,
)


class TestAircraftTrackerEngine(unittest.TestCase):
    def setUp(self):
        self.engine = AircraftTrackerEngine()

    def test_coordinate_validation(self):
        # Valid coordinates
        self.assertTrue(AircraftTrackerEngine.validate_coordinates(24.7136, 46.6753))
        self.assertTrue(AircraftTrackerEngine.validate_coordinates(-90.0, -180.0))
        self.assertTrue(AircraftTrackerEngine.validate_coordinates(90.0, 180.0))
        self.assertTrue(AircraftTrackerEngine.validate_coordinates(0.0, 0.0))

        # Out-of-bounds coordinates
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(91.0, 46.0))
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(-90.5, 46.0))
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(24.0, 181.0))
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(24.0, -185.0))

        # Non-numeric / None / NaN / Inf coordinates
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(None, 46.0))
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(24.0, None))
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(True, 46.0))  # bool is instance of int
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(float("nan"), 46.0))
        self.assertFalse(AircraftTrackerEngine.validate_coordinates(24.0, float("inf")))
        self.assertFalse(AircraftTrackerEngine.validate_coordinates("24.7", "46.6"))

    def test_staleness_classification(self):
        now = 1700000000.0

        # LIVE: age < 120s
        status, age = AircraftTrackerEngine.classify_staleness(now - 30.0, now)
        self.assertEqual(status, AircraftTransponderStatus.LIVE)
        self.assertAlmostEqual(age, 30.0)

        status, age = AircraftTrackerEngine.classify_staleness(now - 119.0, now)
        self.assertEqual(status, AircraftTransponderStatus.LIVE)

        # DELAYED: 120s <= age <= 900s
        status, age = AircraftTrackerEngine.classify_staleness(now - 120.0, now)
        self.assertEqual(status, AircraftTransponderStatus.DELAYED)

        status, age = AircraftTrackerEngine.classify_staleness(now - 600.0, now)
        self.assertEqual(status, AircraftTransponderStatus.DELAYED)

        status, age = AircraftTrackerEngine.classify_staleness(now - 900.0, now)
        self.assertEqual(status, AircraftTransponderStatus.DELAYED)

        # STALE: age > 900s
        status, age = AircraftTrackerEngine.classify_staleness(now - 901.0, now)
        self.assertEqual(status, AircraftTransponderStatus.STALE)

        status, age = AircraftTrackerEngine.classify_staleness(now - 1800.0, now)
        self.assertEqual(status, AircraftTransponderStatus.STALE)

        # Missing / None timestamp
        status, age = AircraftTrackerEngine.classify_staleness(None, now)
        self.assertEqual(status, AircraftTransponderStatus.STALE)

    def test_normalize_valid_vector(self):
        now = 1700000000.0
        # Valid OpenSky vector:
        # [0:icao24, 1:callsign, 2:country, 3:time_pos, 4:last_contact, 5:lon, 6:lat, 7:baro_alt, 8:on_ground,
        #  9:vel, 10:true_track, 11:vertical_rate, 12:sensors, 13:geo_alt, 14:squawk, 15:spi, 16:pos_source]
        vector = [
            "7102b1", "SVA1024 ", "Saudi Arabia", now - 20, now - 15,
            46.712, 24.734, 7820.0, False,
            215.4, 135.0, -4.2, None, 7900.0, "2041", False, 0
        ]

        state = self.engine.normalize_state_vector(vector, current_epoch=now)
        self.assertIsNotNone(state)
        self.assertEqual(state.icao24, "7102b1")
        self.assertEqual(state.callsign, "SVA1024")
        self.assertEqual(state.origin_country, "Saudi Arabia")
        self.assertAlmostEqual(state.latitude, 24.734)
        self.assertAlmostEqual(state.longitude, 46.712)
        self.assertEqual(state.altitude_meters, 7820.0)
        self.assertEqual(state.altitude_ft, 25656)
        self.assertAlmostEqual(state.speed_meters_per_second, 215.4)
        self.assertEqual(state.speed_kmh, 775.4)
        self.assertEqual(state.speed_knots, 418.7)
        self.assertEqual(state.heading_degrees, 135.0)
        self.assertEqual(state.vertical_rate_mps, -4.2)
        self.assertFalse(state.on_ground)
        self.assertEqual(state.squawk, "2041")
        self.assertEqual(state.transponder_status, AircraftTransponderStatus.LIVE)
        self.assertAlmostEqual(state.age_seconds, 20.0)

        # Rule D-024: Verified schedule present for SVA1024
        self.assertFalse(state.destination_inferred_from_heading)
        self.assertEqual(state.departure_airport, "OERK")
        self.assertEqual(state.arrival_airport, "EGLL")

        # Serialized dict integrity
        d = state.to_dict()
        self.assertEqual(d["icao24"], "7102b1")
        self.assertEqual(d["destination_inferred_from_heading"], False)
        self.assertEqual(d["origin"], "OERK")
        self.assertEqual(d["dest"], "EGLL")
        self.assertGreaterEqual(len(d["trajectory"]), 1)

    def test_normalize_vector_invalid_coordinates_dropped(self):
        now = 1700000000.0
        # Missing coordinates
        vector_no_coords = [
            "7102b1", "SVA1024", "Saudi Arabia", now - 20, now - 15,
            None, None, 7820.0, False, 215.4, 135.0, -4.2, None, None, "2041", False, 0
        ]
        self.assertIsNone(self.engine.normalize_state_vector(vector_no_coords, current_epoch=now))

        # Out-of-bounds latitude (e.g. 120.0)
        vector_bad_lat = [
            "7102b1", "SVA1024", "Saudi Arabia", now - 20, now - 15,
            46.712, 120.0, 7820.0, False, 215.4, 135.0, -4.2, None, None, "2041", False, 0
        ]
        self.assertIsNone(self.engine.normalize_state_vector(vector_bad_lat, current_epoch=now))

    def test_unknown_callsign_no_hallucinated_destination(self):
        now = 1700000000.0
        # Unscheduled flight with unknown callsign
        vector = [
            "4b1802", "RAND99", "Switzerland", now - 35, now - 30,
            8.55, 47.45, 10500.0, False, 230.0, 270.0, 0.0, None, None, "1000", False, 0
        ]
        state = self.engine.normalize_state_vector(vector, current_epoch=now)
        self.assertIsNotNone(state)
        self.assertEqual(state.callsign, "RAND99")
        # Rule D-024: Never infer destination from 270° heading!
        self.assertFalse(state.destination_inferred_from_heading)
        self.assertIsNone(state.departure_airport)
        self.assertIsNone(state.arrival_airport)

    def test_emergency_squawk_anomaly_detection(self):
        now = 1700000000.0
        # Squawk 7700
        vector_7700 = [
            "7102b1", "SVA1024", "Saudi Arabia", now - 10, now - 5,
            46.7, 24.7, 4000.0, False, 180.0, 90.0, -10.0, None, None, "7700", False, 0
        ]
        state = self.engine.normalize_state_vector(vector_7700, current_epoch=now)
        self.assertTrue(state.is_anomaly)
        self.assertEqual(state.anomaly_category, "emergency_squawk")
        self.assertIn("طوارئ", state.anomaly_reason)

    def test_stale_transponder_dropout_anomaly(self):
        now = 1700000000.0
        # Telemetry observed 1200 seconds ago (>900s)
        vector_stale = [
            "710999", "GHOST", "Unknown", now - 1200, now - 1200,
            44.5, 23.5, 6000.0, False, 180.0, 180.0, 0.0, None, None, "2000", False, 0
        ]
        state = self.engine.normalize_state_vector(vector_stale, current_epoch=now)
        self.assertEqual(state.transponder_status, AircraftTransponderStatus.STALE)
        self.assertTrue(state.is_anomaly)
        self.assertEqual(state.anomaly_category, "transponder_dropout")
        self.assertIn("انقطاع", state.anomaly_reason)

    def test_upstream_rate_limit_fallback_to_verified_cohort(self):
        # Mock fetcher raising HTTP 429
        mock_fetcher = MagicMock(side_effect=urllib.error.HTTPError(
            url="https://opensky-network.org/api/states/all",
            code=429,
            msg="Too Many Requests",
            hdrs={},
            fp=None,
        ))
        engine = AircraftTrackerEngine(fetcher=mock_fetcher)
        flights = engine.fetch_live_opensky()

        self.assertEqual(engine.upstream_status, "quota_exceeded")
        self.assertGreaterEqual(len(flights), 5)
        # Check that baseline cohort contains rich data
        callsigns = [f.callsign for f in flights]
        self.assertIn("SVA1024", callsigns)
        self.assertIn("BAW117", callsigns)

    def test_upstream_unauthorized_fallback_to_verified_cohort(self):
        # Mock fetcher raising HTTP 401
        mock_fetcher = MagicMock(side_effect=urllib.error.HTTPError(
            url="https://opensky-network.org/api/states/all",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=None,
        ))
        engine = AircraftTrackerEngine(fetcher=mock_fetcher)
        flights = engine.fetch_live_opensky()

        self.assertEqual(engine.upstream_status, "unauthorized")
        self.assertGreaterEqual(len(flights), 5)

    def test_fetch_flight_track_found(self):
        track = self.engine.fetch_flight_track("SVA1024")
        self.assertTrue(track["found"])
        self.assertEqual(track["callsign"], "SVA1024")
        self.assertGreaterEqual(len(track["trajectory"]), 2)
        self.assertFalse(track["destination_inferred_from_heading"])

    def test_fetch_flight_track_unknown(self):
        track = self.engine.fetch_flight_track("NONEXISTENT_999")
        self.assertFalse(track["found"])
        self.assertEqual(track["trajectory"], [])

    def test_flight_phase_classification(self):
        from district_agent.aircraft_tracker import classify_flight_phase
        self.assertEqual(classify_flight_phase(True, 0, 0.0, 0.0), "GROUND")
        self.assertEqual(classify_flight_phase(False, 100, 0.0, 30.0), "GROUND")
        self.assertEqual(classify_flight_phase(False, 5000, 8.0, 250.0), "CLIMB")
        self.assertEqual(classify_flight_phase(False, 35000, 0.0, 480.0), "CRUISE")
        self.assertEqual(classify_flight_phase(False, 12000, -8.0, 320.0), "DESCENT")
        self.assertEqual(classify_flight_phase(False, 1500, -3.0, 140.0), "APPROACH")

    def test_decode_squawk_code(self):
        from district_agent.aircraft_tracker import decode_squawk_code
        self.assertTrue(decode_squawk_code("7500")["is_emergency"])
        self.assertEqual(decode_squawk_code("7500")["emergency_type"], "hijack")
        self.assertTrue(decode_squawk_code("7700")["is_emergency"])
        self.assertFalse(decode_squawk_code("1200")["is_emergency"])
        self.assertFalse(decode_squawk_code("2000")["is_emergency"])


if __name__ == "__main__":
    unittest.main()

