"""Global Change & Compliance Observer.

Discovers spatial and built-environment changes, classifies regulatory compliance
risk, links findings with dated evidence, and enforces strict ethical boundaries
preventing premature legal accusations.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class EvidenceClassification(str, Enum):
    A_VISUAL_CHANGE = "visual_change"                         # تغير بصري مكتشف
    B_UNUSUAL_PATTERN = "unusual_pattern"                     # تغير غير معتاد يستحق التحقيق
    C_REGULATORY_CONFLICT = "regulatory_conflict_review"     # تعارض محتمل مع قاعدة تنظيمية موثقة
    D_VERIFIED_INFRACTION = "verified_infraction"             # حالة محققة رسمياً من جهة مخولة


class ChangeCategory(str, Enum):
    BUILDING_FOOTPRINTS = "building_footprints"               # تغير حدود المباني أو ظهور مبانٍ جديدة
    URBAN_EXPANSION = "urban_expansion"                       # توسع عمراني غير معتاد مقارنة بالتاريخي
    LAND_USE_SHIFT = "land_use_shift"                         # تغيرات في استخدام الأراضي
    VEGETATION_LOSS = "vegetation_loss"                       # إزالة الغطاء النباتي وتراجع الأحزمة الخضراء
    WATER_COASTLINE = "water_coastline"                       # تغيرات مجاري السيول أو السواحل
    EARTHWORKS = "earthworks_excavation"                      # حفر وأعمال أرضية واسعة
    PROTECTED_ENCROACHMENT = "protected_area_encroachment"   # تعديات محتملة على مناطق حماية معلنة
    WASTE_DUMPING = "waste_dumping"                           # تغيرات مكبات النفايات وتراكمات غير مصرحة
    INFRASTRUCTURE_ROADS = "infrastructure_roads"             # شق طرق أو تعديلات في الشبكة
    INDUSTRIAL_CONSTRUCTION = "industrial_construction"       # منشآت ومواقع إنشاءات صناعية


@dataclass
class ChangeObservationCard:
    observation_id: str
    category: ChangeCategory
    classification: EvidenceClassification
    district_name: str
    location_name: str
    coordinates: List[float]                  # [lon, lat]
    polygon_geojson: Optional[Dict[str, Any]]
    date_previous: str
    date_current: str
    estimated_area_m2: float
    confidence_score: float                   # 0.0 to 1.0
    regulatory_rule_id: Optional[str]
    regulatory_rule_description: Optional[str]
    regulatory_source_reference: Optional[str]
    unverified_limitations: List[str]
    suggested_action: str                     # "field_verify", "regulatory_audit", "monitor", "insufficient_evidence"
    evidence_images: List[Dict[str, str]]
    created_at_utc: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class GlobalChangeObserver:
    """Manages spatial change detection registry and regulatory alignment audits."""

    def __init__(self) -> None:
        self._seed_records: List[ChangeObservationCard] = self._create_seed_observations()

    def _create_seed_observations(self) -> List[ChangeObservationCard]:
        return [
            ChangeObservationCard(
                observation_id="chg-sa-2026-001",
                category=ChangeCategory.BUILDING_FOOTPRINTS,
                classification=EvidenceClassification.C_REGULATORY_CONFLICT,
                district_name="حي النرجس، الرياض",
                location_name="شمال طريق الملك سلمان، مجاور لمخطط معتمد",
                coordinates=[46.662, 24.845],
                polygon_geojson={
                    "type": "Polygon",
                    "coordinates": [[[46.661, 24.844], [46.663, 24.844], [46.663, 24.846], [46.661, 24.846], [46.661, 24.844]]],
                },
                date_previous="2025-10-10",
                date_current="2026-10-08",
                estimated_area_m2=2400.0,
                confidence_score=0.92,
                regulatory_rule_id="REG-RIY-SETBACK-104",
                regulatory_rule_description="اشتراطات الارتداد النظامي وحرم الطرق الشريانية",
                regulatory_source_reference="كود البناء السعودي ودليل التخطيط العمراني لأمانة منطقة الرياض",
                unverified_limitations=[
                    "صور الأقمار الصناعية ترصد الهيكل الخارجي ولا تثبت وجود أو عدم وجود ترخيص بناء إلكتروني صادر.",
                    "البت النهائي بوجود مخالفة يستلزم مطابقة رقم الصك ورخصة البناء في منصة 'بلدي'.",
                ],
                suggested_action="field_verify",
                evidence_images=[
                    {"label": "قبل (2025-10)", "url": "https://tiles.maps.eox.at/..."},
                    {"label": "بعد (2026-10)", "url": "https://tiles.maps.eox.at/..."},
                ],
            ),
            ChangeObservationCard(
                observation_id="chg-sa-2026-002",
                category=ChangeCategory.VEGETATION_LOSS,
                classification=EvidenceClassification.A_VISUAL_CHANGE,
                district_name="حي المعادي، القاهرة",
                location_name="منطقة الحزام الشجري المتاخم للمسار الدائري",
                coordinates=[31.280, 29.960],
                polygon_geojson=None,
                date_previous="2025-06-15",
                date_current="2026-09-20",
                estimated_area_m2=6500.0,
                confidence_score=0.86,
                regulatory_rule_id=None,
                regulatory_rule_description="حماية المسطحات الشجرية العامة ومقاومة التصحر",
                regulatory_source_reference="مؤشرات التخطيط البيئي",
                unverified_limitations=[
                    "الانحسار قد يكون ناتجاً عن جفاف موسمي أو أعمال تهذيب وتشذيب مصرحة.",
                ],
                suggested_action="monitor",
                evidence_images=[
                    {"label": "Sentinel-2 NDVI سابق", "url": "https://..."},
                    {"label": "Sentinel-2 NDVI حديث", "url": "https://..."},
                ],
            ),
            ChangeObservationCard(
                observation_id="chg-sa-2026-003",
                category=ChangeCategory.EARTHWORKS,
                classification=EvidenceClassification.B_UNUSUAL_PATTERN,
                district_name="حي الروضة، جدة",
                location_name="أرض فضاء بالقرب من محطة تصريف مياه الأمطار",
                coordinates=[39.162, 21.570],
                polygon_geojson=None,
                date_previous="2026-04-10",
                date_current="2026-10-05",
                estimated_area_m2=4100.0,
                confidence_score=0.89,
                regulatory_rule_id="REG-ENV-EARTH-02",
                regulatory_rule_description="تنظيم أعمال الحفر والتسوية وحظر إلقاء المخلفات",
                regulatory_source_reference="نظام إدارة النفايات البلدية والبيئية",
                unverified_limitations=[
                    "لا يمكن التمييز بين تسوية لأعمال مشروع بنية تحتية رسمي وبين تجريف عشوائي دون بيانات المشروع.",
                ],
                suggested_action="regulatory_audit",
                evidence_images=[],
            ),
        ]

    def list_observations(
        self,
        category: Optional[ChangeCategory] = None,
        min_confidence: float = 0.5,
    ) -> List[ChangeObservationCard]:
        res = self._seed_records
        if category:
            res = [r for r in res if r.category == category]
        return [r for r in res if r.confidence_score >= min_confidence]

    def get_observation(self, obs_id: str) -> Optional[ChangeObservationCard]:
        for r in self._seed_records:
            if r.observation_id == obs_id:
                return r
        return None
