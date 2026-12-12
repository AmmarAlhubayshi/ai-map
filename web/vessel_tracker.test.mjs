import test from "node:test";
import assert from "node:assert/strict";
import {
  classifyVesselStaleness,
  normalizeVesselState,
  buildVesselGeoJSON,
  filterVessels,
  verifyVesselTelemetryParity,
  VESSEL_STALENESS_THRESHOLDS,
  decodeROTSensor,
  decodeNavStatus,
} from "./vessel_tracker.js";

test("classifyVesselStaleness correctly gates LIVE, DELAYED, and STALE maritime telemetry", () => {
  const now = 1700000000;

  // LIVE (<300s)
  const live = classifyVesselStaleness(now - 45, now);
  assert.equal(live.status, "LIVE");
  assert.equal(live.ageSeconds, 45);

  const edgeLive = classifyVesselStaleness(now - 299.9, now);
  assert.equal(edgeLive.status, "LIVE");

  // DELAYED (300s - 1800s)
  const delayed = classifyVesselStaleness(now - 300, now);
  assert.equal(delayed.status, "DELAYED");

  const midDelayed = classifyVesselStaleness(now - 900, now);
  assert.equal(midDelayed.status, "DELAYED");

  const edgeDelayed = classifyVesselStaleness(now - 1800, now);
  assert.equal(edgeDelayed.status, "DELAYED");

  // STALE (>1800s)
  const stale = classifyVesselStaleness(now - 1801, now);
  assert.equal(stale.status, "STALE");

  const oldStale = classifyVesselStaleness(now - 7200, now);
  assert.equal(oldStale.status, "STALE");

  // Invalid / null
  const invalid = classifyVesselStaleness(null, now);
  assert.equal(invalid.status, "STALE");
});

test("normalizeVesselState standardizes fields, units, and enforces Rule D-024", () => {
  const now = 1700000000;
  const raw = {
    mmsi: "403112001",
    imo: "9724123",
    vessel_name: "BAHRI ABHA",
    ship_type: "Tanker",
    flag: "Saudi Arabia",
    latitude: 21.90,
    longitude: 38.65,
    speed_knots: 13.4,
    course_degrees: 325.0,
    heading_degrees: 325.0,
    destination_reported: "YANBU COMMERCIAL PORT",
    eta_reported: "2026-10-15T08:00:00Z",
    draught_meters: 18.2,
    nav_status: "Underway using engine",
    observed_at: now - 120,
    trajectory: [[38.95, 21.60], [38.65, 21.90]],
  };

  const norm = normalizeVesselState(raw, now);
  assert.ok(norm);
  assert.equal(norm.mmsi, "403112001");
  assert.equal(norm.imo, "9724123");
  assert.equal(norm.vessel_name, "BAHRI ABHA");
  assert.equal(norm.ship_type, "Tanker");
  assert.equal(norm.flag, "Saudi Arabia");
  assert.equal(norm.latitude, 21.90);
  assert.equal(norm.longitude, 38.65);
  assert.equal(norm.speed_knots, 13.4);
  assert.equal(norm.course_degrees, 325.0);
  assert.equal(norm.heading_degrees, 325.0);
  assert.equal(norm.destination_reported, "YANBU COMMERCIAL PORT");
  assert.equal(norm.destination, "YANBU COMMERCIAL PORT");
  assert.equal(norm.eta_reported, "2026-10-15T08:00:00Z");
  assert.equal(norm.draught_meters, 18.2);
  assert.equal(norm.nav_status, "Underway using engine");
  assert.equal(norm.transponder_status, "LIVE");
  assert.equal(norm.age_seconds, 120);

  // Strict Rule D-024: Never infer destination or cargo from location
  assert.equal(norm.destination_inferred_from_location, false);
  assert.ok(norm.disclaimer_marine_ethics.includes("D-024"));

  assert.equal(norm.is_anomaly, false);
  assert.ok(Array.isArray(norm.trajectory));
  assert.equal(norm.trajectory.length, 2);
});

test("normalizeVesselState strictly rejects invalid coordinates and invalid MMSI", () => {
  // Out of bounds lat
  assert.equal(normalizeVesselState({ mmsi: "403112001", latitude: 95.0, longitude: 38.0 }), null);
  assert.equal(normalizeVesselState({ mmsi: "403112001", latitude: -92.0, longitude: 38.0 }), null);

  // Out of bounds lon
  assert.equal(normalizeVesselState({ mmsi: "403112001", latitude: 21.0, longitude: 185.0 }), null);
  assert.equal(normalizeVesselState({ mmsi: "403112001", latitude: 21.0, longitude: -190.0 }), null);

  // Missing or non-numeric
  assert.equal(normalizeVesselState({ mmsi: "403112001", latitude: null, longitude: 38.0 }), null);
  assert.equal(normalizeVesselState({ mmsi: "403112001", latitude: NaN, longitude: 38.0 }), null);
  assert.equal(normalizeVesselState({ mmsi: "", latitude: 21.0, longitude: 38.0 }), null);
  assert.equal(normalizeVesselState({ mmsi: "123", latitude: 21.0, longitude: 38.0 }), null);
});

test("buildVesselGeoJSON formats GeoJSON Point features for MapLibre clustering", () => {
  const vessels = [
    { mmsi: "403112001", vessel_name: "BAHRI ABHA", longitude: 38.65, latitude: 21.90 },
    { mmsi: "636019800", vessel_name: "EVER GIVEN", longitude: 33.20, latitude: 27.80 },
  ];

  const geojson = buildVesselGeoJSON(vessels);
  assert.equal(geojson.type, "FeatureCollection");
  assert.equal(geojson.features.length, 2);
  assert.equal(geojson.features[0].type, "Feature");
  assert.equal(geojson.features[0].geometry.type, "Point");
  assert.deepEqual(geojson.features[0].geometry.coordinates, [38.65, 21.90]);
  assert.equal(geojson.features[0].properties.vessel_name, "BAHRI ABHA");
});

test("filterVessels applies multi-criteria filters correctly", () => {
  const mockVessels = [
    {
      mmsi: "403112001",
      vessel_name: "BAHRI ABHA",
      ship_type: "Tanker",
      speed_knots: 13.4,
      transponder_status: "LIVE",
      is_anomaly: false,
    },
    {
      mmsi: "636019800",
      vessel_name: "EVER GIVEN",
      ship_type: "Container Ship",
      speed_knots: 16.8,
      transponder_status: "LIVE",
      is_anomaly: false,
    },
    {
      mmsi: "403991234",
      vessel_name: "RED SEA VOYAGER",
      ship_type: "Bulk Carrier",
      speed_knots: 0.3,
      transponder_status: "LIVE",
      is_anomaly: true,
      anomaly_category: "loitering",
    },
    {
      mmsi: "211281000",
      vessel_name: "NORDIC RUNNER",
      ship_type: "Cargo",
      speed_knots: 12.0,
      transponder_status: "STALE",
      is_anomaly: true,
      anomaly_category: "transponder_dropout",
    },
  ];

  // Search by MMSI
  const byMmsi = filterVessels(mockVessels, { search: "403112" });
  assert.equal(byMmsi.length, 1);
  assert.equal(byMmsi[0].vessel_name, "BAHRI ABHA");

  // Search by name
  const byName = filterVessels(mockVessels, { search: "given" });
  assert.equal(byName.length, 1);
  assert.equal(byName[0].mmsi, "636019800");

  // Filter by ship type
  const tankers = filterVessels(mockVessels, { shipType: "Tanker" });
  assert.equal(tankers.length, 1);
  assert.equal(tankers[0].vessel_name, "BAHRI ABHA");

  // Filter by speed tier (moored < 1 knot)
  const moored = filterVessels(mockVessels, { speedTier: "moored" });
  assert.equal(moored.length, 1);
  assert.equal(moored[0].vessel_name, "RED SEA VOYAGER");

  // Filter by speed tier (fast > 15 knots)
  const fast = filterVessels(mockVessels, { speedTier: "fast" });
  assert.equal(fast.length, 1);
  assert.equal(fast[0].vessel_name, "EVER GIVEN");

  // Filter by status (STALE)
  const stale = filterVessels(mockVessels, { statusFilter: "stale" });
  assert.equal(stale.length, 1);
  assert.equal(stale[0].vessel_name, "NORDIC RUNNER");

  // Filter anomalyOnly
  const anomalies = filterVessels(mockVessels, { anomalyOnly: true });
  assert.equal(anomalies.length, 2);
});

test("verifyVesselTelemetryParity verifies exact match and catches Rule D-024 violations", () => {
  const target = {
    mmsi: "403112001",
    vessel_name: "BAHRI ABHA",
    transponder_status: "LIVE",
    destination_inferred_from_location: false,
  };

  const validDisplay = {
    mmsi: "403112001",
    name: "BAHRI ABHA",
    status: "LIVE مباشر",
    destination: "ميناء ينبع التجاري",
  };
  const verified = verifyVesselTelemetryParity(target, validDisplay);
  assert.equal(verified.valid, true);
  assert.equal(verified.errors.length, 0);

  // Mismatched MMSI
  const mismatchMmsi = verifyVesselTelemetryParity(target, {
    mmsi: "999999999",
    name: "BAHRI ABHA",
  });
  assert.equal(mismatchMmsi.valid, false);

  // Rule D-024 Violation: destination claimed to be inferred from location
  const d024Violation = verifyVesselTelemetryParity(target, {
    mmsi: "403112001",
    name: "BAHRI ABHA",
    status: "LIVE",
    destination: "ميناء جدة (مستنتج من الموقع)",
  });
  assert.equal(d024Violation.valid, false);
  assert.ok(d024Violation.errors.some((e) => e.includes("Rule D-024 Violation")));
});

test("decodeROTSensor computes ROT in deg/min accurately", () => {
  assert.equal(decodeROTSensor(null), null);
  assert.equal(decodeROTSensor(-128), null);
  assert.equal(decodeROTSensor(0), 0);
  assert.equal(decodeROTSensor(127), 708);
  assert.equal(decodeROTSensor(-127), -708);
  const rotRight = decodeROTSensor(20);
  assert.ok(Math.abs(rotRight - (20 / 4.733) ** 2) < 0.5);
});

test("decodeNavStatus maps ITU-R status codes correctly", () => {
  assert.equal(decodeNavStatus(0), "Underway using engine");
  assert.equal(decodeNavStatus(1), "At anchor");
  assert.equal(decodeNavStatus(5), "Moored");
  assert.equal(decodeNavStatus(14), "AIS-SART / MOB / EPIRB active");
});

