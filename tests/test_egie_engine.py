"""Unit tests for EGIE Engine: Spatiotemporal Memory, Evidence Correlation Radar, Novel Pattern Discovery, and Continuous R&D Lab."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone, timedelta

from src.district_agent.egie_engine import (
    SpatiotemporalMemory,
    SpatiotemporalStatus,
    EntitySnapshot,
    EvidenceCorrelationEngine,
    SensorReading,
    SensorModality,
    CorrelationVerdict,
    NovelPatternEngine,
    HypothesisRecord,
    AutonomousRDLab,
    ExperimentDecision,
    EGIEIntelligenceCenter,
)


class TestSpatiotemporalMemory(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = SpatiotemporalMemory()

    def test_classify_live_state(self) -> None:
        now = datetime.now(timezone.utc)

        # 1 min ago -> LIVE
        t_live = (now - timedelta(minutes=1)).isoformat()
        self.assertEqual(self.memory.classify_live_state(t_live), SpatiotemporalStatus.LIVE)

        # 20 min ago -> DELAYED
        t_delayed = (now - timedelta(minutes=20)).isoformat()
        self.assertEqual(self.memory.classify_live_state(t_delayed), SpatiotemporalStatus.DELAYED)

        # 4 hours ago -> STALE
        t_stale = (now - timedelta(hours=4)).isoformat()
        self.assertEqual(self.memory.classify_live_state(t_stale), SpatiotemporalStatus.STALE)

        # 48 hours ago -> HISTORICAL
        t_hist = (now - timedelta(hours=48)).isoformat()
        self.assertEqual(self.memory.classify_live_state(t_hist), SpatiotemporalStatus.HISTORICAL)

        # Simulated flag overrides everything
        self.assertEqual(self.memory.classify_live_state(t_live, is_simulated=True), SpatiotemporalStatus.SIMULATED)

    def test_snapshot_at_reconstructs_timeline_without_leakage(self) -> None:
        # Query at 2024-06-01: Al-Olaya tower was version 1 (45m)
        snaps_2024 = self.memory.get_snapshot_at("2024-06-01T12:00:00Z")
        olaya_2024 = [s for s in snaps_2024 if s.entity_id == "BLD-RUH-OLAYA-01"]
        self.assertEqual(len(olaya_2024), 1)
        self.assertEqual(olaya_2024[0].version, 1)
        self.assertEqual(olaya_2024[0].elevation_m, 45.0)

        # Query at 2025-08-01: Al-Olaya tower was version 2 (75m, under extension)
        snaps_2025 = self.memory.get_snapshot_at("2025-08-01T12:00:00Z")
        olaya_2025 = [s for s in snaps_2025 if s.entity_id == "BLD-RUH-OLAYA-01"]
        self.assertEqual(len(olaya_2025), 1)
        self.assertEqual(olaya_2025[0].version, 2)
        self.assertEqual(olaya_2025[0].elevation_m, 75.0)

        # Query at 2026-06-01: Al-Olaya tower is version 3 (98m, completed)
        snaps_2026 = self.memory.get_snapshot_at("2026-06-01T12:00:00Z")
        olaya_2026 = [s for s in snaps_2026 if s.entity_id == "BLD-RUH-OLAYA-01"]
        self.assertEqual(len(olaya_2026), 1)
        self.assertEqual(olaya_2026[0].version, 3)
        self.assertEqual(olaya_2026[0].elevation_m, 98.0)

    def test_bounding_box_filter(self) -> None:
        # Bounding box around Olaya only (46.68, 24.71)
        bbox_olaya = (46.680, 24.700, 46.690, 24.720)
        snaps = self.memory.get_snapshot_at("2026-06-01T12:00:00Z", bbox=bbox_olaya)
        self.assertTrue(all(s.entity_id.startswith("BLD-RUH-OLAYA") for s in snaps))


class TestEvidenceCorrelationEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = EvidenceCorrelationEngine()

    def test_rule_d024_withheld_when_no_readings(self) -> None:
        res = self.engine.correlate(
            target_id="TGT-01",
            target_name="معلم غير مرصود",
            target_coords=(24.71, 46.68),
            target_timestamp_utc="2026-10-14T00:00:00Z",
            readings=[]
        )
        self.assertEqual(res.verdict, CorrelationVerdict.WITHHELD_INSUFFICIENT_DATA)
        self.assertIsNone(res.composite_confidence)
        self.assertTrue(res.requires_human_in_the_loop)
        self.assertIn("D-024", res.explanation_ar)

    def test_corroborated_confident_on_unanimous_multi_sensor(self) -> None:
        now_iso = "2026-10-14T01:00:00Z"
        readings = [
            SensorReading(
                modality=SensorModality.OPTICAL,
                sensor_name="Sentinel-2 MSI",
                timestamp_utc="2026-10-14T00:45:00Z",
                lat=24.7102,
                lon=46.6801,
                assertion_score=1.0,  # Confirms presence
                raw_confidence=0.92
            ),
            SensorReading(
                modality=SensorModality.SAR_RADAR,
                sensor_name="Sentinel-1 SAR C-Band",
                timestamp_utc="2026-10-14T00:30:00Z",
                lat=24.7100,
                lon=46.6800,
                assertion_score=1.0,  # Confirms presence
                raw_confidence=0.94
            ),
            SensorReading(
                modality=SensorModality.TERRESTRIAL_GIS,
                sensor_name="Municipal Cadastre",
                timestamp_utc="2026-10-13T12:00:00Z",
                lat=24.7100,
                lon=46.6800,
                assertion_score=1.0,
                raw_confidence=0.90
            )
        ]
        res = self.engine.correlate(
            target_id="BLD-01",
            target_name="مبنى تجاري جديد",
            target_coords=(24.7100, 46.6800),
            target_timestamp_utc=now_iso,
            readings=readings
        )
        self.assertEqual(res.verdict, CorrelationVerdict.CORROBORATED_CONFIDENT)
        self.assertIsNotNone(res.composite_confidence)
        self.assertGreaterEqual(res.composite_confidence, 0.70)
        self.assertLessEqual(res.conflict_score, 0.10)
        self.assertFalse(res.requires_human_in_the_loop)

    def test_conflicting_evidence_detected_when_sensors_disagree(self) -> None:
        now_iso = "2026-10-14T01:00:00Z"
        readings = [
            # Sensor 1: Optical confirms building structure
            SensorReading(
                modality=SensorModality.OPTICAL,
                sensor_name="PlanetScope 3m",
                timestamp_utc="2026-10-14T00:50:00Z",
                lat=24.7100,
                lon=46.6800,
                assertion_score=1.0,
                raw_confidence=0.95
            ),
            # Sensor 2: SAR Radar refutes structure (radar transparency / empty surface)
            SensorReading(
                modality=SensorModality.SAR_RADAR,
                sensor_name="Sentinel-1 SAR",
                timestamp_utc="2026-10-14T00:40:00Z",
                lat=24.7100,
                lon=46.6800,
                assertion_score=-1.0,  # Refutes!
                raw_confidence=0.92
            ),
        ]
        res = self.engine.correlate(
            target_id="BLD-DISPUTED",
            target_name="هيكل قيد التحقق",
            target_coords=(24.7100, 46.6800),
            target_timestamp_utc=now_iso,
            readings=readings
        )
        self.assertEqual(res.verdict, CorrelationVerdict.CONFLICTING_EVIDENCE)
        self.assertGreaterEqual(res.conflict_score, 0.45)
        self.assertTrue(res.requires_human_in_the_loop)
        self.assertIn("تعارض", res.explanation_ar)


class TestNovelPatternEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = NovelPatternEngine(eps_spatial_m=2000.0, eps_temporal_days=7.0, min_cluster_size=3)

    def test_clustering_produces_hypothesis_record(self) -> None:
        unclassified = [
            {"lat": 24.881, "lon": 46.611, "timestamp_utc": "2026-10-10T02:00:00Z", "pattern_hint": "نشاط ليلي غير معتاد"},
            {"lat": 24.882, "lon": 46.613, "timestamp_utc": "2026-10-11T03:15:00Z", "pattern_hint": "نشاط ليلي غير معتاد"},
            {"lat": 24.880, "lon": 46.610, "timestamp_utc": "2026-10-12T02:45:00Z", "pattern_hint": "نشاط ليلي غير معتاد"},
        ]
        hypotheses = self.engine.discover_clusters(unclassified)
        self.assertEqual(len(hypotheses), 1)
        h = hypotheses[0]
        self.assertEqual(h.cluster_size, 3)
        self.assertGreater(len(h.validation_protocol), 0)
        self.assertLessEqual(h.estimated_false_positive_rate, 0.30)
        self.assertEqual(h.status, "PROPOSED")


class TestAutonomousRDLab(unittest.TestCase):
    def setUp(self) -> None:
        self.lab = AutonomousRDLab()

    def test_promotion_of_superior_candidate(self) -> None:
        exp = self.lab.run_experiment(
            hypothesis_title="خوارزمية تقطير معززة لشواهد الحركة",
            candidate_model_id="MADAR-EGIE-PROD-v1.5-distilled",
            benchmark_suite="benchmark_kinematics_v1"
        )
        self.assertEqual(exp.decision, ExperimentDecision.PROMOTED)
        self.assertEqual(self.lab.active_production_model, "MADAR-EGIE-PROD-v1.5-distilled")
        self.assertGreaterEqual(exp.delta_f1, 0.015)
        self.assertEqual(self.lab.verified_baselines["MADAR-EGIE-PROD-v1.5-distilled"]["status"], "ACTIVE_PRODUCTION")

    def test_rejection_of_heavy_slow_candidate(self) -> None:
        exp = self.lab.run_experiment(
            hypothesis_title="نموذج ضخم غير محسوب التكلفة",
            candidate_model_id="CANDIDATE-transformer-giant",
            benchmark_suite="benchmark_change_detection_v1"
        )
        self.assertEqual(exp.decision, ExperimentDecision.REJECTED)
        self.assertGreater(exp.latency_ms, 70.0)
        self.assertGreater(len(exp.failure_samples), 0)
        # Production model should not change
        self.assertNotEqual(self.lab.active_production_model, "CANDIDATE-transformer-giant")

    def test_atomic_rollback(self) -> None:
        # First promote a new model
        self.lab.run_experiment(
            hypothesis_title="ترقية تجريبية",
            candidate_model_id="MADAR-EGIE-PROD-v1.5-distilled",
            benchmark_suite="benchmark_kinematics_v1"
        )
        self.assertEqual(self.lab.active_production_model, "MADAR-EGIE-PROD-v1.5-distilled")

        # Now rollback to v1.4
        res = self.lab.rollback_to_model("MADAR-EGIE-PROD-v1.4")
        self.assertEqual(res["status"], "SUCCESS")
        self.assertEqual(self.lab.active_production_model, "MADAR-EGIE-PROD-v1.4")
        self.assertEqual(self.lab.experiment_ledger[0].decision, ExperimentDecision.ROLLED_BACK)


class TestEGIEIntelligenceCenterFacade(unittest.TestCase):
    def setUp(self) -> None:
        self.center = EGIEIntelligenceCenter()

    def test_timeline_snapshot_facade(self) -> None:
        res = self.center.get_timeline_snapshot("2026-06-01T12:00:00Z")
        self.assertIn("query_timestamp_utc", res)
        self.assertGreaterEqual(res["total_entities"], 1)

    def test_evidence_correlation_facade(self) -> None:
        res = self.center.evaluate_evidence_correlation(
            target_id="TGT-TEST",
            target_name="معلم تجريبي",
            target_coords=(24.71, 46.68),
            target_timestamp_utc="2026-10-14T00:00:00Z",
            readings=[
                {
                    "modality": "optical",
                    "sensor_name": "Sentinel-2",
                    "lat": 24.710,
                    "lon": 46.680,
                    "assertion_score": 1.0,
                    "raw_confidence": 0.90
                }
            ]
        )
        self.assertIn("verdict", res)
        self.assertIn("conflict_score", res)

    def test_rd_status_and_experiment_facade(self) -> None:
        status = self.center.get_rd_status()
        self.assertIn("active_production_model", status)
        self.assertIn("benchmarks", status)
        self.assertGreaterEqual(len(status["recent_experiments"]), 1)


if __name__ == "__main__":
    unittest.main()
