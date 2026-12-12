from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .evidence import EvidenceSource, EvidenceState, IndicatorEvidence, ObservationPeriod
from .models import PlaceAnalysis, PlaceCandidate, SourceStatus


class ProviderError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_json(url: str, *, user_agent: str, timeout: int = 25) -> Any:
    request = Request(url, headers={"User-Agent": user_agent, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ProviderError(f"المصدر لم يستجب بنجاح: {exc}") from exc


class NominatimGeocoder:
    """One-shot, user-triggered search. Not suitable for autocomplete or bulk geocoding."""

    endpoint = "https://nominatim.openstreetmap.org/search"
    area_categories = {
        "suburb", "neighbourhood", "quarter", "borough", "city_district", "district",
        # Some mapped neighborhood relations are returned as administrative.
        # The strict boundary extent checks still reject city-scale selections.
        "administrative",
    }

    @classmethod
    def _is_area_boundary(cls, osm_type: str, category: str) -> bool:
        return osm_type in {"relation", "way"} and category in cls.area_categories

    def __init__(self, user_agent: str | None = None):
        self.user_agent = user_agent or os.getenv("DISTRICT_AGENT_USER_AGENT", "")
        if not self.user_agent.strip() or "contact" not in self.user_agent.lower():
            raise ProviderError(
                "عرّف DISTRICT_AGENT_USER_AGENT بقيمة تحدد التطبيق ووسيلة تواصل، "
                "مثال: DistrictIntelligence/0.1 (contact: you@example.com)."
            )

    def search(self, query: str) -> list[PlaceCandidate]:
        if not query.strip():
            raise ValueError("اكتب اسم المكان.")
        params = urlencode({"q": query, "format": "jsonv2", "limit": 5, "addressdetails": 1})
        rows = _get_json(f"{self.endpoint}?{params}", user_agent=self.user_agent)
        candidates: list[PlaceCandidate] = []
        for row in rows:
            osm_type = str(row.get("osm_type", "")).lower()
            if osm_type not in {"relation", "way", "node"}:
                continue
            raw_bbox = row.get("boundingbox")
            bbox = None
            if isinstance(raw_bbox, list) and len(raw_bbox) == 4:
                # Nominatim order: south, north, west, east.
                south, north, west, east = map(float, raw_bbox)
                bbox = (west, south, east, north)
            category = str(row.get("type") or row.get("class") or "unknown")
            candidates.append(PlaceCandidate(
                osm_type=osm_type,
                osm_id=int(row["osm_id"]),
                display_name=str(row.get("display_name", query)),
                category=category,
                bbox=bbox,
                has_boundary=self._is_area_boundary(osm_type, category),
            ))
        return candidates


class OverpassEvidenceProvider:
    """Fetch a bounded, user-selected OSM boundary; never crawls the planet."""

    endpoint = "https://overpass-api.de/api/interpreter"
    categories = {
        "health": '["amenity"~"^(hospital|clinic|doctors|pharmacy)$"]',
        "education": '["amenity"~"^(school|kindergarten|college|university)$"]',
        "food_and_daily_shops": '["shop"~"^(supermarket|convenience|bakery|greengrocer)$"]',
        "parks": '["leisure"="park"]',
    }

    def __init__(self, user_agent: str | None = None, endpoint: str | None = None):
        self.user_agent = user_agent or os.getenv(
            "DISTRICT_AGENT_USER_AGENT", "DistrictIntelligence/0.1 (contact: unset)"
        )
        self.endpoint = endpoint or os.getenv("DISTRICT_AGENT_OVERPASS_URL", self.endpoint)

    @staticmethod
    def _area_statement(candidate: PlaceCandidate) -> str:
        # map_to_area instead of the 2.4e9/3.6e9 id offsets, which collide for way ids above 1.2e9.
        if candidate.osm_type == "relation":
            return f"rel({int(candidate.osm_id)});map_to_area->.searchArea;"
        if candidate.osm_type == "way":
            return f"way({int(candidate.osm_id)});map_to_area->.searchArea;"
        raise ValueError("لا يملك العنصر المحدد حدوداً مكانية قابلة للتحليل.")

    def analyze(self, candidate: PlaceCandidate) -> PlaceAnalysis:
        self._validate_neighborhood(candidate)
        area = self._area_statement(candidate)
        selectors = "\n".join(
            f"nwr{selector}(area.searchArea);" for selector in self.categories.values()
        )
        query = f"[out:json][timeout:20];{area}({selectors});out tags center;"
        request = Request(
            self.endpoint,
            data=urlencode({"data": query}).encode("utf-8"),
            headers={"User-Agent": self.user_agent, "Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=35) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ProviderError(f"تعذر جمع الأدلة من Overpass: {exc}") from exc

        counts = {name: 0 for name in self.categories}
        for element in payload.get("elements", []):
            tags = element.get("tags", {})
            for name, selector in self.categories.items():
                if self._matches(tags, selector):
                    counts[name] += 1
                    break

        osm_base = payload.get("osm3s", {}).get("timestamp_osm_base")
        osm_period_end = osm_base if isinstance(osm_base, str) and osm_base.strip() else None
        return PlaceAnalysis(
            place=candidate,
            evidence_counts=counts,
            total_features=sum(counts.values()),
            evidence_note=(
                "هذه أعداد معالم مسجلة في OpenStreetMap داخل الحد المختار؛ لا تمثل تعداداً مؤكداً "
                "للخدمات على الأرض، ولا تكفي وحدها لحساب درجة جودة أو قابلية عيش."
            ),
            sources=[SourceStatus(
                source="OpenStreetMap via Overpass API",
                status="ok" if payload.get("elements") else "empty",
                retrieved_at=utc_now(),
                license="Open Database License (ODbL)",
                attribution="© OpenStreetMap contributors",
                detail=str(payload.get("osm3s", {}).get("timestamp_osm_base", "تاريخ قاعدة المصدر غير متاح")),
            )],
            metrics=[
                IndicatorEvidence(
                    indicator_id=f"osm_mapped_features.{category}",
                    status=EvidenceState.AVAILABLE,
                    value=count,
                    unit="mapped_feature",
                    source=EvidenceSource(
                        source_id="osm_overpass",
                        name="OpenStreetMap via Overpass API",
                        publisher="OpenStreetMap contributors",
                        url="https://www.openstreetmap.org/copyright",
                        license="ODbL 1.0",
                        attribution="© OpenStreetMap contributors",
                        # ODbL permits both with attribution and share-alike; conditions must be shown.
                        redistribution="conditional",
                        commercial_use="conditional",
                    ),
                    retrieved_at=utc_now(),
                    period=ObservationPeriod(end=osm_period_end),
                    transformation=(
                        f"Count distinct returned OSM elements matching category '{category}' "
                        "inside the selected boundary; no quality score is calculated."
                    ),
                    limitations=(
                        "A zero is a measured count of mapped OSM records, not proof that no real-world service exists.",
                        "OSM completeness is unknown; counts are not a census of services.",
                    ),
                )
                for category, count in counts.items()
            ],
            warnings=[
                "قد تعكس الأعداد نقص رسم البيانات أو اختلاف ممارسات الوسم بين البلدان.",
                "لا تُعرض درجة كلية في هذا الإصدار؛ لا توجد معايرة عالمية متحققة.",
            ],
        )

    @staticmethod
    def _validate_neighborhood(candidate: PlaceCandidate) -> None:
        if not candidate.has_boundary or candidate.category not in NominatimGeocoder.area_categories:
            raise ValueError("اختر حياً له حد معروف؛ لن أحلل مدينة أو نقطة على أنها حي.")
        if candidate.bbox is None:
            raise ValueError("المصدر لم يعطِ حدوداً مكانية قابلة للتحقق لهذا الحي.")
        west, south, east, north = candidate.bbox
        import math
        if not all(math.isfinite(value) for value in (west, south, east, north)):
            raise ValueError("حدود المكان تحتوي إحداثيات غير صالحة.")
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("حدود المكان ليست مستطيلاً صالحاً وفق WGS84.")
        height_km = (north - south) * 111.32
        width_km = (east - west) * 111.32 * math.cos(math.radians((south + north) / 2))
        if width_km > 40 or height_km > 40 or width_km * height_km > 500:
            raise ValueError("المساحة المختارة أوسع من نطاق حي؛ حدد منطقة أصغر لتجنب استعلام ضخم.")

    @staticmethod
    def _matches(tags: dict[str, str], selector: str) -> bool:
        if '"amenity"' in selector:
            allowed = selector.split("^")[-1].split("$")[0].replace("\\", "").split("|")
            return tags.get("amenity") in allowed
        if '"shop"' in selector:
            allowed = selector.split("^")[-1].split("$")[0].replace("\\", "").split("|")
            return tags.get("shop") in allowed
        return tags.get("leisure") == "park"


class LocalOllama:
    """Thin client for Ollama's /api/chat tool-calling interface."""

    def __init__(self, model: str, base_url: str = "http://localhost:11434"):
        self.model = model
        self.base_url = base_url.rstrip("/")

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        return self._chat(messages, tools, json_mode=False)

    def chat_json(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        """Request Ollama's JSON-constrained output mode for strict vision schemas."""
        return self._chat(messages, tools, json_mode=True)

    def _chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], *, json_mode: bool) -> dict[str, Any]:
        payload = {"model": self.model, "messages": messages, "tools": tools, "stream": False}
        if json_mode:
            payload["format"] = "json"
        body = json.dumps(payload).encode()
        request = Request(
            f"{self.base_url}/api/chat", data=body,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urlopen(request, timeout=180) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ProviderError(f"تعذر الاتصال بنموذج Ollama المحلي: {exc}") from exc
        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, dict):
            raise ProviderError("أعاد Ollama استجابة بلا كائن message صالح.")
        return message
