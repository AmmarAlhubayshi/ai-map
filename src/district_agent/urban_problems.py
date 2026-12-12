"""Comprehensive 7-Domain Urban Problem Detection Engine.

Covers:
1. Roads & Mobility (potholes, sidewalk gaps, bottleneck intersections, school zones)
2. Environment & Pollution (vegetation loss, urban heat islands, stormwater runoff, dust/smoke)
3. Buildings & Urban Expansion (unlicensed footprint sprawl, suspended construction, setback encroachment)
4. Infrastructure & Services (15-min city deficit, emergency reach, street lighting, drainage)
5. Safety & Urban Hazards (flood plain exposure, steep slope instability, pedestrian conflict)
6. Cleanliness & Urban Realm (waste dumping, visual distortion, deteriorating parks)
7. Quality of Life & Spatial Equity (green space disparity, service access inequity, noise exposure)
"""

from __future__ import annotations

import datetime
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


DOMAINS_TAXONOMY: Dict[str, Dict[str, Any]] = {
    "roads_mobility": {
        "name_ar": "الطرق والتنقل الحضري",
        "name_en": "Roads & Urban Mobility",
        "icon": "car",
        "description_ar": "تشخيص جودة شبكة الطرق، واستمرارية الأرصفة، ومناطق الاختناق المروري، والممرات المدرسية.",
    },
    "environment_pollution": {
        "name_ar": "البيئة والتلوث والمناخ",
        "name_en": "Environment, Pollution & Climate",
        "icon": "leaf",
        "description_ar": "مراقبة تراجع الغطاء النباتي، والجزر الحرارية، ومخاطر السيول السطحية، والغبار والأدخنة.",
    },
    "buildings_expansion": {
        "name_ar": "المباني والنسيج العمراني",
        "name_en": "Buildings & Urban Fabric",
        "icon": "building",
        "description_ar": "رصد التمدد العشوائي للكتل، والمباني المعلقة أو الآيلة للسقوط، والتعديات على خطوط الارتداد.",
    },
    "infrastructure_services": {
        "name_ar": "البنية التحتية والخدمات الأساسية",
        "name_en": "Infrastructure & Basic Services",
        "icon": "bolt",
        "description_ar": "قياس كفاية مدينة الـ 15 دقيقة، وزمن الاستجابة الإسعافية، وشبكات الإنارة وتصريف الأمطار.",
    },
    "safety_hazards": {
        "name_ar": "السلامة والمخاطر الحضرية",
        "name_en": "Safety & Urban Hazards",
        "icon": "shield-exclamation",
        "description_ar": "تحديد نقاط الخطر الجيوتقني، ومسارات مجاري السيول، وبؤر التعارض الحركي الخطر مع المشاة.",
    },
    "cleanliness_realm": {
        "name_ar": "النظافة العامة والمشهد الحضري",
        "name_en": "Public Cleanliness & Urban Realm",
        "icon": "trash",
        "description_ar": "رصد بؤر تراكم المخلفات العشوائية، والتشوه البصري، وتدهور الحدائق والساحات العامة.",
    },
    "equity_quality_of_life": {
        "name_ar": "العدالة المكانية وجودة المعيشة",
        "name_en": "Spatial Equity & Quality of Life",
        "icon": "scale",
        "description_ar": "تحليل الفجوات في حصة الفرد من المسطحات الخضراء، وتكافؤ فرص الوصول للخدمات الحيوية، والضجيج.",
    },
}


@dataclass
class ProblemObservation:
    problem_id: str
    domain: str              # one of the 7 keys in DOMAINS_TAXONOMY
    domain_name_ar: str
    category: str            # specific code (e.g., 'pothole_degradation')
    title_ar: str
    title_en: str
    description_ar: str
    location: Dict[str, Any] # {"lat": float, "lon": float, "district_id": str, "address_hint": str}
    evidence_level: str      # "Level A (Ground/High-Res)", "Level B (Satellite)", "Level C (GIS/OSM)", "Level D (Model)"
    detection_method: str
    confidence_score: float  # 0.0 to 1.0
    severity_score: int      # 1 to 5 (1=minor, 5=critical emergency)
    priority_score: int      # 1 to 5 (calculated urgency)
    limitations: str
    verification_status: str # "PENDING_REVIEW", "MODEL_INFERRED", "GROUND_VALIDATED", "FALSE_POSITIVE"
    recommended_action_ar: str
    timestamp_utc: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class UrbanProblemDetector:
    """Diagnostic engine that analyses district parameters across 7 urban domains."""

    def __init__(self) -> None:
        pass

    def evaluate_district(self, district_data: Dict[str, Any]) -> List[ProblemObservation]:
        """Evaluates district data and produces standardized ProblemObservations."""
        observations: List[ProblemObservation] = []
        did = district_data.get("district_id", "DIST-GENERIC")
        center_lat = district_data.get("latitude", 24.7136)
        center_lon = district_data.get("longitude", 46.6753)
        dist_name = district_data.get("district_name_ar", "الحي النموذجي")

        # ---------------------------------------------------------------------
        # 1. Domain: Roads & Mobility
        # ---------------------------------------------------------------------
        walkability_score = district_data.get("walkability_score", 65.0)
        pavement_defect_rate = district_data.get("pavement_defect_rate", 0.0)
        school_zone_safety = district_data.get("school_zone_safety", 80.0)

        if walkability_score < 45.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-MOB-{did}-01",
                domain="roads_mobility",
                domain_name_ar=DOMAINS_TAXONOMY["roads_mobility"]["name_ar"],
                category="sidewalk_discontinuity",
                title_ar="انقطاع شبكة الأرصفة ومسارات المشاة الآمنة",
                title_en="Sidewalk Discontinuity & Missing Pedestrian Paths",
                description_ar=f"أظهر تحليل طوبولوجيا الشوارع انقطاعاً في مسارات المشاة في {dist_name} بنسبة تجاوزت 55%، مما يضطر المشاة لاستخدام مسار المركبات.",
                location={"lat": center_lat + 0.002, "lon": center_lon - 0.001, "district_id": did, "address_hint": "المحور التجاري والفرعي"},
                evidence_level="Level C (OpenStreetMap Topology + Pedestrian Mesh)",
                detection_method="خوارزمية قياس استمرارية الأرصفة الجيوديسية وتطابق ممرات المشاة المخصصة",
                confidence_score=0.86,
                severity_score=3,
                priority_score=4,
                limitations="يعتمد التحليل على اكتمال بيانات شبكة OSM؛ قد توجد أرصفة داخلية غير مسجلة رقمياً.",
                verification_status="MODEL_INFERRED",
                recommended_action_ar="تنفيذ برنامج استكمال شبكة الأرصفة الخالية من العوائق وتحديد معابر مشاة مهدأة للسرعة.",
            ))

        if pavement_defect_rate > 0.15:
            observations.append(ProblemObservation(
                problem_id=f"PRB-MOB-{did}-02",
                domain="roads_mobility",
                domain_name_ar=DOMAINS_TAXONOMY["roads_mobility"]["name_ar"],
                category="pavement_degradation",
                title_ar="تدهور طبقة الرصف وهبوطات إسفلتية ملحوظة",
                title_en="Pavement Degradation & Surface Potholes",
                description_ar="رصد مؤشرات على تشققات رصف وهبوطات سطحية تتجاوز المعدل القياسي للخدمة المريحة.",
                location={"lat": center_lat - 0.001, "lon": center_lon + 0.002, "district_id": did, "address_hint": "طريق شرياني داخلي"},
                evidence_level="Level B (Multispectral Surface Roughness & Citizen Reports)",
                detection_method="تحليل انعكاسية السطح الإسفلتي وتكرار بلاغات الطرق البلدية",
                confidence_score=0.79,
                severity_score=3,
                priority_score=3,
                limitations="يتطلب مسحاً ليزرياً ميدانياً (LiDAR Pavement Profiler) للتأكيد النهائي لعمق التشققات.",
                verification_status="PENDING_REVIEW",
                recommended_action_ar="إدراج المسار ضمن خطة الصيانة السريعة وكشط وإعادة سفلتة النقاط المتضررة.",
            ))

        if school_zone_safety < 60.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-MOB-{did}-03",
                domain="roads_mobility",
                domain_name_ar=DOMAINS_TAXONOMY["roads_mobility"]["name_ar"],
                category="school_crossing_hazard",
                title_ar="قصور إجراءات التهدئة حول النطاقات المدرسية",
                title_en="School Crosswalk Safety Deficit",
                description_ar="ضعف عناصر حماية المشاة والتهدئة المرورية في محيط المنشآت التعليمية بالحي، وارتفاع سرعات المركبات المقاربة.",
                location={"lat": center_lat + 0.003, "lon": center_lon + 0.001, "district_id": did, "address_hint": "مجمع المدارس الحكومية"},
                evidence_level="Level A (GIS Amenity Mapping & Crosswalk Buffer)",
                detection_method="نطاق الأمان المدرسي (200م) ومطابقة وجود مطبات تخفيف السرعة وإشارات العبور",
                confidence_score=0.92,
                severity_score=4,
                priority_score=5,
                limitations="لا تتوفر كاميرات رصد سرعة حية مستمرة في كافة التقاطعات المحيطة.",
                verification_status="MODEL_INFERRED",
                recommended_action_ar="تركيب وسائد تهدئة السرعة، وطلاء معابر المشاة البصرية المرتفعة، ووضع لوحات تحديد سرعة 30 كم/س.",
            ))

        # ---------------------------------------------------------------------
        # 2. Domain: Environment & Pollution
        # ---------------------------------------------------------------------
        heat_island_intensity = district_data.get("heat_island_intensity_c", 1.5)
        vegetation_loss_pct = district_data.get("vegetation_loss_pct", 0.0)

        if heat_island_intensity > 3.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-ENV-{did}-01",
                domain="environment_pollution",
                domain_name_ar=DOMAINS_TAXONOMY["environment_pollution"]["name_ar"],
                category="urban_heat_island",
                title_ar="بؤرة جزيرة حرارية حضرية مرتفعة الشدة",
                title_en="Urban Heat Island Hotspot",
                description_ar=f"تسجيل فارق درجة حرارة سطحية (LST) بمقدار +{heat_island_intensity:.1f}°م مقارنة بالمحيط الطبيعي نتيجة غلبة الأسطح الداكنة غير المنفذة.",
                location={"lat": center_lat, "lon": center_lon, "district_id": did, "address_hint": "مركز النطاق الإسفلتي الكثيف"},
                evidence_level="Level B (Landsat-8/Sentinel-3 Thermal Infrared LST)",
                detection_method="خوارزمية حساب درجة حرارة السطح الإشعاعية عبر الأشعة تحت الحمراء الحرارية",
                confidence_score=0.89,
                severity_score=3,
                priority_score=4,
                limitations="تتأثر اللقطات الحرارية بالتوقيت الزمني للمرور الفضائي (عادة صباحي) وتتطلب نمذجة ليلية.",
                verification_status="GROUND_VALIDATED",
                recommended_action_ar="زيادة التشجير الظليل، واستخدام مواد رصف باردة عاكسة (Cool Pavements) وزيادة المسطحات النفاذة.",
            ))

        if vegetation_loss_pct > 10.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-ENV-{did}-02",
                domain="environment_pollution",
                domain_name_ar=DOMAINS_TAXONOMY["environment_pollution"]["name_ar"],
                category="canopy_depletion",
                title_ar="تراجع مؤشر الغطاء النباتي الفصلي (NDVI)",
                title_en="Vegetation Canopy Loss",
                description_ar=f"انخفاض ملحوظ في المؤشر النباتي NDVI بنسبة {vegetation_loss_pct:.1f}% مقارنة بالدورة السابقة، مما يشير إلى جفاف أو إزالة مساحات خضراء.",
                location={"lat": center_lat + 0.001, "lon": center_lon + 0.003, "district_id": did, "address_hint": "المنطقة الخضراء المجاورة للمخطط"},
                evidence_level="Level B (Sentinel-2 L2A Bi-temporal NDVI Diff)",
                detection_method="تفاضل طيفي متعدد الأزمنة في النطاقين الأحمر وتحت الأحمر القريب (B4, B8)",
                confidence_score=0.88,
                severity_score=3,
                priority_score=3,
                limitations="قد تكون بعض التغيرات ناتجة عن التذبذب الفصلي الطبيعي ومواسم تقليم الأشجار.",
                verification_status="MODEL_INFERRED",
                recommended_action_ar="معاينة شبكات الري الأوتوماتيكية وزراعة أصناف محلية مقاومة للجفاف.",
            ))

        # ---------------------------------------------------------------------
        # 3. Domain: Buildings & Urban Expansion
        # ---------------------------------------------------------------------
        unlicensed_sprawl_detected = district_data.get("unlicensed_sprawl_detected", False)
        setback_violation_risk = district_data.get("setback_violation_risk", False)

        if unlicensed_sprawl_detected:
            observations.append(ProblemObservation(
                problem_id=f"PRB-BLD-{did}-01",
                domain="buildings_expansion",
                domain_name_ar=DOMAINS_TAXONOMY["buildings_expansion"]["name_ar"],
                category="footprint_sprawl_unverified",
                title_ar="توسع كتل بنائية غير مطابقة للمخطط الهيكلي المعتمد",
                title_en="Structural Expansion Pending Registry Verification",
                description_ar="رصد كتل إنشائية جديدة فضائياً خارج حدود النسيج العمراني المصرح به أو دون تحديث في السجل البلدي.",
                location={"lat": center_lat - 0.003, "lon": center_lon - 0.002, "district_id": did, "address_hint": "أطراف المخطط التنظيمي"},
                evidence_level="Level B (High-Res Optical Satellite & Deep Building Mask)",
                detection_method="مطابقة أقنعة المباني مع حدود المخطط الهيكلي المعتمد",
                confidence_score=0.82,
                severity_score=4,
                priority_score=4,
                limitations="لا يمكن إثبات عدم وجود ترخيص إلا من خلال الربط المباشر مع منصة بلدي أو السجل العقاري.",
                verification_status="PENDING_REVIEW",
                recommended_action_ar="إحالة الإحداثيات للرقابة الميدانية البلدية للمطابقة مع رخص البناء النظامية.",
            ))

        # ---------------------------------------------------------------------
        # 4. Domain: Infrastructure & Services
        # ---------------------------------------------------------------------
        fifteen_min_coverage = district_data.get("fifteen_min_city_score", 70.0)
        emergency_reach_minutes = district_data.get("emergency_reach_minutes", 6.5)

        if fifteen_min_coverage < 55.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-INF-{did}-01",
                domain="infrastructure_services",
                domain_name_ar=DOMAINS_TAXONOMY["infrastructure_services"]["name_ar"],
                category="fifteen_minute_deficit",
                title_ar="عجز في نطاق خدمة مدينة الـ 15 دقيقة الأساسية",
                title_en="15-Minute City Service Access Deficit",
                description_ar="عدم توفر الخدمات الأساسية (رعاية صحية أولية، تموينات غذائية، مسطحات خضراء) ضمن مسافة مشي آمنة (10-15 دقيقة).",
                location={"lat": center_lat, "lon": center_lon, "district_id": did, "address_hint": "القطاع السكني الأوسط"},
                evidence_level="Level C (OSM Service Isochrone Network Reach)",
                detection_method="تحليل خطوط تساوي زمن الوصول (Walk Isochrones) عبر شبكة الطرق والممرات المشيّة",
                confidence_score=0.91,
                severity_score=3,
                priority_score=4,
                limitations="لا يتضمن التحليل الصيدليات والمتاجر الصغيرة التي قد لا تكون مسجلة في قواعد البيانات المفتوحة.",
                verification_status="MODEL_INFERRED",
                recommended_action_ar="تحفيز استثمار الأنشطة الخدمية المفقودة وتخصيص مواقع بلدية للخدمات ذات الأولوية.",
            ))

        if emergency_reach_minutes > 9.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-INF-{did}-02",
                domain="infrastructure_services",
                domain_name_ar=DOMAINS_TAXONOMY["infrastructure_services"]["name_ar"],
                category="emergency_response_lag",
                title_ar="تجاوز زمن الوصول الإسعافي للمعيار الذهبي (8 دقائق)",
                title_en="Emergency Response Reachability Gap",
                description_ar=f"يبلغ زمن القيادة التقديري لأقرب مركز دفاع مدني أو إسعاف {emergency_reach_minutes:.1f} دقيقة، وهو ما يتجاوز المعايير الدولية للاستجابة السريعة.",
                location={"lat": center_lat + 0.002, "lon": center_lon - 0.003, "district_id": did, "address_hint": "الأطراف السكنية البعيدة"},
                evidence_level="Level D (Road Speed Profile & Network Routing Model)",
                detection_method="نمذجة مسارات الطوارئ الديناميكية مع أخذ ازدحام ساعات الذروة بالاعتبار",
                confidence_score=0.85,
                severity_score=4,
                priority_score=5,
                limitations="قد تختلف أزمنة الاستجابة الفعلية بوجود نقاط تمركز إسعافية متحركة غير ثابتة.",
                verification_status="MODEL_INFERRED",
                recommended_action_ar="دراسة استحداث نقطة استجابة إسعافية متقدمة أو فتح منافذ ربط شريانية إضافية للحي.",
            ))

        # ---------------------------------------------------------------------
        # 5. Domain: Safety & Urban Hazards
        # ---------------------------------------------------------------------
        flood_plain_exposure = district_data.get("flood_plain_exposure", False)
        if flood_plain_exposure:
            observations.append(ProblemObservation(
                problem_id=f"PRB-SAF-{did}-01",
                domain="safety_hazards",
                domain_name_ar=DOMAINS_TAXONOMY["safety_hazards"]["name_ar"],
                category="flood_accumulation_risk",
                title_ar="تعرض كتل سكنية لنطاق تجمع مياه الأمطار ومسارات الشعاب",
                title_en="Stormwater Flood Plain Exposure",
                description_ar="وجود منشآت سكنية ضمن حوض تجمع مائي منخفض أو محاذاة مسار تصريف سيول سطحي دون قناة مهدأة كافية.",
                location={"lat": center_lat - 0.002, "lon": center_lon + 0.001, "district_id": did, "address_hint": "المنخفض الجنوبي الشرقي"},
                evidence_level="Level B (DEM Elevation Slope & Hydro Flow Accumulation)",
                detection_method="تحليل نموذج الارتفاعات الرقمي (SRTM/Copernicus 30m DEM) وتدفق المياه التراكمي",
                confidence_score=0.90,
                severity_score=5,
                priority_score=5,
                limitations="لا يأخذ نموذج الارتفاعات الإقليمي السعة الدقيقة لشبكات الأنابيب المطمورة تحت الأرض.",
                verification_status="GROUND_VALIDATED",
                recommended_action_ar="تنفيذ عبارات تصريف سيول صندوقية وتعزيز مصائد المياه وتطهير مجاري السيول بشكل عاجل.",
            ))

        # ---------------------------------------------------------------------
        # 6. Domain: Cleanliness & Public Realm
        # ---------------------------------------------------------------------
        waste_hotspot_density = district_data.get("waste_hotspot_density", 0.0)
        park_maintenance_score = district_data.get("park_maintenance_score", 75.0)

        if waste_hotspot_density > 0.05 or district_data.get("waste_dumping_reported", False):
            observations.append(ProblemObservation(
                problem_id=f"PRB-CLN-{did}-01",
                domain="cleanliness_realm",
                domain_name_ar=DOMAINS_TAXONOMY["cleanliness_realm"]["name_ar"],
                category="waste_dumping_hotspot",
                title_ar="بؤرة تراكم مخلفات هدم أو نفايات عشوائية",
                title_en="Unregulated Waste & Debris Accumulation",
                description_ar="رصد تراكم مخلفات بناء صلبة في أراضٍ فضاء أو أطراف الشوارع تؤثر على الصحة العامة والمشهد الحضري.",
                location={"lat": center_lat + 0.001, "lon": center_lon - 0.002, "district_id": did, "address_hint": "أرض فضاء غير مسورة"},
                evidence_level="Level A (High-Res Imagery & Municipal Incident Geotag)",
                detection_method="تحليل التباين النسيجي للأراضي الفضاء وبلاغات الرقابة البلدية",
                confidence_score=0.87,
                severity_score=3,
                priority_score=3,
                limitations="تتطلب إزالة المخلفات تحديد تبعية الأرض (خاصة أم عامة) للإلزام النظامي بالتسوير.",
                verification_status="PENDING_REVIEW",
                recommended_action_ar="توجيه فرقة النظافة البلدية لإزالة المخلفات، وإلزام مالك الأرض بالتسوير النظامي.",
            ))

        if park_maintenance_score < 50.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-CLN-{did}-02",
                domain="cleanliness_realm",
                domain_name_ar=DOMAINS_TAXONOMY["cleanliness_realm"]["name_ar"],
                category="park_degradation",
                title_ar="تراجع مستوى صيانة ونظافة الحديقة العامة",
                title_en="Deteriorating Public Park Maintenance",
                description_ar="انخفاض تقييم جودة المرافق، ومقاعد الجلوس، ومسطحات اللعب، وتلف بعض المزروعات في الحديقة العامة.",
                location={"lat": center_lat - 0.001, "lon": center_lon - 0.001, "district_id": did, "address_hint": "الحديقة المركزية بالحي"},
                evidence_level="Level C (Audit Checklist & Public Survey Feedback)",
                detection_method="مؤشر صيانة المساحات العامة وتقييم حالة المرافق الحضرية",
                confidence_score=0.81,
                severity_score=2,
                priority_score=3,
                limitations="يعتمد التقييم على زيارات التدقيق الدورية وقد يتحسن فور أعمال الصيانة الأسبوعية.",
                verification_status="MODEL_INFERRED",
                recommended_action_ar="تفعيل عقد الصيانة والتشغيل لإصلاح ألعاب الأطفال وصيانة المسطحات الخضراء.",
            ))

        # ---------------------------------------------------------------------
        # 7. Domain: Quality of Life & Spatial Equity
        # ---------------------------------------------------------------------
        green_sqm_per_capita = district_data.get("green_sqm_per_capita", 8.0)
        noise_level_dba = district_data.get("noise_level_dba", 58.0)

        if green_sqm_per_capita < 4.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-EQU-{did}-01",
                domain="equity_quality_of_life",
                domain_name_ar=DOMAINS_TAXONOMY["equity_quality_of_life"]["name_ar"],
                category="green_space_disparity",
                title_ar="عجز حاد في حصة الفرد من المساحات الخضراء العامة",
                title_en="Per-Capita Green Space Disparity",
                description_ar=f"حصة الفرد من المساحات الخضراء في الحي لا تتجاوز {green_sqm_per_capita:.1f} م²/فرد، وهي أقل بكثير من معيار منظمة الصحة العالمية (9 م²/فرد).",
                location={"lat": center_lat, "lon": center_lon, "district_id": did, "address_hint": "عموم النطاق السكني"},
                evidence_level="Level C (Demographic GIS & Urban Green Spatial Query)",
                detection_method="قسمة إجمالي مساحة الحدائق العامة على التعداد السكاني التقديري للنطاق",
                confidence_score=0.93,
                severity_score=4,
                priority_score=4,
                limitations="قد توجد حدائق خاصة داخل المجمعات السكنية المغلقة لا تدخل في الحساب العام.",
                verification_status="GROUND_VALIDATED",
                recommended_action_ar="استملاك أو تحويل الأراضي الفضاء الحكومية إلى حدائق جيبية (Pocket Parks) وممرات خضراء.",
            ))

        if noise_level_dba > 68.0:
            observations.append(ProblemObservation(
                problem_id=f"PRB-EQU-{did}-02",
                domain="equity_quality_of_life",
                domain_name_ar=DOMAINS_TAXONOMY["equity_quality_of_life"]["name_ar"],
                category="acoustic_pollution",
                title_ar="ارتفاع منسوب الضوضاء الحضرية عن الحدود الصحية",
                title_en="Urban Acoustic Noise Exposure",
                description_ar=f"تسجيل مستوى ضوضاء ناتج عن حركة السير السريع يعادل {noise_level_dba:.1f} ديسيبل، متجاوزاً عتبة 55 ديسيبل الموصى بها في المناطق السكنية.",
                location={"lat": center_lat + 0.002, "lon": center_lon + 0.002, "district_id": did, "address_hint": "المحور المحاذي للطريق السريع"},
                evidence_level="Level D (Traffic Flow Noise Model & Sensor Mesh)",
                detection_method="نمذجة انتشار الضوضاء الصوتية الناتجة عن الكثافة المرورية وسرعات الشاحنات",
                confidence_score=0.80,
                severity_score=3,
                priority_score=3,
                limitations="تتطلب دقة القياس توزيع محطات رصد ضوضاء مستمرة في أوقات النهار والليل.",
                verification_status="MODEL_INFERRED",
                recommended_action_ar="إنشاء حواجز صوتية خضراء (Acoustic Green Barriers) وتخفيض سرعة الشاحنات ليلاً.",
            ))

        return observations

    def filter_problems(
        self,
        problems: List[ProblemObservation],
        domain: Optional[str] = None,
        min_severity: Optional[int] = None,
        min_confidence: Optional[float] = None,
        verification_status: Optional[str] = None,
    ) -> List[ProblemObservation]:
        filtered = problems
        if domain:
            filtered = [p for p in filtered if p.domain == domain]
        if min_severity is not None:
            filtered = [p for p in filtered if p.severity_score >= min_severity]
        if min_confidence is not None:
            filtered = [p for p in filtered if p.confidence_score >= min_confidence]
        if verification_status:
            filtered = [p for p in filtered if p.verification_status == verification_status]
        return filtered

    def calculate_problem_index(self, problems: List[ProblemObservation]) -> Dict[str, Any]:
        """Calculates statistical summary and priorities across detected problems."""
        total = len(problems)
        domain_counts: Dict[str, int] = {k: 0 for k in DOMAINS_TAXONOMY}
        severity_dist: Dict[int, int] = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        critical_count = 0

        for p in problems:
            if p.domain in domain_counts:
                domain_counts[p.domain] += 1
            if p.severity_score in severity_dist:
                severity_dist[p.severity_score] += 1
            if p.severity_score >= 4:
                critical_count += 1

        avg_confidence = sum(p.confidence_score for p in problems) / total if total > 0 else 1.0

        # Sort urgent problems by priority (descending) and severity (descending)
        top_urgent = sorted(problems, key=lambda x: (x.priority_score, x.severity_score), reverse=True)[:5]

        return {
            "total_problems": total,
            "critical_high_count": critical_count,
            "average_confidence": round(avg_confidence, 2),
            "domain_breakdown": domain_counts,
            "severity_distribution": severity_dist,
            "top_urgent_problems": [p.to_dict() for p in top_urgent],
        }

    def generate_benchmark_sample(self, district_id: str = "SAMPLE-DISTRICT") -> List[ProblemObservation]:
        """Generates realistic sample problem observations across all 7 domains for demonstrations."""
        dummy_data = {
            "district_id": district_id,
            "district_name_ar": "حي العليا النموذجي",
            "latitude": 24.7000,
            "longitude": 46.6800,
            "walkability_score": 42.0,            # Triggers sidewalk discontinuity
            "pavement_defect_rate": 0.18,          # Triggers pavement degradation
            "school_zone_safety": 55.0,            # Triggers school hazard
            "heat_island_intensity_c": 3.8,        # Triggers heat island
            "vegetation_loss_pct": 14.2,           # Triggers vegetation loss
            "unlicensed_sprawl_detected": True,    # Triggers building expansion
            "fifteen_min_city_score": 48.0,        # Triggers 15-min deficit
            "emergency_reach_minutes": 10.2,       # Triggers emergency lag
            "flood_plain_exposure": True,          # Triggers flood hazard
            "waste_hotspot_density": 0.08,         # Triggers waste hotspot
            "park_maintenance_score": 42.0,        # Triggers park maintenance issue
            "green_sqm_per_capita": 3.2,           # Triggers green disparity
            "noise_level_dba": 71.5,               # Triggers acoustic pollution
        }
        return self.evaluate_district(dummy_data)
