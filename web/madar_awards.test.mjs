import test from "node:test";
import assert from "node:assert/strict";
import {
  MADAR_BADGES,
  evaluateMadarAwards,
  generateDigitalCertificate,
} from "./madar_awards.js";

test("MADAR_BADGES contains 36 unique audited badges across 7 categories", () => {
  assert.equal(MADAR_BADGES.length, 36);
  const ids = new Set(MADAR_BADGES.map((b) => b.badge_id));
  assert.equal(ids.size, 36);

  const categories = new Set(MADAR_BADGES.map((b) => b.category_id));
  assert.equal(categories.size, 7);

  for (const b of MADAR_BADGES) {
    assert.ok(b.title_ar.length > 3);
    assert.ok(b.title_en.length > 3);
    assert.ok(b.required_min_score >= 50);
    assert.ok(b.required_min_completeness >= 50);
  }
});

test("Stage 1: Incomplete data withholds all badges as WITHHELD_INSUFFICIENT_DATA (D-024)", () => {
  const result = evaluateMadarAwards({
    district_id: "DIST-SPARSE",
    district_name_ar: "حي البيانات الناقصة",
    data_completeness_pct: 30.0,
    confidence_grade: "low",
    metrics: { environment_sustainability: 95.0, mobility_accessibility: 95.0 },
  });

  assert.equal(result.badges_earned_count, 0);
  assert.equal(result.badges_withheld_count, 36);
  for (const evalItem of result.badges_evaluated) {
    assert.equal(evalItem.status, "WITHHELD_INSUFFICIENT_DATA");
    assert.ok(evalItem.reason_ar.includes("D-024"));
  }
});

test("Stage 2: High performing district earns badges and certificates", () => {
  const result = evaluateMadarAwards({
    district_id: "DIST-EXCELLENT",
    district_name_ar: "حي النخيل النموذجي",
    district_name_en: "Al-Nakheel Model",
    data_completeness_pct: 95.0,
    confidence_grade: "high",
    metrics: {
      environment_sustainability: 95.0,
      mobility_accessibility: 92.0,
      urban_resilience: 91.0,
      growth_planning: 88.0,
      basic_services: 94.0,
      equity: 90.0,
      smart_infrastructure: 92.0,
    },
  });

  assert.ok(result.badges_earned_count >= 20);
  assert.ok(result.certificates.length >= 20);

  const cert = result.certificates[0];
  assert.ok(cert.cert_id.startsWith("MADAR-CERT-"));
  assert.ok(cert.verification_url.startsWith("https://madar.urban-ai.org/verify/"));
  assert.ok(cert.verification_hash.length >= 32);
});
