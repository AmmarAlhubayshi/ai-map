import test from "node:test";
import assert from "node:assert/strict";
import {
  calculateBboxAreaKm2,
  calculateDataQuality,
  computeSpatialCompleteness,
  haversineKm,
} from "./data_quality.js";

test("haversineKm and calculateBboxAreaKm2 calculate geodetic area accurately", () => {
  const dist = haversineKm([46.7, 24.7], [50.1, 26.4]);
  assert.ok(dist > 350 && dist < 420, `Distance should be ~380km, got ${dist}`);

  const area = calculateBboxAreaKm2([46.6, 24.6, 46.8, 24.8]);
  assert.ok(area > 400 && area < 550, `Area should be ~460km2, got ${area}`);

  assert.equal(calculateBboxAreaKm2([10, 10, 5, 5]), 0);
  assert.equal(calculateBboxAreaKm2(null), 0);
});

test("computeSpatialCompleteness calculates spatial ratio within bounds", () => {
  const records = [
    { lon: 46.65, lat: 24.65 },
    { lon: 46.75, lat: 24.65 },
    { lon: 46.65, lat: 24.75 },
    { lon: 46.75, lat: 24.75 },
  ];
  const expectedBbox = [46.60, 24.60, 46.80, 24.80];
  const res = computeSpatialCompleteness(records, expectedBbox);

  assert.ok(res.ratio >= 0.20 && res.ratio <= 0.35, `Ratio should be around 0.25, got ${res.ratio}`);
  assert.deepEqual(res.observedBbox, [46.65, 24.65, 46.75, 24.75]);
  assert.equal(res.errors.length, 0);
});

test("computeSpatialCompleteness rejects out-of-bounds records", () => {
  const records = [{ lon: -74.0, lat: 40.7 }]; // NYC
  const expectedBbox = [46.60, 24.60, 46.80, 24.80]; // Riyadh
  const res = computeSpatialCompleteness(records, expectedBbox);

  assert.equal(res.ratio, 0);
  assert.ok(res.errors.some((e) => e.includes("خارج النطاق الجغرافي المطلوب")));
});

test("calculateDataQuality on empty dataset adheres strictly to Rule D-024", () => {
  const res = calculateDataQuality("aircraft_adsb", []);

  assert.equal(res.completeness, 0);
  assert.equal(res.stale, true);
  assert.equal(res.totalRecords, 0);
  assert.equal(res.ruleD024Adherent, true);
  assert.ok(res.validationErrors[0].includes("D-024"));
});

test("calculateDataQuality correctly scores schema and detects live staleness", () => {
  const nowIso = new Date().toISOString();
  const records = [
    {
      icao24: "7102b1",
      callsign: "SVA1024",
      origin_country: "Saudi Arabia",
      lon: 46.71,
      lat: 24.73,
      altitude_m: 7800,
      speed_kmh: 770,
      heading_deg: 135,
      squawk: "2041",
      transponder_status: "LIVE",
      last_contact_utc: nowIso,
    },
  ];

  const res = calculateDataQuality("aircraft_adsb", records, null, null, "live", "last_contact_utc");

  assert.ok(res.completeness >= 0.9, `Completeness should be >= 0.9, got ${res.completeness}`);
  assert.equal(res.stale, false);
  assert.equal(res.totalRecords, 1);
  assert.equal(res.validRecords, 1);
  assert.equal(res.ruleD024Adherent, true);
});
