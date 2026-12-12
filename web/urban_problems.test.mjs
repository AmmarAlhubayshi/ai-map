import test from "node:test";
import assert from "node:assert/strict";
import {
  DOMAINS_TAXONOMY,
  evaluateUrbanProblems,
  calculateProblemIndex,
  generateSampleProblems,
} from "./urban_problems.js";

test("urban problems taxonomy has all 7 standardized domains", () => {
  assert.equal(Object.keys(DOMAINS_TAXONOMY).length, 7);
  assert.ok(DOMAINS_TAXONOMY.roads_mobility);
  assert.ok(DOMAINS_TAXONOMY.environment_pollution);
  assert.ok(DOMAINS_TAXONOMY.buildings_expansion);
  assert.ok(DOMAINS_TAXONOMY.infrastructure_services);
  assert.ok(DOMAINS_TAXONOMY.safety_hazards);
  assert.ok(DOMAINS_TAXONOMY.cleanliness_realm);
  assert.ok(DOMAINS_TAXONOMY.equity_quality_of_life);
});

test("evaluateUrbanProblems triggers across multiple domains when indicators are poor", () => {
  const problems = generateSampleProblems("TEST-DIST-01");
  assert.ok(problems.length >= 8);

  const domains = new Set(problems.map((p) => p.domain));
  assert.equal(domains.size, 7, "All 7 domains must be triggered in the comprehensive sample");

  for (const p of problems) {
    assert.ok(p.problem_id.startsWith("PRB-"));
    assert.ok(p.severity_score >= 1 && p.severity_score <= 5);
    assert.ok(p.priority_score >= 1 && p.priority_score <= 5);
    assert.ok(p.confidence_score >= 0.7);
    assert.ok(p.recommended_action_ar.length > 10);
  }
});

test("calculateProblemIndex summarizes counts, severity and top priorities", () => {
  const problems = generateSampleProblems("TEST-DIST-02");
  const idx = calculateProblemIndex(problems);

  assert.equal(idx.total_problems, problems.length);
  assert.ok(idx.critical_high_count >= 1);
  assert.equal(Object.keys(idx.domain_breakdown).length, 7);
  assert.ok(idx.top_urgent_problems.length <= 5);
});
