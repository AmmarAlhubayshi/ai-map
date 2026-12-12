import { test } from "node:test";
import assert from "node:assert/strict";
import { EOX_YEARS, buildStyle, detailLevel, eoxTiles, orbitKeyframes } from "./style.js";

test("style is dark, globe-projected and layered by zoom", () => {
  const style = buildStyle();
  assert.equal(style.projection.type, "globe");
  assert.equal(style.layers[0].paint["background-color"], "#050913");
  const ids = style.layers.map((l) => l.id);
  for (const id of ["satellite", "satellite-compare", "buildings-3d", "roads-minor", "label-suburb"]) assert.ok(ids.includes(id), id);
  assert.equal(new Set(ids).size, ids.length, "layer ids unique");
  assert.equal(style.layers.find((l) => l.id === "buildings-3d").minzoom, 13);
  for (const l of style.layers) if (l.source) assert.ok(style.sources[l.source], `${l.id} source exists`);
});

test("all remote hosts are on the CSP allowlist", () => {
  const style = JSON.stringify(buildStyle());
  const hosts = new Set([...style.matchAll(/https:\/\/([^/"\\]+)/g)].map((m) => m[1]));
  const allowed = new Set(["tiles.openfreemap.org", "tiles.maps.eox.at", "s2maps.eu"]);
  for (const h of hosts) assert.ok(allowed.has(h), h);
});

test("EOX years are validated", () => {
  assert.match(eoxTiles(2025), /s2cloudless-2025_3857/);
  assert.throws(() => eoxTiles(2016));
  assert.throws(() => eoxTiles("2020"));
  assert.deepEqual(EOX_YEARS, [...EOX_YEARS].sort());
});

test("detail levels deepen with zoom", () => {
  assert.equal(detailLevel(0).id, "planet");
  assert.equal(detailLevel(10).id, "city");
  assert.equal(detailLevel(14).id, "district");
  assert.equal(detailLevel(18).id, "street");
  assert.throws(() => detailLevel(NaN));
});

test("orbit makes a full deterministic circle", () => {
  const frames = orbitKeyframes([46.7, 24.7], { steps: 4 });
  assert.deepEqual(frames.map((f) => f.bearing), [0, 90, 180, 270, 360]);
  assert.throws(() => orbitKeyframes([NaN, 1]));
});

test("visual themes support cartoon and anime styles", () => {
  const cartoon = buildStyle({ theme: "cartoon" });
  assert.equal(cartoon.name, "district-intelligence-cartoon");
  assert.equal(cartoon.layers[0].paint["background-color"], "#74b9ff");
  assert.equal(cartoon.sky["sky-color"], "#74b9ff");
  const cBuildings = cartoon.layers.find((l) => l.id === "buildings-3d");
  assert.equal(cBuildings.paint["fill-extrusion-opacity"], 0.95);

  const anime = buildStyle({ theme: "anime" });
  assert.equal(anime.name, "district-intelligence-anime");
  assert.equal(anime.layers[0].paint["background-color"], "#030014");
  assert.equal(anime.sky["sky-color"], "#030014");
  const aBuildings = anime.layers.find((l) => l.id === "buildings-3d");
  assert.equal(aBuildings.paint["fill-extrusion-opacity"], 0.68);
});

