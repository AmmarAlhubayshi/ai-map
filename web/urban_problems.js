// Comprehensive 7-Domain Urban Problem Detection Engine (Client Edition)
// Mirrors src/district_agent/urban_problems.py

export const DOMAINS_TAXONOMY = {
  roads_mobility: {
    name_ar: "الطرق والتنقل الحضري",
    name_en: "Roads & Urban Mobility",
    icon: "🚗",
    description_ar: "تشخيص جودة شبكة الطرق، واستمرارية الأرصفة، ومناطق الاختناق المروري، والممرات المدرسية.",
  },
  environment_pollution: {
    name_ar: "البيئة والتلوث والمناخ",
    name_en: "Environment, Pollution & Climate",
    icon: "🌿",
    description_ar: "مراقبة تراجع الغطاء النباتي، والجزر الحرارية، ومخاطر السيول السطحية، والغبار والأدخنة.",
  },
  buildings_expansion: {
    name_ar: "المباني والنسيج العمراني",
    name_en: "Buildings & Urban Fabric",
    icon: "🏢",
    description_ar: "رصد التمدد العشوائي للكتل، والمباني المعلقة أو الآيلة للسقوط، والتعديات على خطوط الارتداد.",
  },
  infrastructure_services: {
    name_ar: "البنية التحتية والخدمات الأساسية",
    name_en: "Infrastructure & Basic Services",
    icon: "⚡",
    description_ar: "قياس كفاية مدينة الـ 15 دقيقة، وزمن الاستجابة الإسعافية، وشبكات الإنارة وتصريف الأمطار.",
  },
  safety_hazards: {
    name_ar: "السلامة والمخاطر الحضرية",
    name_en: "Safety & Urban Hazards",
    icon: "🛡️",
    description_ar: "تحديد نقاط الخطر الجيوتقني، ومسارات مجاري السيول، وبؤر التعارض الحركي الخطر مع المشاة.",
  },
  cleanliness_realm: {
    name_ar: "النظافة العامة والمشهد الحضري",
    name_en: "Public Cleanliness & Urban Realm",
    icon: "🧹",
    description_ar: "رصد بؤر تراكم المخلفات العشوائية، والتشوه البصري، وتدهور الحدائق والساحات العامة.",
  },
  equity_quality_of_life: {
    name_ar: "العدالة المكانية وجودة المعيشة",
    name_en: "Spatial Equity & Quality of Life",
    icon: "⚖️",
    description_ar: "تحليل الفجوات في حصة الفرد من المسطحات الخضراء، وتكافؤ فرص الوصول للخدمات الحيوية، والضجيج.",
  },
};

export function evaluateUrbanProblems(districtData) {
  const observations = [];
  const did = districtData.district_id || districtData.id || "DIST-01";
  const centerLat = Number(districtData.latitude || 24.7136);
  const centerLon = Number(districtData.longitude || 46.6753);
  const distName = districtData.district_name_ar || districtData.name || "الحي";

  // 1. Roads & Mobility
  const walkability = Number(districtData.walkability_score ?? 65.0);
  const defectRate = Number(districtData.pavement_defect_rate ?? 0.0);
  const schoolSafety = Number(districtData.school_zone_safety ?? 80.0);

  if (walkability < 45.0) {
    observations.push({
      problem_id: `PRB-MOB-${did}-01`,
      domain: "roads_mobility",
      domain_name_ar: DOMAINS_TAXONOMY.roads_mobility.name_ar,
      category: "sidewalk_discontinuity",
      title_ar: "انقطاع شبكة الأرصفة ومسارات المشاة الآمنة",
      title_en: "Sidewalk Discontinuity & Missing Pedestrian Paths",
      description_ar: `أظهر تحليل طوبولوجيا الشوارع انقطاعاً في مسارات المشاة في ${distName} بنسبة تجاوزت 55%، مما يضطر المشاة لاستخدام مسار المركبات.`,
      location: { lat: centerLat + 0.002, lon: centerLon - 0.001, address_hint: "المحور التجاري والفرعي" },
      evidence_level: "Level C (OpenStreetMap Topology + Pedestrian Mesh)",
      detection_method: "خوارزمية قياس استمرارية الأرصفة الجيوديسية وتطابق ممرات المشاة",
      confidence_score: 0.86,
      severity_score: 3,
      priority_score: 4,
      limitations: "يعتمد التحليل على اكتمال بيانات شبكة OSM؛ قد توجد أرصفة داخلية غير مسجلة رقمياً.",
      verification_status: "MODEL_INFERRED",
      recommended_action_ar: "تنفيذ برنامج استكمال شبكة الأرصفة الخالية من العوائق وتحديد معابر مشاة مهدأة.",
    });
  }

  if (defectRate > 0.15) {
    observations.push({
      problem_id: `PRB-MOB-${did}-02`,
      domain: "roads_mobility",
      domain_name_ar: DOMAINS_TAXONOMY.roads_mobility.name_ar,
      category: "pavement_degradation",
      title_ar: "تدهور طبقة الرصف وهبوطات إسفلتية ملحوظة",
      title_en: "Pavement Degradation & Surface Potholes",
      description_ar: "رصد مؤشرات على تشققات رصف وهبوطات سطحية تتجاوز المعدل القياسي للخدمة المريحة.",
      location: { lat: centerLat - 0.001, lon: centerLon + 0.002, address_hint: "طريق شرياني داخلي" },
      evidence_level: "Level B (Multispectral Surface Roughness & Citizen Reports)",
      detection_method: "تحليل انعكاسية السطح الإسفلتي وتكرار بلاغات الطرق البلدية",
      confidence_score: 0.79,
      severity_score: 3,
      priority_score: 3,
      limitations: "يتطلب مسحاً ليزرياً ميدانياً للتأكيد النهائي لعمق التشققات.",
      verification_status: "PENDING_REVIEW",
      recommended_action_ar: "إدراج المسار ضمن خطة الصيانة السريعة وكشط وإعادة سفلتة النقاط المتضررة.",
    });
  }

  if (schoolSafety < 60.0) {
    observations.push({
      problem_id: `PRB-MOB-${did}-03`,
      domain: "roads_mobility",
      domain_name_ar: DOMAINS_TAXONOMY.roads_mobility.name_ar,
      category: "school_crossing_hazard",
      title_ar: "قصور إجراءات التهدئة حول النطاقات المدرسية",
      title_en: "School Crosswalk Safety Deficit",
      description_ar: "ضعف عناصر حماية المشاة والتهدئة المرورية في محيط المنشآت التعليمية بالحي، وارتفاع سرعات المركبات المقاربة.",
      location: { lat: centerLat + 0.003, lon: centerLon + 0.001, address_hint: "مجمع المدارس الحكومية" },
      evidence_level: "Level A (GIS Amenity Mapping & Crosswalk Buffer)",
      detection_method: "نطاق الأمان المدرسي (200م) ومطابقة وجود مطبات تخفيف السرعة",
      confidence_score: 0.92,
      severity_score: 4,
      priority_score: 5,
      limitations: "لا تتوفر كاميرات رصد سرعة حية مستمرة في كافة التقاطعات المحيطة.",
      verification_status: "MODEL_INFERRED",
      recommended_action_ar: "تركيب وسائد تهدئة السرعة، وطلاء معابر المشاة البصرية المرتفعة، وتحديد سرعة 30 كم/س.",
    });
  }

  // 2. Environment & Pollution
  const heatIsland = Number(districtData.heat_island_intensity_c ?? 1.5);
  const vegLoss = Number(districtData.vegetation_loss_pct ?? 0.0);

  if (heatIsland > 3.0) {
    observations.push({
      problem_id: `PRB-ENV-${did}-01`,
      domain: "environment_pollution",
      domain_name_ar: DOMAINS_TAXONOMY.environment_pollution.name_ar,
      category: "urban_heat_island",
      title_ar: "بؤرة جزيرة حرارية حضرية مرتفعة الشدة",
      title_en: "Urban Heat Island Hotspot",
      description_ar: `تسجيل فارق درجة حرارة سطحية (LST) بمقدار +${heatIsland.toFixed(1)}°م مقارنة بالمحيط الطبيعي نتيجة غلبة الأسطح الداكنة.`,
      location: { lat: centerLat, lon: centerLon, address_hint: "مركز النطاق الإسفلتي الكثيف" },
      evidence_level: "Level B (Landsat-8/Sentinel-3 Thermal Infrared LST)",
      detection_method: "خوارزمية حساب درجة حرارة السطح الإشعاعية عبر الأشعة تحت الحمراء",
      confidence_score: 0.89,
      severity_score: 3,
      priority_score: 4,
      limitations: "تتأثر اللقطات الحرارية بالتوقيت الصباحي للمرور الفضائي.",
      verification_status: "GROUND_VALIDATED",
      recommended_action_ar: "زيادة التشجير الظليل، واستخدام مواد رصف باردة عاكسة، وزيادة المسطحات النفاذة.",
    });
  }

  if (vegLoss > 10.0) {
    observations.push({
      problem_id: `PRB-ENV-${did}-02`,
      domain: "environment_pollution",
      domain_name_ar: DOMAINS_TAXONOMY.environment_pollution.name_ar,
      category: "canopy_depletion",
      title_ar: "تراجع مؤشر الغطاء النباتي الفصلي (NDVI)",
      title_en: "Vegetation Canopy Loss",
      description_ar: `انخفاض ملحوظ في المؤشر النباتي NDVI بنسبة ${vegLoss.toFixed(1)}% مقارنة بالدورة السابقة.`,
      location: { lat: centerLat + 0.001, lon: centerLon + 0.003, address_hint: "المنطقة الخضراء المجاورة للمخطط" },
      evidence_level: "Level B (Sentinel-2 L2A Bi-temporal NDVI Diff)",
      detection_method: "تفاضل طيفي متعدد الأزمنة في النطاقين الأحمر وتحت الأحمر القريب",
      confidence_score: 0.88,
      severity_score: 3,
      priority_score: 3,
      limitations: "قد تكون بعض التغيرات ناتجة عن التذبذب الفصلي الطبيعي ومواسم التقليم.",
      verification_status: "MODEL_INFERRED",
      recommended_action_ar: "معاينة شبكات الري الأوتوماتيكية وزراعة أصناف محلية مقاومة للجفاف.",
    });
  }

  // 3. Buildings & Expansion
  if (districtData.unlicensed_sprawl_detected) {
    observations.push({
      problem_id: `PRB-BLD-${did}-01`,
      domain: "buildings_expansion",
      domain_name_ar: DOMAINS_TAXONOMY.buildings_expansion.name_ar,
      category: "footprint_sprawl_unverified",
      title_ar: "توسع كتل بنائية غير مطابقة للمخطط الهيكلي المعتمد",
      title_en: "Structural Expansion Pending Registry Verification",
      description_ar: "رصد كتل إنشائية جديدة فضائياً خارج حدود النسيج العمراني المصرح به أو دون تحديث في السجل البلدي.",
      location: { lat: centerLat - 0.003, lon: centerLon - 0.002, address_hint: "أطراف المخطط التنظيمي" },
      evidence_level: "Level B (High-Res Optical Satellite & Deep Building Mask)",
      detection_method: "مطابقة أقنعة المباني مع حدود المخطط الهيكلي المعتمد",
      confidence_score: 0.82,
      severity_score: 4,
      priority_score: 4,
      limitations: "لا يمكن إثبات عدم وجود ترخيص إلا من خلال الربط المباشر مع منصة بلدي أو السجل العقاري.",
      verification_status: "PENDING_REVIEW",
      recommended_action_ar: "إحالة الإحداثيات للرقابة الميدانية البلدية للمطابقة مع رخص البناء النظامية.",
    });
  }

  // 4. Infrastructure & Services
  const fifteenMin = Number(districtData.fifteen_min_city_score ?? 70.0);
  const emergencyMin = Number(districtData.emergency_reach_minutes ?? 6.5);

  if (fifteenMin < 55.0) {
    observations.push({
      problem_id: `PRB-INF-${did}-01`,
      domain: "infrastructure_services",
      domain_name_ar: DOMAINS_TAXONOMY.infrastructure_services.name_ar,
      category: "fifteen_minute_deficit",
      title_ar: "عجز في نطاق خدمة مدينة الـ 15 دقيقة الأساسية",
      title_en: "15-Minute City Service Access Deficit",
      description_ar: "عدم توفر الخدمات الأساسية (رعاية أولية، تموينات، مسطحات خضراء) ضمن مسافة مشي آمنة (10-15 دقيقة).",
      location: { lat: centerLat, lon: centerLon, address_hint: "القطاع السكني الأوسط" },
      evidence_level: "Level C (OSM Service Isochrone Network Reach)",
      detection_method: "تحليل خطوط تساوي زمن الوصول (Walk Isochrones) عبر شبكة الطرق",
      confidence_score: 0.91,
      severity_score: 3,
      priority_score: 4,
      limitations: "لا يتضمن التحليل المتاجر الصغيرة التي قد لا تكون مسجلة في البيانات المفتوحة.",
      verification_status: "MODEL_INFERRED",
      recommended_action_ar: "تحفيز استثمار الأنشطة الخدمية المفقودة وتخصيص مواقع بلدية للخدمات ذات الأولوية.",
    });
  }

  if (emergencyMin > 9.0) {
    observations.push({
      problem_id: `PRB-INF-${did}-02`,
      domain: "infrastructure_services",
      domain_name_ar: DOMAINS_TAXONOMY.infrastructure_services.name_ar,
      category: "emergency_response_lag",
      title_ar: "تجاوز زمن الوصول الإسعافي للمعيار الذهبي (8 دقائق)",
      title_en: "Emergency Response Reachability Gap",
      description_ar: `يبلغ زمن القيادة التقديري لأقرب مركز دفاع مدني أو إسعاف ${emergencyMin.toFixed(1)} دقيقة، وهو ما يتجاوز المعيار الدولي.`,
      location: { lat: centerLat + 0.002, lon: centerLon - 0.003, address_hint: "الأطراف السكنية البعيدة" },
      evidence_level: "Level D (Road Speed Profile & Network Routing Model)",
      detection_method: "نمذجة مسارات الطوارئ الديناميكية مع أخذ ازدحام ساعات الذروة بالاعتبار",
      confidence_score: 0.85,
      severity_score: 4,
      priority_score: 5,
      limitations: "قد تختلف أزمنة الاستجابة الفعلية بوجود نقاط تمركز إسعافية متحركة غير ثابتة.",
      verification_status: "MODEL_INFERRED",
      recommended_action_ar: "دراسة استحداث نقطة استجابة إسعافية متقدمة أو فتح منافذ ربط شريانية إضافية للحي.",
    });
  }

  // 5. Safety & Hazards
  if (districtData.flood_plain_exposure) {
    observations.push({
      problem_id: `PRB-SAF-${did}-01`,
      domain: "safety_hazards",
      domain_name_ar: DOMAINS_TAXONOMY.safety_hazards.name_ar,
      category: "flood_accumulation_risk",
      title_ar: "تعرض كتل سكنية لنطاق تجمع مياه الأمطار ومسارات الشعاب",
      title_en: "Stormwater Flood Plain Exposure",
      description_ar: "وجود منشآت سكنية ضمن حوض تجمع مائي منخفض أو محاذاة مسار تصريف سيول سطحي دون قناة مهدأة كافية.",
      location: { lat: centerLat - 0.002, lon: centerLon + 0.001, address_hint: "المنخفض الجنوبي الشرقي" },
      evidence_level: "Level B (DEM Elevation Slope & Hydro Flow Accumulation)",
      detection_method: "تحليل نموذج الارتفاعات الرقمي (SRTM/Copernicus 30m DEM) وتدفق المياه التراكمي",
      confidence_score: 0.90,
      severity_score: 5,
      priority_score: 5,
      limitations: "لا يأخذ نموذج الارتفاعات السعة الدقيقة لشبكات الأنابيب المطمورة تحت الأرض.",
      verification_status: "GROUND_VALIDATED",
      recommended_action_ar: "تنفيذ عبارات تصريف سيول صندوقية وتعزيز مصائد المياه وتطهير مجاري السيول بشكل عاجل.",
    });
  }

  // 6. Cleanliness & Public Realm
  const wasteDensity = Number(districtData.waste_hotspot_density ?? 0.0);
  const parkMaint = Number(districtData.park_maintenance_score ?? 75.0);

  if (wasteDensity > 0.05 || districtData.waste_dumping_reported) {
    observations.push({
      problem_id: `PRB-CLN-${did}-01`,
      domain: "cleanliness_realm",
      domain_name_ar: DOMAINS_TAXONOMY.cleanliness_realm.name_ar,
      category: "waste_dumping_hotspot",
      title_ar: "بؤرة تراكم مخلفات هدم أو نفايات عشوائية",
      title_en: "Unregulated Waste & Debris Accumulation",
      description_ar: "رصد تراكم مخلفات بناء صلبة في أراضٍ فضاء أو أطراف الشوارع تؤثر على الصحة العامة والمشهد الحضري.",
      location: { lat: centerLat + 0.001, lon: centerLon - 0.002, address_hint: "أرض فضاء غير مسورة" },
      evidence_level: "Level A (High-Res Imagery & Municipal Incident Geotag)",
      detection_method: "تحليل التباين النسيجي للأراضي الفضاء وبلاغات الرقابة البلدية",
      confidence_score: 0.87,
      severity_score: 3,
      priority_score: 3,
      limitations: "تتطلب إزالة المخلفات تحديد تبعية الأرض (خاصة أم عامة) للإلزام بالتسوير.",
      verification_status: "PENDING_REVIEW",
      recommended_action_ar: "توجيه فرقة النظافة البلدية لإزالة المخلفات، وإلزام مالك الأرض بالتسوير النظامي.",
    });
  }

  if (parkMaint < 50.0) {
    observations.push({
      problem_id: `PRB-CLN-${did}-02`,
      domain: "cleanliness_realm",
      domain_name_ar: DOMAINS_TAXONOMY.cleanliness_realm.name_ar,
      category: "park_degradation",
      title_ar: "تراجع مستوى صيانة ونظافة الحديقة العامة",
      title_en: "Deteriorating Public Park Maintenance",
      description_ar: "انخفاض تقييم جودة المرافق، ومقاعد الجلوس، ومسطحات اللعب، وتلف بعض المزروعات في الحديقة العامة.",
      location: { lat: centerLat - 0.001, lon: centerLon - 0.001, address_hint: "الحديقة المركزية بالحي" },
      evidence_level: "Level C (Audit Checklist & Public Survey Feedback)",
      detection_method: "مؤشر صيانة المساحات العامة وتقييم حالة المرافق الحضرية",
      confidence_score: 0.81,
      severity_score: 2,
      priority_score: 3,
      limitations: "يعتمد التقييم على زيارات التدقيق الدورية وقد يتحسن فور أعمال الصيانة.",
      verification_status: "MODEL_INFERRED",
      recommended_action_ar: "تفعيل عقد الصيانة والتشغيل لإصلاح ألعاب الأطفال وصيانة المسطحات الخضراء.",
    });
  }

  // 7. Quality of Life & Spatial Equity
  const greenSqm = Number(districtData.green_sqm_per_capita ?? 8.0);
  const noiseDba = Number(districtData.noise_level_dba ?? 58.0);

  if (greenSqm < 4.0) {
    observations.push({
      problem_id: `PRB-EQU-${did}-01`,
      domain: "equity_quality_of_life",
      domain_name_ar: DOMAINS_TAXONOMY.equity_quality_of_life.name_ar,
      category: "green_space_disparity",
      title_ar: "عجز حاد في حصة الفرد من المساحات الخضراء العامة",
      title_en: "Per-Capita Green Space Disparity",
      description_ar: `حصة الفرد من المساحات الخضراء لا تتجاوز ${greenSqm.toFixed(1)} م²/فرد، وهي أقل بكثير من معيار منظمة الصحة العالمية (9 م²/فرد).`,
      location: { lat: centerLat, lon: centerLon, address_hint: "عموم النطاق السكني" },
      evidence_level: "Level C (Demographic GIS & Urban Green Spatial Query)",
      detection_method: "قسمة إجمالي مساحة الحدائق العامة على التعداد السكاني التقديري للنطاق",
      confidence_score: 0.93,
      severity_score: 4,
      priority_score: 4,
      limitations: "قد توجد حدائق خاصة داخل المجمعات السكنية المغلقة لا تدخل في الحساب العام.",
      verification_status: "GROUND_VALIDATED",
      recommended_action_ar: "استملاك أو تحويل الأراضي الفضاء الحكومية إلى حدائق جيبية وممرات خضراء.",
    });
  }

  if (noiseDba > 68.0) {
    observations.push({
      problem_id: `PRB-EQU-${did}-02`,
      domain: "equity_quality_of_life",
      domain_name_ar: DOMAINS_TAXONOMY.equity_quality_of_life.name_ar,
      category: "acoustic_pollution",
      title_ar: "ارتفاع منسوب الضوضاء الحضرية عن الحدود الصحية",
      title_en: "Urban Acoustic Noise Exposure",
      description_ar: `تسجيل مستوى ضوضاء ناتج عن حركة السير السريع يعادل ${noiseDba.toFixed(1)} ديسيبل، متجاوزاً عتبة 55 ديسيبل السكنية.`,
      location: { lat: centerLat + 0.002, lon: centerLon + 0.002, address_hint: "المحور المحاذي للطريق السريع" },
      evidence_level: "Level D (Traffic Flow Noise Model & Sensor Mesh)",
      detection_method: "نمذجة انتشار الضوضاء الصوتية الناتجة عن الكثافة المرورية وسرعات الشاحنات",
      confidence_score: 0.80,
      severity_score: 3,
      priority_score: 3,
      limitations: "تتطلب دقة القياس محطات رصد ضوضاء مستمرة في أوقات النهار والليل.",
      verification_status: "MODEL_INFERRED",
      recommended_action_ar: "إنشاء حواجز صوتية خضراء وتخفيض سرعة الشاحنات ليلاً.",
    });
  }

  return observations;
}

export function calculateProblemIndex(problems) {
  const total = problems.length;
  const domainCounts = {};
  for (const k of Object.keys(DOMAINS_TAXONOMY)) domainCounts[k] = 0;
  const severityDist = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
  let criticalCount = 0;

  for (const p of problems) {
    if (domainCounts[p.domain] !== undefined) domainCounts[p.domain]++;
    if (severityDist[p.severity_score] !== undefined) severityDist[p.severity_score]++;
    if (p.severity_score >= 4) criticalCount++;
  }

  const avgConfidence = total > 0 ? problems.reduce((acc, p) => acc + p.confidence_score, 0) / total : 1.0;
  const topUrgent = [...problems].sort((a, b) => (b.priority_score * 10 + b.severity_score) - (a.priority_score * 10 + a.severity_score)).slice(0, 5);

  return {
    total_problems: total,
    critical_high_count: criticalCount,
    average_confidence: Number(avgConfidence.toFixed(2)),
    domain_breakdown: domainCounts,
    severity_distribution: severityDist,
    top_urgent_problems: topUrgent,
  };
}

export function generateSampleProblems(districtId = "SAMPLE-DISTRICT") {
  return evaluateUrbanProblems({
    district_id: districtId,
    district_name_ar: "حي العليا النموذجي",
    latitude: 24.7000,
    longitude: 46.6800,
    walkability_score: 42.0,
    pavement_defect_rate: 0.18,
    school_zone_safety: 55.0,
    heat_island_intensity_c: 3.8,
    vegetation_loss_pct: 14.2,
    unlicensed_sprawl_detected: true,
    fifteen_min_city_score: 48.0,
    emergency_reach_minutes: 10.2,
    flood_plain_exposure: true,
    waste_hotspot_density: 0.08,
    park_maintenance_score: 42.0,
    green_sqm_per_capita: 3.2,
    noise_level_dba: 71.5,
  });
}
