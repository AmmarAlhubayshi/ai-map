# AI Map · District Intelligence AI

مشروع لاستكشاف قابلية العيش في الأحياء باستخدام أدلة مكانية قابلة للتتبع. الدرجة، إن عُرضت، ناتجة عن قواعد معلنة؛ لا يقررها نموذج لغوي.

## حالة النسخة المنشورة

هذه نسخة مصدر تجريبية محلية. بعض وحدات الحركة والموصلات تستخدم أمثلة أو بيانات اصطناعية/محاكاة؛ وجود حالة LIVE أو connected في مثال أو اختبار لا يثبت اتصالًا حيًا أو تغطية إنتاجية. لا تُستخدم المخرجات لتقييم السلامة أو أسعار السكن أو قرارات عالية الأثر. راجع المصدر وتغطية كل مؤشر قبل استخدامه.

لا تتضمن الحزمة قواعد الذاكرة المحلية أو سجل البحث أو مفاتيح الخدمات أو ملفات النماذج أو المشاريع الأخرى التي كانت بجانب هذا المشروع. لم تُشغّل خدمات الخرائط أو Ollama أثناء تجهيز النشر. الفحوص الحالية موثقة في [تقرير تجهيز النشر](docs/knowledge/publication-verification.md).

## الوضع الحالي

يوجد الآن نموذج أولي لنواة وكيل عالمي يستخدم Ollama محلياً لاستدعاء أداة تحليل مقيدة. يجمع أعداد معالم OpenStreetMap لمكان يحدده المستخدم؛ لا يصدر درجة جودة كلية أو يدعي اكتمال تغطية الكوكب. التغطية الإنتاجية ما زالت عملاً لاحقاً.

## لقطات من النموذج الأولي

لقطات محلية سابقة من واجهة الاختبار؛ بياناتها قد تكون محاكاة، ولا تثبت تغطية حية أو إعادة فحص اليوم. إسناد الخرائط ومصادرها ظاهر في الواجهة، وتبقى شروطها الخاصة سارية.

![الكرة الأرضية وواجهة الاستكشاف العربية](docs/media/ai-map-globe.png)

<details><summary>واجهة الوكيل في لقطة اختبار سابقة</summary>

![واجهة الوكيل ومثال حي باستخدام بيانات الاختبار](docs/media/ai-map-agent.png)

</details>

## وثائق المشروع

ابدأ من [فهرس المعرفة](docs/knowledge/00-index.md)، ثم راجع [متطلبات المنتج](docs/knowledge/product-requirements.md) و[خطة الوكيل](docs/knowledge/agent-plan.md). إرشادات الوكلاء في [AGENTS.md](AGENTS.md) و[CLAUDE.md](CLAUDE.md).

لتقييم توجيه الوكيل محلياً دون طلبات إلى خدمات الخرائط: `uv run district-agent-eval --model qwen3.5:9b`. وصف مجموعة v1 وخط الأساس في [معيار الوكيل](docs/knowledge/agent-benchmark-v1.md).

## مبادئ لا نتنازل عنها

- نقص البيانات لا يعني درجة صفرية ولا يعني غياب الخدمة.
- اعرض تغطية الأدلة وجودة المصدر وحداثته منفصلة عن تقييم المكان.
- اربط كل نتيجة بمصدرها وتاريخها وطريقة حسابها.
- يحفظ الوكيل التشغيلات وإصدارات المعايير محلياً، ويعرض التغيّر التاريخي عند قابلية المقارنة.
- بطاقة التقييم تحفظ المجالات السبعة وأوزان الملف المؤسس؛ لا يدخل أي مجال في الدرجة قبل معايرة المؤشر ومصدره.
- الخرائط الفضائية تُحلل لغطاء الأرض والنباتات فقط عند دقتها، ولا تستنتج السلامة منها.
- لا تجعل النموذج يختلق الحقائق أو يحسب الدرجات؛ يستدعي أدوات تعرض أدلة محددة فقط.
- لا تستخدم خدمة Nominatim العامة للإكمال التلقائي أو البحث الجماعي.

## واجهة الكرة الأرضية

```powershell
$env:DISTRICT_AGENT_USER_AGENT = "DistrictIntelligence/0.2 (contact: you@example.com)"
uv run district-agent-web            # ثم افتح http://localhost:8000/ (لا يحفظ شيئاً على القرص؛ --persist-cache لحفظ الطلبات)
```

خادم محلي آمن (127.0.0.1 فقط) يخدم الواجهة ويمرر طلبات Nominatim وOverpass وSTAC وOllama بعد التحقق والتخزين المؤقت. الواجهة: أرض داكنة في الفضاء بخمس طبقات تفاصيل، مدينة ثلاثية الأبعاد، سبعة مؤشرات وصول أولية بحدود تجريبية غير معايرة، أسباب نقص الأدلة، فحص البنية العامة، مقارنة صور الأقمار 2017-2025، جولة في الشارع، بطاقة صورة لكل حي، ووكيل يشرح الأرقام المقاسة فقط. نسب المؤشرات ليست عتبات رسمية أو شهادة، ولا تمثل حالياً قياس WHO أو SDG 11.2.1 الرسمي.

- مراحل المنصة: [platform-phases.md](docs/knowledge/platform-phases.md)
- الأمان: [platform-security.md](docs/knowledge/platform-security.md)
- تصور المشروع للناس والشركات والحكومات: [product-vision.md](docs/knowledge/product-vision.md)

الاختبارات:

```powershell
uv run python -m unittest discover -s tests                     # بايثون
node --test (Get-ChildItem web -Filter *.test.mjs).FullName                                                  # محركات الواجهة
uv run district-agent --badge-agent-benchmark template          # الوكيل والأوسمة (20 حالة)
uv run district-agent --badge-agent-benchmark ollama            # نفس الحالات مع نموذجك المحلي
```

## الخطوة التالية

مراحل البناء وحالتها في [مراحل البناء](docs/knowledge/build-phases.md).

جرّب النموذج الأولي في مناطق من أقاليم متعددة، ثم ابنِ سجل المصادر ومجموعة التقييم العالمية حسب [قائمة العمل](docs/knowledge/backlog.md).

## تشغيل النموذج الأولي محلياً

يتطلب Python 3.11+ و[Ollama](https://ollama.com/). النموذج الافتراضي `qwen3.5:9b` موجود مسبقاً في بيئة التطوير هذه (حجمه نحو 6.6GB)؛ على جهاز آخر نزّله محلياً.

```powershell
uv sync --group dev
ollama pull qwen3.5:9b
$env:DISTRICT_AGENT_USER_AGENT = "DistrictIntelligence/0.1 (contact: you@example.com)"
uv run district-agent --list-la-neighborhoods
uv run district-agent "Al Olaya, Riyadh, Saudi Arabia"
uv run district-agent "Pearl District, Portland, Oregon, USA" --request "اعرض أحدث مشاهد الأقمار الصناعية لهذا الحي"
uv run district-agent --satellite-scenes "Florida, USA"
uv run district-agent --satellite-scenes --satellite-bbox -180 -90 180 90
uv run district-agent --satellite-history relation/7692258
uv run district-agent --history relation/123
uv run district-agent --review-run RUN_ID --review-status approved --review-note "تمت مراجعة المصدر"
uv run district-agent --source-status "Tampa, Florida, USA"
$env:OHSOME_API_KEY = "<مفتاح مجاني من account.heigit.org>"
uv run district-agent --osm-history "Pearl District, Portland, Oregon, USA"
```

دليل التثبيت والتدريب الذاتي وخطة التجربة البصرية لمدة 12 ساعة في [وثيقة التدريب والتشغيل](docs/knowledge/installation-and-12h-training.md). البحث عن بيانات Sentinel-2 متاح الآن؛ تنزيل/قص مشاهد أصلية وتشغيل التدريب البصري الواسع لم يبدأ بعد.

خطة التوسع على الولايات المتحدة، كتالوج المصادر الرسمي المبدئي، قواعد تحليل الصور والاختبار التراكمي موثقة في [خطة الرؤية الوطنية](docs/knowledge/us-national-vision-training.md). يوجد مكوّن برمجي تجريبي يقبل صورة مرخصة مؤرخة ويحوّلها إلى ملاحظات مرئية غير معتمدة وغير محتسبة؛ لا يقوم بجلب الصور ولا يعني أن الولايات المتحدة قد جرى تحليلها أو أن النموذج خضع لضبط أوزان.

البحث يُرسل مرة واحدة إلى Nominatim بعد تشغيل الأمر، ثم يُطلب منك تأكيد الحد. بعدها يستعلم الوكيل عن أدلة OSM عبر Overpass. لا يشغّل هذا الأمر جلباً عالمياً.

لصور الأقمار، يعرض `--satellite-scenes` مشاهد Sentinel-2 L2A الحديثة لأي مساحة يحددها المستخدم، من حي إلى دولة أو العالم؛ لا يوجد حد لمساحة البحث الفضائي. تُحفظ بيانات البحث في سجل الذاكرة المحلي وتُعرض عبر `--satellite-history PLACE_KEY`. حدود عدد النتائج والمدة تخص طلبات الفهرس فقط، وليست قيداً جغرافياً. دقة Sentinel-2 الأصلية 10 م لا تكشف الأزقة أو الأرصفة؛ لا يحلل البرنامج الأصول الأصلية آلياً حتى الآن.

بطاقة المعايير الحالية تحفظ الأوزان المقترحة في [منهجية التقييم](docs/knowledge/evaluation-methodology.md). لا تصدر درجة كلية حتى تعتمد معايير القياس والمعايرة المطلوبة. السجل المحلي `.district_agent/memory.sqlite3` لا يُرفع إلى Git؛ لا تضع فيه معلومات شخصية.
