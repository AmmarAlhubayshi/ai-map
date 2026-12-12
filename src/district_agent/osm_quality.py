"""OSM history signals for the evidence-coverage audit.

Inspired by HeiGIT's ohsome quality API "mapping saturation" indicator: if the
number of mapped features in an area is still climbing year over year, a low
count more likely reflects incomplete mapping than absent services. This module
uses a simple growth-ratio rule instead of OQAPI's fitted curves, and its
thresholds are uncalibrated design hypotheses. A plateau never proves that the
map is complete; it only removes one reason to distrust the current count.
"""
from __future__ import annotations

import json
import math
import os
from datetime import date
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import PlaceCandidate
from .providers import ProviderError, utc_now


METHOD_VERSION = "osm-saturation-v0"
# Uncalibrated thresholds: relative growth in the most recent interval.
PLATEAU_MAX_GROWTH = 0.05
GROWING_MIN_GROWTH = 0.15
MIN_FEATURES_FOR_JUDGEMENT = 5
MIN_POINTS = 4

# Same feature definitions as OverpassEvidenceProvider, in ohsome filter syntax.
OHSOME_FILTERS = {
    "health": "amenity in (hospital, clinic, doctors, pharmacy)",
    "education": "amenity in (school, kindergarten, college, university)",
    "food_and_daily_shops": "shop in (supermarket, convenience, bakery, greengrocer)",
    "parks": "leisure=park",
}


def mapping_saturation(series: list[tuple[str, float]]) -> dict[str, Any]:
    """Classify a yearly feature-count series deterministically."""
    values = [float(value) for _, value in series]
    if any(not math.isfinite(value) or value < 0 for value in values):
        raise ValueError("Feature counts must be finite and non-negative")
    result: dict[str, Any] = {
        "method": METHOD_VERSION,
        "points": len(values),
        "latest_count": int(values[-1]) if values else None,
        "latest_timestamp": series[-1][0] if series else None,
        "recent_growth_ratio": None,
    }
    if len(values) < MIN_POINTS:
        return {**result, "status": "insufficient_history"}
    if values[-1] < MIN_FEATURES_FOR_JUDGEMENT:
        return {**result, "status": "too_few_features"}
    previous = values[-2]
    growth = (values[-1] - previous) / previous if previous else math.inf
    result["recent_growth_ratio"] = round(growth, 3) if math.isfinite(growth) else None
    if growth <= PLATEAU_MAX_GROWTH:
        status = "plateau"
    elif growth >= GROWING_MIN_GROWTH:
        status = "still_growing"
    else:
        status = "slowing"
    return {**result, "status": status}


def _default_end() -> str:
    today = date.today()
    # The history database lags real time; the first day of the previous month
    # keeps requests inside the published data window in normal operation.
    year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return date(year, month, 1).isoformat()


class OhsomeHistoryProvider:
    """Bounded yearly OSM feature-count history for one selected area (ohsome API v2)."""

    endpoint = "https://api.heigit.org/ohsome-api/v2-rc/stats/features/count.json"

    def __init__(self, api_key: str | None = None, endpoint: str | None = None, opener=urlopen):
        self.api_key = api_key if api_key is not None else os.getenv("OHSOME_API_KEY", "")
        self.endpoint = endpoint or os.getenv("DISTRICT_AGENT_OHSOME_URL", self.endpoint)
        self._open = opener

    def history(self, place: PlaceCandidate, start: str = "2016-01-01", end: str | None = None) -> dict[str, Any]:
        if not self.api_key.strip():
            raise ProviderError(
                "عرّف OHSOME_API_KEY في متغيرات البيئة (مفتاح مجاني من account.heigit.org). "
                "لا تضع المفتاح في ملفات المشروع."
            )
        if place.bbox is None:
            raise ValueError("المكان لا يملك حدوداً مكانية قابلة للاستعلام.")
        west, south, east, north = place.bbox
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("حدود المكان ليست مستطيلاً صالحاً وفق WGS84.")
        end = end or _default_end()
        categories = {}
        for name, feature_filter in OHSOME_FILTERS.items():
            series = self._count_series([west, south, east, north], feature_filter, start, end)
            categories[name] = {"filter": feature_filter, "series": series, **mapping_saturation(series)}
        return {
            "source": "ohsome API (HeiGIT) over OpenStreetMap history",
            "license": "OpenStreetMap data: ODbL; © OpenStreetMap contributors",
            "place_key": place.key,
            "place_name": place.display_name,
            "area_kind": "bounding_box_of_selected_place",
            "time_window": {"start": start, "end": end, "interval": "P1Y"},
            "retrieved_at": utc_now(),
            "method": METHOD_VERSION,
            "categories": categories,
            "limitations": [
                "Counts use the place's bounding box, which can include features outside the neighborhood polygon.",
                "A plateau means mapping stopped growing, not that every real-world service is mapped.",
                "Thresholds are uncalibrated hypotheses and are not used in any score.",
            ],
        }

    def _count_series(self, aoi: list[float], feature_filter: str, start: str, end: str) -> list[tuple[str, float]]:
        body = json.dumps({
            "aoi": aoi,
            "filter": feature_filter,
            "time": {"start": start, "end": end, "interval": "P1Y"},
        }).encode("utf-8")
        request = Request(self.endpoint, data=body, method="POST", headers={
            "Authorization": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": os.getenv("DISTRICT_AGENT_USER_AGENT", "DistrictIntelligence/0.1"),
        })
        try:
            with self._open(request, timeout=40) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ProviderError(f"تعذر جلب تاريخ OSM من ohsome: {exc}") from exc
        return parse_count_response(payload)


def parse_count_response(payload: Any) -> list[tuple[str, float]]:
    """Accept the v2 columnar shape and the v1 list-of-objects shape."""
    result = payload.get("result") if isinstance(payload, dict) else None
    if isinstance(result, dict):
        timestamps, values = result.get("timestamp"), result.get("value")
        if not isinstance(timestamps, list) or not isinstance(values, list) or len(timestamps) != len(values):
            raise ProviderError("استجابة ohsome لا تحتوي سلسلة زمنية صالحة.")
        pairs = list(zip(timestamps, values))
    elif isinstance(result, list):
        pairs = [(item.get("timestamp"), item.get("value")) for item in result if isinstance(item, dict)]
    else:
        raise ProviderError("استجابة ohsome لا تحتوي حقل result صالحاً.")
    series = []
    for timestamp, value in pairs:
        if not isinstance(timestamp, str) or not isinstance(value, (int, float)):
            raise ProviderError("قيمة غير صالحة في سلسلة ohsome.")
        series.append((timestamp, float(value)))
    return series


SATURATION_LABELS_AR = {
    "plateau": "توقف النمو تقريباً (لا يثبت الاكتمال)",
    "slowing": "النمو يتباطأ",
    "still_growing": "ما زال الرسم ينمو؛ العدد الحالي غالباً ناقص",
    "too_few_features": "معالم قليلة جداً للحكم",
    "insufficient_history": "تاريخ غير كافٍ للحكم",
}
