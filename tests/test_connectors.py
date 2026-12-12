"""Unit tests for Unified Geospatial Data Connectors."""

import unittest
from district_agent.connectors import (
    DataSourceType,
    UpdateCadence,
    OpenSkyFlightConnector,
    AISMaritimeConnector,
    FIRMSFireConnector,
    SatelliteSTACConnector,
    OvertureBuildingsConnector,
    OSRMRouteConnector,
)


class TestDataConnectors(unittest.TestCase):

    def test_opensky_connector_health_and_states(self):
        conn = OpenSkyFlightConnector()
        health = conn.get_health()
        self.assertEqual(health.source_id, "opensky_adsb")
        self.assertEqual(health.cadence, UpdateCadence.LIVE)
        self.assertEqual(health.connection_status, "connected")

        states = conn.fetch_states()
        self.assertGreater(len(states), 0)
        first = states[0]
        self.assertIn("icao24", first)
        self.assertIn("callsign", first)
        self.assertIn("altitude_m", first)
        self.assertIn("velocity_mps", first)

        # Test bbox filter
        filtered = conn.fetch_states(bbox=[45.0, 23.0, 48.0, 26.0])
        for f in filtered:
            self.assertTrue(45.0 <= f["longitude"] <= 48.0)
            self.assertTrue(23.0 <= f["latitude"] <= 26.0)

    def test_maritime_ais_connector(self):
        conn = AISMaritimeConnector()
        health = conn.get_health()
        self.assertEqual(health.source_type, DataSourceType.MARITIME)
        vessels = conn.fetch_vessels()
        self.assertGreater(len(vessels), 0)
        self.assertTrue(any(v.get("is_loitering") for v in vessels))

    def test_firms_thermal_connector(self):
        conn = FIRMSFireConnector()
        anomalies = conn.fetch_anomalies()
        self.assertGreater(len(anomalies), 0)
        first = anomalies[0]
        self.assertIn("frp_mw", first)
        self.assertIn("confidence", first)
        self.assertIn("sensor", first)

    def test_stac_satellite_connector(self):
        conn = SatelliteSTACConnector()
        scenes = conn.search_scenes(
            bbox=[46.6, 24.6, 46.8, 24.8],
            start_date="2026-10-01",
            end_date="2026-10-14",
            max_cloud=10,
        )
        self.assertGreater(len(scenes), 0)
        self.assertLessEqual(scenes[0]["cloud_cover_percent"], 10)

    def test_overture_buildings_connector(self):
        conn = OvertureBuildingsConnector()
        res = conn.fetch_district_buildings_summary("riyadh-olaya")
        self.assertIn("total_buildings", res)
        self.assertIn("gers_id_prefix", res)
        self.assertGreater(res["total_buildings"], 0)

    def test_osrm_route_connector(self):
        conn = OSRMRouteConnector()
        trace = [[46.68, 24.69], [46.69, 24.70], [46.70, 24.71]]
        match = conn.match_trace(trace)
        self.assertTrue(match["matched"])
        self.assertGreater(match["snapped_distance_km"], 0.0)


if __name__ == "__main__":
    unittest.main()
