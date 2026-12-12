// District Hierarchy Registry & Resumable Geospatial Extraction Client.
// Pure ES module, unit-tested. Handles hierarchy navigation, query progress,
// boundary classification, and Rule D-024 coverage breakdown.

export const BOUNDARY_TYPE_LABELS = {
  official_admin_boundary: {
    ar: "حد إداري رسمي معتمد",
    en: "Official Administrative Boundary",
    badgeClass: "badge-official",
    description: "حد معتمد من السجل البلدي أو علاقة OSM بمستوى admin_level=9/10",
  },
  curated_polygon: {
    ar: "مضلع حضري موثق",
    en: "Curated Urban Polygon",
    badgeClass: "badge-curated",
    description: "مضلع تم تدقيقه هندسياً ومطابقته للمخطط الحضري المعتمد",
  },
  inferred_synthetic: {
    ar: "حد مستنتج تقديري",
    en: "Inferred Synthetic Boundary",
    badgeClass: "badge-inferred",
    description: "غلاف محدب مستنتج من تجمعات المباني والخدمات — يتطلب اعتماداً رسمياً",
  },
  point_centroid_only: {
    ar: "نقطة مركز فقط (حد مفقود)",
    en: "Point Centroid Only (Missing Boundary)",
    badgeClass: "badge-point-only",
    description: "تتوفر إحداثيات مركز الحي فقط؛ مضلع الحدود غير متوفر في المصدر",
  },
};

export const BOUNDARY_CONFIDENCE_LABELS = {
  high: { ar: "موثوقية مرتفعة", en: "High Confidence", color: "#10b981" },
  medium: { ar: "موثوقية متوسطة", en: "Medium Confidence", color: "#3b82f6" },
  low: { ar: "موثوقية منخفضة", en: "Low Confidence", color: "#f59e0b" },
  unverified: { ar: "غير محقق (مركز فقط)", en: "Unverified", color: "#ef4444" },
};

export const QUALITY_STATUS_LABELS = {
  evaluation_ready: {
    ar: "جاهز ومكتمل للتقييم",
    en: "Evaluation Ready",
    color: "#10b981",
    icon: "✅",
  },
  insufficient_geometry: {
    ar: "محجوب: مضلع الحدود مفقود (D-024)",
    en: "Withheld: Missing Geometry",
    color: "#ef4444",
    icon: "🚫",
  },
  insufficient_evidence: {
    ar: "محجوب: المعالم غير مرسومة (D-024)",
    en: "Withheld: Insufficient Features",
    color: "#f59e0b",
    icon: "⚠️",
  },
  withheld_d024: {
    ar: "محجوب بقرار تدقيق البيانات (D-024)",
    en: "Withheld (Rule D-024)",
    color: "#94a3b8",
    icon: "🔒",
  },
};

/**
 * Validates a district object against the unified hierarchy schema.
 */
export function validateDistrictSchema(district) {
  if (!district || typeof district !== "object") return false;
  if (!district.district_id || typeof district.district_id !== "string") return false;
  if (!district.name_ar || typeof district.name_ar !== "string") return false;
  if (!district.city_id || typeof district.city_id !== "string") return false;
  if (!district.country_code || typeof district.country_code !== "string") return false;
  if (!Array.isArray(district.center) || district.center.length < 2) return false;
  if (!Array.isArray(district.bbox) || district.bbox.length < 4) return false;
  if (!BOUNDARY_TYPE_LABELS[district.boundary_type]) return false;
  if (!BOUNDARY_CONFIDENCE_LABELS[district.boundary_confidence]) return false;
  if (!QUALITY_STATUS_LABELS[district.quality_status]) return false;

  // Strict Rule D-024 enforcement:
  if (district.boundary_type === "point_centroid_only") {
    if (district.quality_status === "evaluation_ready") {
      // Point-only can NEVER be declared evaluation ready!
      return false;
    }
    if (!district.withholding_reason || district.withholding_reason.trim().length === 0) {
      // Must contain explicit documented withholding reason
      return false;
    }
  }

  return true;
}

/**
 * Calculates city discovery vs completion statistics.
 */
export function computeCityCoverageStats(districts) {
  if (!Array.isArray(districts)) return { total: 0, completed: 0, missingBoundary: 0, withheld: 0, coveragePct: 0 };
  const total = districts.length;
  const completed = districts.filter(d => d.quality_status === "evaluation_ready").length;
  const missingBoundary = districts.filter(d => d.boundary_type === "point_centroid_only").length;
  const withheld = districts.filter(d => d.quality_status !== "evaluation_ready").length;
  const coveragePct = total > 0 ? Math.round((completed / total) * 1000) / 10 : 0;
  return {
    total,
    completed,
    missingBoundary,
    withheld,
    coveragePct,
  };
}

/**
 * Formats a clean HTML badge for a district's boundary classification.
 */
export function formatBoundaryBadge(boundaryType, confidence) {
  const tInfo = BOUNDARY_TYPE_LABELS[boundaryType] || BOUNDARY_TYPE_LABELS.point_centroid_only;
  const cInfo = BOUNDARY_CONFIDENCE_LABELS[confidence] || BOUNDARY_CONFIDENCE_LABELS.unverified;
  return `<span class="badge ${tInfo.badgeClass}" title="${tInfo.description}" style="border-right: 3px solid ${cInfo.color}; padding: 2px 8px; font-size: 0.75rem; border-radius: 4px; display: inline-flex; align-items: center; gap: 4px;">
    <span>${tInfo.ar}</span>
  </span>`;
}

/**
 * Formats a clean HTML status indicator for Rule D-024 adherence.
 */
export function formatQualityStatusTag(status, withholdingReason) {
  const sInfo = QUALITY_STATUS_LABELS[status] || QUALITY_STATUS_LABELS.withheld_d024;
  const tooltip = withholdingReason ? ` title="${withholdingReason}"` : "";
  return `<span class="status-tag" style="color: ${sInfo.color}; font-size: 0.78rem; font-weight: 600;"${tooltip}>
    ${sInfo.icon} ${sInfo.ar}
  </span>`;
}
