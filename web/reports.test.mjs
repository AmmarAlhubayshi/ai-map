import test from "node:test";
import assert from "node:assert/strict";
import {
  createReport,
  updateReportStatus,
  findSimilarReports,
  filterReports,
  getReportStats,
  reportsToGeoJSON,
  INITIAL_REPORTS,
} from "./reports.js";

test("createReport validates title and coordinates", () => {
  assert.throws(() => createReport({ title: "a" }));
  assert.throws(() => createReport({ title: "valid title", coordinates: "invalid" }));

  const rep = createReport({
    title: "حفرة في الطريق",
    category: "roads",
    coordinates: [46.7, 24.7],
    district: "حي العليا",
    reporter_name: "أحمد",
  });
  assert.equal(rep.title, "حفرة في الطريق");
  assert.equal(rep.status, "logged");
  assert.equal(rep.category, "roads");
  assert.equal(rep.timeline.length, 1);
});

test("updateReportStatus progresses report lifecycle", () => {
  const rep = createReport({
    title: "عمود إنارة لا يعمل",
    category: "lighting",
    coordinates: [46.7, 24.7],
  });
  const updated = updateReportStatus(rep, "confirmed", "تم التحقق الميداني", "المراقب البلدي");
  assert.equal(updated.status, "confirmed");
  assert.equal(updated.timeline.length, 2);
  assert.equal(updated.timeline[1].by, "المراقب البلدي");
  assert.throws(() => updateReportStatus(rep, "non_existent_status"));
});

test("findSimilarReports detects nearby duplicate reports", () => {
  const reports = [
    {
      id: "r1",
      title: "تجمع مياه راكدة",
      category: "drainage",
      status: "logged",
      coordinates: [46.7001, 24.7001],
    },
    {
      id: "r2",
      title: "أرض فضاء مهملة",
      category: "facilities",
      status: "logged",
      coordinates: [46.8000, 24.8000], // far away
    },
  ];

  const duplicates = findSimilarReports(reports, {
    title: "تجمع مياه في الشارع",
    category: "drainage",
    coordinates: [46.7002, 24.7002], // ~15 meters away
    maxRadiusM: 100,
  });

  assert.equal(duplicates.length, 1);
  assert.equal(duplicates[0].report.id, "r1");
});

test("filterReports filters by category, status, and query", () => {
  const filtered = filterReports(INITIAL_REPORTS, { category: "roads" });
  assert.ok(filtered.every((r) => r.category === "roads"));

  const byStatus = filterReports(INITIAL_REPORTS, { status: "resolved" });
  assert.ok(byStatus.every((r) => r.status === "resolved"));

  const byQuery = filterReports(INITIAL_REPORTS, { query: "إنارة" });
  assert.ok(byQuery.length >= 1);
});

test("reportsToGeoJSON formats features with properties", () => {
  const geojson = reportsToGeoJSON(INITIAL_REPORTS);
  assert.equal(geojson.type, "FeatureCollection");
  assert.equal(geojson.features.length, INITIAL_REPORTS.length);
  assert.equal(geojson.features[0].type, "Feature");
  assert.ok(Array.isArray(geojson.features[0].geometry.coordinates));
  assert.ok(geojson.features[0].properties.title);
});
