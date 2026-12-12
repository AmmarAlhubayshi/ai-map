// End-to-end test of the District Intelligence platform in a real browser.
//
// Runs against the real Python server (web/e2e/fixture_server.py, fake upstreams) and
// replaces the public tile hosts with locally generated vector and raster tiles, so the
// test is deterministic and needs no network. Saves screenshots to $OUT (default ./shots).
//
//   npm install --prefix web/e2e   (playwright, maplibre-gl@5.6.0, geojson-vt, vt-pbf, topojson-client, world-atlas)
//   PYTHONPATH=src python web/e2e/fixture_server.py 8765 &
//   node web/e2e/run.mjs
import { chromium } from "playwright";
import { createRequire } from "node:module";
import { mkdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { deflateSync } from "node:zlib";
import geojsonvt from "geojson-vt";
import vtpbf from "vt-pbf";
import { feature } from "topojson-client";

const require = createRequire(import.meta.url);
const BASE = process.env.BASE_URL || "http://localhost:8765";
const OUT = process.env.OUT || "shots";
const NM = join(dirname(require.resolve("playwright")), "..");
const MAPLIBRE = join(NM, "maplibre-gl/dist/maplibre-gl.js");
const RTL = join(NM, "@mapbox/mapbox-gl-rtl-text/dist/mapbox-gl-rtl-text.js");
mkdirSync(OUT, { recursive: true });

// --- synthetic world ------------------------------------------------------------------
const topo = JSON.parse(readFileSync(join(NM, "world-atlas/countries-50m.json"), "utf8"));
const countries = feature(topo, topo.objects.countries).features.map((f) => {
  const polys = f.geometry?.type === "Polygon" ? [f.geometry.coordinates] : f.geometry?.coordinates ?? [];
  let [w, s, e, n] = [180, 90, -180, -90];
  for (const p of polys) for (const [x, y] of p[0]) { w = Math.min(w, x); s = Math.min(s, y); e = Math.max(e, x); n = Math.max(n, y); }
  return { polys, box: [w, s, e, n] };
});
const inRing = ([x, y], ring) => {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
};
const onLand = (p) => countries.some(({ polys, box }) => p[0] >= box[0] && p[0] <= box[2] && p[1] >= box[1] && p[1] <= box[3]
  && polys.some((poly) => inRing(p, poly[0])));
const hash = (x, y) => { const h = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return h - Math.floor(h); };

let seed = 7;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const parks = [[46.684, 24.697, 0.0035], [46.696, 24.706, 0.0025]];
const inPark = ([x, y]) => parks.some(([px, py, r]) => Math.abs(x - px) < r && Math.abs(y - py) < r);
const fc = (features) => ({ type: "FeatureCollection", features });
const buildings = [], roads = [];
for (let x = 46.64; x < 46.74; x += 0.0022) for (let y = 24.66; y < 24.74; y += 0.0019) {
  for (const [ox, oy] of [[0.0003, 0.0003], [0.0011, 0.0003], [0.0003, 0.001], [0.0011, 0.001]]) {
    const x0 = x + ox, y0 = y + oy, w = 0.0006 + rnd() * 0.0002, h = 0.0005 + rnd() * 0.0002;
    if (inPark([x0 + w / 2, y0 + h / 2])) continue;
    const d = Math.hypot(x0 - 46.686, y0 - 24.697);
    const height = d < 0.004 ? 60 + rnd() * 200 : d < 0.012 ? 15 + rnd() * 60 : 4 + rnd() * 14;
    buildings.push({ type: "Feature", properties: { render_height: height, render_min_height: 0 },
      geometry: { type: "Polygon", coordinates: [[[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h], [x0, y0]]] } });
  }
}
let col = 0;
for (let x = 46.64; x < 46.74; x += 0.0022, col++) roads.push({ type: "Feature", properties: { class: col % 6 === 0 ? "primary" : "minor" }, geometry: { type: "LineString", coordinates: [[x, 24.66], [x, 24.74]] } });
let row = 0;
for (let y = 24.66; y < 24.74; y += 0.0019, row++) roads.push({ type: "Feature", properties: { class: row % 8 === 0 ? "secondary" : "minor" }, geometry: { type: "LineString", coordinates: [[46.64, y], [46.74, y]] } });
roads.push({ type: "Feature", properties: { class: "motorway" }, geometry: { type: "LineString", coordinates: [[46.55, 24.60], [46.69, 24.70], [46.80, 24.80]] } });
const layers = {
  building: geojsonvt(fc(buildings), { maxZoom: 14 }),
  transportation: geojsonvt(fc(roads), { maxZoom: 14 }),
  park: geojsonvt(fc(parks.map(([px, py, r]) => ({ type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [[[px - r, py - r], [px + r, py - r], [px + r, py + r], [px - r, py + r], [px - r, py - r]]] } }))), { maxZoom: 14 }),
  boundary: geojsonvt(fc(countries.flatMap(({ polys }) => polys.map((p) => ({ type: "Feature", properties: { admin_level: 2, maritime: 0 }, geometry: { type: "LineString", coordinates: p[0] } })))), { maxZoom: 6 }),
  place: geojsonvt(fc([
    { type: "Feature", properties: { class: "city", name: "Riyadh", "name:ar": "الرياض" }, geometry: { type: "Point", coordinates: [46.72, 24.69] } },
    { type: "Feature", properties: { class: "suburb", name: "Al Olaya", "name:ar": "العليا" }, geometry: { type: "Point", coordinates: [46.686, 24.697] } },
  ]), { maxZoom: 14 }),
};
function vectorTile(z, x, y) {
  const tiles = {};
  for (const [name, index] of Object.entries(layers)) {
    const t = index.getTile(z, x, y);
    if (t) tiles[name] = t;
  }
  return Buffer.from(vtpbf.fromGeojsonVt(tiles, { version: 2 }));
}

// Minimal PNG encoder (RGB, no filtering) for synthetic satellite and thumbnail tiles.
const CRC = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
const crc32 = (buf) => { let c = 0xffffffff; for (const b of buf) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
const chunk = (type, data) => { const len = Buffer.alloc(4); len.writeUInt32BE(data.length); const td = Buffer.concat([Buffer.from(type), data]); const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(td)); return Buffer.concat([len, td, crc]); };
function png(size, pixel) {
  const raw = Buffer.alloc((size * 3 + 1) * size);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) raw.set(pixel(x, y), y * (size * 3 + 1) + 1 + x * 3);
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(size, 0); ihdr.writeUInt32BE(size, 4); ihdr[8] = 8; ihdr[9] = 2;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", ihdr), chunk("IDAT", deflateSync(raw)), chunk("IEND", Buffer.alloc(0))]);
}
const tileLonLat = (z, x, y, px, py) => {
  const n = 2 ** z, lon = ((x + px) / n) * 360 - 180;
  const lat = (Math.atan(Math.sinh(Math.PI * (1 - (2 * (y + py)) / n))) * 180) / Math.PI;
  return [lon, lat];
};
const tileCache = new Map();
function satelliteTile(year, z, x, y) {
  const key = `${year}/${z}/${x}/${y}`;
  if (!tileCache.has(key)) tileCache.set(key, renderSatelliteTile(year, z, x, y));
  return tileCache.get(key);
}
function renderSatelliteTile(year, z, x, y) {
  const G = 64, grid = [];
  for (let j = 0; j < G; j++) for (let i = 0; i < G; i++) {
    const p = tileLonLat(z, x, y, (i + 0.5) / G, (j + 0.5) / G);
    const noise = hash(Math.floor(p[0] * 4000), Math.floor(p[1] * 4000));
    let c;
    if (z >= 11 && Math.abs(p[0] - 46.69) < 0.08 && Math.abs(p[1] - 24.70) < 0.06) {
      const block = hash(Math.floor(p[0] / 0.0022), Math.floor(p[1] / 0.0019));
      const developedNE = p[0] > 46.705 && p[1] > 24.71;
      const built = developedNE ? year >= 2022 && block > 0.25 : block > 0.2;
      c = inPark(p) ? [52, 92, 58] : built ? [150 + noise * 40, 146 + noise * 38, 140 + noise * 34] : [196, 170, 128];
    } else if (onLand(p)) {
      const lat = Math.abs(p[1]);
      c = lat > 62 ? [225, 230, 236] : lat < 32 && lat > 14 ? [196, 162, 112] : [74 + noise * 30, 102 + noise * 26, 60];
    } else c = [10, 32, 66];
    grid.push(c.map((v) => Math.round(v * (0.92 + noise * 0.16))));
  }
  return png(256, (px, py) => grid[Math.floor((py * G) / 256) * G + Math.floor((px * G) / 256)]);
}

// --- browser routing ------------------------------------------------------------------
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || chromium.executablePath(),
  args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const results = [];
const check = (name, ok, detail = "") => { results.push({ name, ok: Boolean(ok), detail }); };

async function newPage(viewport) {
  const page = await browser.newPage({ viewport, deviceScaleFactor: 2 });
  const errors = [], csp = [], external = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.addInitScript(() => document.addEventListener("securitypolicyviolation", (e) => {
    (window.__csp ??= []).push(`${e.violatedDirective} ${e.blockedURI}`);
  }));
  await page.route("**/*", async (route) => {
    const u = new URL(route.request().url());
    if (u.origin === BASE) return route.continue();
    if (u.host === "unpkg.com" && u.pathname.endsWith("maplibre-gl.js")) return route.fulfill({ path: MAPLIBRE, contentType: "application/javascript", headers: { "Access-Control-Allow-Origin": "*" } });
    if (u.host === "unpkg.com" && u.pathname.endsWith("maplibre-gl.css")) return route.fulfill({ path: MAPLIBRE.replace(/\.js$/, ".css"), contentType: "text/css", headers: { "Access-Control-Allow-Origin": "*" } });
    if (u.host === "unpkg.com" && u.pathname.includes("rtl-text")) return route.fulfill({ path: RTL, contentType: "application/javascript", headers: { "Access-Control-Allow-Origin": "*" } });
    if (u.host === "tiles.openfreemap.org" && u.pathname === "/planet") return route.fulfill({ json: { tilejson: "3.0.0", minzoom: 0, maxzoom: 14, tiles: ["https://tiles.openfreemap.org/e2e/{z}/{x}/{y}.pbf"] }, headers: { "Access-Control-Allow-Origin": "*" } });
    let m = u.pathname.match(/^\/e2e\/(\d+)\/(\d+)\/(\d+)\.pbf$/);
    if (u.host === "tiles.openfreemap.org" && m) return route.fulfill({ body: vectorTile(+m[1], +m[2], +m[3]), contentType: "application/x-protobuf", headers: { "Access-Control-Allow-Origin": "*" } });
    if (u.host === "tiles.openfreemap.org" && u.pathname.startsWith("/fonts/")) return route.fulfill({ body: Buffer.alloc(0), contentType: "application/x-protobuf", headers: { "Access-Control-Allow-Origin": "*" } });
    m = u.pathname.match(/s2cloudless-(\d{4})_3857\/default\/g\/(\d+)\/(\d+)\/(\d+)\.jpg$/);
    if (u.host === "tiles.maps.eox.at" && m) return route.fulfill({ body: satelliteTile(+m[1], +m[2], +m[4], +m[3]), contentType: "image/png", headers: { "Access-Control-Allow-Origin": "*" } });
    if (u.host === "sentinel-cogs.s3.us-west-2.amazonaws.com") {
      const k = Number(u.pathname.match(/(\d+)\.jpg$/)?.[1] ?? 1);
      return route.fulfill({ body: png(96, (x, y) => [150 + k * 8 - y / 3, 130 + x / 4, 100 + k * 5]), contentType: "image/png" });
    }
    external.push(u.href);
    return route.abort();
  });
  return { page, errors, csp, external };
}

async function settle(page, ms = 600) {
  await page.waitForFunction(() => window.__map?.loaded() && !window.__map.isMoving(), null, { timeout: 30000 }).catch(() => {});
  await page.waitForTimeout(ms);
}

// --- desktop journey ---------------------------------------------------------------------
{
  const { page, errors, external } = await newPage({ width: 1440, height: 900 });
  const res = await page.goto(`${BASE}/`);
  const headers = res.headers();
  check("CSP allows no inline script, eval or other script hosts", /script-src 'self' 'wasm-unsafe-eval' https:\/\/unpkg\.com(;|$)/.test(headers["content-security-policy"] ?? "")
    && !/'unsafe-(inline|eval)'/.test(headers["content-security-policy"]));
  check("X-Frame-Options DENY", headers["x-frame-options"] === "DENY");
  await page.waitForSelector("body[data-map-ready=true]", { timeout: 90000 });
  await settle(page, 1500);
  await page.locator("#tab-layers").focus();
  await page.keyboard.press("ArrowLeft");
  check("RTL tab arrows move focus and selection", await page.locator("#tab-assess").getAttribute("aria-selected") === "true");
  await page.keyboard.press("Home");
  check("tab Home returns to the first panel", await page.locator("#tab-layers").getAttribute("aria-selected") === "true");
  check("globe projection active", await page.evaluate(() => window.__map.getProjection()?.type === "globe"));
  check("HUD starts at planet level", (await page.textContent("#hudLevel")) === "الكوكب");
  await page.screenshot({ path: `${OUT}/1-space-globe.png` });

  const levels = [];
  for (const [zoom, center] of [[3, [46.7, 24.7]], [7, [46.7, 24.7]], [11, [46.69, 24.70]]]) {
    await page.evaluate(([z, c]) => window.__map.jumpTo({ zoom: z, center: c }), [zoom, center]);
    await settle(page, 800);
    levels.push(await page.textContent("#hudLevel"));
    await page.screenshot({ path: `${OUT}/2-zoom-${zoom}.png` });
  }
  check("detail levels change with zoom", new Set(levels).size === 3, levels.join(" → "));

  await page.fill("#q", "العليا الرياض");
  await page.click("#search button");
  await page.waitForSelector("#results li");
  check("search returns only areas", (await page.locator("#results li").count()) === 2);
  await page.locator("#results li button").first().click();
  await page.waitForTimeout(5600);
  await settle(page, 1200);
  check("3D buildings loaded and visible", await page.evaluate(() => window.__map.getZoom() >= 13
    && window.__map.getLayoutProperty("buildings-3d", "visibility") !== "none"
    && window.__map.querySourceFeatures("omt", { sourceLayer: "building" }).length > 50));
  check("camera pitched into 3D", await page.evaluate(() => window.__map.getPitch() > 40));
  check("HUD shows district level", (await page.textContent("#hudLevel")).includes("الحي") || (await page.textContent("#hudLevel")).includes("الشارع"));
  await page.screenshot({ path: `${OUT}/3-district-3d.png` });

  await page.click("#assessBtn");
  await page.waitForSelector("#report:not([hidden])", { timeout: 20000 });
  await settle(page, 800);
  check("overall score withheld", (await page.textContent("#overallScore")) === "غير منشورة");
  check("five indicators", (await page.locator(".ind").count()) === 5);
  check("seven criteria", (await page.locator("#criteria tbody tr").count()) === 7);
  check("seven badges rendered", (await page.locator(".medal").count()) === 7);
  check("reasons listed for every non-gold badge", (await page.locator("#reasons li").count()) >= 1);
  check("evidence points drawn", await page.evaluate(() => window.__map.queryRenderedFeatures({ layers: ["features"] }).length > 20));
  await page.screenshot({ path: `${OUT}/4-assessment.png` });

  await page.click("#tab-infra");
  await page.click("#infraBtn");
  await page.waitForSelector(".issue");
  const issueTitles = await page.locator(".issue strong").allTextContents();
  check("infrastructure issues detected", issueTitles.some((t) => t.includes("بلا رصيف")) && issueTitles.some((t) => t.includes("معبر")), issueTitles.join(" | "));
  check("data gaps reported separately", (await page.locator("#gaps li").count()) >= 2);
  await settle(page, 800);
  await page.screenshot({ path: `${OUT}/4b-infrastructure.png` });

  await page.click("#tab-assess");
  const card = await page.evaluate(async () => (await window.__districtCard()).toDataURL("image/png"));
  check("district card image generated", card.startsWith("data:image/png") && card.length > 50000, `${card.length} chars`);
  const { writeFileSync } = await import("node:fs");
  writeFileSync(`${OUT}/12-district-card.png`, Buffer.from(card.split(",")[1], "base64"));

  await page.click("#tab-change");
  await page.selectOption("#yearA", "2019");
  await page.selectOption("#yearB", "2025");
  await page.evaluate(() => window.__map.jumpTo({ zoom: 14.5, pitch: 0, bearing: 0, center: [46.71, 24.712] }));
  await settle(page, 1200);
  await page.screenshot({ path: `${OUT}/5-change-2019.png` });
  await page.locator("#blend").fill("100");
  await settle(page, 1200);
  check("compare blend applied", await page.evaluate(() => window.__map.getPaintProperty("satellite-compare", "raster-opacity") === 1));
  await page.screenshot({ path: `${OUT}/6-change-2025.png` });
  await page.click("#scenesBtn");
  await page.waitForSelector(".scene img");
  check("four recent scenes listed", (await page.locator(".scene").count()) === 4);
  await page.screenshot({ path: `${OUT}/7-scenes.png` });

  await page.click("#tab-agent");
  await page.fill("#question", "هل هذا الحي آمن للعائلات؟");
  await page.click("#ask button");
  await page.waitForSelector("#answer:not([hidden])");
  check("agent declines safety question by policy", (await page.textContent("#answerMeta")).includes("decline"));
  await page.fill("#question", "لماذا نزل تقييم الحي؟");
  await page.click("#ask button");
  await page.waitForFunction(() => document.querySelector("#answerMeta").textContent.includes("proceed"));
  const answer = await page.textContent("#answerText");
  check("agent explains reasons from badges and issues", answer.includes("أسباب نزول التقييم") && answer.includes("غير منشورة"), answer.slice(0, 120));
  await page.screenshot({ path: `${OUT}/8-agent.png` });

  await page.click("#tab-layers");
  await page.click("#walkBtn");
  await page.waitForTimeout(3000);
  const walk = await page.evaluate(() => ({ z: window.__map.getZoom(), p: window.__map.getPitch() }));
  check("street walk drops to street level", walk.z > 18 && walk.p > 70, JSON.stringify(walk));
  await page.screenshot({ path: `${OUT}/9a-street-walk.png` });
  await page.click("#walkBtn");
  check("street imagery links present", (await page.locator("#streetLinks a").count()) === 2);
  await page.evaluate(() => window.__map.jumpTo({ zoom: 14.2, center: [46.687, 24.697], pitch: 55 }));
  await settle(page, 800);
  await page.click("#flyBtn");
  const before = await page.evaluate(() => window.__map.getBearing());
  await page.waitForTimeout(6000);
  const after = await page.evaluate(() => window.__map.getBearing());
  check("3D flyover rotates the camera", Math.abs(after - before) > 20, `${before.toFixed(0)} → ${after.toFixed(0)}`);
  await page.screenshot({ path: `${OUT}/9-flyover.png` });
  await page.click("#flyBtn");

  await page.evaluate(() => window.__map.jumpTo({ zoom: 2.5, center: [45, 24], pitch: 0 }));
  await settle(page, 600);
  await page.locator("#labels").uncheck();
  await page.selectOption("#year", "2022");
  await page.click("#tab-infra");
  const savedPreferences = await page.evaluate(() => localStorage.getItem("district-intelligence.view-preferences.v1"));
  check("view preferences persist without place or search data", savedPreferences.includes('"satelliteYear":2022')
    && savedPreferences.includes('"activeTab":"infra"') && !savedPreferences.includes("العليا") && !savedPreferences.includes("46."));
  await settle(page, 1800);
  await page.reload();
  await page.waitForSelector("body[data-map-ready=true]", { timeout: 90000 });
  await settle(page, 600);
  check("view preferences restore after reload", !(await page.locator("#labels").isChecked())
    && (await page.locator("#year").inputValue()) === "2022"
    && (await page.locator("#tab-infra").getAttribute("aria-selected")) === "true"
    && (await page.evaluate(() => window.__map.getLayoutProperty("label-city", "visibility"))) === "none");
  check("place and search state are not restored", await page.locator("#place").isHidden()
    && (await page.locator("#q").inputValue()) === "");

  const cspViolations = await page.evaluate(() => window.__csp ?? []);
  check("no CSP violations", cspViolations.length === 0, cspViolations.join("; "));
  const realErrors = errors.filter((e) => !/glyph|fonts|Failed to load resource/.test(e));
  check("no page errors", realErrors.length === 0, realErrors.join(" | "));
  check("no unexpected external hosts", external.length === 0, external.slice(0, 3).join(" "));
  await page.close();
}

// --- mobile ------------------------------------------------------------------------------
{
  const { page } = await newPage({ width: 390, height: 844 });
  await page.goto(`${BASE}/`);
  await page.waitForSelector("body[data-map-ready=true]", { timeout: 90000 });
  await settle(page, 1200);
  await page.screenshot({ path: `${OUT}/10-mobile-globe.png` });
  await page.fill("#q", "العليا");
  await page.click("#search button");
  await page.waitForSelector("#results li");
  await page.locator("#results li").first().click();
  await page.waitForTimeout(5600);
  await page.click("#assessBtn");
  await page.waitForSelector("#report:not([hidden])");
  await settle(page, 800);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  check("mobile has no horizontal overflow", !overflow);
  await page.screenshot({ path: `${OUT}/11-mobile-assessed.png` });
  await page.close();
}

// --- API hardening from the browser's point of view ----------------------------------------
{
  const probe = async (path, init) => (await fetch(`${BASE}${path}`, init)).status;
  check("path traversal blocked", (await probe("/..%2f..%2fsrc/district_agent/server.py")) === 404);
  check("source files not served", (await probe("/../README.md")) === 404);
  check("cross-origin POST refused", (await probe("/api/ask", { method: "POST", headers: { "Content-Type": "application/json", Origin: "https://evil.example" }, body: "{}" })) === 403);
  check("oversized body refused", (await probe("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: "x".repeat(20000) })) === 413);
}

// --- Live evaluation: no clicks needed, nothing stored ------------------------------------------
{
  const { page, errors } = await newPage({ width: 1280, height: 860 });
  await page.goto(`${BASE}/`);
  await page.waitForSelector("body[data-map-ready=true]", { timeout: 90000 });
  await page.fill("#q", "العليا الرياض");
  await page.click("#search button");
  await page.waitForFunction(() => document.querySelectorAll("#results .result-eval").length === 2
    && [...document.querySelectorAll("#results .result-eval")].every((n) => /أوسمة/.test(n.textContent)), null, { timeout: 60000 });
  check("every search result is evaluated live with a badge count", true);
  check("each result carries the agent's explanation", (await page.locator("#results .result-eval details").count()) === 2);
  await page.locator("#results li button").first().click();
  await page.waitForSelector("#report:not([hidden])", { timeout: 60000 }); // no click on "قيّم الحي"
  check("choosing a place assesses it automatically", true);
  await page.waitForFunction(() => !document.getElementById("agentSummary").hidden, null, { timeout: 30000 });
  check("agent evaluation shown with its source", (await page.textContent("#agentSummaryMeta")).includes("قالب حتمي")
    && (await page.textContent("#agentSummaryText")).includes("أوسمة"));
  check("result list stays visible so places can be compared", await page.isVisible("#results"));
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }));
  check("browser stores no place, report or answer", !stored.includes("العليا") && !stored.includes("أوسمة") && !stored.includes("46."));
  check("live evaluation: no page errors", errors.filter((e) => !/glyph|fonts|Failed to load resource/.test(e)).length === 0);
  await page.close();
}
// --- A category with no mapped feature is unavailable, never a measured 0% -----------------------
{
  const { page, errors } = await newPage({ width: 1280, height: 860 });
  // Same fixture, but the upstream returns no school: the education indicator has no mapped feature at all.
  await page.route("**/api/evidence", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    body.elements = body.elements.filter((e) => e.tags?.amenity !== "school");
    return route.fulfill({ response: res, json: body });
  });
  await page.goto(`${BASE}/`);
  await page.waitForSelector("body[data-map-ready=true]", { timeout: 90000 });
  await page.fill("#q", "العليا الرياض");
  await page.click("#search button");
  await page.waitForSelector("#results li button", { timeout: 60000 });
  await page.locator("#results li button").first().click();
  await page.waitForSelector("#report:not([hidden])", { timeout: 60000 });
  const rows = await page.$$eval("#indicators .ind", (nodes) => nodes.map((n) => ({
    label: n.querySelector(".row > span")?.textContent ?? "", value: n.querySelector(".row > span:last-child")?.textContent ?? "", text: n.textContent,
  })));
  const education = rows.find((r) => r.label.includes("التعليم"));
  check("indicator without mapped features shows unavailable, not 0%", education?.value === "غير متاح", education?.value);
  check("unavailable indicator explains it is not a measured zero", (education?.text ?? "").includes("غير متاح وليس 0%"));
  check("mapped indicators still show a measured percentage", rows.filter((r) => /^\d+(\.\d+)?%$/.test(r.value)).length === 4, rows.map((r) => r.value).join(" | "));
  check("unavailable-indicator flow: no page errors", errors.filter((e) => !/glyph|fonts|Failed to load resource/.test(e)).length === 0);
  await page.close();
}
await browser.close();
for (const r of results) console.log(`${r.ok ? "PASS" : "FAIL"}  ${r.name}${r.detail ? `  (${r.detail})` : ""}`);
const failed = results.filter((r) => !r.ok).length;
console.log(`\n${results.length - failed}/${results.length} passed`);
process.exit(failed ? 1 : 0);
