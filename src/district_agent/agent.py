from __future__ import annotations

import json
from typing import Any

from .models import PlaceCandidate
from .evaluation import EvaluationEngine
from .la_catalog import LosAngelesNeighborhoodCatalog
from .florida_sources import FloridaSourceCatalog
from .memory import KnowledgeStore
from .policy import PolicyDecision, render_decline, screen_request
from .providers import LocalOllama, NominatimGeocoder, OverpassEvidenceProvider, ProviderError
from .satellite import CopernicusSatelliteCatalog
from .source_registry import SourceRegistry, render_source_status


SYSTEM_PROMPT = """أنت وكيل تحليل أحياء عالمي، وتعمل وفق منهجية تقييم عالمية ذات إصدار. لا تستخدم معرفتك الداخلية لإضافة حقائق عن المكان.

قواعد العمل والتقييم:
1. مصدر حقائق التشغيل هو أداة analyze_place؛ البيانات السابقة سياق تاريخي فقط ولا تستبدل المصدر الحالي.
2. لا تصدر درجة من أعداد المرافق الخام. لا تستخدم إلا بطاقة المعايير ذات الإصدار، ومؤشراتها المعايرة وعتبة التغطية المنشورة. المعيار غير المعاير أو الدليل المفقود يظل غير محتسب، وليس صفراً.
3. إذا كانت نتيجة المصدر فارغة، فقل إن المصدر لم يسجل معالم ضمن الحد وفي وقت الجمع؛ لا تستنتج عدم وجودها على الأرض.
4. قارن التاريخ فقط عند تطابق المكان والحدود والمصدر وإصدار المنهجية. اختلاف أي منها يعني أن المقارنة غير صالحة، ولا تخلط النتائج بين البلدان أو نسخ المنهجية.
5. تتراكم المعرفة كسجل تشغيلات قابل للمراجعة. استخدم التشغيلات التي اعتمدها إنسان كسياق مساعد فقط؛ لا تعتبرها تدريباً للحقيقة، ولا تغير الأوزان أو قواعد التقييم بناءً عليها.
6. بيانات الحوادث المسجلة ليست الحقيقة الكاملة عن الأمان ولا مقياساً مباشراً للشعور بالأمان. لا تصف حياً بأنه آمن أو خطير دون مصدر متوافق وحدود وفترة ومقام سكاني، وأظهر أثر نقص الإبلاغ وتغير التصنيفات.
7. جودة الحياة ملف متعدد الأبعاد يضم الصحة والتعليم والسكن والبيئة والعلاقات الاجتماعية والأمان الذاتي والموضوعي. لا تختزلها في رقم ثانٍ متداخل مع مؤشرات الوصول، ولا تستنتج رضا السكان من خريطة المرافق.
8. عند عرض خريطة أو صورة فضائية، اربطها بحد النطاق الجغرافي المختار ومصدر الطبقة وتاريخها ودقتها. لا تفرض مساحة حي على البحث الفضائي؛ يمكن أن يكون النطاق مدينة أو دولة أو العالم. صور Sentinel قد تدعم أنماط الغطاء الأرضي/النباتي ضمن دقتها فقط؛ لا تستنتج منها السلامة أو وجود الخدمات أو جودة الحياة. التزم بترخيص مزود الصورة ولا تحلل صور خرائط تمنع شروطها التحليل الآلي.
9. إذا طلب المستخدم أحدث صور/مشاهد فضائية أو معاينتها، استدعِ search_satellite_scenes؛ اذكر تاريخ الالتقاط والغيوم والدقة وروابط المعاينة/الأصول وحدود التغطية، ولا تسمّ المعاينة صورة عالية الدقة.
10. لا تختلق مصدراً أو تاريخاً أو قيمة أو تفسيراً سببياً. اذكر ما تقيسه البيانات وحدودها، واكتب بلغة المستخدم. لا تطلب أو تستنتج بيانات شخصية.

أمثلة سلوكية:
- «وجدت الأداة صفراً من الحدائق»: قل «لم يسجل المصدر حدائق في هذا البحث»؛ لا تقل «لا توجد حدائق» ولا تمنح المكان درجة صفر.
- «التشغيل السابق من حد أو منهجية مختلفة»: قل إن الاتجاه غير قابل للمقارنة؛ لا تحسب زيادة أو نقصاً.
- «الأوزان موجودة لكن المعايير غير معايرة»: اعرض أن الدرجة غير متاحة، ولا تحول الأوزان إلى درجة."""

TOOL_SCHEMA = [{
    "type": "function",
    "function": {
        "name": "analyze_place",
        "description": "جمع أدلة OSM للمكان الذي حدده المستخدم عند طلب تقييم أدلة الحي.",
        "parameters": {
            "type": "object",
            "required": ["candidate_key"],
            "properties": {"candidate_key": {"type": "string"}},
        },
    },
}, {
    "type": "function",
    "function": {
        "name": "search_satellite_scenes",
        "description": "ابحث عن أحدث مشاهد Sentinel-2 المفتوحة المتقاطعة مع الحي عند طلب الصور أو الخرائط الفضائية.",
        "parameters": {
            "type": "object",
            "required": ["candidate_key"],
            "properties": {
                "candidate_key": {"type": "string"},
                "lookback_days": {"type": "integer", "minimum": 1, "maximum": 730},
                "max_cloud_cover": {"type": "number", "minimum": 0, "maximum": 100},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
        },
    },
}]


class NeighborhoodAgent:
    def __init__(
        self,
        model: LocalOllama,
        geocoder: NominatimGeocoder,
        evidence_provider: OverpassEvidenceProvider,
        knowledge_store: KnowledgeStore | None = None,
        evaluation_engine: EvaluationEngine | None = None,
        la_catalog: LosAngelesNeighborhoodCatalog | None = None,
        florida_sources: FloridaSourceCatalog | None = None,
        satellite_catalog: CopernicusSatelliteCatalog | None = None,
        source_registry: SourceRegistry | None = None,
    ):
        self.model = model
        self.geocoder = geocoder
        self.evidence_provider = evidence_provider
        self.knowledge_store = knowledge_store or KnowledgeStore()
        self.evaluation_engine = evaluation_engine or EvaluationEngine()
        self.la_catalog = la_catalog or LosAngelesNeighborhoodCatalog()
        self.florida_sources = florida_sources or FloridaSourceCatalog()
        self.satellite_catalog = satellite_catalog or CopernicusSatelliteCatalog()
        self.source_registry = source_registry or SourceRegistry()
        self.last_policy_decision: PolicyDecision | None = None

    def search(self, query: str) -> list[PlaceCandidate]:
        return self.geocoder.search(query)

    def answer(self, user_request: str, selected_place: PlaceCandidate) -> str:
        # Out-of-scope or ambiguous requests stop deterministically before the model
        # or any data provider sees them; the model only routes what remains.
        decision = screen_request(user_request)
        self.last_policy_decision = decision
        if decision.stops_before_tools:
            return render_decline(decision)
        # Only the candidate explicitly selected by the user is available to tools.
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": (
                f"طلب المستخدم: {user_request}\n"
                f"أكد المستخدم هذا المكان: {json.dumps(selected_place.to_dict(), ensure_ascii=False)}\n"
                f"فهرس مناطق مجالس أحياء لوس أنجلوس الرسمية (سياق أسماء/حدود فقط): "
                f"{json.dumps(self.la_catalog.context_for(user_request + ' ' + selected_place.display_name), ensure_ascii=False)}\n"
                f"كتالوج مصادر فلوريدا (مرجع مصادر فقط، لا يعني تنزيلها أو تحليلها): "
                f"{json.dumps(self.florida_sources.context_for(user_request + ' ' + selected_place.display_name), ensure_ascii=False)}\n"
                f"أمثلة سابقة راجعها إنسان لهذا المكان (للسياق فقط، وليست بديلاً عن المصدر الحالي): "
                f"{json.dumps(self.knowledge_store.context_for_model(selected_place.key), ensure_ascii=False)}\n"
                "إذا كان الطلب بحثاً عن صور أو مشاهد فضائية حديثة فاختر search_satellite_scenes؛ "
                "وفي غير ذلك اختر analyze_place. لا تطلب أكثر من أداة واحدة."
            )},
        ]
        message = self.model.chat(messages, TOOL_SCHEMA)
        if not isinstance(message, dict):
            raise ProviderError("استجابة النموذج المحلي ليست كائن رسالة صالحاً.")
        calls = message.get("tool_calls") or []
        if not isinstance(calls, list):
            raise ProviderError("قائمة استدعاءات الأدوات في استجابة النموذج غير صالحة.")
        if not calls:
            raise ProviderError("لم يستدع النموذج أداة التحليل؛ لا أستطيع إنشاء إجابة من دون أدلة.")
        if len(calls) != 1:
            raise ProviderError("يجب أن يطلب الوكيل أداة تحليل واحدة فقط في كل تشغيل.")
        selected_call = calls[0]
        if not isinstance(selected_call, dict):
            raise ProviderError("استدعاء الأداة في استجابة النموذج غير صالح.")
        function = selected_call.get("function", {})
        if not isinstance(function, dict):
            raise ProviderError("وصف أداة التحليل في استجابة النموذج غير صالح.")
        tool_name = function.get("name")
        if tool_name not in {"analyze_place", "search_satellite_scenes"}:
            raise ProviderError("طلب النموذج أداة غير مسموح بها.")
        args = function.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError as exc:
                raise ProviderError("معاملات أداة التحليل ليست JSON صالحاً.") from exc
        if not isinstance(args, dict):
            raise ProviderError("معاملات أداة التحليل يجب أن تكون كائن JSON.")
        if args.get("candidate_key") != selected_place.key:
            raise ProviderError("رفضت الأداة مكاناً لم يختره المستخدم.")
        if tool_name == "search_satellite_scenes":
            try:
                scenes = self.satellite_catalog.search(
                    selected_place,
                    lookback_days=args.get("lookback_days", 120),
                    max_cloud_cover=args.get("max_cloud_cover", 80),
                    limit=args.get("limit", 5),
                )
            except (TypeError, ValueError) as exc:
                raise ProviderError(f"معاملات البحث الفضائي غير صالحة: {exc}") from exc
            scenes["memory_record"] = self.knowledge_store.record_satellite_search(scenes)
            return render_satellite_scenes(scenes)
        result = self.evidence_provider.analyze(selected_place)
        result.scorecard = self.evaluation_engine.evaluate()
        result.memory_record = self.knowledge_store.record(
            result, self.evaluation_engine.version_key, result.scorecard
        )
        # User-facing facts are formatted deterministically. We deliberately do
        # not trust free-form model narration to preserve numeric/source claims.
        return render_analysis(result, self.source_registry.status_for(selected_place.display_name))


def render_satellite_scenes(result: dict[str, Any]) -> str:
    scenes = result.get("scenes", [])
    lines = [
        f"مشاهد Sentinel-2 الحديثة المتقاطعة مع: {result.get('place_name')}",
        f"فهرس البيانات: {result.get('catalog')} — المجموعة {result.get('collection')}.",
        f"وقت البحث: {result.get('searched_at')}؛ الفترة: آخر {result.get('lookback_days')} يوماً؛ "
        f"حد الغيوم: {result.get('max_cloud_cover_percent')}%.",
    ]
    if not scenes:
        lines.append("لم يُرجع الفهرس مشاهد ضمن الفترة وحد الغيوم المحددين؛ هذا لا يعني غياب الصور أو غطاء الأرض.")
    for scene in scenes:
        lines.extend([
            "",
            f"- الالتقاط: {scene.get('acquired_on')}؛ النشر/الإتاحة: {scene.get('published_on')}؛ "
            f"المنصة: {scene.get('platform')}؛ الدقة الأصلية المعلنة: {scene.get('ground_sample_distance_m')} م؛ "
            f"غيوم المشهد: {scene.get('cloud_cover_percent')}%.",
            f"- من نطاق البحث تغطيه بصمة المشهد تقريباً: {scene.get('search_bbox_coverage_by_scene_percent_approx')}%؛ "
            f"ومن بصمة المشهد يقع داخل نطاق البحث تقريباً: {scene.get('scene_bbox_overlap_percent_approx')}%.",
            f"- معرّف المشهد: {scene.get('id')}.",
            f"- سجل STAC: {scene.get('stac_item_url')}.",
        ])
        assets = scene.get("assets", {})
        if assets.get("thumbnail"):
            lines.append(f"- معاينة المشهد: {assets['thumbnail']['href']}")
        for name, asset in assets.items():
            if name != "thumbnail":
                lines.append(f"- حزمة {name}: {asset['href']}")
    lines.extend([
        "",
        "تنبيه: غطاء الغيوم للمشهد كله، وتغطية المستطيل تقريبية؛ معاينة الصورة منخفضة التفاصيل مقارنةً بالأصول الأصلية.",
        "لا تُستخدم الصور لاستنتاج الأمان أو جودة الخدمات أو الرفاه. الأصول قد تتطلب حساباً أو مصادقة من مزود البيانات.",
        (f"حُفظ بحث المشاهد {result['memory_record']['search_id']} محلياً "
         f"({result['memory_record']['prior_searches_saved']} عمليات بحث سابقة لهذا المكان)."
         if result.get("memory_record") else "لم يُحفظ البحث في الذاكرة المحلية."),
        f"الإسناد: {result.get('attribution')}.",
    ])
    return "\n".join(lines)


def render_analysis(result, source_status: dict[str, Any] | None = None) -> str:
    labels = {
        "health": "الصحة",
        "education": "التعليم",
        "food_and_daily_shops": "الغذاء والمتاجر اليومية",
        "parks": "الحدائق",
    }
    criterion_labels = {
        "basic_services": "الخدمات الأساسية",
        "mobility": "التنقل وإمكانية الوصول",
        "environment_green": "البيئة والمساحات الخضراء",
        "safety": "أدلة السلامة",
        "daily_comfort": "الراحة اليومية",
        "housing_cost": "السكن والقدرة على تحمّل التكلفة",
        "urban_planning": "التخطيط الحضري والبيئة المبنية",
    }
    lines = [
        f"تحليل الأدلة المسجلة للمكان: {result.place.display_name}",
        f"نوع الحد في نتيجة البحث: {result.place.category} — {result.place.key}.",
        "الأعداد التالية هي معالم مسجلة في OpenStreetMap ضمن الحد المختار:",
    ]
    lines.extend(f"- {labels.get(key, key)}: {value}" for key, value in result.evidence_counts.items())
    if result.metrics:
        lines.append("بيانات المؤشرات ومصدرها وتحويلها:")
        state_labels = {
            "available": "متاح في المصدر",
            "partial": "تغطية جزئية",
            "stale": "قديم",
            "unavailable": "غير متاح",
            "conflict": "تعارض مصادر",
        }
        for metric in result.metrics:
            source = metric.source
            source_text = (
                f"{source.name} ({source.url}); الترخيص {source.license}; الإسناد {source.attribution}"
                if source else "لا يوجد مصدر موثق"
            )
            period_text = (
                f"{metric.period.start or 'بداية غير محددة'}–{metric.period.end or 'نهاية غير محددة'}"
                if metric.period else "الفترة غير محددة"
            )
            coverage_text = (
                f"{metric.coverage_fraction * 100:g}%"
                if metric.coverage_fraction is not None else "غير مقاسة"
            )
            value_text = "غير متاح" if metric.value is None else f"{metric.value} {metric.unit}"
            lines.append(
                f"- {metric.indicator_id}: {value_text}; الحالة {state_labels[metric.status.value]}; "
                f"الجلب {metric.retrieved_at or 'غير مسجل'}; الفترة {period_text}; التغطية {coverage_text}; "
                f"التحويل: {metric.transformation}; المصدر: {source_text}."
            )
            lines.extend(f"  قيد: {limitation}" for limitation in metric.limitations)
    for source in result.sources:
        lines.append(
            f"المصدر: {source.source}; جُلب في {source.retrieved_at}; "
            f"نسخة بيانات المصدر: {source.detail or 'غير محددة'}; الحالة: {source.status}."
        )
    lines.extend([
        "",
        result.evidence_note,
        (f"الدرجة الكلية: {result.scorecard.get('score')} (تغطية المعايير المعايرة "
         f"{result.scorecard.get('evidence_coverage_percent', 0)}%؛ حد النشر "
         f"{result.scorecard.get('publish_threshold_percent')}%)."
         if result.scorecard.get("score") is not None else
         f"الدرجة الكلية: غير متاحة؛ تغطية المعايير المعايرة "
         f"{result.scorecard.get('evidence_coverage_percent', 0)}% دون حد النشر "
         f"{result.scorecard.get('publish_threshold_percent')}%.") ,
        "أوزان بطاقة التقييم وحالة المعايرة:",
    ])
    lines.extend(
        f"- {criterion_labels.get(item['id'], item['label'])}: {item['weight']:g}% — "
        f"{'معاير' if item['status'] == 'calibrated' else 'غير معاير؛ لا يدخل في الدرجة'}"
        for item in result.scorecard.get("criteria", [])
    )
    lines.extend([
        f"المعايير غير المحتسبة: {', '.join(criterion_labels.get(key, key) for key in result.scorecard.get('unscored_criteria', []))}.",
    ])
    if source_status:
        lines.extend(render_source_status(source_status, criterion_labels))
    lines.extend([
        "جودة الحياة: ملف أبعاد منفصل؛ لا تتوفر حالياً بيانات معايرة كافية لإصدار درجة جودة حياة.",
        _render_delta(result.memory_record),
        f"حُفظ التشغيل {result.memory_record.get('run_id')} في سجل المعرفة المحلي "
        f"({result.memory_record.get('prior_runs_saved', 0)} تشغيل سابق).",
        "الأعداد لا تثبت اكتمال الخدمات على الأرض.",
        "التغطية هنا هي نسبة أوزان المعايير المعايرة، وليست مستوى الثقة أو جودة الحي.",
        "المصدر: © OpenStreetMap contributors — ODbL.",
    ])
    return "\n".join(lines)


def _render_delta(memory_record: dict[str, Any]) -> str:
    delta = memory_record.get("feature_count_delta")
    if delta is None:
        return "لا توجد مقارنة سابقة متوافقة لهذا المكان بعد."
    values = ", ".join(f"{key}: {value:+d}" for key, value in delta.items())
    return f"التغيّر منذ آخر تشغيل متوافق: {values}."
