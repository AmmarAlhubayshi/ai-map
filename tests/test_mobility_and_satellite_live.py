"""Unit tests for Live Mobility, Satellite Analytical Intelligence, and Data Sources Health."""

import json
import unittest
from district_agent.connectors import OpenSkyFlightConnector, AISMaritimeConnector, SourcesHealthMonitor
from district_agent.mobility import GlobalMobilityIntelligenceCenter
from district_agent.satellite_intelligence import SatelliteIntelligenceCenter
from district_agent.server import Platform


class TestMobilityAndSatelliteLive(unittest.TestCase):

    def setUp(self):
        self.mobility_center = GlobalMobilityIntelligenceCenter()
        self.sat_center = SatelliteIntelligenceCenter()
        self.platform = Platform()

    def test_live_flights_telemetry_and_dropouts(self):
        flights = self.mobility_center.get_live_flights()
        self.assertGreaterEqual(len(flights), 5)
        for f in flights:
            self.assertIn("icao24", f)
            self.assertIn("callsign", f)
            self.assertIn("altitude_m", f)
            self.assertIn("heading_deg", f)
            self.assertIn("transponder_status", f)
            self.assertIn("trajectory", f)
            self.assertIn(f["transponder_status"], ["LIVE", "DELAYED", "STALE", "OFFLINE"])
            self.assertGreaterEqual(len(f["trajectory"]), 1)

        # Stale/dropout flight handling
        ghost = next((f for f in flights if f.get("transponder_status") == "STALE"), None)
        if ghost:
            self.assertTrue(ghost.get("is_anomaly"))
            self.assertIn("انقطاع", ghost.get("anomaly_reason"))

    def test_live_vessels_telemetry(self):
        vessels = self.mobility_center.get_live_vessels()
        self.assertGreaterEqual(len(vessels), 4)
        for v in vessels:
            self.assertIn("mmsi", v)
            self.assertIn("vessel_name", v)
            self.assertIn("ship_type", v)
            self.assertIn("speed_knots", v)
            self.assertIn("heading_deg", v)
            self.assertIn("nav_status", v)
            self.assertIn("trajectory", v)

    def test_flight_track_retrieval(self):
        track = self.mobility_center.get_flight_track("SVA1024")
        self.assertTrue(track["found"])
        self.assertEqual(track["callsign"], "SVA1024")
        self.assertGreater(len(track["trajectory"]), 2)

        notFound = self.mobility_center.get_flight_track("NONEXISTENT_999")
        self.assertFalse(notFound["found"])

    def test_sources_health_monitor(self):
        health = self.mobility_center.get_sources_health()
        self.assertEqual(health["overall_status"], "operational")
        self.assertEqual(len(health["sources"]), 5)
        source_ids = [s["source_id"] for s in health["sources"]]
        self.assertIn("opensky_adsb", source_ids)
        self.assertIn("maritime_ais_gfw", source_ids)
        self.assertIn("copernicus_stac", source_ids)
        self.assertIn("nasa_firms", source_ids)
        self.assertIn("osm_overpass", source_ids)
        for s in health["sources"]:
            self.assertEqual(s["status"], "connected")
            self.assertGreater(s["latency_ms"], 0)
            self.assertGreater(s["records_ingested"], 0)

    def test_satellite_bitemporal_analytical_summary(self):
        bbox = [46.66, 24.68, 46.72, 24.74] # Riyadh pilot
        res = self.sat_center.analyze_bitemporal_change(
            bbox=bbox,
            date_before="2025-10-14",
            date_after="2026-10-14",
            sensor_type="sentinel-2"
        )
        self.assertIn("built_up_change_m2", res)
        self.assertGreater(res["built_up_change_m2"], 0)
        self.assertIn("built_up_change_hectares", res)
        self.assertIn("ndvi_delta_pct", res)
        self.assertIn("ndwi_delta_pct", res)
        self.assertIn("firms_hotspots_count", res)
        self.assertIn("confidence_score", res)
        self.assertGreater(res["confidence_score"], 0.8)
        self.assertIn("executive_summary_ar", res)
        self.assertIn("الملخص التنفيذي", res["executive_summary_ar"])
        self.assertIn("detection_limitations", res)
        self.assertGreater(len(res["detection_limitations"]), 1)

    def test_platform_satellite_analyze_change_endpoint(self):
        payload = {
            "bbox": [46.66, 24.68, 46.72, 24.74],
            "date_before": "2025-10-14",
            "date_after": "2026-10-14",
            "sensor_type": "sentinel-2"
        }
        res = self.platform.satellite_analyze_change(payload)
        self.assertEqual(res["temporal_delta_days"], 365)
        self.assertIn("scene_before", res)
        self.assertIn("scene_after", res)
        self.assertEqual(res["scene_before"]["date"], "2025-10-14")
        self.assertEqual(res["scene_after"]["date"], "2026-10-14")


if __name__ == "__main__":
    unittest.main()
