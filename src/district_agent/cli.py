from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

from .agent import NeighborhoodAgent
from .la_catalog import LosAngelesNeighborhoodCatalog
from .memory import KnowledgeStore
from .models import PlaceCandidate
from .providers import LocalOllama, NominatimGeocoder, OverpassEvidenceProvider, ProviderError
from .osm_quality import OhsomeHistoryProvider
from .satellite import CopernicusSatelliteCatalog
from .source_registry import SourceRegistry
from .vision import ImageEvidenceMetadata, NeighborhoodImageAnalyzer


NOMINATIM_NOTICE = (
    "سيُرسل اسم المكان الذي كتبته إلى خدمة Nominatim التابعة لـ OpenStreetMap للبحث مرة واحدة. "
    "الخدمة العامة ليست للبحث التلقائي أو الجماعي، وتخضع لحد أقصى طلب واحد في الثانية. "
    "السياسة: https://operations.osmfoundation.org/policies/nominatim/"
)


def _select_candidate(candidates):
    selectable = [candidate for candidate in candidates if candidate.has_boundary]
    if not selectable:
        print("لم أجد مضلع حي مناسباً ضمن النتائج؛ لن أخمّن حدود الحي.")
        if candidates:
            print("نتائج البحث التي رُفضت لعدم امتلاكها حدّاً قابلاً للتحليل:")
            for candidate in candidates:
                print(f"- {candidate.display_name} [{candidate.osm_type}/{candidate.osm_id}; {candidate.category}]")
            print("أضف اسم المدينة والدولة أو استخدم اسماً محلياً أدق للحي.")
        else:
            print("لم يُرجع البحث نتائج. تحقق من كتابة الاسم والاتصال بالخدمة.")
        return None
    if len(selectable) == 1:
        return selectable[0]
    print("اختر المكان المطابق؛ لن أحلل نتيجة ملتبسة تلقائياً:")
    for index, candidate in enumerate(selectable, start=1):
        print(f"{index}. {candidate.display_name} [{candidate.key}; {candidate.category}]")
    try:
        choice = int(input("رقم المكان: ").strip())
    except (ValueError, EOFError):
        return None
    return selectable[choice - 1] if 1 <= choice <= len(selectable) else None


def _candidate_from_bbox(bounds: tuple[float, float, float, float]) -> PlaceCandidate:
    identity = int(hashlib.sha256(",".join(f"{value:.8f}" for value in bounds).encode()).hexdigest()[:12], 16)
    return PlaceCandidate(
        "bbox", identity, f"Custom WGS84 area {bounds}", "custom_bbox",
        bbox=bounds, has_boundary=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="وكيل عالمي لتحليل أدلة الأحياء من مصادر جغرافية.")
    parser.add_argument("place", nargs="?", help="اسم الحي/المكان، مع المدينة والدولة لتجنب الالتباس")
    parser.add_argument("--request", help="طلب الوكيل عن الحي المحدد، مثل البحث عن مشاهد فضائية")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--history", metavar="OSM_KEY", help="عرض السجل التراكمي لمعرف مثل relation/123")
    actions.add_argument("--review-run", metavar="RUN_ID", help="مراجعة تشغيل محفوظ قبل استخدامه كحالة معتمدة")
    actions.add_argument("--review-observation", metavar="OBSERVATION_ID", help="مراجعة ملاحظة بصرية محفوظة")
    actions.add_argument("--visual-history", metavar="PLACE_KEY", help="عرض سجل الملاحظات البصرية لمفتاح مكان")
    actions.add_argument("--analyze-image", metavar="IMAGE_PATH", help="تحليل صورة جوية/فضائية محلية مرخصة كملاحظات أولية فقط")
    actions.add_argument("--list-la-neighborhoods", action="store_true", help="عرض مناطق مجالس الأحياء الرسمية في لوس أنجلوس")
    actions.add_argument("--satellite-scenes", action="store_true", help="البحث عن أحدث مشاهد Sentinel-2 لأي نطاق جغرافي محدد")
    actions.add_argument("--source-status", metavar="PLACE_TEXT", help="عرض حالة المصادر لكل معيار لاسم مكان، دون أي طلب شبكة")
    actions.add_argument("--osm-history", action="store_true", help="سلسلة سنوية لأعداد معالم OSM ومؤشر تشبع الرسم عبر ohsome (يتطلب OHSOME_API_KEY)")
    actions.add_argument("--badge-agent-benchmark", choices=["template", "ollama"],
                         help="اختبار إجابات الوكيل عن الأوسمة والأسباب والبنية (20 حالة)؛ ollama يقيس سرد النموذج المحلي")
    actions.add_argument("--satellite-history", metavar="PLACE_KEY", help="عرض سجل بحث الصور الفضائية لمعرف مكان")
    parser.add_argument("--satellite-bbox", nargs=4, type=float, metavar=("WEST", "SOUTH", "EAST", "NORTH"),
                        help="حدود WGS84 مخصصة للبحث الفضائي؛ تقبل نطاقاً محلياً أو دولة أو العالم")
    parser.add_argument("--review-status", choices=["approved", "corrected", "rejected"])
    parser.add_argument("--review-note", default="")
    parser.add_argument("--image-metadata", metavar="JSON_PATH", help="ملف JSON يحوي place_key وبيانات مصدر الصورة وترخيصها وحدودها ودقتها")
    parser.add_argument("--model", default=os.getenv("DISTRICT_AGENT_MODEL", "qwen3.5:9b"), help="اسم نموذج Ollama المحلي")
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    parser.add_argument("--satellite-days", type=int, default=120, help="الفترة السابقة للبحث الفضائي (1-730 يوماً)")
    parser.add_argument("--satellite-cloud-cover", type=float, default=80, help="أقصى غطاء غيوم للمشهد (0-100%%)")
    parser.add_argument("--satellite-limit", type=int, default=5, help="عدد المشاهد الفضائية المطلوبة (1-20)")
    args = parser.parse_args(argv)

    if args.badge_agent_benchmark:
        from . import agent_eval
        from .server import ApiError, Platform, RateLimiter, TTLCache

        def offline(*_):
            raise ApiError(502, "model disabled for template benchmark")

        platform = Platform(cache=TTLCache(":memory:"), limiter=RateLimiter(sleep=lambda s: None),
                            user_agent="DistrictIntelligence/benchmark (contact: local)", model=args.model, ollama_url=args.ollama_url)
        if args.badge_agent_benchmark == "template":
            platform.fetch = offline
        report = agent_eval.run(platform)
        for result in report["results"]:
            mark = "✓" if result["passed"] else "✗"
            print(f"{mark} {result['id']} [{result['source']}] {'; '.join(result['failures'])}")
        print(f"\nالنتيجة: {report['passed']}/{report['cases']} ({report['pass_rate']}%)")
        return 0 if report["passed"] == report["cases"] else 1

    if args.list_la_neighborhoods:
        catalog = LosAngelesNeighborhoodCatalog()
        print("\n".join(catalog.names()))
        print(f"\nالمجموع: {len(catalog.records)} منطقة مجلس حي رسمية؛ ليست قائمة شاملة لكل الأسماء المحلية.")
        return 0
    store = KnowledgeStore()
    if args.analyze_image:
        if (args.place or args.history or args.review_run or args.review_observation
                or args.visual_history or args.review_status or args.review_note):
            parser.error("--analyze-image لا يستخدم مع تحليل مكان أو سجل أو مراجعة تشغيل")
        if not args.image_metadata:
            parser.error("--analyze-image يتطلب --image-metadata")
        try:
            with open(args.image_metadata, encoding="utf-8") as metadata_file:
                payload = json.load(metadata_file)
            place_key = str(payload.pop("place_key", "")).strip()
            if not place_key:
                raise ValueError("ملف metadata يتطلب place_key غير فارغ.")
            metadata = ImageEvidenceMetadata(**{
                **payload,
                "bbox_wgs84": tuple(payload["bbox_wgs84"]),
            })
            image_path = args.analyze_image
            suffix = os.path.splitext(image_path)[1].lower()
            mime_type = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}.get(suffix)
            if not mime_type:
                raise ValueError("امتداد الصورة يجب أن يكون .jpg أو .jpeg أو .png")
            with open(image_path, "rb") as image_file:
                result = NeighborhoodImageAnalyzer(
                    LocalOllama(args.model, args.ollama_url)
                ).analyze(
                    image_file.read(), mime_type, metadata,
                    prior_approved_observations=store.approved_visual_context(place_key),
                )
            observation_id = store.record_visual_observation(place_key, result)
        except (OSError, json.JSONDecodeError, TypeError, KeyError, ProviderError, ValueError) as exc:
            print(f"تعذر تحليل الصورة: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"observation_id": observation_id, **result}, ensure_ascii=False, indent=2))
        print("\nهذه ملاحظات غير مراجعة، ولا تدخل في درجات التقييم.")
        return 0
    if args.visual_history:
        print(json.dumps(store.visual_history(args.visual_history), ensure_ascii=False, indent=2))
        return 0
    if args.review_observation:
        if not args.review_status:
            parser.error("--review-observation يتطلب --review-status")
        try:
            store.review_visual_observation(args.review_observation, args.review_status, args.review_note)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"تم حفظ حالة مراجعة الملاحظة البصرية: {args.review_status}")
        return 0
    if args.history:
        print(json.dumps(store.history(args.history), ensure_ascii=False, indent=2))
        return 0
    if args.review_run:
        if not args.review_status:
            parser.error("--review-run يتطلب --review-status")
        try:
            store.mark_reviewed(args.review_run, args.review_status, args.review_note)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"تم حفظ حالة المراجعة: {args.review_status}")
        return 0
    if args.source_status:
        print(json.dumps(SourceRegistry().status_for(args.source_status), ensure_ascii=False, indent=2))
        return 0
    if args.osm_history:
        if bool(args.satellite_bbox) == bool(args.place):
            parser.error("--osm-history يتطلب اسم مكان أو --satellite-bbox WEST SOUTH EAST NORTH، وليس كليهما")
        try:
            if args.satellite_bbox:
                selected = _candidate_from_bbox(tuple(args.satellite_bbox))
            else:
                print(NOMINATIM_NOTICE)
                selected = _select_candidate(NominatimGeocoder().search(args.place))
            if selected is None:
                return 2
            print(json.dumps(OhsomeHistoryProvider().history(selected), ensure_ascii=False, indent=2))
            return 0
        except (ProviderError, ValueError) as exc:
            print(f"تعذر جلب تاريخ OSM: {exc}", file=sys.stderr)
            return 1
    if args.satellite_history:
        print(json.dumps(store.satellite_history(args.satellite_history), ensure_ascii=False, indent=2))
        return 0
    if args.satellite_scenes:
        if args.request:
            parser.error("استخدم --request مع تحليل الوكيل، أو --satellite-scenes للبحث المباشر، وليس كليهما")
        if args.satellite_bbox and args.place:
            parser.error("استخدم اسم المكان أو --satellite-bbox، وليس كليهما")
        if not args.satellite_bbox and not args.place:
            parser.error("--satellite-scenes يتطلب اسم مكان أو --satellite-bbox WEST SOUTH EAST NORTH")
        try:
            if args.satellite_bbox:
                selected = _candidate_from_bbox(tuple(args.satellite_bbox))
            else:
                print(NOMINATIM_NOTICE)
                geocoder = NominatimGeocoder()
                selected = _select_candidate(geocoder.search(args.place))
            if selected is None:
                return 2
            result = CopernicusSatelliteCatalog().search(
                selected,
                lookback_days=args.satellite_days,
                max_cloud_cover=args.satellite_cloud_cover,
                limit=args.satellite_limit,
            )
            result["memory_record"] = store.record_satellite_search(result)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        except (ProviderError, ValueError) as exc:
            print(f"تعذر البحث عن مشاهد الأقمار الصناعية: {exc}", file=sys.stderr)
            return 1
    if not args.place:
        if sys.stdin.isatty():
            try:
                args.place = input("اكتب اسم الحي والمدينة والدولة للتحليل: ").strip()
            except EOFError:
                args.place = ""
        if not args.place:
            parser.error("أدخل اسم مكان للتحليل أو استخدم --history/--review-run")
    if (args.review_status or args.review_note) and not (args.review_run or args.review_observation):
        parser.error("--review-status و--review-note يستخدمان مع --review-run أو --review-observation فقط")

    print(NOMINATIM_NOTICE)
    try:
        geocoder = NominatimGeocoder()
        candidates = geocoder.search(args.place)
        selected = _select_candidate(candidates)
        if selected is None:
            return 2
        agent = NeighborhoodAgent(
            model=LocalOllama(args.model, args.ollama_url),
            geocoder=geocoder,
            evidence_provider=OverpassEvidenceProvider(),
            knowledge_store=store,
        )
        request_text = args.request.strip() if args.request else f"حلل الحي {args.place}"
        if not request_text:
            parser.error("--request لا يقبل نصاً فارغاً")
        print(agent.answer(request_text, selected))
        print("\nإسناد البيانات: © OpenStreetMap contributors — ODbL")
        return 0
    except (ProviderError, ValueError) as exc:
        print(f"تعذر إكمال التحليل: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
