import test from "node:test";
import assert from "node:assert/strict";
import {
  classifyStaleness,
  normalizeAircraftState,
  buildFlightGeoJSON,
  filterFlights,
  verifyTelemetryParity,
  STALENESS_THRESHOLDS,
  classifyFlightPhase,
  decodeSquawkCode,
} from "./aircraft_tracker.js";

test("classifyStaleness correctly gates LIVE, DELAYED, and STALE telemetry", () => {
  const now = 1700000000;

  // LIVE (<120s)
  const live = classifyStaleness(now - 45, now);
  assert.equal(live.status, "LIVE");
  assert.equal(live.ageSeconds, 45);

  const edgeLive = classifyStaleness(now - 119.9, now);
  assert.equal(edgeLive.status, "LIVE");

  // DELAYED (120s - 900s)
  const delayed = classifyStaleness(now - 120, now);
  assert.equal(delayed.status, "DELAYED");

  const midDelayed = classifyStaleness(now - 450, now);
  assert.equal(midDelayed.status, "DELAYED");

  const edgeDelayed = classifyStaleness(now - 900, now);
  assert.equal(edgeDelayed.status, "DELAYED");

  // STALE (>900s)
  const stale = classifyStaleness(now - 901, now);
  assert.equal(stale.status, "STALE");

  const oldStale = classifyStaleness(now - 2400, now);
  assert.equal(oldStale.status, "STALE");

  // Invalid / null
  const invalid = classifyStaleness(null, now);
  assert.equal(invalid.status, "STALE");
});

test("normalizeAircraftState standardizes fields and unit conversions", () => {
  const now = 1700000000;
  const raw = {
    icao24: "7102B1",
    callsign: "SVA1024",
    origin_country: "Saudi Arabia",
    longitude: 46.712,
    latitude: 24.734,
    altitude_meters: 8000,
    speed_meters_per_second: 200,
    heading_degrees: 135,
    vertical_rate_mps: -5.0,
    squawk: "2041",
    time_position: now - 30,
    departure_airport: "OERK",
    arrival_airport: "EGLL",
  };

  const norm = normalizeAircraftState(raw, now);
  assert.ok(norm);
  assert.equal(norm.icao24, "7102b1");
  assert.equal(norm.callsign, "SVA1024");
  assert.equal(norm.origin_country, "Saudi Arabia");
  assert.equal(norm.longitude, 46.712);
  assert.equal(norm.latitude, 24.734);
  assert.equal(norm.altitude_meters, 8000);
  assert.equal(norm.altitude_ft, 26247); // 8000 * 3.28084
  assert.equal(norm.speed_kmh, 720);     // 200 * 3.6
  assert.equal(norm.speed_knots, 388.8); // 200 * 1.94384
  assert.equal(norm.heading_degrees, 135);
  assert.equal(norm.transponder_status, "LIVE");
  assert.equal(norm.age_seconds, 30);
  assert.equal(norm.destination_inferred_from_heading, false); // Strict Rule D-024
  assert.equal(norm.origin, "OERK");
  assert.equal(norm.dest, "EGLL");
  assert.equal(norm.is_anomaly, false);
  assert.ok(Array.isArray(norm.trajectory));
  assert.ok(norm.trajectory.length >= 1);
});

test("normalizeAircraftState strictly rejects invalid coordinates", () => {
  // Out of bounds lat
  assert.equal(normalizeAircraftState({ icao24: "7102b1", latitude: 95.0, longitude: 46.0 }), null);
  assert.equal(normalizeAircraftState({ icao24: "7102b1", latitude: -92.0, longitude: 46.0 }), null);

  // Out of bounds lon
  assert.equal(normalizeAircraftState({ icao24: "7102b1", latitude: 24.0, longitude: 185.0 }), null);
  assert.equal(normalizeAircraftState({ icao24: "7102b1", latitude: 24.0, longitude: -190.0 }), null);

  // Missing or non-numeric
  assert.equal(normalizeAircraftState({ icao24: "7102b1", latitude: null, longitude: 46.0 }), null);
  assert.equal(normalizeAircraftState({ icao24: "7102b1", latitude: NaN, longitude: 46.0 }), null);
  assert.equal(normalizeAircraftState({ icao24: "", latitude: 24.0, longitude: 46.0 }), null);
});

test("buildFlightGeoJSON formats GeoJSON Point features for MapLibre clustering", () => {
  const flights = [
    { icao24: "7102b1", callsign: "SVA1024", longitude: 46.7, latitude: 24.7, altitude_m: 7800 },
    { icao24: "4006c4", callsign: "BAW117", longitude: -0.4, latitude: 51.5, altitude_m: 3200 },
  ];

  const geojson = buildFlightGeoJSON(flights);
  assert.equal(geojson.type, "FeatureCollection");
  assert.equal(geojson.features.length, 2);

  const f0 = geojson.features[0];
  assert.equal(f0.type, "Feature");
  assert.equal(f0.geometry.type, "Point");
  assert.deepEqual(f0.geometry.coordinates, [46.7, 24.7]);
  assert.equal(f0.properties.icao24, "7102b1");
  assert.equal(f0.properties.destination_inferred_from_heading, false);
});

test("filterFlights applies text search, altitude tiers, and status filters correctly", () => {
  const dataset = [
    { icao24: "7102b1", callsign: "SVA1024", altitude_meters: 8000, transponder_status: "LIVE", is_anomaly: false, operator: "Saudia" },
    { icao24: "7104f2", callsign: "SVA214", altitude_meters: 1200, transponder_status: "LIVE", is_anomaly: false, operator: "Saudia" },
    { icao24: "4006c4", callsign: "BAW117", altitude_meters: 3500, transponder_status: "DELAYED", is_anomaly: false, operator: "British Airways" },
    { icao24: "710999", callsign: "GHOST", altitude_meters: 7500, transponder_status: "STALE", is_anomaly: true, operator: "Unknown" },
    { icao24: "991204", callsign: "TEST-ANO", altitude_meters: 2100, transponder_status: "LIVE", is_anomaly: true, operator: "Kinematic Test" },
  ];

  // Search filter
  const saudia = filterFlights(dataset, { search: "Saudia" });
  assert.equal(saudia.length, 2);

  const icaoMatch = filterFlights(dataset, { search: "4006c4" });
  assert.equal(icaoMatch.length, 1);
  assert.equal(icaoMatch[0].callsign, "BAW117");

  // Altitude tiers: low (<1500m), mid (1500-6000m), high (>6000m)
  const lowAlt = filterFlights(dataset, { altitudeTier: "low" });
  assert.equal(lowAlt.length, 1);
  assert.equal(lowAlt[0].callsign, "SVA214");

  const midAlt = filterFlights(dataset, { altitudeTier: "mid" });
  assert.equal(midAlt.length, 2); // BAW117 (3500) and TEST-ANO (2100)

  const highAlt = filterFlights(dataset, { altitudeTier: "high" });
  assert.equal(highAlt.length, 2); // SVA1024 (8000) and GHOST (7500)

  // Status filters
  const liveOnly = filterFlights(dataset, { statusFilter: "live" });
  assert.equal(liveOnly.length, 3);

  const staleOnly = filterFlights(dataset, { statusFilter: "stale" });
  assert.equal(staleOnly.length, 1);
  assert.equal(staleOnly[0].callsign, "GHOST");

  // Anomalies only
  const anomalies = filterFlights(dataset, { anomalyOnly: true });
  assert.equal(anomalies.length, 2);
});

test("verifyTelemetryParity verifies exact match and catches D-024 rule violations", () => {
  const target = {
    icao24: "7102b1",
    callsign: "SVA1024",
    transponder_status: "LIVE",
    destination_inferred_from_heading: false,
    arrival_airport: null,
  };

  // Valid display map
  const validMap = {
    icao24: "7102b1",
    callsign: "SVA1024",
    status: "LIVE بث مباشر",
    destination: "غير مسجل في إشارة ADS-B — لا يُستنتج من الاتجاه",
  };
  const res1 = verifyTelemetryParity(target, validMap);
  assert.equal(res1.valid, true);
  assert.equal(res1.errors.length, 0);

  // Mismatched ICAO24
  const badIcaoMap = { ...validMap, icao24: "999999" };
  const res2 = verifyTelemetryParity(target, badIcaoMap);
  assert.equal(res2.valid, false);
  assert.ok(res2.errors[0].includes("ICAO24 parity mismatch"));

  // Rule D-024 violation check: claiming destination was inferred from heading
  const violatingMap = { ...validMap, destination: "مستنتج من الاتجاه: مطار دبي" };
  const res3 = verifyTelemetryParity(target, violatingMap);
  assert.equal(res3.valid, false);
  assert.ok(res3.errors.some((e) => e.includes("Rule D-024 Violation")));
});

test("classifyFlightPhase correctly identifies flight regimes", () => {
  assert.equal(classifyFlightPhase(true, 0, 0, 0), "GROUND");
  assert.equal(classifyFlightPhase(false, 100, 0, 30), "GROUND");
  assert.equal(classifyFlightPhase(false, 4000, 6.0, 240), "CLIMB");
  assert.equal(classifyFlightPhase(false, 33000, 0.0, 470), "CRUISE");
  assert.equal(classifyFlightPhase(false, 14000, -7.0, 300), "DESCENT");
  assert.equal(classifyFlightPhase(false, 1800, -2.5, 145), "APPROACH");
});

test("decodeSquawkCode maps emergency and standard codes accurately", () => {
  const sqk7500 = decodeSquawkCode("7500");
  assert.equal(sqk7500.isEmergency, true);
  assert.equal(sqk7500.emergencyType, "hijack");

  const sqk7700 = decodeSquawkCode("7700");
  assert.equal(sqk7700.isEmergency, true);

  const sqk1200 = decodeSquawkCode("1200");
  assert.equal(sqk1200.isEmergency, false);
});

