import test from "node:test";
import assert from "node:assert/strict";

import {
  IMAGERY_ASSET_TYPES,
  IMAGERY_STATUS_LABELS,
  validateNeighborhoodImage,
  lonlatToTile,
  generateEOXTileUrl,
  rankAndSelectImage,
  formatImageryMetadataPill,
} from "./imagery.js";

test("IMAGERY_ASSET_TYPES contains satellite, aerial, street_level, and diagram_synthetic", () => {
  assert.ok(IMAGERY_ASSET_TYPES.satellite);
  assert.ok(IMAGERY_ASSET_TYPES.aerial);
  assert.ok(IMAGERY_ASSET_TYPES.street_level);
  assert.ok(IMAGERY_ASSET_TYPES.diagram_synthetic);
  assert.equal(IMAGERY_ASSET_TYPES.satellite.typicalResolution, 10.0);
});

test("validateNeighborhoodImage validates compliant authentic image", () => {
  const valid = {
    neighborhoodId: "riyadh-olaya",
    sourceName: "Copernicus Sentinel-2",
    sourceUrl: "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/g/14/7031/10316.jpg",
    retrievedAt: new Date().toISOString(),
    status: "available",
    assetType: "satellite",
    resolutionMeters: 10.0,
    license: "CC BY-NC-SA 4.0",
  };
  assert.equal(validateNeighborhoodImage(valid), true);
});

test("validateNeighborhoodImage strictly rejects available image with missing URL", () => {
  const invalid = {
    neighborhoodId: "riyadh-olaya",
    sourceName: "Copernicus Sentinel-2",
    sourceUrl: "",
    retrievedAt: new Date().toISOString(),
    status: "available",
    assetType: "satellite",
  };
  assert.equal(validateNeighborhoodImage(invalid), false);
});

test("validateNeighborhoodImage enforces Rule D-024 withholding reason on missing/restricted", () => {
  const missingWithoutReason = {
    neighborhoodId: "unmapped",
    sourceName: "Copernicus Sentinel-2",
    sourceUrl: "",
    retrievedAt: new Date().toISOString(),
    status: "missing",
    assetType: "satellite",
    withholdingReason: "",
  };
  assert.equal(validateNeighborhoodImage(missingWithoutReason), false);

  const missingWithReason = {
    ...missingWithoutReason,
    withholdingReason: "الصورة غير متوفرة لعدم اكتمال الإحداثيات بموجب القاعدة D-024",
  };
  assert.equal(validateNeighborhoodImage(missingWithReason), true);
});

test("lonlatToTile and generateEOXTileUrl produce correct tile coordinates and URL", () => {
  // Al-Olaya Riyadh (lon: 46.6854, lat: 24.6972)
  const tile = lonlatToTile(46.6854, 24.6972, 14);
  assert.equal(tile.x, 10316);
  assert.equal(tile.y, 7031);

  const url = generateEOXTileUrl(46.6854, 24.6972, 14, 2025);
  assert.equal(url, "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/g/14/7031/10316.jpg");
});

test("rankAndSelectImage prefers cloud-free satellite over high-cloud and diagram", () => {
  const cloudy = {
    neighborhoodId: "test",
    sourceName: "Cloudy S2",
    sourceUrl: "https://example.com/cloudy.jpg",
    status: "available",
    assetType: "satellite",
    cloudCoverPercent: 60.0,
    resolutionMeters: 10.0,
  };
  const clean = {
    neighborhoodId: "test",
    sourceName: "Clean S2 2025",
    sourceUrl: "https://example.com/clean.jpg",
    status: "available",
    assetType: "satellite",
    cloudCoverPercent: 0.0,
    resolutionMeters: 10.0,
    capturedAt: "2025-06-15T00:00:00Z",
  };
  const diagram = {
    neighborhoodId: "test",
    sourceName: "Synthetic Diagram",
    sourceUrl: "https://example.com/map.svg",
    status: "available",
    assetType: "diagram_synthetic",
    resolutionMeters: null,
  };

  const selected = rankAndSelectImage([cloudy, diagram, clean]);
  assert.equal(selected.sourceName, "Clean S2 2025");
});

test("formatImageryMetadataPill renders valid markup", () => {
  const img = {
    assetType: "satellite",
    resolutionMeters: 10.0,
    capturedAt: "2025-06-15T00:00:00Z",
  };
  const html = formatImageryMetadataPill(img);
  assert.ok(html.includes("قمر صناعي"));
  assert.ok(html.includes("10 م"));
  assert.ok(html.includes("2025"));
});
