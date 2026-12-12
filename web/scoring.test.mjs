import test from "node:test";
import assert from "node:assert/strict";
import { computeQualityOfLife, DEFAULT_PILLAR_WEIGHTS, PILLARS_META } from "./scoring.js";

test("scoring engine calculates deterministic quality of life scorecard", () => {
  const indicators = {
    parks: { mapped_count: 5, share_by_radius_m: { "300": 75.0 } },
    health: { mapped_count: 8, share_of_area_within_800m: 80.0 },
    education: { mapped_count: 6, share_of_area_within_800m: 85.0 },
    food: { mapped_count: 12, share_of_area_within_800m: 90.0 },
    transit: { mapped_count: 15, share_by_radius_m: { "500": 80.0 } },
  };
  const issues = [];
  const reports = [
    { id: "1", category: "cleanliness", status: "resolved" },
    { id: "2", category: "cleanliness", status: "resolved" },
  ];

  const result = computeQualityOfLife({ indicators, issues, reports });
  assert.equal(typeof result.overall_score, "number");
  assert.ok(result.overall_score >= 70 && result.overall_score <= 100);
  assert.equal(result.completeness_percent, 100);
  assert.equal(result.pillars.green_spaces.status, "measured");
  assert.equal(result.pillars.essential_services.status, "measured");
});

test("missing indicators are handled as insufficient_data, not zero (D-024)", () => {
  const result = computeQualityOfLife({ indicators: {}, issues: [], reports: [] });
  assert.equal(result.pillars.green_spaces.score, null);
  assert.equal(result.pillars.green_spaces.status, "insufficient_data");
  assert.equal(result.pillars.essential_services.score, null);
  assert.equal(result.pillars.essential_services.status, "insufficient_data");
  assert.ok(result.completeness_percent < 100);
});

test("custom weights change overall aggregate proportionally", () => {
  const indicators = {
    parks: { mapped_count: 10, share_by_radius_m: { "300": 90.0 } }, // high
    transit: { mapped_count: 2, share_by_radius_m: { "500": 30.0 } }, // low
  };
  const highGreen = computeQualityOfLife({
    indicators, issues: [], reports: [], customWeights: { green_spaces: 80, transit_mobility: 10 },
  });
  const highTransit = computeQualityOfLife({
    indicators, issues: [], reports: [], customWeights: { green_spaces: 10, transit_mobility: 80 },
  });
  assert.ok(highGreen.overall_score > highTransit.overall_score);
});
