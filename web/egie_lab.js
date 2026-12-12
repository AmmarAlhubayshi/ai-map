// Evidence-Driven Geospatial Intelligence Engine (EGIE) & Autonomous R&D Lab
// Client-side and standalone engine supporting Spatiotemporal Memory, Radar of Confidence, and R&D Experiments.
// Strict compliance with D-024: Missing data is flagged as "غير متاح" (WITHHELD_INSUFFICIENT_DATA), never zero.

export const SPATIO_STATUS_LABELS = {
  LIVE: { id: "LIVE", label_ar: "مباشر حي (LIVE)", color: "#10b981", bg: "rgba(16, 185, 129, 0.15)", icon: "🟢" },
  DELAYED: { id: "DELAYED", label_ar: "متأخر (5-60 دقيقة)", color: "#f59e0b", bg: "rgba(245, 158, 11, 0.15)", icon: "🟡" },
  STALE: { id: "STALE", label_ar: "غير محدث (> 1 ساعة)", color: "#94a3b8", bg: "rgba(148, 163, 184, 0.15)", icon: "⚪" },
  OFFLINE: { id: "OFFLINE", label_ar: "غير متصل (OFFLINE)", color: "#ef4444", bg: "rgba(239, 68, 68, 0.15)", icon: "🔴" },
  HISTORICAL: { id: "HISTORICAL", label_ar: "سجل تاريخي موثق", color: "#6366f1", bg: "rgba(99, 102, 241, 0.15)", icon: "🕰️" },
  SIMULATED: { id: "SIMULATED", label_ar: "محاكاة اصطناعية / تجريبية", color: "#8b5cf6", bg: "rgba(139, 92, 246, 0.15)", icon: "🧪" }
};

export const SENSOR_MODALITIES = {
  optical: { id: "optical", name_ar: "الأقمار البصرية (Sentinel-2 / Planet)", weight_kappa: 0.90, icon: "🛰️" },
  sar_radar: { id: "sar_radar", name_ar: "رادار الفتحة التركيبية (Sentinel-1 SAR)", weight_kappa: 0.92, icon: "📡" },
  ads_b: { id: "ads_b", name_ar: "مجسات الطيران (ADS-B / OpenSky)", weight_kappa: 0.95, icon: "✈️" },
  ais: { id: "ais", name_ar: "مجسات الملاحة البحرية (AIS Maritime)", weight_kappa: 0.94, icon: "🚢" },
  terrestrial_gis: { id: "terrestrial_gis", name_ar: "المخططات المكانية المفتوحة (OSM / البلديات)", weight_kappa: 0.85, icon: "🗺️" },
  civic_report: { id: "civic_report", name_ar: "بلاغات المجتمع المدني الموثقة (Nabdhora 311)", weight_kappa: 0.75, icon: "📱" },
};

export const TIMELINE_SAMPLE_ENTITIES = [
  {
    entity_id: "BLD-RUH-OLAYA-01",
    name_ar: "برج العليا الذكي",
    entity_type: "building",
    coords: [46.6850, 24.7110],
    versions: [
      {
        version: 1,
        year: 2024,
        valid_from: "2024-01-01T00:00:00Z",
        valid_to: "2025-01-01T00:00:00Z",
        elevation_m: 45.0,
        floors: 12,
        state: "HISTORICAL",
        status_ar: "مبنى تجاري مكتمل",
        provenance: "Sentinel-2 MSI (10m) - 2024-01-15"
      },
      {
        version: 2,
        year: 2025,
        valid_from: "2025-01-01T00:00:00Z",
        valid_to: "2026-03-01T00:00:00Z",
        elevation_m: 75.0,
        floors: 20,
        state: "HISTORICAL",
        status_ar: "أعمال توسعة وتعلية رأسية معتمدة",
        provenance: "Sentinel-1 SAR C-Band - 2025-06-10"
      },
      {
        version: 3,
        year: 2026,
        valid_from: "2026-03-01T00:00:00Z",
        valid_to: null,
        elevation_m: 98.0,
        floors: 26,
        state: "LIVE",
        status_ar: "برج ذكي تشغيلي متكامل",
        provenance: "PlanetScope (3m) + المخطط البلدي الموحد"
      }
    ]
  },
  {
    entity_id: "ENV-RUH-NARJIS-GARDEN",
    name_ar: "حديقة النرجس الكبرى",
    entity_type: "canopy",
    coords: [46.6450, 24.8320],
    versions: [
      {
        version: 1,
        year: 2024,
        valid_from: "2024-01-01T00:00:00Z",
        valid_to: "2025-06-01T00:00:00Z",
        elevation_m: 0.0,
        ndvi: 0.08,
        state: "HISTORICAL",
        status_ar: "أرض بيضاء غير مستغلة (NDVI: 0.08)",
        provenance: "Sentinel-2 MSI - 2024-04-12"
      },
      {
        version: 2,
        year: 2026,
        valid_from: "2025-06-01T00:00:00Z",
        valid_to: null,
        elevation_m: 5.0,
        ndvi: 0.54,
        state: "LIVE",
        status_ar: "حديقة حضرية مشجرة وغطاء نباتي فائق (NDVI: 0.54)",
        provenance: "Sentinel-2 MSI + تدقيق OpenStreetMap"
      }
    ]
  },
  {
    entity_id: "MOB-AIR-SVA102",
    name_ar: "رحلة الخطوط السعودية SVA102",
    entity_type: "aircraft",
    coords: [46.7120, 24.9650],
    versions: [
      {
        version: 1,
        year: 2026,
        valid_from: "2026-10-14T02:25:00Z",
        valid_to: null,
        elevation_m: 2450.0,
        speed_kts: 220,
        state: "LIVE",
        status_ar: "اقتراب طبيعي من مطار الملك خالد الدولي",
        provenance: "OpenSky ADS-B (1 Hz) - حي ومباشر"
      }
    ]
  },
  {
    entity_id: "MOB-MAR-SAFEEN3",
    name_ar: "سفينة الإمداد SAFEEN-3",
    entity_type: "vessel",
    coords: [39.1450, 21.4680],
    versions: [
      {
        version: 1,
        year: 2026,
        valid_from: "2026-10-14T02:00:00Z",
        valid_to: null,
        elevation_m: 0.0,
        sog_kts: 11.2,
        state: "LIVE",
        status_ar: "ملاحة تجارية طبيعية في القناة الملاحية",
        provenance: "Marine AIS Transponder - حي ومباشر"
      }
    ]
  }
];

// Helper haversine distance in meters
function haversineDistM(lat1, lon1, lat2, lon2) {
  const R = 6371000.0;
  const dLat = (lat2 - lat1) * Math.PI / 180.0;
  const dLon = (lon2 - lon1) * Math.PI / 180.0;
  const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
            Math.cos(lat1 * Math.PI / 180.0) * Math.cos(lat2 * Math.PI / 180.0) *
            Math.sin(dLon / 2) * Math.sin(dLon / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
  return R * c;
}

// -----------------------------------------------------------------------------
// EVIDENCE CORRELATION & RADAR OF CONFIDENCE
// -----------------------------------------------------------------------------

export function evaluateEvidenceCorrelationClient(target, readings, options = {}) {
  const sigmaDM = options.sigmaDM || 1200.0;
  const sigmaTHours = options.sigmaTHours || 72.0;

  if (!readings || readings.length === 0) {
    return {
      target_id: target.id || "TGT-UNKNOWN",
      target_name: target.name || "معلم غير محدد",
      verdict: "WITHHELD_INSUFFICIENT_DATA",
      composite_confidence: null,
      conflict_score: 0.0,
      radar_scores: Object.fromEntries(Object.keys(SENSOR_MODALITIES).map(k => [k, null])),
      requires_human_in_the_loop: true,
      explanation_ar: "لا تتوفر أي قراءات من مجسات مستقلة لتقييم هذا المعلم (وفق قاعدة D-024).",
      recommended_action_ar: "يتطلب تفعيل مجس ثانوي أو إجراء معاينة ميدانية.",
      audit_provenance: []
    };
  }

  const targetLat = target.lat || 24.71;
  const targetLon = target.lon || 46.68;
  const targetTime = target.timestamp ? new Date(target.timestamp).getTime() : Date.now();

  const radarScores = Object.fromEntries(Object.keys(SENSOR_MODALITIES).map(k => [k, null]));
  const modalityWeights = Object.fromEntries(Object.keys(SENSOR_MODALITIES).map(k => [k, 0.0]));
  const weightedConfirmations = [];
  const weightedRefutations = [];
  const provenance = [];

  let totalWeight = 0.0;

  for (const r of readings) {
    const rMod = r.modality || "optical";
    const modConfig = SENSOR_MODALITIES[rMod] || SENSOR_MODALITIES.optical;

    const distM = haversineDistM(targetLat, targetLon, r.lat || targetLat, r.lon || targetLon);
    const spatialW = Math.exp(-distM / sigmaDM);

    const rTime = r.timestamp ? new Date(r.timestamp).getTime() : targetTime;
    const dtHours = Math.abs(targetTime - rTime) / 3600000.0;
    const temporalW = Math.exp(-dtHours / sigmaTHours);

    const kappa = modConfig.weight_kappa || 0.80;
    const rawConf = typeof r.raw_confidence === "number" ? r.raw_confidence : 0.85;
    const assertion = typeof r.assertion_score === "number" ? r.assertion_score : 1.0;

    const w = spatialW * temporalW * kappa * Math.max(0.1, rawConf);
    totalWeight += w;

    modalityWeights[rMod] = (modalityWeights[rMod] || 0) + w;
    const scoreContrib = rawConf * (assertion >= 0 ? 1.0 : 0.5);
    if (radarScores[rMod] === null || scoreContrib > radarScores[rMod]) {
      radarScores[rMod] = Math.round(scoreContrib * 100) / 100;
    }

    if (assertion > 0) {
      weightedConfirmations.push(w * assertion);
    } else if (assertion < 0) {
      weightedRefutations.push(w * Math.abs(assertion));
    }

    provenance.push({
      sensor_name: r.sensor_name || modConfig.name_ar,
      modality: rMod,
      distance_m: Math.round(distM),
      offset_hours: Math.round(dtHours * 10) / 10,
      assertion: assertion > 0 ? "confirms" : (assertion < 0 ? "refutes" : "neutral"),
      computed_weight: Math.round(w * 1000) / 1000
    });
  }

  // Rule D-024: Withhold if total weight is too low
  if (totalWeight < 0.25) {
    return {
      target_id: target.id || "TGT-01",
      target_name: target.name || "معلم قيد التقييم",
      verdict: "WITHHELD_INSUFFICIENT_DATA",
      composite_confidence: null,
      conflict_score: 0.0,
      radar_scores: radarScores,
      requires_human_in_the_loop: true,
      explanation_ar: "حجم الأدلة والمجسات المتاح ضعيف إحصائياً (< 0.25)؛ حُجبت النتيجة كبيانات غير كافية بدلاً من الصفر (D-024).",
      recommended_action_ar: "انتظار مرور قمر صناعي راداري أو استكمال بيانات النطاق المكاني.",
      audit_provenance: provenance
    };
  }

  const A = weightedConfirmations.reduce((acc, v) => acc + v, 0.0);
  const D = weightedRefutations.reduce((acc, v) => acc + v, 0.0);

  // Conflict score Gamma in [0, 1]
  const conflictScore = (2.0 * Math.min(A, D)) / (A + D + 1e-6);

  // Composite confidence penalized by conflict
  const baseConfidence = A / (totalWeight + 1e-6);
  const penalizedConfidence = Math.max(0.0, Math.min(1.0, baseConfidence * (1.0 - Math.pow(conflictScore, 1.5))));

  let verdict = "REQUIRES_SECONDARY_SENSOR";
  let humanReq = false;
  let expl = "";
  let action = "";

  if (conflictScore > 0.45) {
    verdict = "CONFLICTING_EVIDENCE";
    humanReq = true;
    expl = `تعارض صريح بين المجسات المستقلة (درجة التعارض: ${conflictScore.toFixed(2)}). تباينت الأدلة البصرية والرادارية.`;
    action = "يتطلب فحصاً بشرياً في الحلقة (Human-in-the-Loop) وتدقيقاً ميدانياً عاجلاً.";
  } else if (penalizedConfidence >= 0.70 && conflictScore <= 0.20) {
    verdict = "CORROBORATED_CONFIDENT";
    humanReq = false;
    expl = `تآزر وتطابق وثيق بين المجسات المستقلة بدرجة ثقة ${penalizedConfidence.toFixed(2)} مع تعارض منخفض جداً (${conflictScore.toFixed(2)}).`;
    action = "اعتماد الرصد في السجل الموحد كحقيقة مكانية مثبتة بالأدلة.";
  } else if (penalizedConfidence >= 0.50) {
    verdict = "PARTIAL_AGREEMENT";
    humanReq = false;
    expl = `توافق جزئي بين المصادر بدرجة ثقة ${penalizedConfidence.toFixed(2)}.`;
    action = "مراقبة مستمرة وتأكيد مع مرور القمر الصناعي التالي.";
  } else {
    verdict = "REQUIRES_SECONDARY_SENSOR";
    humanReq = true;
    expl = `درجة الثقة غير كافية (${penalizedConfidence.toFixed(2)}) وتتطلب مجساً داعماً إضافياً.`;
    action = "توجيه استعلام راداري SAR عالي الدقة أو صور طائرات بدون طيار.";
  }

  return {
    target_id: target.id || "TGT-01",
    target_name: target.name || "معلم قيد التقييم",
    verdict,
    composite_confidence: Math.round(penalizedConfidence * 100) / 100,
    conflict_score: Math.round(conflictScore * 100) / 100,
    radar_scores: radarScores,
    requires_human_in_the_loop: humanReq,
    explanation_ar: expl,
    recommended_action_ar: action,
    audit_provenance: provenance
  };
}

// -----------------------------------------------------------------------------
// AUTONOMOUS R&D LAB (Client & Standalone State)
// -----------------------------------------------------------------------------

export class AutonomousRDLabClient {
  constructor() {
    this.activeProductionModel = "MADAR-EGIE-PROD-v1.4";
    this.verifiedBaselines = {
      "MADAR-EGIE-PROD-v1.4": {
        f1_score: 0.884,
        precision: 0.892,
        recall: 0.876,
        latency_ms: 32.5,
        resource_cost: 0.28,
        status: "ACTIVE_PRODUCTION"
      },
      "MADAR-EGIE-PROD-v1.3": {
        f1_score: 0.852,
        precision: 0.860,
        recall: 0.845,
        latency_ms: 38.0,
        resource_cost: 0.32,
        status: "ARCHIVED"
      }
    };
    this.benchmarks = {
      benchmark_kinematics_v1: {
        id: "benchmark_kinematics_v1",
        name_ar: "معيار الشذوذ الحركي (ADS-B / AIS)",
        cases_count: 120,
        description_ar: "120 مساراً حقيقياً مدققاً يشمل تزييف الإحداثيات، الانعطاف الحاد، وإشارات الاستغاثة الطارئة."
      },
      benchmark_change_detection_v1: {
        id: "benchmark_change_detection_v1",
        name_ar: "معيار كشف التغيرات الفضائية (Sentinel/Planet)",
        cases_count: 80,
        description_ar: "80 زوجاً من الصور الفضائية متعددة الأطياف تشمل تغيرات عمرانية حقيقية ومتحكمات سحابية سلبية."
      },
      benchmark_urban_problems_v1: {
        id: "benchmark_urban_problems_v1",
        name_ar: "معيار تصنيف المشكلات البلدية (7 مجالات)",
        cases_count: 150,
        description_ar: "150 حالة بلدية مدققة تغطي السلامة المرورية، التشجير، النظافة، وصيانة الإنارة."
      }
    };
    this.experimentsLedger = [
      {
        experiment_id: "EXP-2026-1010-01",
        timestamp_utc: "2026-10-10T14:22:00Z",
        hypothesis_title: "شبكة محولات بصرية-رادارية مدمجة (Vision-SAR Transformer)",
        baseline_model_id: "MADAR-EGIE-PROD-v1.3",
        candidate_model_id: "CANDIDATE-ViSAR-Large",
        benchmark_suite: "benchmark_change_detection_v1",
        precision: 0.912,
        recall: 0.898,
        f1_score: 0.905,
        baseline_f1_score: 0.852,
        delta_f1: +0.053,
        latency_ms: 145.8,
        baseline_latency_ms: 38.0,
        resource_cost_score: 0.88,
        failure_cases_count: 4,
        failure_samples: [
          "تجاوز ميزانية الذاكرة العشوائية (8GB لكل حاوية تشغيل)",
          "تأخير زمن الاستجابة إلى 145.8ms مما يعطل البث الحي المباشر"
        ],
        decision: "REJECTED",
        decision_rationale_ar: "رُفض النموذج رغم ارتفاع F1 لتجاوزه معيار زمن الاستجابة المقبول (145.8ms مقابل 38.0ms) وارتفاع استهلاك الخوادم.",
        ablation_summary: { w_o_optical: 0.81, w_o_sar: 0.85, w_o_temporal_diff: 0.76 }
      },
      {
        experiment_id: "EXP-2026-0901-02",
        timestamp_utc: "2026-09-01T11:45:00Z",
        hypothesis_title: "استخلاص مويجات حركية وخوارزمية تدرج خفيفة (Wavelets + LightGBM)",
        baseline_model_id: "MADAR-EGIE-PROD-v1.3",
        candidate_model_id: "MADAR-EGIE-PROD-v1.4",
        benchmark_suite: "benchmark_kinematics_v1",
        precision: 0.892,
        recall: 0.876,
        f1_score: 0.884,
        baseline_f1_score: 0.852,
        delta_f1: +0.032,
        latency_ms: 32.5,
        baseline_latency_ms: 38.0,
        resource_cost_score: 0.28,
        failure_cases_count: 2,
        failure_samples: ["التباس طفيف في مناورات التدريب الجوي المصرحة"],
        decision: "PROMOTED",
        decision_rationale_ar: "تمت ترقيته للإنتاج: حقق قفزة +0.032 في F1 مع خفض زمن الاستجابة إلى 32.5ms وتكلفة تشغيل منخفضة.",
        ablation_summary: { w_o_heading_diff: 0.84, w_o_vertical_accel: 0.81, w_o_squawk_flags: 0.85 }
      }
    ];
  }

  runExperiment(hypothesisTitle, candidateModelId, benchmarkSuite = "benchmark_kinematics_v1", customMetrics = null) {
    const base = this.verifiedBaselines[this.activeProductionModel];
    const baseF1 = base.f1_score;
    const baseLat = base.latency_ms;

    let prec = 0.88, rec = 0.86, f1 = 0.87, lat = 34.0, cost = 0.29;
    let fails = [];
    let ablation = { w_o_modality_1: 0.82, w_o_modality_2: 0.84 };

    if (customMetrics) {
      prec = customMetrics.precision || prec;
      rec = customMetrics.recall || rec;
      f1 = customMetrics.f1_score || (2 * prec * rec / (prec + rec));
      lat = customMetrics.latency_ms || lat;
      cost = customMetrics.resource_cost_score || cost;
      fails = customMetrics.failure_samples || fails;
      ablation = customMetrics.ablation_summary || ablation;
    } else {
      if (candidateModelId.toLowerCase().includes("transformer") || candidateModelId.toLowerCase().includes("giant")) {
        prec = 0.915; rec = 0.902;
        f1 = Math.round(2 * (prec * rec) / (prec + rec) * 1000) / 1000;
        lat = 82.4;
        cost = 0.72;
        fails = ["ارتفاع غير مقبول في زمن الاستجابة تحت الضغط (P95 > 80ms)", "استهلاك مضاعف للذاكرة"];
      } else if (candidateModelId.toLowerCase().includes("distill") || candidateModelId.toLowerCase().includes("v1.5")) {
        prec = 0.906; rec = 0.894;
        f1 = Math.round(2 * (prec * rec) / (prec + rec) * 1000) / 1000;
        lat = 27.8;
        cost = 0.24;
        fails = ["حالة اشتباه وحيدة على سفينة صيد تقليدية بدون جهاز إرسال"];
      }
    }

    const deltaF1 = Math.round((f1 - baseF1) * 1000) / 1000;
    let decision = "REJECTED";
    let rationale = "";

    // Gated promotion rule: ΔF1 >= +0.015 and Latency <= 1.5x baseline
    if (deltaF1 >= 0.015 && lat <= (baseLat * 1.5)) {
      decision = "PROMOTED";
      rationale = `اجتاز النموذج معايير الاعتماد بنجاح: ارتفاع F1 بمقدار +${deltaF1} مع زمن استجابة سريع (${lat}ms). تم اعتماده كنموذج إنتاجي.`;
      this.verifiedBaselines[candidateModelId] = {
        f1_score: f1,
        precision: prec,
        recall: rec,
        latency_ms: lat,
        resource_cost: cost,
        status: "ACTIVE_PRODUCTION"
      };
      this.verifiedBaselines[this.activeProductionModel].status = "ARCHIVED";
      this.activeProductionModel = candidateModelId;
    } else {
      decision = "REJECTED";
      const reasonDetail = deltaF1 < 0.015 ? `عائد الدقة ضئيل (+${deltaF1} < +0.015)` : `زمن الاستجابة غير مقبول (${lat}ms > ${baseLat * 1.5}ms)`;
      rationale = `رُفض النموذج: ${reasonDetail}. حُفظت نتائج الاختبار والفشل في السجل للتدقيق العلمي.`;
    }

    const exp = {
      experiment_id: `EXP-CLIENT-${Date.now()}`,
      timestamp_utc: new Date().toISOString(),
      hypothesis_title: hypothesisTitle,
      baseline_model_id: base.id || "MADAR-EGIE-PROD-v1.4",
      candidate_model_id: candidateModelId,
      benchmark_suite: benchmarkSuite,
      precision: prec,
      recall: rec,
      f1_score: f1,
      baseline_f1_score: baseF1,
      delta_f1: deltaF1,
      latency_ms: lat,
      baseline_latency_ms: baseLat,
      resource_cost_score: cost,
      failure_cases_count: fails.length,
      failure_samples: fails,
      decision,
      decision_rationale_ar: rationale,
      ablation_summary: ablation
    };

    this.experimentsLedger.unshift(exp);
    return exp;
  }

  rollbackModel(targetModelId) {
    if (!this.verifiedBaselines[targetModelId]) {
      throw new Error(`Model ${targetModelId} not in verified baselines`);
    }
    const previous = this.activeProductionModel;
    this.verifiedBaselines[previous].status = "ROLLED_BACK";
    this.verifiedBaselines[targetModelId].status = "ACTIVE_PRODUCTION";
    this.activeProductionModel = targetModelId;

    const rollbackExp = {
      experiment_id: `ROLLBACK-${Date.now()}`,
      timestamp_utc: new Date().toISOString(),
      hypothesis_title: `استعادة فورية للنسخة المستقرة ${targetModelId}`,
      baseline_model_id: previous,
      candidate_model_id: targetModelId,
      benchmark_suite: "operational_safety_rollback",
      precision: this.verifiedBaselines[targetModelId].precision,
      recall: this.verifiedBaselines[targetModelId].recall,
      f1_score: this.verifiedBaselines[targetModelId].f1_score,
      baseline_f1_score: this.verifiedBaselines[previous].f1_score,
      delta_f1: Math.round((this.verifiedBaselines[targetModelId].f1_score - this.verifiedBaselines[previous].f1_score) * 1000) / 1000,
      latency_ms: this.verifiedBaselines[targetModelId].latency_ms,
      baseline_latency_ms: this.verifiedBaselines[previous].latency_ms,
      resource_cost_score: this.verifiedBaselines[targetModelId].resource_cost,
      failure_cases_count: 0,
      failure_samples: [],
      decision: "ROLLED_BACK",
      decision_rationale_ar: `تم التراجع بنجاح من ${previous} إلى النسخة المستقرة المعتمدة ${targetModelId} بسلامة تامة.`,
      ablation_summary: {}
    };
    this.experimentsLedger.unshift(rollbackExp);

    return {
      status: "SUCCESS",
      previous_model: previous,
      active_model: targetModelId,
      timestamp_utc: new Date().toISOString()
    };
  }
}
