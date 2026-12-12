import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { badgeSummary, computeBadges } from "./badges.js";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const standard = read("../src/district_agent/badge_standard_v1.json");
const { cases } = read("../data/evaluation/badge_cases_v1.json");

for (const c of cases) {
  test(`badge case ${c.id}: ${c.description}`, () => {
    const badges = computeBadges(c.indicators, standard);
    const byId = Object.fromEntries(badges.map((b) => [b.id, b]));
    for (const [id, tier] of Object.entries(c.expected)) assert.equal(byId[id].tier, tier, id);
    if (c.first_reason_contains) assert.ok(badgeSummary(badges).reasons[0].includes(c.first_reason_contains));
  });
}
