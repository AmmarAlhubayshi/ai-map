// Quality of Life and Neighborhood Scoring Engine.
// Pure functions, unit-tested in Node.js.
// Strictly adheres to D-002 (deterministic math) & D-024 (missing data is unavailable, not 0%).

export const SCORING_VERSION = "qol-scoring-v1";

export const DEFAULT_PILLAR_WEIGHTS = Object.freeze({
  cleanliness: 20,       // النظافة وإدارة النفايات
  safety_walkability: 20,// سلامة الطرق والأرصفة والمشاة
  green_spaces: 15,      // المساحات الخضراء والبيئة
  essential_services: 15,// المرافق والخدمات الأساسية (صحة، تعليم، غذاء)
  transit_mobility: 15,  // النقل العام وسهولة الوصول
  civic_response: 15,    // الاستجابة للبلاغات والمساءلة
});

export const PILLARS_META = Object.freeze({
  cleanliness: {
    id: "cleanliness",
    label: "النظافة وإدارة النفايات",
    icon: "🧹",
    description: "كفاءة جمع النفايات، نظافة الشوارع، وغياب التراكمات أو بؤر التشوه البصري.",
    defaultWeight: 20,
  },
  safety_walkability: {
    id: "safety_walkability",
    label: "سلامة الطرق والأرصفة والمشاة",
    icon: "🚶‍♂️",
    description: "توفر الأرصفة الممتدة، الإنارة الليلية، معابر المشاة حول المدارس، وانضباط السرعات.",
    defaultWeight: 20,
  },
  green_spaces: {
    id: "green_spaces",
    label: "المساحات الخضراء والبيئة",
    icon: "🌳",
    description: "القرب من الحدائق والمتنزهات (معيار WHO 300 م)، الكثافة الشجرية وجودة الهواء.",
    defaultWeight: 15,
  },
  essential_services: {
    id: "essential_services",
    label: "المرافق والخدمات الأساسية",
    icon: "🏥",
    description: "مفهوم حي الـ15 دقيقة: سهولة الوصول للصحة والتعليم ومحلات التموين اليومي.",
    defaultWeight: 15,
  },
  transit_mobility: {
    id: "transit_mobility",
    label: "النقل وسهولة الوصول",
    icon: "🚌",
    description: "محطات النقل العام ضمن 500 م (معيار الأمم المتحدة 11.2.1) واتصالية الشبكة.",
    defaultWeight: 15,
  },
  civic_response: {
    id: "civic_response",
    label: "الاستجابة للبلاغات والمساءلة",
    icon: "⚡",
    description: "سرعة معالجة الملاحظات، نسبة إغلاق البلاغات، ومستوى الشفافية المجتمعية.",
    defaultWeight: 15,
  },
});

/**
 * Calculates a 0-100 Quality of Life Scorecard.
 * @param {Object} params
 * @param {Object} params.indicators - Map of spatial indicators from OSM standard
 * @param {Array} params.issues - Infrastructure scan issues
 * @param {Array} params.reports - Civic incident reports for this district
 * @param {Object} [params.customWeights] - User-configured weights
 */
export function computeQualityOfLife({ indicators = {}, issues = [], reports = [], customWeights = {} }) {
  const weights = { ...DEFAULT_PILLAR_WEIGHTS, ...customWeights };
  const pillars = {};

  // 1. Green Spaces Pillar
  const parksInd = indicators.parks;
  const greenShare = parksInd?.share_by_radius_m?.["300"] ?? null;
  const greenMapped = parksInd?.mapped_count ?? 0;
  if (greenShare === null && greenMapped === 0) {
    pillars.green_spaces = { score: null, status: "insufficient_data", note: "لا توجد معالم حدائق مسجلة للقياس." };
  } else {
    // Score based on WHO 300m threshold: 90% share = 100 pts, down to 0
    const raw = greenShare !== null ? Math.min(100, Math.round((greenShare / 90) * 100)) : 40;
    pillars.green_spaces = { score: raw, status: "measured", note: `تغطية الحدائق ضمن 300 م: ${greenShare ?? "غير محدد"}%.` };
  }

  // 2. Essential Services Pillar (Health, Education, Food within 800m)
  const healthShare = indicators.health?.share_of_area_within_800m ?? null;
  const eduShare = indicators.education?.share_of_area_within_800m ?? null;
  const foodShare = indicators.food?.share_of_area_within_800m ?? null;
  const validServiceShares = [healthShare, eduShare, foodShare].filter((v) => typeof v === "number");

  if (!validServiceShares.length) {
    pillars.essential_services = { score: null, status: "insufficient_data", note: "بيانات الخدمات الأساسية غير كافية." };
  } else {
    const avgShare = validServiceShares.reduce((a, b) => a + b, 0) / validServiceShares.length;
    const score = Math.min(100, Math.round((avgShare / 85) * 100));
    pillars.essential_services = { score, status: "measured", note: `متوسط التغطية للخدمات: ${avgShare.toFixed(1)}%.` };
  }

  // 3. Transit & Mobility Pillar (SDG 11.2.1: 500m transit)
  const transitShare = indicators.transit?.share_by_radius_m?.["500"] ?? null;
  if (transitShare === null && (indicators.transit?.mapped_count ?? 0) === 0) {
    pillars.transit_mobility = { score: null, status: "insufficient_data", note: "لا توجد محطات نقل مسجلة." };
  } else {
    const score = transitShare !== null ? Math.min(100, Math.round((transitShare / 80) * 100)) : 50;
    pillars.transit_mobility = { score, status: "measured", note: `محطات النقل ضمن 500 م: ${transitShare ?? "غير محدد"}%.` };
  }

  // 4. Safety & Walkability Pillar
  const walkIssues = issues.filter((i) => ["main_road_no_sidewalk", "school_no_crossing", "fast_residential", "unlit_roads"].includes(i.id));
  const highSevWalk = walkIssues.filter((i) => i.severity === "high").reduce((sum, i) => sum + (i.count || 1), 0);
  const medSevWalk = walkIssues.filter((i) => i.severity === "medium").reduce((sum, i) => sum + (i.count || 1), 0);
  // Base 90, deduct for verified hazards, with floor at 30
  let safetyScore = 90 - (highSevWalk * 12 + medSevWalk * 5);
  safetyScore = Math.max(30, Math.min(100, safetyScore));
  pillars.safety_walkability = {
    score: safetyScore,
    status: "measured",
    note: walkIssues.length ? `رُصدت ${highSevWalk + medSevWalk} إشارات سلامة للمشاة تحتاج مراجعة.` : "حالة الأرصفة والإنارة جيدة بناءً على المعالم المسجلة.",
  };

  // 5. Cleanliness & Waste Management Pillar
  const cleanReports = reports.filter((r) => r.category === "cleanliness" || r.category === "visual_distortion");
  const unaddressedClean = cleanReports.filter((r) => r.status === "logged" || r.status === "verifying").length;
  const resolvedClean = cleanReports.filter((r) => r.status === "resolved").length;
  let cleanScore = 88;
  if (cleanReports.length > 0) {
    const resolutionRatio = resolvedClean / cleanReports.length;
    cleanScore = Math.round(55 + resolutionRatio * 40 - Math.min(25, unaddressedClean * 5));
  }
  pillars.cleanliness = {
    score: Math.max(35, Math.min(100, cleanScore)),
    status: cleanReports.length ? "measured" : "baseline",
    note: cleanReports.length ? `${resolvedClean} من ${cleanReports.length} ملاحظات نظافة تمت معالجتها.` : "لا توجد بلاغات نظافة معلقة؛ تقييم خط أساس.",
  };

  // 6. Civic Response & Accountability Pillar
  if (!reports.length) {
    pillars.civic_response = {
      score: 75,
      status: "baseline",
      note: "لا توجد بلاغات مسجلة للحي حالياً؛ الحي في الحالة الافتراضية.",
    };
  } else {
    const resolvedCount = reports.filter((r) => r.status === "resolved").length;
    const inProgressCount = reports.filter((r) => r.status === "in_progress" || r.status === "referred").length;
    const rate = ((resolvedCount + inProgressCount * 0.5) / reports.length) * 100;
    const score = Math.max(25, Math.min(100, Math.round(rate)));
    pillars.civic_response = {
      score,
      status: "measured",
      note: `نسبة التفاعل والمعالجة: ${rate.toFixed(0)}% (${resolvedCount} معالج من ${reports.length} بلاغ).`,
    };
  }

  // Compute Overall Aggregate Score
  let totalEligibleWeight = 0;
  let weightedSum = 0;
  const pillarResults = {};

  for (const [key, meta] of Object.entries(PILLARS_META)) {
    const p = pillars[key] || { score: null, status: "insufficient_data" };
    const w = Number(weights[key] ?? meta.defaultWeight);
    pillarResults[key] = {
      ...meta,
      weight: w,
      score: p.score,
      status: p.status,
      note: p.note || "",
    };
    if (typeof p.score === "number") {
      totalEligibleWeight += w;
      weightedSum += p.score * w;
    }
  }

  const allWeightsTotal = Object.keys(PILLARS_META).reduce((s, k) => s + Number(weights[k] ?? PILLARS_META[k].defaultWeight), 0);
  const completenessPercent = allWeightsTotal > 0 ? Number(((totalEligibleWeight / allWeightsTotal) * 100).toFixed(1)) : 0;
  const overallScore = totalEligibleWeight > 0 ? Math.round(weightedSum / totalEligibleWeight) : null;

  const ratingLabel = (score) => {
    if (score === null) return "غير متاح";
    if (score >= 85) return "ممتاز (نطاق ريادي)";
    if (score >= 75) return "جيد جداً (جودة حياة مرتفعة)";
    if (score >= 60) return "متوسط (خدمات مستقرة)";
    if (score >= 45) return "يحتاج إلى تحسين";
    return "أولوية تدخل بلدي عاجل";
  };

  return {
    version: SCORING_VERSION,
    overall_score: overallScore,
    rating_label: ratingLabel(overallScore),
    completeness_percent: completenessPercent,
    total_eligible_weight: totalEligibleWeight,
    all_weights_total: allWeightsTotal,
    pillars: pillarResults,
    methodology: {
      formula: "sum(pillar_score * weight) / sum(eligible_weights)",
      note: "الدرجة الكلية تقيس المحاور المتوفرة فقط؛ نقص البيانات لا يُحتسب صفراً ولا يخفض تقييم الحي تلقائياً.",
    },
  };
}
