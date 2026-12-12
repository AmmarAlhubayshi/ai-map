import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  areaKm2, assess, classify, contains, haversine, overpassQuery, samplePoints, shareWithin,
} from "./standard.js";

const rubric = JSON.parse(readFileSync(new URL("../src/district_agent/rubric_v2.json", import.meta.url), "utf8"));
// ~1.11 km x ~1.0 km square at the equator.
const square = { type: "Polygon", coordinates: [[[0, 0], [0.01, 0], [0.01, 0.009], [0, 0.009], [0, 0]]] };
const node = (id, lon, lat, tags) => ({ type: "node", id, lon, lat, tags });

test("area and containment are geodesically sane", () => {
  assert.ok(Math.abs(areaKm2(square) - 1.11 * 0.995) < 0.02);
  assert.ok(contains(square, [0.005, 0.004]));
  assert.ok(!contains(square, [0.02, 0.004]));
  const holed = { type: "Polygon", coordinates: [square.coordinates[0], [[0.004, 0.004], [0.006, 0.004], [0.006, 0.006], [0.004, 0.006], [0.004, 0.004]]] };
  assert.ok(!contains(holed, [0.005, 0.005]));
  assert.ok(areaKm2(holed) < areaKm2(square));
  assert.ok(Math.abs(haversine([0, 0], [0, 1]) - 111195) < 10);
});

test("classification matches the Python Overpass categories", () => {
  assert.equal(classify({ amenity: "pharmacy" }), "health");
  assert.equal(classify({ amenity: "university" }), "education");
  assert.equal(classify({ shop: "bakery" }), "food");
  assert.equal(classify({ leisure: "park" }), "parks");
  assert.equal(classify({ highway: "bus_stop" }), "transit");
  assert.equal(classify({ amenity: "bar" }), null);
  assert.match(overpassQuery("relation", 5), /rel\(5\);map_to_area->\.a;/);
  assert.match(overpassQuery("way", 1300000000), /way\(1300000000\);map_to_area/);
  assert.throws(() => overpassQuery("node", 5));
  assert.throws(() => overpassQuery("way", 1.5));
});

test("sampling is deterministic and proximity share is bounded", () => {
  const a = samplePoints(square), b = samplePoints(square);
  assert.deepEqual(a, b);
  assert.ok(a.points.length > 200);
  assert.equal(shareWithin(a.points, [], 800), 0);
  assert.equal(shareWithin(a.points, [[0.005, 0.0045]], 5000), 1);
  const corner = shareWithin(a.points, [[0, 0]], 800);
  assert.ok(corner > 0 && corner < 1);
});

test("assessment never publishes a score while criteria are uncalibrated", () => {
  const elements = [
    node(1, 0.002, 0.002, { amenity: "clinic" }),
    node(1, 0.002, 0.002, { amenity: "clinic" }),
    node(2, 0.008, 0.007, { shop: "supermarket" }),
    { type: "way", id: 3, center: { lon: 0.005, lat: 0.005 }, tags: { leisure: "park" } },
  ];
  const r = assess({ geometry: square, elements, rubric, retrievedAt: "t", placeName: "x" });
  assert.equal(r.indicators.health.mapped_count, 1, "duplicates removed");
  assert.equal(r.indicators.parks.mapped_count, 1);
  assert.equal(r.indicators.education.mapped_count, 0);
  assert.equal(r.indicators.education.share_of_area_within_800m, null, "no mapped features is unavailable, not 0%");
  assert.equal(r.indicators.education.signal, "no_features_mapped");
  assert.deepEqual(r.indicators.education.share_by_radius_m, { 300: null, 500: null, 800: null });
  assert.equal(r.indicators.health.signal, "sparse_mapping");
  assert.ok(r.indicators.health.share_of_area_within_800m > 0);
  assert.equal(r.overall.score, null);
  assert.equal(r.overall.published, false);
  assert.ok(r.criteria.every((c) => c.score === null));
  assert.equal(r.criteria.find((c) => c.id === "safety").evidence_status, "no_connected_source");
  assert.equal(r.criteria.find((c) => c.id === "basic_services").evidence_status, "measured_not_calibrated");
  assert.ok(r.warnings[0].includes("قليل جداً"));
});

test("a calibrated rubric still needs supplied scores; city-scale areas are refused", () => {
  const calibrated = { ...rubric, criteria: rubric.criteria.map((c) => ({ ...c, status: "calibrated" })) };
  const r = assess({ geometry: square, elements: [], rubric: calibrated, retrievedAt: "t", placeName: "x" });
  assert.equal(r.overall.score, null);
  assert.equal(r.overall.reason, "calibrated_scores_not_supplied");
  const huge = { type: "Polygon", coordinates: [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]] };
  assert.throws(() => assess({ geometry: huge, elements: [], rubric, retrievedAt: "t", placeName: "x" }), /أكبر من نطاق حي/);
});
