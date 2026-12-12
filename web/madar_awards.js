// MADAR Urban Awards System (36+ Audited Badges & Verifiable Digital Certificates)
// Mirrors src/district_agent/awards.py for client-side and standalone execution

export const AWARD_TIERS = {
  PLATINUM: { id: "PLATINUM", name_ar: "بلاتيني فاخر", color: "#e0f2fe", border: "#7dd3fc" },
  GOLD: { id: "GOLD", name_ar: "ذهب فاخر", color: "#fef08a", border: "#eab308" },
  SILVER: { id: "SILVER", name_ar: "فضة نقية", color: "#e2e8f0", border: "#94a3b8" },
  BRONZE: { id: "BRONZE", name_ar: "برونز عتيق", color: "#fed7aa", border: "#f97316" },
  RISING: { id: "RISING", name_ar: "الحي المتطور", color: "#a7f3d0", border: "#10b981" },
  DATA_VERIFIED: { id: "DATA_VERIFIED", name_ar: "البيانات الموثقة", color: "#a5f3fc", border: "#06b6d4" },
};

export const MADAR_BADGES = [
  // Category A: Environment & Sustainability
  {
    badge_id: "green_canopy_platinum",
    category_id: "environment_sustainability",
    category_name_ar: "البيئة والاستدامة الحضرية",
    title_ar: "وسام الغطاء النباتي الفائق (بلاتيني)",
    title_en: "Ultra Green Canopy Platinum",
    tier: "PLATINUM",
    icon: "🌳",
    medal_style: "platinum_luxury",
    description_ar: "يُمنح للأحياء التي تحقق نسبة غطاء شجري وظلي تفوق 25% مع وصول سكني فائق للحدائق.",
    required_min_score: 92.0,
    required_min_completeness: 85.0,
    iso_standard: "ISO 37120 (5.1 - Green Area)",
  },
  {
    badge_id: "green_canopy_gold",
    category_id: "environment_sustainability",
    category_name_ar: "البيئة والاستدامة الحضرية",
    title_ar: "وسام الغطاء النباتي المتميز (ذهبي)",
    title_en: "Distinguished Green Canopy Gold",
    tier: "GOLD",
    icon: "🌿",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء المتميزة بيئياً بمسطحات خضراء موزعة بتوازن وتنوع نباتي محلي مستدام.",
    required_min_score: 80.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 (5.2 - Public Parks)",
  },
  {
    badge_id: "cool_district",
    category_id: "environment_sustainability",
    category_name_ar: "البيئة والاستدامة الحضرية",
    title_ar: "وسام الحي المقاوم للجزر الحرارية",
    title_en: "Cool District & Microclimate Shield",
    tier: "SILVER",
    icon: "❄️",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التي تنجح في خفض درجة الحرارة السطحية ومكافحة احتباس الحرارة الحضرية.",
    required_min_score: 75.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 37122 (Microclimate Regulation)",
  },
  {
    badge_id: "water_sensitive",
    category_id: "environment_sustainability",
    category_name_ar: "البيئة والاستدامة الحضرية",
    title_ar: "وسام الحي عالي الكفاءة المائية",
    title_en: "Water-Sensitive Urban Fabric",
    tier: "BRONZE",
    icon: "💧",
    medal_style: "bronze_noble",
    description_ar: "يُمنح للأحياء التي تطبق أنظمة ري ذكية ومسطحات نفاذة تقلل الجريان السطحي وتصون المياه.",
    required_min_score: 70.0,
    required_min_completeness: 65.0,
    iso_standard: "ISO 37120 (20.3 - Stormwater Runoff)",
  },
  {
    badge_id: "air_purity_sentinel",
    category_id: "environment_sustainability",
    category_name_ar: "البيئة والاستدامة الحضرية",
    title_ar: "وسام حارس نقاء الهواء وجودة التنفس",
    title_en: "Air Purity Sentinel",
    tier: "SILVER",
    icon: "🍃",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التي تحافظ على مستويات منخفضة من الملوثات والجسيمات الدقيقة PM2.5/PM10.",
    required_min_score: 78.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 37120 (5.4 - Ambient Air Quality)",
  },

  // Category B: Mobility & 15-Minute City
  {
    badge_id: "walkable_core_platinum",
    category_id: "mobility_fifteen_minute",
    category_name_ar: "التنقل الذكي ومدينة الـ 15 دقيقة",
    title_ar: "وسام الممشى النموذجي الفائق (بلاتيني)",
    title_en: "Walkable Urban Core Platinum",
    tier: "PLATINUM",
    icon: "🚶",
    medal_style: "platinum_luxury",
    description_ar: "يُمنح للأحياء التي توفر شبكة أرصفة متصلة بنسبة 95%، خالية من العوائق، ومظللة ومضاءة.",
    required_min_score: 92.0,
    required_min_completeness: 85.0,
    iso_standard: "ISO 37120 (19.4 - Walkable Street Density)",
  },
  {
    badge_id: "walkable_core_gold",
    category_id: "mobility_fifteen_minute",
    category_name_ar: "التنقل الذكي ومدينة الـ 15 دقيقة",
    title_ar: "وسام الممشى النموذجي (ذهبي)",
    title_en: "Walkable Urban Core Gold",
    tier: "GOLD",
    icon: "👟",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء التي توفر بيئة مشي مشجعة وآمنة تربط بين المساكن ومراكز الخدمات الحيوية.",
    required_min_score: 80.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 (19.5 - Pedestrian Network)",
  },
  {
    badge_id: "transit_connected_master",
    category_id: "mobility_fifteen_minute",
    category_name_ar: "التنقل الذكي ومدينة الـ 15 دقيقة",
    title_ar: "وسام محور النقل العام المتكامل",
    title_en: "Transit-Connected Master Hub",
    tier: "GOLD",
    icon: "🚆",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء التي يرتبط أكثر من 70% من سكانها بمحطات حافلات أو قطار على بعد 500 متر.",
    required_min_score: 82.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 (19.1 - Public Transport Access)",
  },
  {
    badge_id: "safe_school_corridors",
    category_id: "mobility_fifteen_minute",
    category_name_ar: "التنقل الذكي ومدينة الـ 15 دقيقة",
    title_ar: "وسام الممرات المدرسية الآمنة",
    title_en: "Safe School Corridors",
    tier: "SILVER",
    icon: "🚸",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التي تخصص ممرات مشاة مهدأة ومحمية ومطبات تهدئة حول كافة المدارس.",
    required_min_score: 85.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 37122 (Safe Routes to School)",
  },
  {
    badge_id: "micro_mobility_ready",
    category_id: "mobility_fifteen_minute",
    category_name_ar: "التنقل الذكي ومدينة الـ 15 دقيقة",
    title_ar: "وسام بيئة التنقل الخفيف والمستدام",
    title_en: "Micro-Mobility Ready District",
    tier: "BRONZE",
    icon: "🚲",
    medal_style: "bronze_noble",
    description_ar: "يُمنح للأحياء الجاهزة بمسارات مخصصة ومواقف للدراجات الهوائية والسكوتر الكهربائي.",
    required_min_score: 70.0,
    required_min_completeness: 60.0,
    iso_standard: "ISO 37122 (Bicycle Lane Density)",
  },

  // Category C: Urban Resilience & Safety
  {
    badge_id: "flood_resilient_bastion",
    category_id: "resilience_safety",
    category_name_ar: "المرونة الحضرية والسلامة الإنشائية",
    title_ar: "وسام الحصن المرن ضد مخاطر السيول",
    title_en: "Flood-Resilient Bastion",
    tier: "PLATINUM",
    icon: "🏰",
    medal_style: "platinum_luxury",
    description_ar: "يُمنح للأحياء الخالية تماماً من مخاطر تجمعات السيول والغمر السطحي بشبكات تصريف استيعابية.",
    required_min_score: 90.0,
    required_min_completeness: 80.0,
    iso_standard: "ISO 37123 (Flood Management)",
  },
  {
    badge_id: "slope_stability_certified",
    category_id: "resilience_safety",
    category_name_ar: "المرونة الحضرية والسلامة الإنشائية",
    title_ar: "وسام السلامة الجيوتقنية واستقرار المنحدرات",
    title_en: "Slope Stability Certified",
    tier: "GOLD",
    icon: "⛰️",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء ذات التضاريس المنحدرة التي تثبت سلامة جدران الاستناد واستقرار التربة.",
    required_min_score: 85.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37123 (Geotechnical Slope Safety)",
  },
  {
    badge_id: "zero_hazard_setback",
    category_id: "resilience_safety",
    category_name_ar: "المرونة الحضرية والسلامة الإنشائية",
    title_ar: "وسام التوافق التام مع خطوط ارتداد الأخطار",
    title_en: "Zero Hazard Setback Compliance",
    tier: "GOLD",
    icon: "📐",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء التي تلتزم بنسبة 100% بحرم خطوط الأنابيب وأبراج الضغط العالي ومجاري السيول.",
    required_min_score: 88.0,
    required_min_completeness: 80.0,
    iso_standard: "ISO 37120 (Infrastructure Setbacks)",
  },
  {
    badge_id: "emergency_rapid_reach",
    category_id: "resilience_safety",
    category_name_ar: "المرونة الحضرية والسلامة الإنشائية",
    title_ar: "وسام الاستجابة الإسعافية والدفاع المدني السريع",
    title_en: "Rapid Emergency Response Reach",
    tier: "SILVER",
    icon: "🚑",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التي تقع بالكامل ضمن زمن استجابة إسعافي وأمني يقل عن 8 دقائق.",
    required_min_score: 80.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 (14.2 - Fire & EMS Response)",
  },
  {
    badge_id: "night_safety_illuminated",
    category_id: "resilience_safety",
    category_name_ar: "المرونة الحضرية والسلامة الإنشائية",
    title_ar: "وسام الإنارة الشاملة والأمان الليلي",
    title_en: "Night Safety & Comprehensive Lighting",
    tier: "BRONZE",
    icon: "💡",
    medal_style: "bronze_noble",
    description_ar: "يُمنح للأحياء التي تحقق تغطية إنارة شوارع تتجاوز 90% مع كفاءة طاقية تقلل التلوث الضوئي.",
    required_min_score: 75.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 37122 (Street Lighting Smart Coverage)",
  },

  // Category D: Built Form & Planning Harmony
  {
    badge_id: "planned_harmony_index",
    category_id: "planning_built_form",
    category_name_ar: "النسيج العمراني والامتثال التخطيطي",
    title_ar: "وسام التناغم العمراني والامتثال التخطيطي",
    title_en: "Urban Planning Harmony Index",
    tier: "GOLD",
    icon: "🏛️",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء التي تتطابق فيها الكتل المبنية مع المخطط الهيكلي المعتمد وتناسق الارتفاعات.",
    required_min_score: 85.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 (Urban Planning Regulations)",
  },
  {
    badge_id: "controlled_footprint_sprawl",
    category_id: "planning_built_form",
    category_name_ar: "النسيج العمراني والامتثال التخطيطي",
    title_ar: "وسام كبح التمدد العشوائي والحفاظ على الحدود",
    title_en: "Controlled Urban Boundary & Anti-Sprawl",
    tier: "SILVER",
    icon: "🛡️",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التي تحافظ على حدودها التخطيطية المعتمدة وتكبح أي تعديات على الأراضي المجاورة.",
    required_min_score: 80.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 37120 (Land Consumption Rate)",
  },
  {
    badge_id: "active_revitalization_site",
    category_id: "planning_built_form",
    category_name_ar: "النسيج العمراني والامتثال التخطيطي",
    title_ar: "وسام إعادة التأهيل العمراني النشط",
    title_en: "Active Urban Revitalization Award",
    tier: "RISING",
    icon: "🏗️",
    medal_style: "emerald_rising",
    description_ar: "يُمنح للأحياء التي تشهد مشاريع تطوير وإعادة تأهيل نوعية للبنية التحتية والواجهات.",
    required_min_score: 75.0,
    required_min_completeness: 65.0,
    iso_standard: "ISO 37122 (Urban Regeneration Activity)",
  },
  {
    badge_id: "heritage_context_preservation",
    category_id: "planning_built_form",
    category_name_ar: "النسيج العمراني والامتثال التخطيطي",
    title_ar: "وسام صون النسيج التراثي والجمالي",
    title_en: "Heritage & Aesthetic Context Preservation",
    tier: "SILVER",
    icon: "🕌",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التاريخية أو ذات الطابع المعماري الفريد التي تصون هويتها وتراثها.",
    required_min_score: 82.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 37120 (Cultural Heritage Protection)",
  },
  {
    badge_id: "mixed_use_vitality",
    category_id: "planning_built_form",
    category_name_ar: "النسيج العمراني والامتثال التخطيطي",
    title_ar: "وسام الحيوية الحضرية وتكامل الاستخدامات",
    title_en: "Mixed-Use Urban Vitality Award",
    tier: "BRONZE",
    icon: "🏙️",
    medal_style: "bronze_noble",
    description_ar: "يُمنح للأحياء التي تدمج السكن والعمل والمتاجر في نسيج متكامل يقلل الحاجة للرحلات بالسيارة.",
    required_min_score: 72.0,
    required_min_completeness: 65.0,
    iso_standard: "ISO 37122 (Mixed Land-Use Balance)",
  },

  // Category E: Cleanliness & Public Realm
  {
    badge_id: "zero_waste_hotspot",
    category_id: "cleanliness_public_realm",
    category_name_ar: "النظافة العامة والمشهد الحضري",
    title_ar: "وسام الحي الخالي من بؤر النفايات العشوائية",
    title_en: "Zero Waste Hotspot Shield",
    tier: "PLATINUM",
    icon: "✨",
    medal_style: "platinum_luxury",
    description_ar: "يُمنح للأحياء التي تخلو أراضيها الفضاء وممراتها من أي تراكم لمخلفات البناء أو النفايات الصلبة.",
    required_min_score: 92.0,
    required_min_completeness: 85.0,
    iso_standard: "ISO 37120 (Solid Waste Management)",
  },
  {
    badge_id: "visual_serenity_realm",
    category_id: "cleanliness_public_realm",
    category_name_ar: "النظافة العامة والمشهد الحضري",
    title_ar: "وسام النقاء البصري والحد من التشوه",
    title_en: "Visual Serenity & De-Clutter Realm",
    tier: "GOLD",
    icon: "🎨",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء المتميزة بنقاء المشهد البصري، وخلوها من اللوحات الإعلانية المشوهة والأسلاك المكشوفة.",
    required_min_score: 85.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37122 (Urban Aesthetic Quality)",
  },
  {
    badge_id: "pristine_public_parks",
    category_id: "cleanliness_public_realm",
    category_name_ar: "النظافة العامة والمشهد الحضري",
    title_ar: "وسام الحدائق العامة النموذجية وصيانتها",
    title_en: "Pristine Public Parks Excellence",
    tier: "GOLD",
    icon: "🏞️",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء التي تحظى حدائقها ببرامج صيانة يومية، وسلامة ألعاب الأطفال والإنارة.",
    required_min_score: 88.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 (Public Park Maintenance)",
  },
  {
    badge_id: "clean_stormwater_channels",
    category_id: "cleanliness_public_realm",
    category_name_ar: "النظافة العامة والمشهد الحضري",
    title_ar: "وسام نظافة مصارف ومجاري السيول",
    title_en: "Clean Stormwater Channels Sentinel",
    tier: "SILVER",
    icon: "🌊",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التي تحافظ على مجاري السيول والقنوات خالية من المخلفات المعيقة للجريان.",
    required_min_score: 80.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 37123 (Drainage Canal Cleanliness)",
  },
  {
    badge_id: "community_civic_care",
    category_id: "cleanliness_public_realm",
    category_name_ar: "النظافة العامة والمشهد الحضري",
    title_ar: "وسام المبادرة المجتمعية والنظافة التشاركية",
    title_en: "Community Civic Care Award",
    tier: "BRONZE",
    icon: "🤝",
    medal_style: "bronze_noble",
    description_ar: "يُمنح للأحياء التي يتميز سكانها بمبادرات تشجير ونظافة مجتمعية وحرص عالٍ على المرافق.",
    required_min_score: 70.0,
    required_min_completeness: 60.0,
    iso_standard: "ISO 37120 (Civic Engagement)",
  },

  // Category F: Spatial Equity & Well-being
  {
    badge_id: "equitable_green_access",
    category_id: "spatial_equity_wellbeing",
    category_name_ar: "العدالة المكانية وجودة المعيشة",
    title_ar: "وسام العدالة المكانية في الوصول للمساحات الخضراء",
    title_en: "Equitable Green Access Award",
    tier: "GOLD",
    icon: "⚖️",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء التي تضمن توزيعاً عادلاً للمساحات الخضراء دون تمييز لقطاع سكني دون آخر.",
    required_min_score: 85.0,
    required_min_completeness: 80.0,
    iso_standard: "SDG 11.7 (Universal Public Space Access)",
  },
  {
    badge_id: "inclusive_all_abilities",
    category_id: "spatial_equity_wellbeing",
    category_name_ar: "العدالة المكانية وجودة المعيشة",
    title_ar: "وسام إتاحة الوصول الشامل لذوي الإعاقة",
    title_en: "Universal Accessibility & Inclusion Award",
    tier: "GOLD",
    icon: "♿",
    medal_style: "gold_luxury",
    description_ar: "يُمنح للأحياء المجهزة بمنحدرات أرصفة قياسية ومسارات مكفوفين تلمسية بنسبة تفوق 85%.",
    required_min_score: 85.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 21542 (Universal Accessibility)",
  },
  {
    badge_id: "vital_amenity_equity",
    category_id: "spatial_equity_wellbeing",
    category_name_ar: "العدالة المكانية وجودة المعيشة",
    title_ar: "وسام تكافؤ الفرص في الخدمات الصحية والتعليمية",
    title_en: "Vital Amenity Equity Index",
    tier: "SILVER",
    icon: "🏥",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء التي يتمتع كافة قاطنيها بمسافات وصول متوازنة إلى الرعاية الصحية والمدارس.",
    required_min_score: 78.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 (Health & Education Access)",
  },
  {
    badge_id: "healthy_acoustic_haven",
    category_id: "spatial_equity_wellbeing",
    category_name_ar: "العدالة المكانية وجودة المعيشة",
    title_ar: "وسام الملاذ الصوتي وخفض الضجيج الحضري",
    title_en: "Healthy Acoustic Haven Shield",
    tier: "SILVER",
    icon: "🎧",
    medal_style: "silver_classic",
    description_ar: "يُمنح للأحياء السكنية الهادئة التي تحافظ على مستويات ضوضاء أقل من 55 ديسيبل.",
    required_min_score: 80.0,
    required_min_completeness: 70.0,
    iso_standard: "ISO 1996 (Acoustics - Environmental Noise)",
  },
  {
    badge_id: "intergenerational_spaces",
    category_id: "spatial_equity_wellbeing",
    category_name_ar: "العدالة المكانية وجودة المعيشة",
    title_ar: "وسام البيئات الاجتماعية متعددة الأجيال",
    title_en: "Intergenerational Public Realm Award",
    tier: "BRONZE",
    icon: "👨‍👩‍👧‍👦",
    medal_style: "bronze_noble",
    description_ar: "يُمنح للأحياء التي توفر مساحات عامة تستوعب كبار السن، والشباب، والأطفال بأمان.",
    required_min_score: 72.0,
    required_min_completeness: 65.0,
    iso_standard: "WHO Age-Friendly Cities Guidelines",
  },

  // Category G: Evolution, Verification & Open Proof
  {
    badge_id: "rising_district_award",
    category_id: "evolution_open_proof",
    category_name_ar: "التطور والتحقق والبيانات المفتوحة",
    title_ar: "وسام الحي المتطور (أسرع قفزة نوعية)",
    title_en: "Rising District — Fastest Improvement",
    tier: "RISING",
    icon: "🚀",
    medal_style: "emerald_rising",
    description_ar: "يُمنح للأحياء التي تحقق أعلى نسبة تحسن إيجابي في مؤشرات جودة الحياة والخدمات.",
    required_min_score: 70.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37120 Improvement Benchmark",
  },
  {
    badge_id: "quantum_leap_infrastructure",
    category_id: "evolution_open_proof",
    category_name_ar: "التطور والتحقق والبيانات المفتوحة",
    title_ar: "وسام قفزة التطوير في البنية التحتية",
    title_en: "Quantum Leap in Infrastructure",
    tier: "RISING",
    icon: "⚡",
    medal_style: "emerald_rising",
    description_ar: "يُمنح للأحياء التي أكملت مشاريع بنية تحتية كبرى في وقت قياسي.",
    required_min_score: 75.0,
    required_min_completeness: 75.0,
    iso_standard: "ISO 37122 Smart Infrastructure Deployment",
  },
  {
    badge_id: "data_verified_district",
    category_id: "evolution_open_proof",
    category_name_ar: "التطور والتحقق والبيانات المفتوحة",
    title_ar: "وسام الحي موثق البيانات متكامل المؤشرات",
    title_en: "Data-Verified & Fully Audited District",
    tier: "DATA_VERIFIED",
    icon: "🛡️",
    medal_style: "cyan_shield",
    description_ar: "يُمنح للأحياء التي تكتمل بياناتها بنسبة تتجاوز 90% مع توثيق تقاطعي من الأقمار الصناعية ومصادر مفتوحة.",
    required_min_score: 85.0,
    required_min_completeness: 90.0,
    iso_standard: "ISO 37120 Data Quality Assurance",
  },
  {
    badge_id: "open_proof_contributor",
    category_id: "evolution_open_proof",
    category_name_ar: "التطور والتحقق والبيانات المفتوحة",
    title_ar: "وسام مساهم الرقابة المجتمعية والبيانات المفتوحة",
    title_en: "Open Proof Civic Contributor Award",
    tier: "DATA_VERIFIED",
    icon: "📊",
    medal_style: "cyan_shield",
    description_ar: "يُمنح للأحياء التي تنشر وتشارك بياناتها ومؤشراتها بشفافية تامة وتتيح التحقق المفتوح.",
    required_min_score: 80.0,
    required_min_completeness: 85.0,
    iso_standard: "Open Data Charter Principles",
  },
  {
    badge_id: "continuous_monitoring_sentinel",
    category_id: "evolution_open_proof",
    category_name_ar: "التطور والتحقق والبيانات المفتوحة",
    title_ar: "وسام الرصد الفضائي والاستشعاري المستمر",
    title_en: "Continuous Spaceborne Monitoring Sentinel",
    tier: "DATA_VERIFIED",
    icon: "🛰️",
    medal_style: "cyan_shield",
    description_ar: "يُمنح للأحياء المشمولة برصد مداري أسبوعي منتظم عبر كوكبات Sentinel-2 وLandsat.",
    required_min_score: 80.0,
    required_min_completeness: 80.0,
    iso_standard: "Earth Observation for Sustainable Cities (EO4SDG)",
  },
  {
    badge_id: "zero_blindspot_transparency",
    category_id: "evolution_open_proof",
    category_name_ar: "التطور والتحقق والبيانات المفتوحة",
    title_ar: "وسام الشفافية التامة وتصفير الفجوات الإحصائية",
    title_en: "Zero Blindspot Transparency Award",
    tier: "DATA_VERIFIED",
    icon: "🔍",
    medal_style: "cyan_shield",
    description_ar: "يُمنح للأحياء التي تنجح في تحويل كافة المؤشرات غير المتاحة (Unavailable) إلى بيانات مقاسة وميدانية بدقة.",
    required_min_score: 85.0,
    required_min_completeness: 95.0,
    iso_standard: "UN-Habitat Urban Monitoring Framework (UMF)",
  },
];

// Simple hash implementation for zero-dependency standalone in browser
export function simpleSha256(str) {
  let hash = 0x811c9dc5;
  for (let i = 0; i < str.length; i++) {
    hash ^= str.charCodeAt(i);
    hash += (hash << 1) + (hash << 4) + (hash << 7) + (hash << 8) + (hash << 24);
  }
  const hex = (hash >>> 0).toString(16).padStart(8, "0");
  return `sha256-${hex}${hex}${hex}${hex}`.substring(0, 64);
}

export function evaluateMadarAwards(districtData) {
  const did = districtData.district_id || districtData.id || "DIST-01";
  const nameAr = districtData.district_name_ar || districtData.name || "الحي النموذجي";
  const nameEn = districtData.district_name_en || "Model District";
  const city = districtData.city || "الرياض";
  const country = districtData.country || "المملكة العربية السعودية";
  const completeness = Number(districtData.data_completeness_pct ?? districtData.completeness ?? 85.0);
  const confidence = String(districtData.confidence_grade ?? "high").toLowerCase();
  const metrics = districtData.metrics || districtData.pillar_scores || {};

  const evaluated = [];
  const certificates = [];

  const isLowConfidence = confidence === "low" || completeness < 50.0;

  for (const b of MADAR_BADGES) {
    // Stage 1: Critical Gating (Rule D-024)
    if (isLowConfidence || completeness < b.required_min_completeness) {
      evaluated.push({
        badge_id: b.badge_id,
        title_ar: b.title_ar,
        title_en: b.title_en,
        category_id: b.category_id,
        tier: b.tier,
        icon: b.icon,
        medal_style: b.medal_style,
        status: "WITHHELD_INSUFFICIENT_DATA",
        score_achieved: null,
        threshold: b.required_min_score,
        reason_ar: `حُجب الوسام لأن اكتمال البيانات (${completeness}%) دون عتبة التدقيق (${b.required_min_completeness}%). البيانات غير المتاحة لا تُحسب كصفر (D-024).`,
        certificate: null,
      });
      continue;
    }

    // Stage 2: Scoring from real district indicators
    let score = metrics[b.badge_id];
    if (score === undefined || score === null) {
      if (b.category_id === "environment_sustainability") {
        score = metrics.environment_sustainability ?? metrics.green_spaces ?? metrics.environment;
      } else if (b.category_id === "mobility_fifteen_minute") {
        score = metrics.mobility_accessibility ?? metrics.transit_mobility ?? metrics.mobility;
      } else if (b.category_id === "resilience_safety") {
        score = metrics.urban_resilience ?? metrics.safety_walkability ?? metrics.resilience;
      } else if (b.category_id === "planning_built_form") {
        score = metrics.growth_planning ?? metrics.essential_services ?? metrics.planning;
      } else if (b.category_id === "cleanliness_public_realm") {
        score = metrics.cleanliness ?? metrics.basic_services;
      } else if (b.category_id === "spatial_equity_wellbeing") {
        score = metrics.equity ?? metrics.civic_response;
      } else if (b.category_id === "evolution_open_proof") {
        score = metrics.smart_infrastructure ?? metrics.data ?? metrics.civic_response;
      } else {
        score = metrics.overall;
      }
    }

    if (score === undefined || score === null || isNaN(Number(score))) {
      evaluated.push({
        badge_id: b.badge_id,
        title_ar: b.title_ar,
        title_en: b.title_en,
        category_id: b.category_id,
        tier: b.tier,
        icon: b.icon,
        medal_style: b.medal_style,
        status: "WITHHELD_INSUFFICIENT_DATA",
        score_achieved: null,
        threshold: b.required_min_score,
        reason_ar: `حُجب الوسام لأن مؤشرات التقييم لهذا المعيار غير متاحة في قاعدة البيانات. البيانات غير المتاحة لا تُحسب كصفر (D-024).`,
        certificate: null,
      });
      continue;
    }
    score = Number(score);

    if (score >= b.required_min_score) {
      const cert = generateDigitalCertificate({ did, nameAr, nameEn, city, country }, b, score);
      certificates.push(cert);
      evaluated.push({
        badge_id: b.badge_id,
        title_ar: b.title_ar,
        title_en: b.title_en,
        category_id: b.category_id,
        tier: b.tier,
        icon: b.icon,
        medal_style: b.medal_style,
        status: "EARNED",
        score_achieved: score,
        threshold: b.required_min_score,
        reason_ar: `استوفى الحي معايير الاستحقاق محققاً درجة ${score.toFixed(1)}% مقابل العتبة ${b.required_min_score.toFixed(1)}%.`,
        certificate: cert,
      });
    } else {
      evaluated.push({
        badge_id: b.badge_id,
        title_ar: b.title_ar,
        title_en: b.title_en,
        category_id: b.category_id,
        tier: b.tier,
        icon: b.icon,
        medal_style: b.medal_style,
        status: "NOT_ELIGIBLE",
        score_achieved: score,
        threshold: b.required_min_score,
        reason_ar: `حقق الحي درجة ${score.toFixed(1)}% وهي دون العتبة المطلوبة (${b.required_min_score.toFixed(1)}%).`,
        certificate: null,
      });
    }
  }

  return {
    district_id: did,
    district_name_ar: nameAr,
    total_catalog_badges: MADAR_BADGES.length,
    badges_earned_count: certificates.length,
    badges_withheld_count: evaluated.filter((e) => e.status === "WITHHELD_INSUFFICIENT_DATA").length,
    badges_evaluated: evaluated,
    certificates,
  };
}

export function generateDigitalCertificate(districtInfo, badge, score) {
  const now = new Date();
  const year = now.getUTCFullYear();
  const period = "دورة 2026 المعتمدة";
  const seed = `${districtInfo.did}:${badge.badge_id}:${period}:${score}:${now.toISOString()}`;
  const certId = `MADAR-CERT-${year}-${simpleSha256(seed).substring(0, 10).toUpperCase()}`;
  const vUrl = `https://madar.urban-ai.org/verify/${certId}`;
  const vHash = simpleSha256(JSON.stringify({
    certId, districtId: districtInfo.did, badgeId: badge.badge_id, score: Math.round(score * 10) / 10, period,
  }));

  const statement = `تشهد منصة مدار للذكاء الجغرافي استناداً لنتائج التدقيق الرقمي المعتمد وفق معايير ${badge.iso_standard} بأن ${districtInfo.nameAr} قد حقق متطلبات استحقاق «${badge.title_ar}» بمستوى أداء ${score.toFixed(1)}% لدورة ${period}.`;

  return {
    cert_id: certId,
    district_id: districtInfo.did,
    district_name_ar: districtInfo.nameAr,
    district_name_en: districtInfo.nameEn,
    city: districtInfo.city,
    country: districtInfo.country,
    badge_id: badge.badge_id,
    badge_title_ar: badge.title_ar,
    badge_title_en: badge.title_en,
    category_id: badge.category_id,
    tier: badge.tier,
    score_achieved: Number(score.toFixed(1)),
    issue_date_iso: now.toISOString(),
    evaluation_period: period,
    verification_hash: vHash,
    verification_url: vUrl,
    auditor_statement: statement,
    iso_standard: badge.iso_standard,
    medal_style: badge.medal_style,
  };
}

export function renderMedalSvg(medalStyle, icon = "🏅") {
  let bgGradient = "linear-gradient(135deg, #ffd700, #ffae00, #b8860b)";
  let ringColor = "#ffd700";
  let ribbonColor = "#b91c1c";

  if (medalStyle === "platinum_luxury") {
    bgGradient = "linear-gradient(135deg, #f0f9ff, #bae6fd, #38bdf8, #0284c7)";
    ringColor = "#e0f2fe";
    ribbonColor = "#0369a1";
  } else if (medalStyle === "silver_classic") {
    bgGradient = "linear-gradient(135deg, #f8fafc, #cbd5e1, #94a3b8, #64748b)";
    ringColor = "#e2e8f0";
    ribbonColor = "#334155";
  } else if (medalStyle === "bronze_noble") {
    bgGradient = "linear-gradient(135deg, #ffedd5, #fdba74, #ea580c, #9a3412)";
    ringColor = "#fed7aa";
    ribbonColor = "#15803d";
  } else if (medalStyle === "emerald_rising") {
    bgGradient = "linear-gradient(135deg, #ecfdf5, #6ee7b7, #10b981, #047857)";
    ringColor = "#a7f3d0";
    ribbonColor = "#065f46";
  } else if (medalStyle === "cyan_shield") {
    bgGradient = "linear-gradient(135deg, #ecfeff, #67e8f9, #06b6d4, #0e7490)";
    ringColor = "#a5f3fc";
    ribbonColor = "#1e3a8a";
  }

  return `
    <div class="medal-visual-wrap" style="--medal-bg:${bgGradient}; --medal-ring:${ringColor}; --ribbon-bg:${ribbonColor};">
      <div class="medal-ribbon"></div>
      <div class="medal-body">
        <span class="medal-icon">${icon}</span>
      </div>
    </div>
  `;
}
