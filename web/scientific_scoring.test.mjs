import test from "node:test";
import assert from "node:assert/strict";
import {
  SCIENTIFIC_EVAL_VERSION,
  PUBLISH_THRESHOLD_PCT,
  DEFAULT_SCIENTIFIC_WEIGHTS,
  SCIENTIFIC_CRITERIA_META,
  SCIENTIFIC_BADGES_CATALOG,
  calculateDistanceDecay,
  calculateAmenityEntropy,
  weightedScore,
  evaluateDistrictScientifically,
  generateUnassessedDistrictsReport,
} from "./scientific_scoring.js";

test("calculateDistanceDecay respects optimal radius and linear decay", () => {
  // Within optimal radius: 1.0
  assert.equal(calculateDistanceDecay(150, 300, 900), 1.0);
  assert.equal(calculateDistanceDecay(300, 300, 900), 1.0);

  // Beyond max radius: 0.0
  assert.equal(calculateDistanceDecay(900, 300, 900), 0.0);
  assert.equal(calculateDistanceDecay(1200, 300, 900), 0.0);

  // Midpoint (600m between 300 and 900): 0.5
  assert.equal(calculateDistanceDecay(600, 300, 900), 0.5);
});

test("calculateAmenityEntropy calculates normalized Shannon-Wiener index", () => {
  // Monoculture: only one amenity category with items -> entropy is 0.0
  const mono = { health: 15, education: 0, food: 0, parks: 0, transit: 0 };
  assert.equal(calculateAmenityEntropy(mono), 0.0);

  // Perfectly balanced distribution across 5 categories -> entropy is 1.0
  const balanced = { health: 10, education: 10, food: 10, parks: 10, transit: 10 };
  const hBalanced = calculateAmenityEntropy(balanced);
  assert.ok(Math.abs(hBalanced - 1.0) < 0.001);

  // Empty or invalid counts
  assert.equal(calculateAmenityEntropy({}), 0.0);
  assert.equal(calculateAmenityEntropy(null), 0.0);
});

test("weightedScore verifies bounds, validates positive weights and matches exact manual calculation", () => {
  // Case 1: Manual calculation parity
  // 60 * 0.4 + 90 * 0.4 + 100 * 0.2 = 24 + 36 + 20 = 80.0
  const items = [
    { id: "c1", weight: 40.0, score: 60.0, confidence: 0.9 },
    { id: "c2", weight: 40.0, score: 90.0, confidence: 0.8 },
    { id: "c3", weight: 20.0, score: 100.0, confidence: 0.85 },
  ];
  const res = weightedScore(items);
  assert.equal(res.score, 80.0);
  assert.equal(res.completenessPct, 100.0);
  assert.equal(res.status, "published");

  // Case 2: Outlier rejection (>100 or <0)
  assert.throws(() => {
    weightedScore([{ id: "err1", weight: 50, score: 105.0 }]);
  }, /خارج النطاق المقبول/);

  assert.throws(() => {
    weightedScore([{ id: "err2", weight: 50, score: -5.0 }]);
  }, /خارج النطاق المقبول/);

  // Case 3: Negative weight rejection
  assert.throws(() => {
    weightedScore([{ id: "err3", weight: -10, score: 80.0 }]);
  }, /وزن المعيار غير صالح/);
});

test("weightedScore enforces Rule D-024 withholding when completeness is below 50%", () => {
  // Only 20% weight available (below PUBLISH_THRESHOLD_PCT 50%)
  const items = [
    { id: "parks_green", weight: 20.0, score: 90.0 },
    { id: "essential_services", weight: 25.0, score: null },
    { id: "transit_mobility", weight: 20.0, score: null },
    { id: "walkability_network", weight: 15.0, score: null },
    { id: "service_distribution", weight: 10.0, score: null },
    { id: "environmental_urban", weight: 10.0, score: null },
  ];
  const res = weightedScore(items);
  assert.equal(res.score, null);
  assert.equal(res.status, "withheld_insufficient_data");
  assert.equal(res.completenessPct, 20.0);
  assert.ok(res.reason.includes("D-024"));
});

test("evaluateDistrictScientifically withholds overall score if district lacks polygon geometry", () => {
  const result = evaluateDistrictScientifically({
    districtId: "dist-point-only",
    districtName: "حي تجريبي نقطي",
    polygonGeometry: null, // missing polygon
    areaKm2: 0,
    rawIndicators: { parks: { mapped_count: 5 } },
  });

  assert.equal(result.overallScore, null);
  assert.equal(result.isPublished, false);
  assert.equal(result.confidenceGrade, "withheld");
  assert.ok(result.withholdingReason.includes("الحدود الجغرافية"));
  assert.equal(result.earnedBadges.length, 0);
  assert.ok(result.withheldBadges.length > 0);
});

test("evaluateDistrictScientifically calculates all 6 criteria and audits badges with valid polygon", () => {
  const result = evaluateDistrictScientifically({
    districtId: "dist-al-yasmin",
    districtName: "الياسمين",
    city: "الرياض",
    country: "المملكة العربية السعودية",
    areaKm2: 5.4,
    polygonGeometry: {
      type: "Polygon",
      coordinates: [[[46.6, 24.8], [46.7, 24.8], [46.7, 24.9], [46.6, 24.9], [46.6, 24.8]]],
    },
    rawIndicators: {
      parks: { mapped_count: 4, share_within_300m: 75.0 },
      health: { mapped_count: 5, share_within_800m: 85.0 },
      education: { mapped_count: 6, share_within_800m: 90.0 },
      food: { mapped_count: 10, share_within_800m: 80.0 },
      transit: { mapped_count: 8, share_within_500m: 78.0 },
      walkability: { intersection_density_per_km2: 52.0 },
      environmental: { ndvi_vegetation_index: 0.35 },
    },
    reports: [
      { id: "rep1", category: "cleanliness", status: "resolved" },
      { id: "rep2", category: "cleanliness", status: "resolved" },
    ],
    issues: [],
  });

  assert.equal(result.isPublished, true);
  assert.ok(typeof result.overallScore === "number");
  assert.ok(result.overallScore >= 70 && result.overallScore <= 100);
  assert.ok(result.completenessPct >= 80);
  assert.equal(result.criteria.length, 6);

  // Check badges
  assert.ok(result.earnedBadges.length > 0);
  const earnedBadgeIds = result.earnedBadges.map((b) => b.id);
  assert.ok(earnedBadgeIds.includes("green_district") || earnedBadgeIds.includes("walkable_district"));
  // Never grant badge on missing data
  for (const b of result.earnedBadges) {
    assert.ok(b.achievedCompleteness >= b.minCompletenessPct);
  }
});

test("generateUnassessedDistrictsReport categorizes evaluable vs unassessed districts and gives remediation", () => {
  const sampleDistricts = [
    {
      id: "eval-1",
      name: "حي النخيل",
      city: "الرياض",
      area_km2: 4.2,
      geometry: { type: "Polygon", coordinates: [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]] },
      indicators: {
        parks: { mapped_count: 3, share_within_300m: 70.0 },
        health: { mapped_count: 4, share_within_800m: 80.0 },
        transit: { mapped_count: 4, share_within_500m: 70.0 },
      },
    },
    {
      id: "no-geom",
      name: "حي غير محدد الحدود",
      city: "الرياض",
      area_km2: 0,
      geometry: { type: "Point", coordinates: [46.7, 24.7] }, // Point only
    },
    {
      id: "too-large",
      name: "محافظة أو منطقة نائية",
      city: "منطقة الرياض",
      area_km2: 500.0, // > 150 km2
      geometry: { type: "Polygon", coordinates: [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]] },
    },
  ];

  const report = generateUnassessedDistrictsReport(sampleDistricts);
  assert.equal(report.totalCatalogDistricts, 3);
  assert.equal(report.evaluatedDistrictsCount, 1);
  assert.equal(report.unassessedDistrictsCount, 2);
  assert.equal(report.reasonsBreakdown.insufficient_geometry, 1);
  assert.equal(report.reasonsBreakdown.out_of_bounds_area, 1);

  // Verify remediation notes are populated
  for (const item of report.unassessedDistricts) {
    assert.ok(item.explanation.length > 5);
    assert.ok(item.remediation.length > 5);
  }
});
