# DATA_SOURCES.md — الدليل الشامل لمصادر البيانات والواجهات البرمجية

**مشروع:** منصة مدار للذكاء الجغرافي واستخبارات الأحياء ثلاثية الأبعاد (MADAR / NABDHORA AI MAP)  
**تاريخ المراجعة والاعتماد:** 2026-10-14  
**المعيار الصارم:** قاعدة النزاهة والامتثال D-024 (منع التخمين وحجب التقييم عند نقص البيانات)

---

## 1. المعمارية الهندسية لمصادر البيانات (Geospatial Architecture)

تعتمد المنصة معمارية تدفق بيانات جغرافية خماسية المراحل (5-Stage Geo-ETL Pipeline) مستلهمة من أفضل الممارسات المفتوحة:
1. **الاستخراج (Extraction):** استعلام محدد بالنطاق الجغرافي (Bounding Box WGS84) لمنع سحب كوكب الأرض بالكامل.
2. **التنظيف والتحويل (Cleaning & Coordinate Transformation):** توحيد الإحداثيات إلى WGS84 (EPSG:4326) والإسقاط الكروي للكرة الأرضية (EPSG:3857)، مع تنقية القيم الشاذة رياضياً.
3. **التدقيق وبوابة الجودة (Quality Gating & Validation):** احتساب نسبة الاكتمال الحقلي والمكاني، ورصد تقادم البيانات (Staleness).
4. **الفهرسة المكانية والتقاطع (Spatial Indexing & Correlation):** مطابقة المعالم وحساب التقاطعات الجيوديسية (Haversine & Polygonal Containment).
5. **التصدير والعرض الموثق (Export & Audit):** تقديم بطاقات ذكاء جغرافي مشفوعة بنسب الدقة والقيود التوثيقية والترخيص.

---

## 2. مصفوفة مصادر البيانات المعتمدة في المنصة

| المصدر الجغرافي | المزود الرسمي | البروتوكول والصيغة | التردد والتحديث | التغطية الجغرافية | حدود الطلبات والكوتا | الترخيص والإسناد |
|---|---|---|---|---|---|---|
| **OpenFreeMap Vector Tiles** | OpenFreeMap / OSM | PBF Vector Tiles (HTTP/2) | ربع سنوي / سنوي | عالمية لكامل اليابسة | غير محدود (خوادم مفتوحة) | Free & Open / ODbL 1.0 |
| **EOX Sentinel-2 Cloudless** | EOX IT Services GmbH | WMTS Tile / JPEG (10m) | سنوي (موزاييك 2025) | عالمية خالية من السحب | استخدام عام غير تجاري | CC BY-NC-SA 4.0 |
| **AWS Terrain-RGB DEM** | AWS Open Data / Mapzen | WebP / PNG Elevation | ثابت معتمد | عالمية (ارتفاعات التضاريس) | مفتوح ومجاني | Mapzen Open License |
| **OSM Nominatim Geocoder** | OpenStreetMap Foundation | REST JSONv2 / GeoJSON | مباشر عند الطلب | عالمية للعناوين والأحياء | مشدد: 1 طلب/ثانية + UA اتصال | ODbL 1.0 © OpenStreetMap |
| **OSM Overpass API** | FOSSGIS e.V. / OSM | POST Form-Encoded JSON | حي عند الطلب | عالمية (كثافة تطوعية) | محدد: مسار 1 طلب/ثانية | ODbL 1.0 © OpenStreetMap |
| **OpenSky Network ADS-B** | OpenSky Network Association | REST API v2 / JSON | مباشر (10–30 ثانية) | عالمية (تغطية محطات ADS-B) | 4000 طلب/يوم (OAuth2) / 400 (Anonymous) | OpenSky Academic ODbL |
| **Coastal AIS & Marine Hub** | Marine AIS Networks / GFW | NMEA AIVDM / REST / WS | دوري (1–5 دقائق) | الممرات البحرية والخلجان | مفتوح للبث الملاحي العام | SOLAS / Public Marine Broadcast |
| **Copernicus STAC Catalog** | الاتحاد الأوروبي / ESA | STAC API v1.0.0 / GeoJSON | متأخر (كل 5 أيام) | عالمية (Sentinel-2/1) | مجاني ومفتوح | CC BY-SA 3.0 IGO |
| **NASA FIRMS Hotspots** | NASA EOSDIS LANCE | REST CSV / GeoJSON | دوري (كل ساعة إلى 3 ساعات) | عالمية (VIIRS 375m/MODIS 1km) | مفتوح مع مفتاح MAP_KEY | NASA Open Science Data Policy |
| **HeiGIT ohsome API v2** | معهد هايدلبرغ للتقنية الجغرافية | REST JSON / Stats API | شهري (أرشيف تاريخي) | تاريخ OSM التراكمي (من 2016) | كوتا أكاديمية مجانية | ODbL 1.0 / HeiGIT terms |
| **WorldPop Gridded Population** | جامعة ساوثهامبتون | GeoTIFF / Raster Grid | سنوي (تقديرات مأهولة) | شبكة عالمية بدقة 100م | تنزيل مجاني مفتوح | CC BY 4.0 |

---

## 3. تفاصيل حقول البيانات ومخططات التحقق (Data Schemas & Fields)

### 3.1. رصد الطيران المدني (Aircraft ADS-B — OpenSky Network)
- **المخطط المتوقع (`Expected Fields`):**
  - `icao24` (معرّف ICAO السداسي الفريد المكون من 6 خانات)
  - `callsign` (رمز النداء للرحلة)
  - `origin_country` (دولة التسجيل المشغلة)
  - `longitude` / `lon` (خط الطول WGS84 بدقة 4 خانات عشرية)
  - `latitude` / `lat` (خط العرض WGS84 بدقة 4 خانات عشرية)
  - `altitude_m` / `baro_altitude` (الارتفاع البارومتري بالأمتار)
  - `speed_kmh` / `velocity_mps` (السرعة الأرضية الأفقية)
  - `heading_deg` (زاوية الاتجاه من 0 إلى 360 درجة)
  - `squawk` (رمز المستجيب الراداري المكون من 4 أرقام، مثل 7700 للطوارئ)
  - `transponder_status` (حالة الإرسال: `LIVE` مباشر أو `STALE` منقطع)
  - `last_contact_utc` (طابع زمني ISO 8601 لآخر نبضة اتصال)
- **معيار التقادم (Staleness Threshold):** انقطاع البث لأكثر من 120 ثانية يحول الحالة إلى `STALE`.

### 3.2. الملاحة والتتبع البحري (Maritime AIS — Coastal & Marine Traffic)
- **المخطط المتوقع (`Expected Fields`):**
  - `mmsi` (رقم الهوية البحرية للخدمة المتنقلة المكون من 9 أرقام)
  - `vessel_name` (اسم السفينة المسجل رسمياً)
  - `ship_type` (نوع السفينة: ناقلة نفط، سفينة حاويات، بضائع عامة، قاطرة)
  - `flag` (علم دولة تسجيل السفينة)
  - `longitude` / `lon` (خط الطول الجغرافي)
  - `latitude` / `lat` (خط العرض الجغرافي)
  - `speed_knots` (السرعة فوق الأرض بالعقدة البحرية SOG)
  - `course_deg` / `heading_deg` (مسار الإبحار فوق الأرض COG)
  - `destination` (ميناء الوجهة المصرح به)
  - `draught_m` (غاطس السفينة بالأمتار)
  - `nav_status` (الحالة الملاحية: تحت المحرك، راسية في المخطاف، مربوطة بالرصيف)
  - `transponder_status` (حالة جهاز إرسال AIS: `LIVE` أو `STALE`)
  - `last_update_utc` (طابع زمني UTC)
- **معيار التقادم والتطواف:** توقف السفينة خارج الموانئ بسرعة أقل من عقدتين لأكثر من 4 ساعات يصنف كتطواف شاذ (`loitering`)، وانقطاع البث لأكثر من ساعتين في ممر دولي يسجل كفجوة بث (`ais_gap_detected`).

### 3.3. الفهرس الفضائي وصور الأقمار الصناعية (Copernicus STAC Catalog)
- **المخطط المتوقع (`Expected Fields`):**
  - `id` (المعرّف الرسمي للمشهد الملتقط Granule ID)
  - `collection` (المجموعة الفضائية: `sentinel-2-l2a` أو `sentinel-1-grd-sar`)
  - `sensor` (المستشعر: MSI Optical أو C-SAR Radar)
  - `bbox` (النطاق المكاني للمشهد `[min_lon, min_lat, max_lon, max_lat]`)
  - `datetime` (توقيت التقاط الصورة الفضائية)
  - `cloud_cover_percent` (نسبة الغيوم في المشهد من 0 إلى 100%)
  - `resolution_m` (الدقة المكانية: 10م للنطاقات البصرية و20م للرادارية)
  - `assets` (روابط طبقات الصور والأقنية الطيفية True Color / NDVI)

### 3.4. البنية الحضرية والمرافق المفتوحة (OpenStreetMap Overpass API)
- **المخطط المتوقع (`Expected Fields`):**
  - `osm_id` (رقم المعلم في OpenStreetMap)
  - `osm_type` (نوع المعلم: `node` أو `way` أو `relation`)
  - `tags` (الوسوم الوصفية: `amenity`, `shop`, `leisure`, `highway`, `name`)
  - `center` / `geometry` (إحداثيات المركز الهندسي أو مضلع الحدود)

### 3.5. النقاط الحرارية وبؤر الحرائق (NASA FIRMS)
- **المخطط المتوقع (`Expected Fields`):**
  - `event_id` (رمز التنبيه الحراري الفريد)
  - `sensor` (المستشعر: VIIRS 375m أو MODIS 1km)
  - `latitude`, `longitude` (إحداثيات البؤرة الحرارية)
  - `brightness_k` (درجة حرارة السطوع بوحدة كلفن)
  - `frp_mw` (طاقة الإشعاع الحراري بالميغاوات Fire Radiative Power)
  - `confidence` (مستوى الثقة: `low`, `nominal`, `high`)
  - `capture_time_utc` (وقت الرصد الفضائي)

---

## 4. سياسات الترخيص وحقوق الملكية والامتثال الأخلاقي

1. **إسناد البيانات التطوعية OpenStreetMap:**
   - جميع البيانات المستخرجة من OpenStreetMap تخضع لترخيص ODbL 1.0 وتتطلب الإسناد الصريح `© OpenStreetMap contributors`.
2. **البيانات الفضائية الأوروبية Copernicus:**
   - صور وبيانات كوبرنيكوس تخضع لترخيص CC BY-SA 3.0 IGO مع التنويه `Contains modified Copernicus Sentinel data [2026]`.
3. **بيانات ناسا الحرارية NASA FIRMS:**
   - بيانات المجال العام المفتوح التابعة لبرنامج علوم الأرض المفتوحة في ناسا.
4. **بيانات رصد الطيران OpenSky Network:**
   - مرخصة للاستخدام الأكاديمي والبحثي المجتمعي غير التجاري.
5. **منع التخمين وحماية الخصوصية:**
   - تلتزم المنصة بالقاعدة D-024؛ لا يتم تخمين أي رقم مفقود، ولا يتم حفظ بيانات التتبع الشخصي للأفراد أو لوحات المركبات المدنية على الخادم.
