from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import PlaceCandidate
from .providers import ProviderError, utc_now


class CopernicusSatelliteCatalog:
    """Search Sentinel-2 metadata for any valid WGS84 area, from a neighborhood to the globe."""

    endpoint = "https://stac.dataspace.copernicus.eu/v1/search"
    collection = "sentinel-2-l2a"
    max_items_limit = 20
    max_response_bytes = 20 * 1024 * 1024
    imagery_assets = ("B02_10m", "B03_10m", "B04_10m", "B08_10m", "TCI_10m")

    def search(
        self,
        place: PlaceCandidate,
        *,
        lookback_days: int = 120,
        max_cloud_cover: float = 80,
        limit: int = 5,
    ) -> dict[str, Any]:
        # Satellite maps intentionally have no neighborhood/city/country area
        # cap. Validate only the geometry contract required by STAC/WGS84.
        if not place.has_boundary or place.bbox is None:
            raise ValueError("يلزم حد جغرافي صالح للبحث الفضائي؛ يمكن أن يكون الحي أو المدينة أو الدولة أو العالم.")
        if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or not 1 <= lookback_days <= 730:
            raise ValueError("الفترة يجب أن تكون بين يوم واحد و730 يوماً.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= self.max_items_limit:
            raise ValueError(f"عدد النتائج يجب أن يكون بين 1 و{self.max_items_limit}.")
        if isinstance(max_cloud_cover, bool) or not isinstance(max_cloud_cover, (int, float)):
            raise ValueError("حد الغيوم يجب أن يكون رقماً بين 0 و100.")
        if not 0 <= float(max_cloud_cover) <= 100:
            raise ValueError("حد الغيوم يجب أن يكون رقماً بين 0 و100.")
        west, south, east, north = place.bbox
        if (not all(math.isfinite(value) for value in place.bbox)
                or not (-180 <= west < east <= 180 and -90 <= south < north <= 90)):
            raise ValueError("حدود المكان ليست مستطيلاً صالحاً وفق WGS84.")

        now = datetime.now(timezone.utc)
        payload = {
            "collections": [self.collection],
            "bbox": [west, south, east, north],
            "datetime": f"{(now - timedelta(days=lookback_days)).isoformat()}/{now.isoformat()}",
            "limit": limit,
            "query": {"eo:cloud_cover": {"lte": float(max_cloud_cover)}},
            "sortby": [{"field": "properties.datetime", "direction": "desc"}],
        }
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"User-Agent": "DistrictIntelligence/0.1", "Content-Type": "application/json",
                     "Accept": "application/geo+json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=45) as response:
                raw = response.read(self.max_response_bytes + 1)
                if len(raw) > self.max_response_bytes:
                    raise ProviderError("تجاوز رد فهرس الصور الحد الآمن لحجم البيانات الوصفية.")
                result = json.loads(raw.decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ProviderError(f"تعذر البحث في فهرس صور Copernicus STAC: {exc}") from exc
        if not isinstance(result, dict) or not isinstance(result.get("features"), list):
            raise ProviderError("أعاد فهرس Copernicus استجابة STAC غير صالحة.")

        scenes = [self._scene(feature, place.bbox) for feature in result["features"][:limit]]
        scenes.sort(key=lambda scene: scene.get("acquired_on") or "", reverse=True)
        return {
            "catalog": "Copernicus Data Space Ecosystem STAC",
            "collection": self.collection,
            "place_key": place.key,
            "place_name": place.display_name,
            "searched_at": utc_now(),
            "search_bbox_wgs84": list(place.bbox),
            "lookback_days": lookback_days,
            "max_cloud_cover_percent": float(max_cloud_cover),
            "limit": limit,
            "scenes": scenes,
            "returned_count": len(scenes),
            "spatial_scope": "arbitrary_valid_wgs84_bbox",
            "coverage_note": "البحث لا يضع حداً لمساحة النطاق؛ النتائج مشاهد متقاطعة مع النطاق ضمن الفترة والمرشحات وعدد النتائج المطلوب، وليست مسحاً كاملاً لكل بكسل أو لكل المشاهد.",
            "limitations": [
                "حد الغيوم ونسبته وصف للمشهد/القطعة الفضائية كلها، وليس قياساً دقيقاً لسحب الحي وحده.",
                "تداخل مستطيل المشهد مع مستطيل النطاق تقدير هندسي تقريبي، لا يثبت تغطية المضلع كاملاً.",
                "الدقة الأصلية لا تعني أن كل معاينة مصغرة تحتفظ بتلك الدقة؛ استخدم metadata الحزمة الأصلية.",
                "صور Sentinel-2 مناسبة لأنماط الغطاء الأرضي والنباتات على دقتها؛ لا تستنتج الأمان أو الخدمات أو الرفاه.",
                "قد تتطلب روابط الأصول الأصلية حساباً/مصادقة وشروط وصول Copernicus Data Space.",
            ],
            "attribution": "Copernicus Sentinel data [acquisition year]",
        }

    @classmethod
    def _scene(cls, item: Any, place_bbox: tuple[float, float, float, float]) -> dict[str, Any]:
        if not isinstance(item, dict):
            raise ProviderError("احتوى فهرس Copernicus على عنصر غير صالح.")
        properties = item.get("properties") if isinstance(item.get("properties"), dict) else {}
        assets = item.get("assets") if isinstance(item.get("assets"), dict) else {}
        links = item.get("links") if isinstance(item.get("links"), list) else []
        item_link = next((link.get("href") for link in links
                          if isinstance(link, dict) and link.get("rel") == "self"), None)
        item_bbox = item.get("bbox")
        search_overlap_percent = scene_overlap_percent = None
        if isinstance(item_bbox, list) and len(item_bbox) == 4:
            scene_bbox = tuple(item_bbox)
            search_overlap_percent = cls._bbox_overlap_percent(place_bbox, scene_bbox)
            scene_overlap_percent = cls._bbox_overlap_percent(scene_bbox, place_bbox)
        selected_assets = {}
        for name in (*cls.imagery_assets, "thumbnail"):
            asset = assets.get(name)
            if not isinstance(asset, dict):
                continue
            alternate = asset.get("alternate")
            https_asset = alternate.get("https") if isinstance(alternate, dict) else None
            href = https_asset.get("href") if isinstance(https_asset, dict) else asset.get("href")
            if isinstance(href, str):
                selected_assets[name] = {
                    "href": href,
                    "type": asset.get("type"),
                    "title": asset.get("title"),
                    "roles": asset.get("roles", []),
                }
        return {
            "id": item.get("id"),
            "collection": item.get("collection", cls.collection),
            "acquired_on": properties.get("datetime"),
            "published_on": properties.get("published") or properties.get("created"),
            "platform": properties.get("platform"),
            "ground_sample_distance_m": properties.get("gsd"),
            "cloud_cover_percent": properties.get("eo:cloud_cover"),
            "scene_bbox_wgs84": item_bbox,
            "search_bbox_coverage_by_scene_percent_approx": search_overlap_percent,
            "scene_bbox_overlap_percent_approx": scene_overlap_percent,
            "stac_item_url": item_link,
            "assets": selected_assets,
        }

    @staticmethod
    def _bbox_overlap_percent(
        place_bbox: tuple[float, float, float, float],
        scene_bbox: tuple[float, float, float, float],
    ) -> float | None:
        pw, ps, pe, pn = place_bbox
        sw, ss, se, sn = scene_bbox
        if not (pw < pe and ps < pn and sw < se and ss < sn):
            return None
        width = max(0.0, min(pe, se) - max(pw, sw))
        height = max(0.0, min(pn, sn) - max(ps, ss))
        area = (pe - pw) * (pn - ps)
        return round(width * height / area * 100, 1) if area else None
