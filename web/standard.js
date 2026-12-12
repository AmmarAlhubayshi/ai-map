// District Intelligence evidence standard, browser edition.
// Pure functions only: geometry, OSM classification and the scoring gate.
// The gate mirrors src/district_agent/evaluation.py: a criterion contributes to
// a score only when the rubric marks it calibrated, and an overall score is
// published only when calibrated weight coverage reaches the rubric threshold.

export const STANDARD_VERSION = "di-web-standard-v1";
export const EARTH_RADIUS_M = 6371008.8;
export const WALK_RADIUS_M = 800; // ~10 minutes walking, straight line (not network distance)
export const BADGE_RADII_M = [300, 500, 800]; // WHO green space, SDG 11.2.1 transit, 15-minute services
export const MAX_AREA_KM2 = 500;
export const MIN_FEATURES_FOR_SIGNAL = 5;

export const CATEGORIES = {
  health: { label: "الصحة", criterion: "basic_services", test: (t) => /^(hospital|clinic|doctors|pharmacy)$/.test(t.amenity || "") },
  education: { label: "التعليم", criterion: "basic_services", test: (t) => /^(school|kindergarten|college|university)$/.test(t.amenity || "") },
  food: { label: "الغذاء والمتاجر اليومية", criterion: "basic_services", test: (t) => /^(supermarket|convenience|bakery|greengrocer)$/.test(t.shop || "") },
  parks: { label: "الحدائق", criterion: "environment_green", test: (t) => t.leisure === "park" },
  transit: { label: "محطات النقل العام", criterion: "mobility", test: (t) => t.highway === "bus_stop" || t.public_transport === "platform" || t.railway === "station" },
};

// Kept for offline use and tests; the platform asks the local server, which builds the same query.
// map_to_area avoids the 2.4e9/3.6e9 area-id offsets, which collide for way ids above 1.2e9.
export function overpassQuery(osmType, osmId) {
  if (!Number.isInteger(osmId) || osmId <= 0) throw new Error("invalid OSM id");
  if (osmType !== "relation" && osmType !== "way") throw new Error("only relations and ways have areas");
  const selectors = [
    'nwr["amenity"~"^(hospital|clinic|doctors|pharmacy)$"](area.a);',
    'nwr["amenity"~"^(school|kindergarten|college|university)$"](area.a);',
    'nwr["shop"~"^(supermarket|convenience|bakery|greengrocer)$"](area.a);',
    'nwr["leisure"="park"](area.a);',
    'nwr["highway"="bus_stop"](area.a);',
    'nwr["public_transport"="platform"](area.a);',
    'nwr["railway"="station"](area.a);',
  ].join("");
  return `[out:json][timeout:25];${osmType === "relation" ? "rel" : "way"}(${osmId});map_to_area->.a;(${selectors});out tags center;`;
}

export function classify(tags = {}) {
  for (const [key, cat] of Object.entries(CATEGORIES)) if (cat.test(tags)) return key;
  return null;
}

// --- geometry --------------------------------------------------------------

function polygons(geometry) {
  if (!geometry) throw new Error("missing geometry");
  if (geometry.type === "Polygon") return [geometry.coordinates];
  if (geometry.type === "MultiPolygon") return geometry.coordinates;
  throw new Error(`unsupported geometry: ${geometry.type}`);
}

const rad = (d) => (d * Math.PI) / 180;

// Spherical ring area (same approach as Chamberlain & Duquette, used by turf).
function ringArea(ring) {
  let total = 0;
  const n = ring.length;
  if (n < 4) return 0;
  for (let i = 0; i < n - 1; i++) {
    const [x1, y1] = ring[i];
    const [x2, y2] = ring[i + 1];
    total += rad(x2 - x1) * (2 + Math.sin(rad(y1)) + Math.sin(rad(y2)));
  }
  return Math.abs((total * EARTH_RADIUS_M * EARTH_RADIUS_M) / 2);
}

export function areaKm2(geometry) {
  let m2 = 0;
  for (const [outer, ...holes] of polygons(geometry)) {
    m2 += ringArea(outer);
    for (const hole of holes) m2 -= ringArea(hole);
  }
  return m2 / 1e6;
}

function inRing([x, y], ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export function contains(geometry, point) {
  return polygons(geometry).some(([outer, ...holes]) => inRing(point, outer) && !holes.some((h) => inRing(point, h)));
}

export function bbox(geometry) {
  let [w, s, e, n] = [180, 90, -180, -90];
  for (const poly of polygons(geometry)) for (const [x, y] of poly[0]) {
    w = Math.min(w, x); s = Math.min(s, y); e = Math.max(e, x); n = Math.max(n, y);
  }
  return [w, s, e, n];
}

export function haversine([x1, y1], [x2, y2]) {
  const a = Math.sin(rad(y2 - y1) / 2) ** 2 + Math.cos(rad(y1)) * Math.cos(rad(y2)) * Math.sin(rad(x2 - x1) / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(a)));
}

// Regular lon/lat grid clipped to the polygon; deterministic for a geometry.
export function samplePoints(geometry, target = 400) {
  const [w, s, e, n] = bbox(geometry);
  const midLat = rad((s + n) / 2);
  const widthM = (e - w) * 111320 * Math.cos(midLat);
  const heightM = (n - s) * 110574;
  const step = Math.max(25, Math.sqrt((widthM * heightM) / target));
  const dx = step / (111320 * Math.max(Math.cos(midLat), 0.01));
  const dy = step / 110574;
  const points = [];
  for (let y = s + dy / 2; y < n; y += dy) for (let x = w + dx / 2; x < e; x += dx) {
    if (contains(geometry, [x, y])) points.push([x, y]);
  }
  return { points, spacingM: Math.round(step) };
}

export function shareWithin(samples, features, radiusM) {
  if (!samples.length) return null;
  if (!features.length) return 0;
  let covered = 0;
  for (const p of samples) if (features.some((f) => haversine(p, f) <= radiusM)) covered++;
  return covered / samples.length;
}

// --- assessment -------------------------------------------------------------

export function featurePoints(elements = []) {
  const byCategory = Object.fromEntries(Object.keys(CATEGORIES).map((k) => [k, []]));
  const seen = new Set();
  for (const el of elements) {
    const key = `${el.type}/${el.id}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const cat = classify(el.tags);
    const lon = el.lon ?? el.center?.lon;
    const lat = el.lat ?? el.center?.lat;
    if (!cat || !Number.isFinite(lon) || !Number.isFinite(lat)) continue;
    byCategory[cat].push({ point: [lon, lat], name: el.tags?.name || null, id: key });
  }
  return byCategory;
}

export function assess({ geometry, elements, rubric, retrievedAt, osmBase, placeName }) {
  const area = areaKm2(geometry);
  if (!(area > 0)) throw new Error("الحد المختار بلا مساحة صالحة");
  if (area > MAX_AREA_KM2) throw new Error(`المساحة ${area.toFixed(0)} كم² أكبر من نطاق حي (${MAX_AREA_KM2} كم² كحد أقصى)`);
  const byCategory = featurePoints(elements);
  const { points: samples, spacingM } = samplePoints(geometry);

  const indicators = {};
  for (const [key, cat] of Object.entries(CATEGORIES)) {
    const inside = byCategory[key].filter((f) => contains(geometry, f.point));
    const pts = byCategory[key].map((f) => f.point);
    // No mapped feature at all is "no data", never a measured 0%: absence of OSM tags does not prove absence of the service.
    const none = pts.length === 0;
    const share = none ? null : shareWithin(samples, pts, WALK_RADIUS_M);
    const shareByRadius = Object.fromEntries(BADGE_RADII_M.map((r) => {
      const v = none ? null : r === WALK_RADIUS_M ? share : shareWithin(samples, pts, r);
      return [String(r), v === null ? null : Number((v * 100).toFixed(1))];
    }));
    indicators[key] = {
      label: cat.label,
      criterion: cat.criterion,
      mapped_count: inside.length,
      density_per_km2: Number((inside.length / area).toFixed(2)),
      share_of_area_within_800m: share === null ? null : Number((share * 100).toFixed(1)),
      share_by_radius_m: shareByRadius,
      signal: none ? "no_features_mapped" : inside.length >= MIN_FEATURES_FOR_SIGNAL ? "measured" : "sparse_mapping",
    };
  }

  const totalWeight = rubric.criteria.reduce((sum, c) => sum + Number(c.weight), 0);
  const criteria = rubric.criteria.map((c) => {
    const evidence = Object.entries(indicators).filter(([, ind]) => ind.criterion === c.id).map(([k]) => k);
    return {
      id: c.id,
      label: c.label || c.id,
      weight: Number(c.weight),
      calibration: c.status,
      score: null, // no calibrated transform exists in this rubric version; never derived from counts
      evidence_status: evidence.length ? "measured_not_calibrated" : "no_connected_source",
      evidence_indicators: evidence,
      missing_requirements: c.required_evidence || [],
    };
  });
  const calibratedWeight = rubric.criteria.filter((c) => c.status === "calibrated").reduce((s, c) => s + Number(c.weight), 0);
  const coverage = totalWeight ? (calibratedWeight / totalWeight) * 100 : 0;
  const totalMapped = Object.values(indicators).reduce((s, i) => s + i.mapped_count, 0);

  return {
    standard: STANDARD_VERSION,
    methodology: rubric.version,
    place: placeName,
    area_km2: Number(area.toFixed(3)),
    sample_points: samples.length,
    sample_spacing_m: spacingM,
    retrieved_at: retrievedAt,
    osm_data_timestamp: osmBase || null,
    indicators,
    criteria,
    overall: {
      score: null,
      published: false,
      calibrated_weight_coverage_percent: Number(coverage.toFixed(1)),
      publish_threshold_percent: rubric.publish_threshold_percent,
      reason: coverage >= rubric.publish_threshold_percent ? "calibrated_scores_not_supplied" : "insufficient_calibrated_criteria",
    },
    warnings: [
      ...(totalMapped < MIN_FEATURES_FOR_SIGNAL ? ["عدد المعالم المسجلة قليل جداً؛ غالباً نقص في رسم الخريطة لا غياب الخدمات."] : []),
      "المسافات خط مستقيم وليست مسافة مشي على الشبكة.",
      "المعالم القريبة خارج الحد غير محسوبة في التغطية لأن الاستعلام داخل الحد فقط.",
      "OpenStreetMap مصدر تطوعي؛ غياب معلم لا يعني غيابه على الأرض.",
    ],
    sources: [
      { name: "OpenStreetMap via Overpass API", license: "ODbL 1.0", attribution: "© OpenStreetMap contributors" },
      { name: "Boundary via Nominatim", license: "ODbL 1.0", attribution: "© OpenStreetMap contributors" },
    ],
  };
}
