import test from "node:test";
import assert from "node:assert/strict";
import {
  calculateNextStep,
  isInsideBoundary,
  isCollidingWithBuildings,
  formatCompass,
  formatWalkingStats,
} from "./walkable_city.js";

test("calculateNextStep moves correctly north", () => {
  const start = [46.6854, 24.6972];
  const next = calculateNextStep(start, 0, 10.0);
  assert.equal(next[0], start[0]); // longitude unchanged
  assert.ok(next[1] > start[1]);   // latitude increased
});

test("calculateNextStep moves correctly east", () => {
  const start = [46.6854, 24.6972];
  const next = calculateNextStep(start, 90, 15.0);
  assert.ok(next[0] > start[0]);   // longitude increased
  assert.equal(next[1], start[1]); // latitude unchanged
});

test("isInsideBoundary checks point in polygon", () => {
  const poly = [
    [46.6, 24.6],
    [46.8, 24.6],
    [46.8, 24.8],
    [46.6, 24.8],
    [46.6, 24.6],
  ];
  assert.ok(isInsideBoundary([46.7, 24.7], poly));
  assert.ok(!isInsideBoundary([46.9, 24.7], poly));
});

test("isCollidingWithBuildings detects collision with building footprint", () => {
  const buildings = [
    { bbox: [46.685, 24.695, 46.687, 24.698] },
  ];
  assert.ok(isCollidingWithBuildings([46.686, 24.696], buildings));
  assert.ok(!isCollidingWithBuildings([46.690, 24.700], buildings));
});

test("formatCompass returns correct cardinal names", () => {
  assert.ok(formatCompass(0).includes("شمال N"));
  assert.ok(formatCompass(90).includes("شرق E"));
  assert.ok(formatCompass(180).includes("جنوب S"));
  assert.ok(formatCompass(270).includes("غرب W"));
});

test("formatWalkingStats calculates calories and distance", () => {
  const stats = formatWalkingStats(500, 400);
  assert.equal(stats.steps, 500);
  assert.equal(stats.distanceM, 400);
  assert.equal(stats.distanceKm, "0.40");
  assert.equal(stats.caloriesKcal, 18);
  assert.equal(stats.speedKmh, "5.0");
});
