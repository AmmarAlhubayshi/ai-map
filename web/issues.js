// Public-realm issue scan from OpenStreetMap. Pure functions, unit-tested in node.
//
// These are SIGNALS for field verification, not legal findings. A missing tag is a data gap,
// a tagged problem (sidewalk=no, lit=no, surface=dirt) is a documented condition. Building-code
// violations on private property, illegal parking or façade rules cannot be judged from open
// map data or 10 m imagery; that needs official permits, the local code and sub-metre imagery,
// and must go through the authority with human review, never be published per address.

import { haversine } from "./standard.js";

export const ISSUES_VERSION = "di-issues-v1";
export const SCHOOL_CROSSING_RADIUS_M = 150;
const MAIN = new Set(["primary", "secondary", "tertiary"]);
const UNPAVED = new Set(["unpaved", "dirt", "gravel", "ground", "sand", "earth", "mud", "fine_gravel", "compacted"]);
const SEVERITY_ORDER = { high: 0, medium: 1, low: 2, info: 3 };

export function wayLengthM(geometry = []) {
  let total = 0;
  for (let i = 1; i < geometry.length; i++) {
    total += haversine([geometry[i - 1].lon, geometry[i - 1].lat], [geometry[i].lon, geometry[i].lat]);
  }
  return total;
}

const point = (el) => {
  const lon = el.lon ?? el.center?.lon ?? el.geometry?.[Math.floor((el.geometry?.length ?? 0) / 2)]?.lon;
  const lat = el.lat ?? el.center?.lat ?? el.geometry?.[Math.floor((el.geometry?.length ?? 0) / 2)]?.lat;
  return Number.isFinite(lon) && Number.isFinite(lat) ? [lon, lat] : null;
};
const km = (m) => Number((m / 1000).toFixed(2));
const pct = (part, whole) => (whole > 0 ? Number(((part / whole) * 100).toFixed(1)) : null);
const hasSidewalkTag = (t) => ["sidewalk", "sidewalk:both", "sidewalk:left", "sidewalk:right"].some((k) => k in t);
const noSidewalk = (t) => ["no", "none"].includes(t.sidewalk) || ["no", "none"].includes(t["sidewalk:both"]);
const speed = (t) => Number.parseInt(String(t.maxspeed ?? "").replace(/[^\d]/g, ""), 10);

export function scanIssues(elements = [], counts = {}) {
  const roads = elements.filter((e) => e.type === "way" && e.tags?.highway && e.geometry);
  const crossings = elements.filter((e) => e.type === "node" && e.tags?.highway === "crossing").map(point).filter(Boolean);
  const schools = elements.filter((e) => /^(school|kindergarten)$/.test(e.tags?.amenity ?? ""));
  const roadLen = roads.reduce((s, r) => s + wayLengthM(r.geometry), 0);
  const issues = [];
  const add = (issue) => issues.push(issue);
  const lenOf = (list) => list.reduce((s, r) => s + wayLengthM(r.geometry), 0);

  const mainNoSidewalk = roads.filter((r) => MAIN.has(r.tags.highway) && noSidewalk(r.tags));
  add({ id: "main_road_no_sidewalk", label: "طريق رئيسي بلا رصيف", severity: "high", audience: "البلدية",
    count: mainNoSidewalk.length, length_km: km(lenOf(mainNoSidewalk)), points: mainNoSidewalk.map(point).filter(Boolean),
    reason: `${mainNoSidewalk.length} مقطع طريق رئيسي موسوم sidewalk=no بطول ${km(lenOf(mainNoSidewalk))} كم: المشاة يسيرون في الشارع.` });

  const schoolsNoCrossing = schools.filter((s) => {
    const p = point(s);
    return p && !crossings.some((c) => haversine(p, c) <= SCHOOL_CROSSING_RADIUS_M);
  });
  add({ id: "school_no_crossing", label: "مدرسة بلا معبر مشاة موثق", severity: "high", audience: "البلدية والمرور",
    count: schoolsNoCrossing.length, total: schools.length, points: schoolsNoCrossing.map(point).filter(Boolean),
    reason: `${schoolsNoCrossing.length} من ${schools.length} مدرسة أو روضة لا يوجد معبر مشاة مسجل ضمن ${SCHOOL_CROSSING_RADIUS_M} م منها.` });

  const fastResidential = roads.filter((r) => ["residential", "living_street"].includes(r.tags.highway) && speed(r.tags) > 50);
  add({ id: "fast_residential", label: "سرعة عالية في شارع سكني", severity: "medium", audience: "المرور",
    count: fastResidential.length, points: fastResidential.map(point).filter(Boolean),
    reason: `${fastResidential.length} شارع سكني حده الأقصى المسجل أعلى من 50 كم/س.` });

  const unlit = roads.filter((r) => r.tags.lit === "no");
  add({ id: "unlit_roads", label: "شارع غير مضاء", severity: "medium", audience: "البلدية",
    count: unlit.length, length_km: km(lenOf(unlit)), points: unlit.map(point).filter(Boolean),
    reason: `${unlit.length} مقطع موسوم lit=no بطول ${km(lenOf(unlit))} كم.` });

  const unpaved = roads.filter((r) => UNPAVED.has(r.tags.surface));
  add({ id: "unpaved_roads", label: "طريق غير معبد", severity: "medium", audience: "البلدية",
    count: unpaved.length, length_km: km(lenOf(unpaved)), points: unpaved.map(point).filter(Boolean),
    reason: `${unpaved.length} مقطع سطحه ترابي أو حصوي بطول ${km(lenOf(unpaved))} كم.` });

  const abandoned = elements.filter((e) => e.tags?.abandoned === "yes" || /^(ruins|abandoned)$/.test(e.tags?.building ?? ""));
  add({ id: "abandoned_buildings", label: "مبنى مهجور أو متهدم", severity: "medium", audience: "البلدية",
    count: abandoned.length, points: abandoned.map(point).filter(Boolean),
    reason: `${abandoned.length} مبنى موسوم مهجوراً أو أطلالاً؛ يحتاج تحققاً من السلامة الإنشائية.` });

  const construction = elements.filter((e) => e.tags?.landuse === "construction" || e.tags?.highway === "construction");
  add({ id: "construction", label: "أعمال إنشاء جارية", severity: "info", audience: "السكان",
    count: construction.length, points: construction.map(point).filter(Boolean),
    reason: `${construction.length} موقع إنشاء مسجل (طرق أو مبانٍ) قد يؤثر على الحركة مؤقتاً.` });

  const vacant = elements.filter((e) => e.tags?.landuse === "brownfield");
  add({ id: "vacant_land", label: "أرض فضاء مهملة", severity: "low", audience: "البلدية",
    count: vacant.length, points: vacant.map(point).filter(Boolean),
    reason: `${vacant.length} أرض موسومة brownfield (فضاء بعد هدم أو استخدام سابق).` });

  // Data gaps: reported separately so a missing tag is never read as a problem on the ground.
  const gaps = [];
  const documented = roads.filter((r) => hasSidewalkTag(r.tags));
  if (roads.length) gaps.push({ id: "sidewalk_unknown", label: "الأرصفة غير موثقة", share: pct(lenOf(roads) - lenOf(documented), roadLen),
    reason: `${pct(lenOf(roads) - lenOf(documented), roadLen)}% من طول الشوارع بلا أي وسم للرصيف؛ لا نعرف إن كان موجوداً.` });
  const litKnown = roads.filter((r) => "lit" in r.tags);
  if (roads.length) gaps.push({ id: "lighting_unknown", label: "الإضاءة غير موثقة", share: pct(lenOf(roads) - lenOf(litKnown), roadLen),
    reason: `${pct(lenOf(roads) - lenOf(litKnown), roadLen)}% من طول الشوارع بلا وسم إضاءة.` });
  if (Number.isFinite(counts.buildings) && counts.buildings > 0) {
    const share = pct(counts.buildings - (counts.buildings_with_address ?? 0), counts.buildings);
    gaps.push({ id: "address_gap", label: "مبانٍ بلا رقم عنوان", share,
      reason: `${share}% من ${counts.buildings} مبنى بلا رقم عنوان مسجل؛ يعيق الإسعاف والتوصيل إن كان النقص حقيقياً.` });
  }

  issues.sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity] || b.count - a.count);
  return {
    version: ISSUES_VERSION,
    roads_scanned: roads.length,
    road_length_km: km(roadLen),
    issues: issues.filter((i) => i.count > 0),
    data_gaps: gaps,
    limits: [
      "إشارات من OpenStreetMap تحتاج تحققاً ميدانياً، وليست مخالفات قانونية.",
      "مخالفات البناء الخاصة والمواقف تحتاج تصاريح رسمية ونظام البناء المحلي وصوراً بدقة أقل من متر.",
      "طول الطريق يشمل أجزاءه الممتدة خارج حد الحي.",
    ],
  };
}

export function issuesToGeoJSON(scan) {
  return {
    type: "FeatureCollection",
    features: scan.issues.flatMap((i) => i.points.map((p) => ({
      type: "Feature", geometry: { type: "Point", coordinates: p }, properties: { id: i.id, label: i.label, severity: i.severity },
    }))),
  };
}
