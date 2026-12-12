"""Unit tests for Motion Analysis & Unusual Movement Detection Engine."""

import datetime
import unittest
from district_agent.motion_analysis import (
    AlertCategory,
    AlertSeverity,
    MotionAlert,
    MotionAlertLedger,
    MotionAnomalyEngine,
    MotionObservation,
    ReviewStatus,
    angular_difference_deg,
    haversine_distance_m,
    initial_bearing_deg,
)
from district_agent.mobility import GlobalMobilityIntelligenceCenter


class TestGeodeticMath(unittest.TestCase):
    """Verifies precision geodetic mathematical formulas."""

    def test_haversine_distance(self):
        # Riyadh (24.7136, 46.6753) to Jeddah (21.5433, 39.1728) ~ 850 km
        dist_m = haversine_distance_m(24.7136, 46.6753, 21.5433, 39.1728)
        self.assertAlmostEqual(dist_m / 1000.0, 850.0, delta=20.0)

        # Identical point returns 0
        self.assertEqual(haversine_distance_m(24.0, 46.0, 24.0, 46.0), 0.0)

    def test_initial_bearing(self):
        # Due North
        b_north = initial_bearing_deg(0.0, 0.0, 10.0, 0.0)
        self.assertAlmostEqual(b_north, 0.0, delta=0.5)

        # Due East
        b_east = initial_bearing_deg(0.0, 0.0, 0.0, 10.0)
        self.assertAlmostEqual(b_east, 90.0, delta=0.5)

        # Due South
        b_south = initial_bearing_deg(10.0, 0.0, 0.0, 0.0)
        self.assertAlmostEqual(b_south, 180.0, delta=0.5)

        # Due West
        b_west = initial_bearing_deg(0.0, 10.0, 0.0, 0.0)
        self.assertAlmostEqual(b_west, 270.0, delta=0.5)

    def test_angular_difference(self):
        # Simple difference
        self.assertAlmostEqual(angular_difference_deg(10.0, 50.0), 40.0)
        # Wrap-around across 0 / 360 boundary (350 to 10 is 20, not 340)
        self.assertAlmostEqual(angular_difference_deg(350.0, 10.0), 20.0)
        self.assertAlmostEqual(angular_difference_deg(10.0, 350.0), 20.0)
        self.assertAlmostEqual(angular_difference_deg(180.0, 0.0), 180.0)


class TestMotionAnomalyEngine(unittest.TestCase):
    """Tests explainable rule triggers, ethical categorization, and false-positive immunity."""

    def setUp(self):
        self.engine = MotionAnomalyEngine()
        self.now = datetime.datetime.now(datetime.timezone.utc).timestamp()

    def test_unusual_course_change_aircraft(self):
        # Aircraft cruising east (90 deg) at 450 kts then suddenly turns north-west (315 deg) -> 135 deg turn
        t0 = self.now - 60
        t1 = self.now
        obs = [
            MotionObservation(
                entity_id="SVA102",
                timestamp=t0,
                latitude=24.5,
                longitude=46.0,
                speed=450.0,
                heading=90.0,
            ),
            MotionObservation(
                entity_id="SVA102",
                timestamp=t1,
                latitude=24.6,
                longitude=46.2,
                speed=440.0,
                heading=315.0,
            ),
        ]
        alerts = self.engine.evaluate_trajectory("SVA102", "aircraft", obs, current_time_epoch=t1)
        course_alerts = [a for a in alerts if a.rule_id == "UNUSUAL_COURSE_CHANGE"]
        self.assertEqual(len(course_alerts), 1)
        alert = course_alerts[0]
        self.assertEqual(alert.category, AlertCategory.UNUSUAL_MOVEMENT)
        self.assertEqual(alert.severity, AlertSeverity.REVIEW_NEEDED)
        self.assertGreaterEqual(alert.evidence["delta_angle_degrees"], 130.0)
        self.assertIn("رصد تغير حاد", alert.explanation)

    def test_drifting_vessel_heading_jitter_does_not_false_alarm(self):
        # Vessel stationary / drifting at 0.4 knots with wind changing heading 180 deg
        t0 = self.now - 120
        t1 = self.now
        obs = [
            MotionObservation(
                entity_id="403999111",
                timestamp=t0,
                latitude=26.5,
                longitude=50.1,
                speed=0.4,
                heading=30.0,
            ),
            MotionObservation(
                entity_id="403999111",
                timestamp=t1,
                latitude=26.5001,
                longitude=50.1001,
                speed=0.5,
                heading=210.0,  # 180 deg shift, but stationary!
            ),
        ]
        alerts = self.engine.evaluate_trajectory("403999111", "vessel", obs, current_time_epoch=t1)
        course_alerts = [a for a in alerts if a.rule_id == "UNUSUAL_COURSE_CHANGE"]
        self.assertEqual(len(course_alerts), 0, "Stationary/drifting vessels must not trigger course false alarms")

    def test_unusual_rapid_deceleration_vessel(self):
        # Tanker cruising at 16.5 knots drops to 0.3 knots in open water
        t0 = self.now - 180
        t1 = self.now
        obs = [
            MotionObservation(
                entity_id="403218000",
                timestamp=t0,
                latitude=26.5,
                longitude=50.1,
                speed=16.5,
                heading=110.0,
            ),
            MotionObservation(
                entity_id="403218000",
                timestamp=t1,
                latitude=26.52,
                longitude=50.15,
                speed=0.3,
                heading=110.0,
            ),
        ]
        alerts = self.engine.evaluate_trajectory("403218000", "vessel", obs, current_time_epoch=t1)
        decel_alerts = [a for a in alerts if a.rule_id == "UNUSUAL_RAPID_DECELERATION"]
        self.assertEqual(len(decel_alerts), 1)
        alert = decel_alerts[0]
        self.assertEqual(alert.category, AlertCategory.UNUSUAL_MOVEMENT)
        self.assertTrue(alert.evidence["is_full_stop"])
        self.assertGreater(alert.evidence["speed_drop_knots"], 15.0)

    def test_unusual_repetitive_pattern_holding_loop(self):
        # 4 waypoints completing a circular orbit within 15 km diameter
        base_lat, base_lon = 24.5, 46.5
        t_base = self.now - 600
        # 4 corners of an orbit: East -> South -> West -> North -> East
        obs = [
            MotionObservation("AIRCRAFT_ORBIT", t_base + 0, base_lat, base_lon, 280.0, 90.0),
            MotionObservation("AIRCRAFT_ORBIT", t_base + 120, base_lat, base_lon + 0.1, 280.0, 180.0),
            MotionObservation("AIRCRAFT_ORBIT", t_base + 240, base_lat - 0.08, base_lon + 0.1, 280.0, 270.0),
            MotionObservation("AIRCRAFT_ORBIT", t_base + 360, base_lat - 0.08, base_lon, 280.0, 0.0),
            MotionObservation("AIRCRAFT_ORBIT", t_base + 480, base_lat, base_lon, 280.0, 90.0),
        ]
        alerts = self.engine.evaluate_trajectory("AIRCRAFT_ORBIT", "aircraft", obs, current_time_epoch=t_base + 480)
        pattern_alerts = [a for a in alerts if a.rule_id == "UNUSUAL_REPETITIVE_PATTERN"]
        self.assertEqual(len(pattern_alerts), 1)
        alert = pattern_alerts[0]
        self.assertEqual(alert.category, AlertCategory.UNUSUAL_MOVEMENT)
        self.assertGreaterEqual(alert.evidence["cumulative_turn_degrees"], 360.0)
        self.assertIn("Holding Pattern", alert.explanation)

    def test_trajectory_dwell_stop_movingpandas(self):
        # 4 waypoints clustered in 40 meters radius over 15 minutes (900s) at 0.5 kts
        t_base = self.now - 900
        obs = [
            MotionObservation("VESSEL_DWELL", t_base + 0, 26.5000, 50.1000, 0.5, 90.0),
            MotionObservation("VESSEL_DWELL", t_base + 300, 26.5001, 50.1001, 0.4, 95.0),
            MotionObservation("VESSEL_DWELL", t_base + 600, 26.5002, 50.1000, 0.3, 85.0),
            MotionObservation("VESSEL_DWELL", t_base + 900, 26.5001, 50.1002, 0.4, 90.0),
        ]
        alerts = self.engine.evaluate_trajectory("VESSEL_DWELL", "vessel", obs, current_time_epoch=t_base + 900)
        dwell_alerts = [a for a in alerts if a.rule_id == "TRAJECTORY_DWELL_STOP"]
        self.assertEqual(len(dwell_alerts), 1)
        self.assertEqual(dwell_alerts[0].category, AlertCategory.UNUSUAL_MOVEMENT)
        self.assertIn("MovingPandas", dwell_alerts[0].explanation)

    def test_heading_jerk_anomaly(self):
        # Fast aircraft abruptly reversing turn rate: 10s straight, then 10s turning right at 40 deg, then 10s turning left at 10 deg
        t_base = self.now - 30
        obs = [
            MotionObservation("AIRCRAFT_JERK", t_base + 0, 24.5, 46.5, 250.0, 0.0),
            MotionObservation("AIRCRAFT_JERK", t_base + 10, 24.52, 46.5, 250.0, 0.0),
            MotionObservation("AIRCRAFT_JERK", t_base + 20, 24.54, 46.52, 250.0, 60.0),
            MotionObservation("AIRCRAFT_JERK", t_base + 30, 24.56, 46.53, 250.0, 65.0),
        ]
        alerts = self.engine.evaluate_trajectory("AIRCRAFT_JERK", "aircraft", obs, current_time_epoch=t_base + 30)
        jerk_alerts = [a for a in alerts if a.rule_id == "UNUSUAL_HEADING_JERK"]
        self.assertEqual(len(jerk_alerts), 1)
        self.assertEqual(jerk_alerts[0].category, AlertCategory.UNUSUAL_MOVEMENT)

    def test_technical_telemetry_staleness_and_gap(self):
        # Stale vessel (> 1800s / 30 min) with prior 3-hour gap
        t_old = self.now - 14400  # 4 hours ago
        t_stale = self.now - 3600 # 1 hour ago (> 1800s stale)
        obs = [
            MotionObservation("403999111", t_old, 25.1, 52.8, 0.4, 0.0),
            MotionObservation("403999111", t_stale, 25.1, 52.8, 0.4, 0.0),
        ]
        alerts = self.engine.evaluate_trajectory("403999111", "vessel", obs, current_time_epoch=self.now)

        # Must flag technical staleness
        stale_alerts = [a for a in alerts if a.rule_id == "TECH_STALE_DATA"]
        self.assertEqual(len(stale_alerts), 1)
        self.assertEqual(stale_alerts[0].category, AlertCategory.TECHNICAL_TELEMETRY)
        self.assertIn("D-024", stale_alerts[0].explanation)

        # Must flag prior technical gap (3 hours between observations)
        gap_alerts = [a for a in alerts if a.rule_id == "TECH_SIGNAL_GAP"]
        self.assertEqual(len(gap_alerts), 1)
        self.assertEqual(gap_alerts[0].category, AlertCategory.TECHNICAL_TELEMETRY)


class TestMotionAlertLedger(unittest.TestCase):
    """Tests in-memory alert auditing, reviews, and KPI metrics."""

    def setUp(self):
        self.ledger = MotionAlertLedger()
        self.now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        self.alert1 = MotionAlert(
            alert_id="alert-1",
            entity_id="SVA102",
            entity_type="aircraft",
            rule_id="UNUSUAL_COURSE_CHANGE",
            rule_name_ar="انحراف حاد",
            category=AlertCategory.UNUSUAL_MOVEMENT,
            severity=AlertSeverity.REVIEW_NEEDED,
            observed_at=self.now,
            observed_at_iso=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            coordinates=[46.5, 24.5],
            explanation="تحول حاد في الاتجاه",
            confidence=0.88,
            evidence={"delta_angle": 110.0},
        )
        self.alert2 = MotionAlert(
            alert_id="alert-2",
            entity_id="403999111",
            entity_type="vessel",
            rule_id="TECH_STALE_DATA",
            rule_name_ar="تقادم الإشارة",
            category=AlertCategory.TECHNICAL_TELEMETRY,
            severity=AlertSeverity.WARNING,
            observed_at=self.now - 300,
            observed_at_iso=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            coordinates=[52.8, 25.1],
            explanation="انقطاع بث",
            confidence=0.90,
            evidence={"age_sec": 3600},
        )
        self.ledger.record_alerts([self.alert1, self.alert2])

    def test_ledger_kpis_and_filters(self):
        kpis = self.ledger.get_kpis()
        self.assertEqual(kpis["total_alerts"], 2)
        self.assertEqual(kpis["unusual_movement_count"], 1)
        self.assertEqual(kpis["technical_telemetry_count"], 1)
        self.assertEqual(kpis["pending_review_count"], 2)

        # Filter by category
        unusual = self.ledger.get_alerts(category="unusual_movement")
        self.assertEqual(len(unusual), 1)
        self.assertEqual(unusual[0].entity_id, "SVA102")

        tech = self.ledger.get_alerts(category="technical_telemetry")
        self.assertEqual(len(tech), 1)
        self.assertEqual(tech[0].entity_id, "403999111")

    def test_ledger_review_workflow(self):
        # Update alert-1 to verified
        updated = self.ledger.update_review_status("alert-1", "verified", "تم التأكيد مع برج المراقبة")
        self.assertIsNotNone(updated)
        self.assertEqual(updated.review_status, ReviewStatus.VERIFIED)
        self.assertEqual(updated.reviewer_notes, "تم التأكيد مع برج المراقبة")

        # Update alert-2 to dismissed
        updated2 = self.ledger.update_review_status("alert-2", "dismissed", "انقطاع تغطية روتيني")
        self.assertIsNotNone(updated2)
        self.assertEqual(updated2.review_status, ReviewStatus.DISMISSED)

        kpis = self.ledger.get_kpis()
        self.assertEqual(kpis["pending_review_count"], 0)
        self.assertEqual(kpis["verified_count"], 1)
        self.assertEqual(kpis["dismissed_count"], 1)


class TestMobilityCenterMotionIntegration(unittest.TestCase):
    """Verifies GlobalMobilityIntelligenceCenter motion analysis integration."""

    def setUp(self):
        self.center = GlobalMobilityIntelligenceCenter()

    def test_summary_includes_motion_alerts(self):
        summary = self.center.get_mobility_summary()
        self.assertIn("motion_alerts", summary)
        self.assertIn("motion_kpis", summary)
        self.assertIsInstance(summary["motion_alerts"], list)
        self.assertIsInstance(summary["motion_kpis"], dict)
        self.assertIn("unusual_movement_count", summary["motion_kpis"])
        self.assertIn("technical_telemetry_count", summary["motion_kpis"])


if __name__ == "__main__":
    unittest.main()
