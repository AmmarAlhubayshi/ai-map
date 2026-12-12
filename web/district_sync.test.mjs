import test from "node:test";
import assert from "node:assert/strict";

import {
  BOUNDARY_TYPE_LABELS,
  BOUNDARY_CONFIDENCE_LABELS,
  QUALITY_STATUS_LABELS,
  validateDistrictSchema,
  computeCityCoverageStats,
  formatBoundaryBadge,
  formatQualityStatusTag,
} from "./district_sync.js";

test("BOUNDARY_TYPE_LABELS contains all 4 official boundary categories", () => {
  assert.ok(BOUNDARY_TYPE_LABELS.official_admin_boundary);
  assert.ok(BOUNDARY_TYPE_LABELS.curated_polygon);
  assert.ok(BOUNDARY_TYPE_LABELS.inferred_synthetic);
  assert.ok(BOUNDARY_TYPE_LABELS.point_centroid_only);
});

test("validateDistrictSchema validates compliant official district", () => {
  const d = {
    district_id: "SA-RUH-OLAYA",
    name_ar: "حي العليا",
    name_en: "Al-Olaya",
    city_id: "riyadh",
    region_id: "SA-01",
    country_code: "SA",
    center: [46.68, 24.70],
    bbox: [46.66, 24.68, 46.70, 24.72],
    boundary_type: "official_admin_boundary",
    boundary_confidence: "high",
    quality_status: "evaluation_ready",
  };
  assert.equal(validateDistrictSchema(d), true);
});

test("validateDistrictSchema strictly rejects point centroid marked evaluation_ready (Rule D-024)", () => {
  const d = {
    district_id: "SA-RUH-INVALID",
    name_ar: "حي غير صالح",
    city_id: "riyadh",
    country_code: "SA",
    center: [46.68, 24.70],
    bbox: [46.67, 24.69, 46.69, 24.71],
    boundary_type: "point_centroid_only",
    boundary_confidence: "unverified",
    quality_status: "evaluation_ready", // VIOLATION! Cannot be evaluation_ready without boundary
  };
  assert.equal(validateDistrictSchema(d), false);
});

test("validateDistrictSchema accepts point centroid when correctly withheld with reason (Rule D-024)", () => {
  const d = {
    district_id: "SA-RUH-POINT",
    name_ar: "حي بنمار",
    name_en: "Namar",
    city_id: "riyadh",
    region_id: "SA-01",
    country_code: "SA",
    center: [46.68, 24.70],
    bbox: [46.67, 24.69, 46.69, 24.71],
    boundary_type: "point_centroid_only",
    boundary_confidence: "unverified",
    quality_status: "insufficient_geometry",
    withholding_reason: "لا يتوفر مضلع حد إداري معتمد (D-024)",
  };
  assert.equal(validateDistrictSchema(d), true);
});

test("computeCityCoverageStats computes accurate metrics and coverage ratio", () => {
  const districts = [
    { quality_status: "evaluation_ready", boundary_type: "official_admin_boundary" },
    { quality_status: "evaluation_ready", boundary_type: "curated_polygon" },
    { quality_status: "insufficient_geometry", boundary_type: "point_centroid_only" },
    { quality_status: "insufficient_evidence", boundary_type: "inferred_synthetic" },
  ];
  const stats = computeCityCoverageStats(districts);
  assert.equal(stats.total, 4);
  assert.equal(stats.completed, 2);
  assert.equal(stats.missingBoundary, 1);
  assert.equal(stats.withheld, 2);
  assert.equal(stats.coveragePct, 50.0);
});

test("formatBoundaryBadge and formatQualityStatusTag render valid markup", () => {
  const badge = formatBoundaryBadge("official_admin_boundary", "high");
  assert.ok(badge.includes("حد إداري رسمي معتمد"));

  const tag = formatQualityStatusTag("insufficient_geometry", "سبب الحجب");
  assert.ok(tag.includes("مضلع الحدود مفقود"));
  assert.ok(tag.includes("سبب الحجب"));
});
