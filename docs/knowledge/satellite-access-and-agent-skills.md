---
title: الوصول إلى صور الأقمار ومهارات GIS للوكيل
tags:
  - satellite-imagery
  - stac
  - agent-skills
status: implemented-pilot
---

# صور الأقمار ومهارات GIS

## ما أضفناه

- يبحث الوكيل عبر فهرس Copernicus Data Space Ecosystem STAC الرسمي عن أحدث مشاهد Sentinel-2 L2A المتقاطعة مع مستطيل النطاق الجغرافي الذي يختاره المستخدم؛ لا يوجد سقف لمساحة النطاق ويمكن أن يكون حياً أو مدينة أو دولة أو العالم.
- البحث يعرض وقت الالتقاط والنشر والمنصة والدقة الأصلية المعلنة وروابط المشهد والأصول ومعاينة الصورة إن توفرت. توجد حدود تشغيل للزمن والغيوم والصفحة الواحدة كي يبقى رد الفهرس قابلاً للإدارة؛ هذه الحدود لا تقيد المساحة الجغرافية.
- أمر CLI: `uv run district-agent --satellite-scenes "Pearl District, Portland, Oregon, USA"`، مع الخيارات `--satellite-days` و`--satellite-cloud-cover` و`--satellite-limit`.
- يقبل `--satellite-bbox WEST SOUTH EAST NORTH` حدوداً مخصصة؛ مثال عالمي: `uv run district-agent --satellite-scenes --satellite-bbox -180 -90 180 90`. لا يحتاج المسار المخصص إلى Nominatim.
- يستطيع نموذج الوكيل اختيار أداة `search_satellite_scenes` عند طلب صور فضائية، ويستخدم `analyze_place` للأدلة المكانية المسجلة المعتادة.
- تُحفظ استعلامات STAC ونتائجها الوصفية محليًا دون إدخالها في درجة الحي؛ استخدم `--satellite-history PLACE_KEY` لمراجعتها. هذا تراكم لسجل المصادر وليس ضبطًا تلقائيًا لأوزان النموذج.
- لا يُنزّل البرنامج حزم JP2 الضخمة ولا يحلل الصور تلقائيًا في هذه المرحلة. البحث في STAC والمعاينة المنخفضة التفاصيل متاحان؛ الأصول الأصلية قد تتطلب حساب CDSE ومصادقة وشروط وصول. يظل مسار تحليل صورة مرخصة محليًا منفصلًا.

## مصدر البيانات وحدود «الحداثة»

نقطة البحث الحالية `https://stac.dataspace.copernicus.eu/v1/search` ومجموعة `sentinel-2-l2a`. فهرس CDSE يعلن المشاهد وبياناتها المكانية والزمنية والأصول، وهو الخيار الأساسي لأنه رسمي ومحدّث. يمكن إضافة Earth Search أو Microsoft Planetary Computer كمصادر احتياطية لاحقًا عبر واجهة STAC نفسها؛ لكل واحد خصائص وصول وأصول وشروط مختلفة.

اختبار اتصال حي في 2026-10-12 باستخدام حدود Pearl District وجد أحدث مشهد متقاطع ملتقطًا في 2026-10-11، منشورًا في اليوم نفسه، مع `gsd=10m` وغطاء غيوم للمشهد `3.95%`. هذا يثبت وصول البحث والبيانات الوصفية لذلك الاستعلام في ذلك الوقت، ولا يثبت أن كل حي له مشهد صافٍ حديث دائمًا.

**10 أمتار لكل بكسل ليست رؤية للأزقة أو الأرصفة أو واجهات المحلات.** تسمح الدقة باستكشافات عامة للغطاء النباتي والماء والأسطح المبنية/غير المنفذة بحسب المنتج والمعالجة، ولا تصلح لاستنتاج السلامة أو جودة الخدمات أو الرفاه. نسبة الغيوم في خصائص STAC تخص كامل المشهد، لا النطاق وحده. تقاطع المستطيلات المعروض تقدير تغطية تقريبي وليس تحققًا من كل بكسل داخل المضلع.

## مشاريع ومهارات GitHub التي راجعناها

| المصدر | ما نستفيد منه | قرارنا |
|---|---|---|
| [Copernicus STAC API](https://documentation.dataspace.copernicus.eu/APIs/STAC.html) | بحث معياري حسب الحد والتاريخ والغيوم؛ كتالوج Sentinel عالمي مع metadata وأصول | اعتمدناه للوصول الحالي. تغييرات واجهة STAC تُتابع من سجل Copernicus |
| [pystac-client](https://github.com/stac-utils/pystac-client) | واجهة موحدة لفهرسة STAC والتعامل مع الترقيم والتوافق | نستخدم حاليًا طلب STAC محدودًا بمكتبة Python القياسية للحفاظ على اعتماديات التشغيل صفرًا؛ نستبدله إذا احتجنا عملاء/امتدادات أكثر |
| [openmapstack-skills](https://github.com/jaakla/openmapstack-skills) | اكتشاف المصادر، CRS، provenance، عمليات GIS الحتمية، وخطة تقييم من fixtures قابلة لإعادة التشغيل | استلهمنا فصل نتائج الموديل عن الحساب المكاني، وتسجيل المصدر والافتراضات والتحقق الحتمي. لا ثبّتنا المهارة أو CLI الإضافي |
| [geoskills](https://github.com/phuismann/geoskills) و[geospatial-skills](https://github.com/isaaccorley/geospatial-skills) | مهارات صغيرة قابلة للتحميل للبحث في STAC واستخدام بيانات GIS | مرجع للمهارات المركزة؛ لم ننسخ ملفات أو نثبتها لأن تعليماتها وأدواتها قد تتطلب بيئات أخرى |
| [geo-sleuth](https://github.com/Oldcircle/geo-sleuth) | تمييز الأدلة المكانية، البحث المتدرج، وإلزام كل استنتاج بملف/مصدر مع خطأ مكاني | مفيد كفكرة لقواعد الإثبات، لكنه يحل geolocation للصور لا تقييم الأحياء؛ لا نضيفه إلى التشغيل |
| [AWS sample-geospatial-code-agent](https://github.com/aws-samples/sample-geospatial-code-agent) | بنية فصل الوكيل عن مكتبة البيانات المكانية، وSTAC/COG، فهارس نباتية حرارية قابلة للتفسير | استلهام فصل موصل البيانات عن الوكيل؛ بنية AWS/Bedrock أوسع من المنتج المحلي الحالي ولا نستوردها |
| [Microsoft Agora earthscience-stac skill](https://github.com/microsoft/agora-workbench/blob/main/examples/servers/earthscience/skills/SKILL.md) | تعليمات صريحة للبحث والتحميل عبر Planetary Computer STAC وتوقيع روابط الأصول | مفيد عند إضافة مزود MPC؛ توجيه Planetary Computer خاص ببيئته ولا ينطبق على روابط Copernicus |

لم نثبت Skills طرف ثالث ولا حزم raster/GDAL. راجع محتوى المهارة والترخيص وسلامة scripts قبل أي تثبيت؛ ملف `SKILL.md` تعليمات غير موثوقة حتى تتم مراجعته. المبادئ التي تم تطبيقها في النظام: مصدر موثوق، CRS/حدود واضحة، metadata مؤرخة، حدود للبحث، قياس حتمي، ورفض استنتاجات لا تدعمها الدقة.

## تشغيل البحث

```powershell
$env:DISTRICT_AGENT_USER_AGENT = "DistrictIntelligence/0.1 (contact: you@example.com)"
uv run district-agent --satellite-scenes "Florida, USA"
```

يمكن للوكيل المحلي استدعاء أداة البحث الفضائي عند سؤاله عن مشاهد/صور حديثة للمكان بعد تحديد الحد. استعلامات CLI المباشرة لا تحتاج Ollama. لا ينشئ البحث درجة جودة حي ولا يحفظ صورة تلقائيًا؛ تحفظ metadata الوصفية للمشهد في الذاكرة المحلية.

## المصادر والامتثال

- [توثيق Copernicus STAC](https://documentation.dataspace.copernicus.eu/APIs/STAC.html) — endpoint الحديث هو `stac.dataspace.copernicus.eu/v1/`؛ توثيق CDSE يحذر من endpoint القديم المهمل.
- [واجهة فهرس Copernicus](https://stac.dataspace.copernicus.eu/v1/collections/sentinel-2-l2a)
- [واجهة البحث المستخدمة](https://stac.dataspace.copernicus.eu/v1/search)
- [قانون استخدام بيانات Sentinel](https://dataspace.copernicus.eu/terms-and-conditions)
- الإسناد لبيانات Sentinel يتبع صيغة Copernicus الرسمية: `Copernicus Sentinel data [Year]`، واستخدم `Contains modified Copernicus Sentinel data [Year]` عند نشر بيانات معدلة/معالجة.

## سجل التطبيق

- 2026-10-12: إضافة موصل STAC محدود، أداة وكيل للبحث الفضائي، وخيار CLI مباشر؛ لا تنزيل للأصول الأصلية أو تحليل آلي لمشاهد حديثة حتى الآن.
