import test from "node:test";
import assert from "node:assert/strict";
import {
  PACKAGE_TIERS,
  estimatePackageSize,
  buildOfflineCityPackage,
  validatePackageSchema,
  OfflineCityVault,
} from "./city_downloader.js";

test("PACKAGE_TIERS defines LITE, STANDARD, and DETAILED tiers", () => {
  assert.ok(PACKAGE_TIERS.LITE);
  assert.ok(PACKAGE_TIERS.STANDARD);
  assert.ok(PACKAGE_TIERS.DETAILED);
  assert.equal(PACKAGE_TIERS.LITE.id, "LITE");
  assert.equal(PACKAGE_TIERS.STANDARD.id, "STANDARD");
  assert.equal(PACKAGE_TIERS.DETAILED.id, "DETAILED");
});

test("estimatePackageSize scales with tiers and feature counts", () => {
  const lite = estimatePackageSize("LITE", 1000, 200);
  const std = estimatePackageSize("STANDARD", 1000, 200);
  const det = estimatePackageSize("DETAILED", 1000, 200);

  assert.ok(lite.sizeKb < std.sizeKb);
  assert.ok(std.sizeKb < det.sizeKb);
  assert.ok(lite.sizeFormatted.includes("كيلوبايت") || lite.sizeFormatted.includes("ميجابايت"));
});

test("buildOfflineCityPackage builds pilot district Al-Olaya correctly", () => {
  const district = {
    id: 201,
    name_ar: "حي العليا",
    name_en: "Al-Olaya",
    city_ar: "الرياض",
    country_ar: "المملكة العربية السعودية",
    center: [46.6854, 24.6972],
    bbox: [46.668, 24.685, 46.720, 24.735],
  };

  const litePkg = buildOfflineCityPackage(district, "LITE");
  assert.equal(litePkg.tier, "LITE");
  assert.equal(litePkg.district.name_ar, "حي العليا");
  assert.ok(litePkg.roads.length > 0);
  assert.equal(litePkg.buildings, undefined);

  const stdPkg = buildOfflineCityPackage(district, "STANDARD");
  assert.equal(stdPkg.tier, "STANDARD");
  assert.ok(stdPkg.buildings.length > 0);
  assert.ok(stdPkg.amenities.length > 0);
  assert.equal(stdPkg.awards, undefined);

  const detPkg = buildOfflineCityPackage(district, "DETAILED");
  assert.equal(detPkg.tier, "DETAILED");
  assert.ok(detPkg.buildings.length > 0);
  assert.ok(detPkg.civic_reports.length > 0);
  assert.ok(detPkg.awards);
  assert.equal(detPkg.awards.compliance_d024, true);
  assert.ok(detPkg.satellite_baseline);
});

test("validatePackageSchema checks integrity and rejects malformed packages", () => {
  const validPkg = buildOfflineCityPackage({ id: 201, name_ar: "حي العليا" }, "STANDARD");
  assert.equal(validatePackageSchema(validPkg).valid, true);

  assert.equal(validatePackageSchema(null).valid, false);
  assert.equal(validatePackageSchema({}).valid, false);
  assert.equal(validatePackageSchema({ package_version: "bad" }).valid, false);
  assert.equal(validatePackageSchema({ package_version: "madar-city-pkg-v1.0", district: { id: 1 } }).valid, false);
});

test("OfflineCityVault memory fallback persists and retrieves packages safely", async () => {
  const vault = new OfflineCityVault();
  await vault.open(); // runs safely even without DOM indexedDB

  const pkg = buildOfflineCityPackage({ id: 201, name_ar: "حي العليا" }, "STANDARD");
  const id = await vault.savePackage(pkg);
  assert.equal(id, "201_STANDARD");

  const loaded = await vault.getPackage("201_STANDARD");
  assert.ok(loaded);
  assert.equal(loaded.district.name_ar, "حي العليا");

  const list = await vault.listPackages();
  assert.ok(list.length >= 1);
  assert.equal(list[0].id, "201_STANDARD");

  await vault.deletePackage("201_STANDARD");
  const deleted = await vault.getPackage("201_STANDARD");
  assert.equal(deleted, null);
});
