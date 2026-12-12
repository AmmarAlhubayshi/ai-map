import test from "node:test";
import assert from "node:assert/strict";

import {
  SPATIO_STATUS_LABELS,
  SENSOR_MODALITIES,
  TIMELINE_SAMPLE_ENTITIES,
  evaluateEvidenceCorrelationClient,
  AutonomousRDLabClient
} from "./egie_lab.js";

test("SPATIO_STATUS_LABELS contains all 6 spatiotemporal lifecycle states", () => {
  const expectedStates = ["LIVE", "DELAYED", "STALE", "OFFLINE", "HISTORICAL", "SIMULATED"];
  for (const s of expectedStates) {
    assert.ok(SPATIO_STATUS_LABELS[s], `Missing state ${s}`);
    assert.ok(SPATIO_STATUS_LABELS[s].label_ar, `Missing Arabic label for ${s}`);
  }
});

test("TIMELINE_SAMPLE_ENTITIES contains multi-version entities with historical tracking", () => {
  const olaya = TIMELINE_SAMPLE_ENTITIES.find(e => e.entity_id === "BLD-RUH-OLAYA-01");
  assert.ok(olaya, "Al Olaya tower must exist in sample entities");
  assert.equal(olaya.versions.length, 3, "Al Olaya must have 3 versions across 2024-2026");
  assert.equal(olaya.versions[0].year, 2024);
  assert.equal(olaya.versions[0].floors, 12);
  assert.equal(olaya.versions[2].year, 2026);
  assert.equal(olaya.versions[2].floors, 26);
  assert.equal(olaya.versions[2].state, "LIVE");
});

test("evaluateEvidenceCorrelationClient withholds confidence on empty readings (D-024)", () => {
  const res = evaluateEvidenceCorrelationClient({ id: "T-01", name: "Empty Target", lat: 24.7, lon: 46.6 }, []);
  assert.equal(res.verdict, "WITHHELD_INSUFFICIENT_DATA");
  assert.equal(res.composite_confidence, null);
  assert.equal(res.requires_human_in_the_loop, true);
  assert.ok(res.explanation_ar.includes("D-024"));
});

test("evaluateEvidenceCorrelationClient confirms unanimous multi-sensor corroboration", () => {
  const readings = [
    { modality: "optical", raw_confidence: 0.92, assertion_score: 1.0, lat: 24.71, lon: 46.68 },
    { modality: "sar_radar", raw_confidence: 0.94, assertion_score: 1.0, lat: 24.71, lon: 46.68 },
    { modality: "terrestrial_gis", raw_confidence: 0.90, assertion_score: 1.0, lat: 24.71, lon: 46.68 }
  ];
  const res = evaluateEvidenceCorrelationClient({ id: "T-02", name: "Tower", lat: 24.71, lon: 46.68 }, readings);
  assert.equal(res.verdict, "CORROBORATED_CONFIDENT");
  assert.ok(res.composite_confidence >= 0.70);
  assert.ok(res.conflict_score <= 0.20);
  assert.equal(res.requires_human_in_the_loop, false);
});

test("evaluateEvidenceCorrelationClient flags severe conflict when sensors disagree", () => {
  const readings = [
    { modality: "optical", raw_confidence: 0.95, assertion_score: 1.0, lat: 24.71, lon: 46.68 },
    { modality: "sar_radar", raw_confidence: 0.92, assertion_score: -1.0, lat: 24.71, lon: 46.68 } // Refuting
  ];
  const res = evaluateEvidenceCorrelationClient({ id: "T-03", name: "Disputed", lat: 24.71, lon: 46.68 }, readings);
  assert.equal(res.verdict, "CONFLICTING_EVIDENCE");
  assert.ok(res.conflict_score >= 0.45);
  assert.equal(res.requires_human_in_the_loop, true);
  assert.ok(res.explanation_ar.includes("تعارض"));
});

test("AutonomousRDLabClient manages promotion, rejection, and atomic rollback", () => {
  const lab = new AutonomousRDLabClient();
  assert.equal(lab.activeProductionModel, "MADAR-EGIE-PROD-v1.4");
  assert.equal(lab.experimentsLedger.length, 2);

  // 1. Promote superior distilled model
  const expPromoted = lab.runExperiment(
    "نموذج خفيف مقطر",
    "MADAR-EGIE-PROD-v1.5-distilled",
    "benchmark_kinematics_v1"
  );
  assert.equal(expPromoted.decision, "PROMOTED");
  assert.equal(lab.activeProductionModel, "MADAR-EGIE-PROD-v1.5-distilled");
  assert.ok(expPromoted.delta_f1 >= 0.015);

  // 2. Reject heavy giant model
  const expRejected = lab.runExperiment(
    "نموذج ضخم غير محسوب",
    "CANDIDATE-transformer-giant",
    "benchmark_change_detection_v1"
  );
  assert.equal(expRejected.decision, "REJECTED");
  assert.ok(expRejected.failure_samples.length > 0);
  assert.notEqual(lab.activeProductionModel, "CANDIDATE-transformer-giant");

  // 3. Rollback to v1.4
  const rollbackRes = lab.rollbackModel("MADAR-EGIE-PROD-v1.4");
  assert.equal(rollbackRes.status, "SUCCESS");
  assert.equal(lab.activeProductionModel, "MADAR-EGIE-PROD-v1.4");
  assert.equal(lab.experimentsLedger[0].decision, "ROLLED_BACK");
});
