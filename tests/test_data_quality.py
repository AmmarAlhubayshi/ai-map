import unittest
import datetime
from district_agent.data_quality import (
    CadenceCategory,
    DataQuality,
    DataQualityEngine,
    GeospatialDataDiagnostician,
    SourceHealth,
    STALENESS_THRESHOLDS_SEC,
)


class TestDataQualityEngine(unittest.TestCase):
    def test_source_health_model(self):
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        sh = SourceHealth(
            source="OpenSky ADS-B",
            available=True,
            checked_at=now,
            coverage="Global",
            latency_ms=120,
            rate_limit="4000/day",
            cadence=CadenceCategory.LIVE,
        )
        d = sh.to_dict()
        self.assertEqual(d["source"], "OpenSky ADS-B")
        self.assertTrue(d["available"])
        self.assertEqual(d["cadence"], "live")

    def test_haversine_and_bbox_area(self):
        # Riyadh to Dammam approx 380 km
        dist = DataQualityEngine.haversine_distance_km((46.7, 24.7), (50.1, 26.4))
        self.assertTrue(350.0 < dist < 420.0)

        # 1 degree square near equator approx 111 km x 111 km ~ 12300 km2
        area = DataQualityEngine.calculate_bbox_area_km2([0.0, 0.0, 1.0, 1.0])
        self.assertTrue(11000.0 < area < 13000.0)

        # Invalid bbox returns 0.0
        self.assertEqual(DataQualityEngine.calculate_bbox_area_km2([10.0, 10.0, 5.0, 5.0]), 0.0)

    def test_spatial_completeness_calculation(self):
        # 4 records spread across Riyadh
        records = [
            {"longitude": 46.65, "latitude": 24.65},
            {"longitude": 46.75, "latitude": 24.65},
            {"longitude": 46.65, "latitude": 24.75},
            {"longitude": 46.75, "latitude": 24.75},
        ]
        expected_bbox = [46.60, 24.60, 46.80, 24.80]
        ratio, observed_bbox, errors = DataQualityEngine.compute_spatial_completeness(
            records=records,
            expected_bbox=expected_bbox,
        )
        self.assertTrue(0.20 <= ratio <= 0.35)
        self.assertEqual(observed_bbox, [46.65, 24.65, 46.75, 24.75])
        self.assertEqual(len(errors), 0)

    def test_spatial_completeness_out_of_bounds(self):
        # Records in London, expected in Riyadh
        records = [
            {"longitude": -0.12, "latitude": 51.50},
        ]
        expected_bbox = [46.60, 24.60, 46.80, 24.80]
        ratio, observed_bbox, errors = DataQualityEngine.compute_spatial_completeness(
            records=records,
            expected_bbox=expected_bbox,
        )
        self.assertEqual(ratio, 0.0)
        self.assertTrue(any("outside expected bounding box" in err for err in errors))

    def test_evaluate_quality_empty_records_rule_d024(self):
        # Empty dataset must have 0 completeness, marked stale, adhere to D-024
        dq = DataQualityEngine.evaluate_quality(
            source_id="aircraft_adsb",
            records=[],
            cadence=CadenceCategory.LIVE,
        )
        self.assertEqual(dq.completeness, 0.0)
        self.assertTrue(dq.stale)
        self.assertEqual(dq.total_records, 0)
        self.assertTrue(dq.rule_d024_adherent)
        self.assertTrue(any("Rule D-024" in err for err in dq.validation_errors))

    def test_evaluate_quality_fresh_and_complete(self):
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        records = [
            {
                "icao24": "7102b1", "callsign": "SVA1024", "origin_country": "Saudi Arabia",
                "longitude": 46.71, "latitude": 24.73, "altitude_m": 7800,
                "speed_kmh": 770, "heading_deg": 135, "squawk": "2041",
                "transponder_status": "LIVE", "last_contact_utc": now_iso,
            },
            {
                "icao24": "7104f2", "callsign": "SVA214", "origin_country": "Saudi Arabia",
                "longitude": 39.18, "latitude": 21.68, "altitude_m": 1250,
                "speed_kmh": 280, "heading_deg": 340, "squawk": "1420",
                "transponder_status": "LIVE", "last_contact_utc": now_iso,
            },
        ]
        dq = DataQualityEngine.evaluate_quality(
            source_id="aircraft_adsb",
            records=records,
            cadence=CadenceCategory.LIVE,
            timestamp_key="last_contact_utc",
        )
        self.assertFalse(dq.stale)
        self.assertEqual(dq.total_records, 2)
        self.assertEqual(dq.valid_records, 2)
        self.assertTrue(dq.completeness >= 0.9)

    def test_evaluate_quality_stale_detection(self):
        # 10 minutes ago for a LIVE cadence source (threshold is 2 minutes)
        old_time = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=10)).isoformat()
        records = [
            {
                "icao24": "7102b1", "callsign": "SVA1024", "origin_country": "Saudi Arabia",
                "longitude": 46.71, "latitude": 24.73, "altitude_m": 7800,
                "speed_kmh": 770, "heading_deg": 135, "squawk": "2041",
                "transponder_status": "STALE", "last_contact_utc": old_time,
            }
        ]
        dq = DataQualityEngine.evaluate_quality(
            source_id="aircraft_adsb",
            records=records,
            cadence=CadenceCategory.LIVE,
            timestamp_key="last_contact_utc",
        )
        self.assertTrue(dq.stale)
        self.assertTrue(dq.freshness_seconds is not None and dq.freshness_seconds >= 600)

    def test_geospatial_data_diagnostician_matrix(self):
        diag = GeospatialDataDiagnostician()
        matrix = diag.get_source_health_matrix()
        self.assertEqual(len(matrix), 8)
        sources = [s.source for s in matrix]
        self.assertIn("OpenSky Network ADS-B", sources)
        self.assertIn("Coastal AIS & Maritime Traffic", sources)
        self.assertIn("Copernicus Data Space Ecosystem (Sentinel-2/1)", sources)
        self.assertIn("NASA FIRMS Hotspots (Thermal Anomalies)", sources)
        self.assertIn("OpenStreetMap Overpass API (Urban Vector & POIs)", sources)

        # Run full diagnosis
        diag_res = diag.run_full_diagnosis()
        self.assertEqual(diag_res["overall_status"], "operational")
        self.assertIn("quality_reports", diag_res)
        self.assertIn("aviation", diag_res["quality_reports"])
        self.assertIn("maritime", diag_res["quality_reports"])
        self.assertIn("thermal", diag_res["quality_reports"])
        self.assertIn("satellite", diag_res["quality_reports"])
        self.assertTrue(diag_res["summary_metrics"]["avg_completeness"] > 0.5)


if __name__ == "__main__":
    unittest.main()
