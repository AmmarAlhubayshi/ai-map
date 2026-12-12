// Civic Reports, Observations, and Violations Tracking System.
// Inspired by CivicReport, CivicLens, CivicPulse, and CivicStack architectures.
// Pure functions and state management for field verification and accountability.

import { haversine } from "./standard.js";

export const REPORTS_VERSION = "civic-reports-v1";

export const REPORT_CATEGORIES = Object.freeze({
  roads: { id: "roads", label: "طرق وأرصفة", icon: "🛣️", color: "#ff9f43" },
  cleanliness: { id: "cleanliness", label: "نظافة ونفايات", icon: "🗑️", color: "#ee5253" },
  lighting: { id: "lighting", label: "إنارة وأعمدة", icon: "💡", color: "#feca57" },
  drainage: { id: "drainage", label: "تصريف ومياه", icon: "💧", color: "#48dbfb" },
  facilities: { id: "facilities", label: "مرافق وحدائق", icon: "🏞️", color: "#1dd1a1" },
  visual_distortion: { id: "visual_distortion", label: "تشوه بصري", icon: "🏚️", color: "#ff6b6b" },
  other: { id: "other", label: "أخرى", icon: "📌", color: "#8395a7" },
});

export const REPORT_STATUSES = Object.freeze({
  logged: { id: "logged", label: "مرصودة", badgeColor: "#8395a7", step: 1 },
  verifying: { id: "verifying", label: "قيد التحقق", badgeColor: "#feca57", step: 2 },
  confirmed: { id: "confirmed", label: "مؤكدة", badgeColor: "#ff9f43", step: 3 },
  referred: { id: "referred", label: "أُحيلت للجهة المختصة", badgeColor: "#54a0ff", step: 4 },
  in_progress: { id: "in_progress", label: "قيد المعالجة", badgeColor: "#5f27cd", step: 5 },
  resolved: { id: "resolved", label: "تمت المعالجة", badgeColor: "#10ac84", step: 6 },
  closed_insufficient: { id: "closed_insufficient", label: "أُغلقت لعدم كفاية الأدلة", badgeColor: "#576574", step: 0 },
});

export const REPORT_PRIORITIES = Object.freeze({
  critical: { id: "critical", label: "حرجة", color: "#ff4757" },
  high: { id: "high", label: "عالية", color: "#ff6b81" },
  medium: { id: "medium", label: "متوسطة", color: "#ffa502" },
  low: { id: "low", label: "منخفضة", color: "#70a1ff" },
});

export const CATEGORIES = REPORT_CATEGORIES;
export const STATUSES = REPORT_STATUSES;
export const PRIORITIES = REPORT_PRIORITIES;

export const ENTITY_TYPES = Object.freeze({
  user_report: { id: "user_report", label: "بلاغ مجتمعي", badge: "مواطن" },
  system_detected: { id: "system_detected", label: "رصد آلي للنظام", badge: "نظام" },
  verified_issue: { id: "verified_issue", label: "مشكلة محققة", badge: "تحقق ميداني" },
  official_violation: { id: "official_violation", label: "مخالفة معتمدة رسمياً", badge: "جهة رسمية" },
});

// Seed sample records for immediate live demonstration
export const INITIAL_REPORTS = [
  {
    id: "rep-sa-001",
    title: "هبوط إسفلتي وتصدع قرب تقاطع التحلية",
    description: "وجود تصدع في المسار الأيمن يسبب إرباكاً للمركبات وتجمع مياه.",
    category: "roads",
    type: "verified_issue",
    priority: "high",
    status: "in_progress",
    district: "حي العليا، الرياض",
    coordinates: [46.6854, 24.6972],
    location_name: "شارع التحلية متفرع من العليا العام",
    created_at: "2026-10-10T14:20:00Z",
    updated_at: "2026-10-12T09:15:00Z",
    responsible_authority: "أمانة منطقة الرياض - إدارة صيانة الطرق",
    evidence: ["تم التقاط صورة ميدانية والتحقق من العمق 12 سم"],
    timeline: [
      { date: "2026-10-10", status: "logged", note: "تسجيل البلاغ عبر المنصة", by: "مواطن" },
      { date: "2026-10-11", status: "confirmed", note: "تحقق المراقب البلدي وتأكيد الحاجة لكشط وإعادة سفلتة", by: "مراقب بلدي" },
      { date: "2026-10-12", status: "in_progress", note: "إسناد أمر العمل للمقاول المعتمد", by: "إدارة التشغيل والصيانة" },
    ],
  },
  {
    id: "rep-sa-002",
    title: "أعمدة إنارة مطفأة في الشارع الفرعي",
    description: "أربعة أعمدة إنارة لا تعمل منذ 3 أيام مما يسبب عتمة في مسار المشاة.",
    category: "lighting",
    type: "user_report",
    priority: "medium",
    status: "referred",
    district: "حي العليا، الرياض",
    coordinates: [46.6912, 24.7015],
    location_name: "خلف مركز المملكة، ممر المشاة 14",
    created_at: "2026-10-11T18:45:00Z",
    updated_at: "2026-10-13T10:00:00Z",
    responsible_authority: "الشركة السعودية للكهرباء / الأمانة",
    evidence: [],
    timeline: [
      { date: "2026-10-11", status: "logged", note: "تسجيل البلاغ", by: "سكان الحي" },
      { date: "2026-10-13", status: "referred", note: "إحالة البلاغ لفرق صيانة الإنارة", by: "الدعم الفني" },
    ],
  },
  {
    id: "rep-sa-003",
    title: "تراكم مخلفات بناء على رصيف مشاة",
    description: "وجود ركام حفر وترميم يعيق حركة المشاة بالكامل ويشوه المنظر العام.",
    category: "cleanliness",
    type: "official_violation",
    priority: "high",
    status: "resolved",
    district: "حي العليا، الرياض",
    coordinates: [46.6789, 24.6931],
    location_name: "محيط شارع العروبة",
    created_at: "2026-10-05T08:30:00Z",
    updated_at: "2026-10-08T16:20:00Z",
    responsible_authority: "بلدية العليا - الرقابة الشاملة",
    evidence: ["محضر ضبط مخالفة رمي مخلفات بناء رقم 8841"],
    timeline: [
      { date: "2026-10-05", status: "logged", note: "رصد من المراقب", by: "مراقب بلدية العليا" },
      { date: "2026-10-06", status: "confirmed", note: "إشعار صاحب العقار بالإزالة الفورية", by: "لجنة المخالفات" },
      { date: "2026-10-08", status: "resolved", note: "تمت إزالة المخلفات وتنظيف الرصيف وإغلاق البلاغ", by: "فرق النظافة" },
    ],
  },
  {
    id: "rep-sa-004",
    title: "انسداد مصيدة تصريف مياه أمطار",
    description: "انسداد الفتحة بالأتربة الجافة قبل موسم الأمطار، يحتاج شفطاً وقائياً.",
    category: "drainage",
    type: "system_detected",
    priority: "medium",
    status: "confirmed",
    district: "حي النرجس، الرياض",
    coordinates: [46.654, 24.812],
    location_name: "شارع عثمان بن عفان تقاطع أنس بن مالك",
    created_at: "2026-10-12T11:00:00Z",
    updated_at: "2026-10-13T08:00:00Z",
    responsible_authority: "إدارة تصريف السيول ودرء أخطارها",
    evidence: ["تنبيه صيانة دورية مجدولة"],
    timeline: [
      { date: "2026-10-12", status: "logged", note: "اكتشاف عبر مسار الرصد الدوري", by: "النظام" },
      { date: "2026-10-13", status: "confirmed", note: "تأكيد الجدولة مع مقاول الصيانة", by: "فريق الإشراف" },
    ],
  },
  {
    id: "rep-uk-001",
    title: "Broken pavement slab causing tripping hazard",
    description: "Uneven pavement outside Camden High Street station.",
    category: "roads",
    type: "verified_issue",
    priority: "high",
    status: "in_progress",
    district: "Camden, London",
    coordinates: [-0.1425, 51.539],
    location_name: "Camden High St near junction",
    created_at: "2026-10-09T10:00:00Z",
    updated_at: "2026-10-12T15:00:00Z",
    responsible_authority: "Camden Council Highways",
    evidence: [],
    timeline: [
      { date: "2026-10-09", status: "logged", note: "Reported by pedestrian", by: "User" },
      { date: "2026-10-12", status: "in_progress", note: "Barriers placed, scheduled for resurfacing", by: "Council Team" },
    ],
  },
  {
    id: "rep-eg-001",
    title: "تراكم مخلفات حديقة عامة",
    description: "مخلفات تقليم أشجار لم تُرفع من ميدان فكتوريا.",
    category: "facilities",
    type: "user_report",
    priority: "low",
    status: "resolved",
    district: "المعادي، القاهرة",
    coordinates: [31.261, 29.962],
    location_name: "ميدان فكتوريا، دجلة المعادي",
    created_at: "2026-10-08T09:00:00Z",
    updated_at: "2026-10-10T12:00:00Z",
    responsible_authority: "حي المعادي - هيئة النظافة والتجميل",
    evidence: [],
    timeline: [
      { date: "2026-10-08", status: "logged", note: "إخطار بالبلاغ", by: "مواطن" },
      { date: "2026-10-10", status: "resolved", note: "تم رفع المخلفات بالكامل بالسيارات المخصصة", by: "هيئة النظافة" },
    ],
  },
];

/**
 * Creates and registers a new report.
 */
export function createReport(data) {
  if (!data.title || data.title.trim().length < 3) throw new Error("عنوان البلاغ قصير جداً");
  if (!data.coordinates || !Array.isArray(data.coordinates) || data.coordinates.length !== 2) {
    throw new Error("إحداثيات الموقع مطلوبة");
  }

  const id = `rep-${Date.now().toString(36)}-${Math.floor(Math.random() * 1000)}`;
  const now = new Date().toISOString();

  return {
    id,
    title: data.title.trim(),
    description: data.description?.trim() || "",
    category: REPORT_CATEGORIES[data.category] ? data.category : "other",
    type: ENTITY_TYPES[data.type] ? data.type : "user_report",
    priority: REPORT_PRIORITIES[data.priority] ? data.priority : "medium",
    status: "logged",
    district: data.district || "غير محدد",
    coordinates: [Number(data.coordinates[0]), Number(data.coordinates[1])],
    location_name: data.location_name || "",
    created_at: now,
    updated_at: now,
    responsible_authority: data.responsible_authority || "قيد التحديد",
    evidence: data.evidence || [],
    timeline: [
      { date: now.split("T")[0], status: "logged", note: "تم إنشاء البلاغ وقيده في السجل الجغرافي", by: data.reporter_name || "مستخدم" },
    ],
  };
}

/**
 * Progresses report status through the verification lifecycle.
 */
export function updateReportStatus(report, nextStatus, note = "", updatedBy = "النظام") {
  if (!REPORT_STATUSES[nextStatus]) throw new Error(`حالة غير معترف بها: ${nextStatus}`);
  const now = new Date().toISOString();
  return {
    ...report,
    status: nextStatus,
    updated_at: now,
    timeline: [
      ...report.timeline,
      { date: now.split("T")[0], status: nextStatus, note: note || `تحديث الحالة إلى: ${REPORT_STATUSES[nextStatus].label}`, by: updatedBy },
    ],
  };
}

/**
 * Duplicate / Similar Report Detection (CivicLens AI inspired).
 * Checks if a matching report in the same category exists within maxRadiusM.
 */
export function findSimilarReports(existingReports, { title = "", category = "", coordinates = null, maxRadiusM = 250 }) {
  if (!coordinates) return [];
  const titleWords = title.toLowerCase().split(/\s+/).filter((w) => w.length > 2);

  return existingReports.filter((rep) => {
    if (rep.status === "resolved" || rep.status === "closed_insufficient") return false;
    const dist = haversine(coordinates, rep.coordinates);
    if (dist > maxRadiusM) return false;

    // Check category match or title keyword overlap
    const sameCategory = rep.category === category;
    const repWords = rep.title.toLowerCase().split(/\s+/);
    const overlap = titleWords.filter((w) => repWords.some((rw) => rw.includes(w) || w.includes(rw))).length;

    return sameCategory || overlap >= 2;
  }).map((rep) => ({
    report: rep,
    distanceM: Math.round(haversine(coordinates, rep.coordinates)),
  }));
}

/**
 * Filter reports by multiple criteria.
 */
export function filterReports(reports, { category = "all", status = "all", priority = "all", query = "", district = "" } = {}) {
  const q = query.trim().toLowerCase();
  return reports.filter((r) => {
    if (category !== "all" && r.category !== category) return false;
    if (status !== "all" && r.status !== status) return false;
    if (priority !== "all" && r.priority !== priority) return false;
    if (district && !r.district.toLowerCase().includes(district.toLowerCase())) return false;
    if (q) {
      const match = r.title.toLowerCase().includes(q) ||
                    r.description.toLowerCase().includes(q) ||
                    r.location_name.toLowerCase().includes(q) ||
                    r.id.toLowerCase().includes(q);
      if (!match) return false;
    }
    return true;
  });
}

/**
 * Calculate summary statistics for a district or global collection.
 */
export function getReportStats(reports) {
  const total = reports.length;
  const resolved = reports.filter((r) => r.status === "resolved").length;
  const inProgress = reports.filter((r) => r.status === "in_progress" || r.status === "referred").length;
  const pending = reports.filter((r) => r.status === "logged" || r.status === "verifying" || r.status === "confirmed").length;
  const resolutionRate = total > 0 ? Math.round((resolved / total) * 100) : 100;

  const byCategory = {};
  for (const cat of Object.keys(REPORT_CATEGORIES)) {
    byCategory[cat] = reports.filter((r) => r.category === cat).length;
  }

  const byPriority = {};
  for (const p of Object.keys(REPORT_PRIORITIES)) {
    byPriority[p] = reports.filter((r) => r.priority === p).length;
  }

  return {
    total,
    resolved,
    inProgress,
    pending,
    resolutionRate,
    byCategory,
    byPriority,
  };
}

/**
 * Converts reports to a cluster-ready GeoJSON FeatureCollection.
 */
export function reportsToGeoJSON(reports) {
  return {
    type: "FeatureCollection",
    features: reports.map((r) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: r.coordinates },
      properties: {
        id: r.id,
        title: r.title,
        category: r.category,
        category_label: REPORT_CATEGORIES[r.category]?.label || r.category,
        status: r.status,
        status_label: REPORT_STATUSES[r.status]?.label || r.status,
        priority: r.priority,
        type: r.type,
        color: REPORT_CATEGORIES[r.category]?.color || "#ffffff",
      },
    })),
  };
}
