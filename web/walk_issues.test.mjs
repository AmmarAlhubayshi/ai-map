import { test } from "node:test";
import assert from "node:assert/strict";
import { bearing, pathLength, pickStreet, pointAt, streetImageryLinks } from "./walk.js";
import { issuesToGeoJSON, scanIssues, wayLengthM } from "./issues.js";

const square = { type: "Polygon", coordinates: [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]] };

test("pickStreet keeps the longest walkable run inside the boundary", () => {
  const lines = [
    { cls: "motorway", coordinates: [[0.001, 0.001], [0.009, 0.009]] },
    { cls: "minor", coordinates: [[0.001, 0.005], [0.004, 0.005]] },
    { cls: "minor", coordinates: [[-0.01, 0.002], [0.002, 0.002], [0.008, 0.002], [0.02, 0.002]] },
  ];
  const path = pickStreet(lines, square);
  assert.deepEqual(path, [[0.002, 0.002], [0.008, 0.002]]);
  assert.equal(pickStreet([{ cls: "motorway", coordinates: [[0.001, 0.001], [0.002, 0.002]] }], square), null);
});

test("pointAt walks along the path with the right heading", () => {
  const path = [[0, 0], [0, 0.01], [0.01, 0.01]];
  const len = pathLength(path);
  assert.ok(Math.abs(len - 2224) < 5, String(len));
  assert.equal(Math.round(pointAt(path, 0).bearing), 0);
  assert.equal(Math.round(pointAt(path, len - 10).bearing), 90);
  assert.deepEqual(pointAt(path, 1e9).center, [0.01, 0.01]);
  assert.equal(Math.round(bearing([0, 0], [0, -1])), 180);
});

test("street imagery links are https and fixed-precision", () => {
  const links = streetImageryLinks([46.7, 24.69]);
  assert.ok(links.every((l) => l.href.startsWith("https://")));
  assert.match(links[0].href, /lat=24\.69000&lng=46\.70000/);
});

const road = (id, tags, coords) => ({ type: "way", id, tags: { highway: "residential", ...tags }, geometry: coords.map(([lon, lat]) => ({ lon, lat })) });

test("scanIssues separates documented problems from data gaps", () => {
  const elements = [
    road(1, { highway: "primary", sidewalk: "no" }, [[0, 0], [0, 0.01]]),
    road(2, { lit: "no", surface: "dirt" }, [[0.001, 0], [0.001, 0.005]]),
    road(3, { maxspeed: "70" }, [[0.002, 0], [0.002, 0.005]]),
    { type: "node", id: 10, lat: 0.005, lon: 0.005, tags: { amenity: "school" } },
    { type: "node", id: 11, lat: 0.009, lon: 0.009, tags: { amenity: "school" } },
    { type: "node", id: 12, lat: 0.0091, lon: 0.0091, tags: { highway: "crossing" } },
    { type: "way", id: 13, center: { lat: 0.003, lon: 0.003 }, tags: { building: "ruins" } },
    { type: "way", id: 14, center: { lat: 0.004, lon: 0.004 }, tags: { landuse: "construction" } },
  ];
  const scan = scanIssues(elements, { buildings: 200, buildings_with_address: 50 });
  const ids = Object.fromEntries(scan.issues.map((i) => [i.id, i]));
  assert.equal(ids.main_road_no_sidewalk.count, 1);
  assert.equal(ids.school_no_crossing.count, 1);
  assert.equal(ids.school_no_crossing.total, 2);
  assert.equal(ids.fast_residential.count, 1);
  assert.equal(ids.unlit_roads.count, 1);
  assert.equal(ids.unpaved_roads.count, 1);
  assert.equal(ids.abandoned_buildings.count, 1);
  assert.equal(ids.construction.count, 1);
  assert.equal(scan.issues[0].severity, "high");
  assert.ok(!("vacant_land" in ids), "zero-count issues are dropped");
  const gaps = Object.fromEntries(scan.data_gaps.map((g) => [g.id, g]));
  assert.equal(gaps.address_gap.share, 75);
  assert.ok(gaps.sidewalk_unknown.share > 0 && gaps.sidewalk_unknown.share < 100);
  assert.equal(issuesToGeoJSON(scan).features.length, scan.issues.reduce((s, i) => s + i.points.length, 0));
  assert.ok(scan.limits.some((l) => l.includes("ليست مخالفات قانونية")));
});

test("empty scan reports no issues and no gaps", () => {
  const scan = scanIssues([], {});
  assert.deepEqual(scan.issues, []);
  assert.deepEqual(scan.data_gaps, []);
  assert.equal(wayLengthM([]), 0);
});
