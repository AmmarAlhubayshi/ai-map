import test from "node:test";
import assert from "node:assert/strict";
import {
  haversineDistanceM,
  initialBearingDeg,
  angularDifferenceDeg,
  evaluateMotionObservations,
  filterAlerts,
  calculateAlertKpis,
  MOTION_RULES,
} from "./motion_analysis.js";

test("haversineDistanceM calculates geodesic distances accurately", () => {
  // Riyadh (24.71, 46.67) to Jeddah (21.54, 39.17) ~ 850 km
  const distM = haversineDistanceM(24.71, 46.67, 21.54, 39.17);
  assert.ok(distM > 830000 && distM < 870000);
  assert.equal(haversineDistanceM(0, 0, 0, 0), 0);
  assert.equal(haversineDistanceM(NaN, 0, 0, 0), 0);
});

test("initialBearingDeg and angularDifferenceDeg handle circular angles and wrap-around", () => {
  const bNorth = initialBearingDeg(0, 0, 10, 0);
  assert.ok(Math.abs(bNorth - 0) < 0.5);

  const bEast = initialBearingDeg(0, 0, 0, 10);
  assert.ok(Math.abs(bEast - 90) < 0.5);

  // Wrap around: 355 deg to 5 deg is 10 deg difference, not 350 deg
  assert.equal(angularDifferenceDeg(355, 5), 10);
  assert.equal(angularDifferenceDeg(5, 355), 10);
  assert.equal(angularDifferenceDeg(180, 0), 180);
});

test("evaluateMotionObservations detects UNUSUAL_COURSE_CHANGE on sharp aircraft maneuver", () => {
  const now = 1770000000;
  const obs = [
    { timestamp: now - 60, latitude: 24.5, longitude: 46.0, speed: 420, heading: 90 },
    { timestamp: now, latitude: 24.6, longitude: 46.2, speed: 410, heading: 240 }, // 150 deg turn
  ];
  const alerts = evaluateMotionObservations("SVA102", "aircraft", obs, { nowEpoch: now });
  const courseAlerts = alerts.filter((a) => a.rule_id === "UNUSUAL_COURSE_CHANGE");

  assert.equal(courseAlerts.length, 1);
  assert.equal(courseAlerts[0].category, "unusual_movement");
  assert.equal(courseAlerts[0].severity, "review_needed");
  assert.ok(courseAlerts[0].confidence > 0.8);
  assert.match(courseAlerts[0].explanation, /رصد انحراف حاد/);
});

test("evaluateMotionObservations does NOT trigger course alarm on drifting stationary vessel", () => {
  const now = 1770000000;
  const obs = [
    { timestamp: now - 60, latitude: 26.5, longitude: 50.1, speed: 0.5, heading: 40 },
    { timestamp: now, latitude: 26.5001, longitude: 50.1001, speed: 0.4, heading: 220 }, // 180 deg shift, but drifting!
  ];
  const alerts = evaluateMotionObservations("GULF_SHADOW", "vessel", obs, { nowEpoch: now });
  const courseAlerts = alerts.filter((a) => a.rule_id === "UNUSUAL_COURSE_CHANGE");
  assert.equal(courseAlerts.length, 0, "Drifting vessels with low speed must not trigger course change false alerts");
});

test("evaluateMotionObservations detects UNUSUAL_RAPID_DECELERATION on full stop in open sea", () => {
  const now = 1770000000;
  const obs = [
    { timestamp: now - 120, latitude: 26.5, longitude: 50.1, speed: 15.2, heading: 110 },
    { timestamp: now, latitude: 26.51, longitude: 50.12, speed: 0.2, heading: 110 },
  ];
  const alerts = evaluateMotionObservations("PETRO_ARABIA", "vessel", obs, { nowEpoch: now });
  const decelAlerts = alerts.filter((a) => a.rule_id === "UNUSUAL_RAPID_DECELERATION");

  assert.equal(decelAlerts.length, 1);
  assert.equal(decelAlerts[0].category, "unusual_movement");
  assert.equal(decelAlerts[0].evidence.is_full_stop, true);
  assert.ok(decelAlerts[0].evidence.speed_drop_knots >= 15);
});

test("evaluateMotionObservations detects UNUSUAL_REPETITIVE_PATTERN holding loops", () => {
  const now = 1770000000;
  const baseLat = 24.5;
  const baseLon = 46.5;
  const obs = [
    { timestamp: now - 360, latitude: baseLat, longitude: baseLon, speed: 250, heading: 90 },
    { timestamp: now - 240, latitude: baseLat, longitude: baseLon + 0.08, speed: 250, heading: 180 },
    { timestamp: now - 120, latitude: baseLat - 0.06, longitude: baseLon + 0.08, speed: 250, heading: 270 },
    { timestamp: now - 60, latitude: baseLat - 0.06, longitude: baseLon, speed: 250, heading: 0 },
    { timestamp: now, latitude: baseLat, longitude: baseLon, speed: 250, heading: 90 },
  ];
  const alerts = evaluateMotionObservations("HOLDING_FLIGHT", "aircraft", obs, { nowEpoch: now });
  const loopAlerts = alerts.filter((a) => a.rule_id === "UNUSUAL_REPETITIVE_PATTERN");

  assert.equal(loopAlerts.length, 1);
  assert.equal(loopAlerts[0].category, "unusual_movement");
  assert.ok(loopAlerts[0].evidence.cumulative_turn_degrees >= 360);
});

test("evaluateMotionObservations classifies staleness as technical_telemetry and enforces Rule D-024", () => {
  const now = 1770000000;
  const staleObs = [
    { timestamp: now - 3600, latitude: 24.0, longitude: 46.0, speed: 400, heading: 90 }, // 1 hour old (> 120s for aircraft)
  ];
  const alerts = evaluateMotionObservations("STALE_PLANE", "aircraft", staleObs, { nowEpoch: now });
  const techAlerts = alerts.filter((a) => a.rule_id === "TECH_STALE_DATA");

  assert.equal(techAlerts.length, 1);
  assert.equal(techAlerts[0].category, "technical_telemetry");
  assert.match(techAlerts[0].explanation, /D-024/);
});

test("filterAlerts and calculateAlertKpis handle multi-criteria filtering and metrics", () => {
  const alerts = [
    { alert_id: "1", entity_id: "SVA102", category: "unusual_movement", severity: "review_needed", review_status: "pending_review", explanation: "انحراف مسار" },
    { alert_id: "2", entity_id: "403112001", category: "technical_telemetry", severity: "warning", review_status: "verified", explanation: "انقطاع بث" },
    { alert_id: "3", entity_id: "UAE505", category: "unusual_movement", severity: "warning", review_status: "dismissed", explanation: "تباطؤ" },
  ];

  const kpis = calculateAlertKpis(alerts);
  assert.equal(kpis.total, 3);
  assert.equal(kpis.unusual, 2);
  assert.equal(kpis.technical, 1);
  assert.equal(kpis.pending, 1);
  assert.equal(kpis.verified, 1);
  assert.equal(kpis.dismissed, 1);

  const filteredUnusual = filterAlerts(alerts, { category: "unusual_movement" });
  assert.equal(filteredUnusual.length, 2);

  const filteredSearch = filterAlerts(alerts, { search: "SVA102" });
  assert.equal(filteredSearch.length, 1);
  assert.equal(filteredSearch[0].entity_id, "SVA102");
});

test("evaluateMotionObservations detects TRAJECTORY_DWELL_STOP", () => {
  const now = 1700000000;
  const tBase = now - 900;
  const obs = [
    { entity_id: "DWELL_1", timestamp: tBase + 0, latitude: 26.5, longitude: 50.1, speed: 0.5, heading: 90 },
    { entity_id: "DWELL_1", timestamp: tBase + 300, latitude: 26.5001, longitude: 50.1001, speed: 0.4, heading: 95 },
    { entity_id: "DWELL_1", timestamp: tBase + 600, latitude: 26.5002, longitude: 50.1000, speed: 0.3, heading: 85 },
    { entity_id: "DWELL_1", timestamp: tBase + 900, latitude: 26.5001, longitude: 50.1002, speed: 0.4, heading: 90 },
  ];
  const alerts = evaluateMotionObservations("DWELL_1", "vessel", obs, tBase + 900);
  const dwellAlerts = alerts.filter((a) => a.rule_id === "TRAJECTORY_DWELL_STOP");
  assert.equal(dwellAlerts.length, 1);
  assert.equal(dwellAlerts[0].category, "unusual_movement");
});

test("evaluateMotionObservations detects UNUSUAL_HEADING_JERK", () => {
  const now = 1700000000;
  const tBase = now - 30;
  const obs = [
    { entity_id: "JERK_1", timestamp: tBase + 0, latitude: 24.5, longitude: 46.5, speed: 250, heading: 0 },
    { entity_id: "JERK_1", timestamp: tBase + 10, latitude: 24.52, longitude: 46.5, speed: 250, heading: 0 },
    { entity_id: "JERK_1", timestamp: tBase + 20, latitude: 24.54, longitude: 46.52, speed: 250, heading: 60 },
    { entity_id: "JERK_1", timestamp: tBase + 30, latitude: 24.56, longitude: 46.53, speed: 250, heading: 65 },
  ];
  const alerts = evaluateMotionObservations("JERK_1", "aircraft", obs, tBase + 30);
  const jerkAlerts = alerts.filter((a) => a.rule_id === "UNUSUAL_HEADING_JERK");
  assert.equal(jerkAlerts.length, 1);
  assert.equal(jerkAlerts[0].category, "unusual_movement");
});

