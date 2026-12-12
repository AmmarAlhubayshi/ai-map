"""Local web platform server for District Intelligence.

Serves the static globe in ``web/`` and a small JSON API that proxies the
public map services. Proxying server-side lets the platform send a compliant
User-Agent, honour Nominatim's one-request-per-second policy, cache responses,
validate every input, and keep the browser's Content-Security-Policy narrow.

Security posture (see docs/knowledge/platform-security.md):
- binds to 127.0.0.1 by default; no authentication, so do not expose publicly;
- strict input validation and body-size limits on every endpoint;
- static files served only from ``web/`` with an extension allowlist;
- security headers and CSP on every response; errors never echo internals;
- per-client rate limiting and per-upstream pacing; no secrets stored.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from .badges import STANDARD_PATH as BADGE_STANDARD_PATH, TIER_AR, _fmt, badge_summary, compute_badges
from .policy import POLICY_VERSION, screen_request
from .mobility import GlobalMobilityIntelligenceCenter, KinematicAnomalyEngine
from .satellite_intelligence import SatelliteOrbitTracker, SatelliteIntelligenceCenter
from .change_observer import GlobalChangeObserver, ChangeCategory
from .urban_index import MadarUrbanIndexEngine
from .urban_problems import UrbanProblemDetector, DOMAINS_TAXONOMY
from .awards import MadarAwardsEngine, BADGES_CATALOG
from .egie_engine import EGIEIntelligenceCenter
from .data_quality import GeospatialDataDiagnostician, DataQualityEngine, CadenceCategory
from .district_registry import (
    DistrictSyncStore, DistrictSyncPipeline, District, AreaJob,
    BoundaryType, BoundaryConfidence, DistrictQualityStatus, JobStatus,
)
from .imagery_service import (
    NeighborhoodImageryService, NeighborhoodImage,
    ImageryAssetType, ImageryStatus,
)
from .scientific_evaluator import (
    ScientificDistrictEvaluator, UnassessedDistrictReason, UnassessedDistrictsReport,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = PROJECT_ROOT / "web"
RUBRIC_PATH = Path(__file__).with_name("rubric_v2.json")
CACHE_PATH = PROJECT_ROOT / ".district_agent" / "web-cache.sqlite3"

NOMINATIM = "https://nominatim.openstreetmap.org"
OVERPASS = "https://overpass-api.de/api/interpreter"
STAC_SEARCH = "https://earth-search.aws.element84.com/v1/search"
OLLAMA = "http://localhost:11434"

MAX_BODY_BYTES = 16 * 1024
MAX_AREA_DEGREES2 = 4.0
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'wasm-unsafe-eval' https://unpkg.com",  # wasm: Arabic text shaping plugin
    "style-src 'self' https://unpkg.com",
    "img-src 'self' data: blob: https://tiles.maps.eox.at https://sentinel-cogs.s3.us-west-2.amazonaws.com",
    "connect-src 'self' https://tiles.openfreemap.org https://tiles.maps.eox.at https://elevation-tiles-prod.s3.amazonaws.com https://unpkg.com",
    "font-src 'self'",
    "worker-src blob:",
    "child-src blob:",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), camera=(), microphone=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}

# Same feature definitions as web/standard.js and the Python Overpass provider.
OVERPASS_SELECTORS = (
    'nwr["amenity"~"^(hospital|clinic|doctors|pharmacy)$"](area.a);',
    'nwr["amenity"~"^(school|kindergarten|college|university)$"](area.a);',
    'nwr["shop"~"^(supermarket|convenience|bakery|greengrocer)$"](area.a);',
    'nwr["leisure"="park"](area.a);',
    'nwr["highway"="bus_stop"](area.a);',
    'nwr["public_transport"="platform"](area.a);',
    'nwr["railway"="station"](area.a);',
)
# Public-realm issue scan (web/issues.js interprets the result). Signals, not legal findings.
ISSUE_STATEMENTS = (
    'way["highway"~"^(primary|secondary|tertiary|residential|unclassified|living_street)$"](area.a);out tags geom;',
    'node["highway"="crossing"](area.a);out;',
    'nwr["amenity"~"^(school|kindergarten)$"](area.a);out tags center;',
    'nwr["landuse"~"^(construction|brownfield)$"](area.a);out tags center;',
    'nwr["highway"="construction"](area.a);out tags center;',
    'nwr["building"]["abandoned"="yes"](area.a);out tags center;',
    'nwr["building"~"^(ruins|abandoned)$"](area.a);out tags center;',
    'way["building"](area.a);out count;',
    'way["building"]["addr:housenumber"](area.a);out count;',
)
ISSUE_TAGS = {"highway", "sidewalk", "sidewalk:both", "sidewalk:left", "sidewalk:right", "lit", "surface", "maxspeed",
              "amenity", "landuse", "building", "abandoned", "name"}
KEPT_TAGS = {"name", "name:ar", "name:en", "amenity", "shop", "leisure", "highway", "public_transport", "railway"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


Fetch = Callable[[str, str, bytes | None, dict[str, str], float], bytes]


def default_fetch(method: str, url: str, body: bytes | None, headers: dict[str, str], timeout: float) -> bytes:
    request = Request(url, data=body, method=method, headers=headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read(8 * 1024 * 1024 + 1)[: 8 * 1024 * 1024]
    except HTTPError as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, f"upstream returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "upstream unreachable") from exc


class TTLCache:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value BLOB NOT NULL, expires REAL NOT NULL)")
            self._db.commit()

    @staticmethod
    def key(*parts: Any) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()

    def get(self, key: str) -> bytes | None:
        with self._lock:
            row = self._db.execute("SELECT value, expires FROM cache WHERE key = ?", (key,)).fetchone()
        if row and row[1] > time.time():
            return row[0]
        return None

    def put(self, key: str, value: bytes, ttl: float) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?)", (key, value, time.time() + ttl))
            self._db.execute("DELETE FROM cache WHERE expires < ?", (time.time(),))
            self._db.commit()


class RateLimiter:
    """Sliding-window limit per client plus minimum spacing per upstream."""

    def __init__(self, per_minute: int = 60, clock: Callable[[], float] = time.monotonic, sleep=time.sleep):
        self.per_minute = per_minute
        self.clock = clock
        self.sleep = sleep
        self._clients: dict[str, deque[float]] = defaultdict(deque)
        self._upstream_last: dict[str, float] = {}
        self._lock = threading.Lock()

    def allow(self, client: str) -> bool:
        now = self.clock()
        with self._lock:
            window = self._clients[client]
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= self.per_minute:
                return False
            window.append(now)
            return True

    def pace(self, upstream: str, min_interval: float) -> None:
        # Reserve the next slot under the lock, sleep outside it so other requests never stall.
        with self._lock:
            now = self.clock()
            slot = max(now, self._upstream_last.get(upstream, -math.inf) + min_interval)
            self._upstream_last[upstream] = slot
        if slot > now:
            self.sleep(slot - now)


@dataclass
class Platform:
    fetch: Fetch = default_fetch
    cache: TTLCache = field(default_factory=lambda: TTLCache(":memory:"))  # nothing is written to disk unless --persist-cache
    limiter: RateLimiter = field(default_factory=RateLimiter)
    user_agent: str = field(default_factory=lambda: os.getenv("DISTRICT_AGENT_USER_AGENT", ""))
    ollama_url: str = field(default_factory=lambda: os.getenv("OLLAMA_HOST", OLLAMA))
    model: str = field(default_factory=lambda: os.getenv("DISTRICT_AGENT_MODEL", "qwen3.5:9b"))
    web_root: Path = WEB_ROOT
    rubric_path: Path = RUBRIC_PATH
    mobility_center: Any = field(default_factory=GlobalMobilityIntelligenceCenter)
    orbit_tracker: Any = field(default_factory=SatelliteOrbitTracker)
    satellite_center: Any = field(default_factory=SatelliteIntelligenceCenter)
    change_observer: Any = field(default_factory=GlobalChangeObserver)
    urban_index: Any = field(default_factory=MadarUrbanIndexEngine)
    urban_problems: Any = field(default_factory=UrbanProblemDetector)
    awards_engine: Any = field(default_factory=MadarAwardsEngine)
    egie_center: Any = field(default_factory=EGIEIntelligenceCenter)
    data_quality_diagnostician: Any = field(default_factory=GeospatialDataDiagnostician)
    district_sync_store: Any = field(default_factory=lambda: DistrictSyncStore())
    district_sync_pipeline: Any = field(default=None)
    imagery_service: Any = field(default_factory=lambda: NeighborhoodImageryService())
    scientific_evaluator: Any = field(default_factory=lambda: ScientificDistrictEvaluator())

    def __post_init__(self) -> None:
        if self.district_sync_store is not None:
            self.district_sync_store.seed_initial_hierarchy()
            if self.district_sync_pipeline is None:
                def overpass_fetcher(query: str) -> dict:
                    body = urlencode({"data": query}).encode()
                    headers = {**self._headers(), "Content-Type": "application/x-www-form-urlencoded"}
                    resp = self._cached("overpass", 3600 * 24, "POST", f"{OVERPASS}", body, headers, pace=1.0)
                    return resp
                self.district_sync_pipeline = DistrictSyncPipeline(self.district_sync_store, fetcher=overpass_fetcher)

    # -- upstream helpers -------------------------------------------------
    def _headers(self, accept: str = "application/json") -> dict[str, str]:
        if not self.user_agent or "contact" not in self.user_agent.lower():
            raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE,
                           "set DISTRICT_AGENT_USER_AGENT with a contact, e.g. 'DistrictIntelligence/0.1 (contact: you@example.com)'")
        return {"User-Agent": self.user_agent, "Accept": accept}

    def _cached(self, name: str, ttl: float, method: str, url: str, body: bytes | None,
                headers: dict[str, str], pace: float = 0.0, timeout: float = 30) -> Any:
        key = TTLCache.key(name, method, url, body.decode() if body else None)
        hit = self.cache.get(key)
        if hit is None:
            if pace:
                self.limiter.pace(name, pace)
            hit = self.fetch(method, url, body, headers, timeout)
            try:
                parsed = json.loads(hit)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise ApiError(HTTPStatus.BAD_GATEWAY, "upstream returned invalid JSON") from exc
            # Overpass reports timeouts as HTTP 200 + "remark"; Nominatim as {"error": ...}. Never cache those.
            if isinstance(parsed, dict) and (parsed.get("error") or parsed.get("remark")):
                raise ApiError(HTTPStatus.BAD_GATEWAY, f"{name} reported an error; try again later")
            self.cache.put(key, hit, ttl)
        return json.loads(hit)

    # -- endpoints ---------------------------------------------------------
    def search(self, q: str) -> list[dict[str, Any]]:
        q = _text(q, "q", 2, 200)
        params = urlencode({"q": q, "format": "jsonv2", "limit": 6, "polygon_geojson": 1,
                            "polygon_threshold": 0.0001, "accept-language": "ar,en"})
        rows = self._cached("nominatim", 7 * 86400, "GET", f"{NOMINATIM}/search?{params}", None,
                            self._headers(), pace=1.1)
        return [_place(row) for row in rows if _has_area(row)] if isinstance(rows, list) else []

    def reverse(self, lat: Any, lon: Any) -> dict[str, Any] | None:
        lat, lon = _number(lat, "lat", -90, 90), _number(lon, "lon", -180, 180)
        # Four decimals (~11 m latitude) are sufficient for district lookup and reduce
        # precision before the user's clicked point is sent to the geocoder.
        params = urlencode({"lat": f"{lat:.4f}", "lon": f"{lon:.4f}", "zoom": 14, "format": "jsonv2",
                            "polygon_geojson": 1, "polygon_threshold": 0.0001, "accept-language": "ar,en"})
        row = self._cached("nominatim", 7 * 86400, "GET", f"{NOMINATIM}/reverse?{params}", None,
                           self._headers(), pace=1.1)
        return _place(row) if isinstance(row, dict) and _has_area(row) else None

    def evidence(self, payload: dict[str, Any]) -> dict[str, Any]:
        osm_type, osm_id = _area_ref(payload)
        # map_to_area avoids the 2.4e9/3.6e9 id-offset collision for way ids above 1.2e9.
        element = "rel" if osm_type == "relation" else "way"
        query = f"[out:json][timeout:25];{element}({osm_id});map_to_area->.a;({''.join(OVERPASS_SELECTORS)});out tags center;"
        body = urlencode({"data": query}).encode()
        headers = {**self._headers(), "Content-Type": "application/x-www-form-urlencoded"}
        data = self._cached("overpass", 86400, "POST", OVERPASS, body, headers, pace=1.0, timeout=40)
        elements = []
        for el in data.get("elements", [])[:20000]:
            if not isinstance(el, dict):
                continue
            item = {"type": el.get("type"), "id": el.get("id"),
                    "tags": {k: str(v)[:200] for k, v in (el.get("tags") or {}).items() if k in KEPT_TAGS}}
            for key in ("lat", "lon", "center"):
                if key in el:
                    item[key] = el[key]
            elements.append(item)
        return {"osm_base": (data.get("osm3s") or {}).get("timestamp_osm_base"), "elements": elements,
                "license": "ODbL 1.0", "attribution": "© OpenStreetMap contributors"}

    def infrastructure(self, payload: dict[str, Any]) -> dict[str, Any]:
        osm_type, osm_id = _area_ref(payload)
        element = "rel" if osm_type == "relation" else "way"
        query = f"[out:json][timeout:40];{element}({osm_id});map_to_area->.a;{''.join(ISSUE_STATEMENTS)}"
        body = urlencode({"data": query}).encode()
        headers = {**self._headers(), "Content-Type": "application/x-www-form-urlencoded"}
        data = self._cached("overpass", 86400, "POST", OVERPASS, body, headers, pace=1.0, timeout=60)
        elements, counts, count_names = [], {}, ["buildings", "buildings_with_address"]
        for el in (data.get("elements") or [])[:20000]:
            if not isinstance(el, dict):
                continue
            if el.get("type") == "count":
                if count_names:
                    total = (el.get("tags") or {}).get("total")
                    counts[count_names.pop(0)] = int(total) if str(total).isdigit() else None
                continue
            item = {"type": el.get("type"), "id": el.get("id"),
                    "tags": {k: str(v)[:80] for k, v in (el.get("tags") or {}).items() if k in ISSUE_TAGS}}
            for key in ("lat", "lon", "center"):
                if key in el:
                    item[key] = el[key]
            geometry = el.get("geometry")
            if isinstance(geometry, list):
                item["geometry"] = [{"lat": g["lat"], "lon": g["lon"]} for g in geometry[:500]
                                    if isinstance(g, dict) and isinstance(g.get("lat"), (int, float)) and isinstance(g.get("lon"), (int, float))]
            elements.append(item)
        return {"osm_base": (data.get("osm3s") or {}).get("timestamp_osm_base"), "elements": elements, "counts": counts,
                "license": "ODbL 1.0", "attribution": "© OpenStreetMap contributors"}

    def scenes(self, payload: dict[str, Any]) -> dict[str, Any]:
        bbox = payload.get("bbox")
        if not (isinstance(bbox, list) and len(bbox) == 4):
            raise ApiError(HTTPStatus.BAD_REQUEST, "bbox must be [west, south, east, north]")
        w, s, e, n = (_number(v, "bbox", -180, 180) for v in bbox)
        if not (-90 <= s < n <= 90 and w < e) or (e - w) * (n - s) > MAX_AREA_DEGREES2:
            raise ApiError(HTTPStatus.BAD_REQUEST, "bbox is invalid or too large")
        days = int(_number(payload.get("days", 365), "days", 1, 1825))
        cloud = _number(payload.get("max_cloud", 20), "max_cloud", 0, 100)
        end = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())
        start = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(time.time() - days * 86400))
        body = json.dumps({
            "collections": ["sentinel-2-l2a"], "bbox": [w, s, e, n], "datetime": f"{start}/{end}",
            "query": {"eo:cloud_cover": {"lte": cloud}}, "sortby": [{"field": "properties.datetime", "direction": "desc"}],
            "limit": 24,
        }).encode()
        headers = {**self._headers("application/geo+json"), "Content-Type": "application/json"}
        data = self._cached("stac", 6 * 3600, "POST", STAC_SEARCH, body, headers, timeout=40)
        items = []
        features = data.get("features") if isinstance(data, dict) else None
        for feature in (features if isinstance(features, list) else [])[:24]:
            if not isinstance(feature, dict):
                continue
            props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
            assets = feature.get("assets") if isinstance(feature.get("assets"), dict) else {}
            thumb = assets.get("thumbnail", {}).get("href", "") if isinstance(assets.get("thumbnail"), dict) else ""
            thumb = thumb if isinstance(thumb, str) else ""
            items.append({
                "id": str(feature.get("id", ""))[:120],
                "datetime": props.get("datetime"),
                "cloud_cover": props.get("eo:cloud_cover"),
                "platform": props.get("platform"),
                "gsd_m": props.get("gsd", 10),
                "thumbnail": thumb if thumb.startswith("https://sentinel-cogs.s3.us-west-2.amazonaws.com/") else None,
            })
        return {"catalog": "Earth Search (Element 84) STAC", "collection": "sentinel-2-l2a",
                "window": {"start": start, "end": end}, "max_cloud": cloud, "scenes": items,
                "license": "Copernicus Sentinel data, free and open; attribution required",
                "limitations": ["Thumbnails are low-resolution previews of whole tiles, not neighborhood analysis.",
                                "10 m resolution cannot show sidewalks, alleys, crime or service quality."]}

    def ask(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = _text(payload.get("request", ""), "request", 1, 500)
        report = payload.get("report")
        decision = screen_request(request)
        base = {"policy_version": POLICY_VERSION, "action": decision.action, "rule": decision.rule}
        if decision.stops_before_tools:
            return {**base, "answer": decision.message, "source": "policy"}
        if not isinstance(report, dict):
            return {**base, "action": "clarify", "rule": "needs_assessment",
                    "answer": "قيّم الحي أولاً؛ أشرح فقط أرقاماً قيست من المصدر.", "source": "policy"}
        facts = _report_facts(report)
        intent = intent_of(request)
        template = _template_answer(facts, intent)
        base["intent"] = intent
        narration = self._narrate(request, facts, template)
        if narration and grounded(narration, facts):
            return {**base, "answer": narration, "source": f"ollama:{self.model}", "grounding": "passed"}
        return {**base, "answer": template, "source": "deterministic_template",
                "grounding": "model_unavailable" if narration is None else "rejected_ungrounded_numbers"}

    def _narrate(self, request: str, facts: dict[str, Any], draft: str) -> str | None:
        system = ("أعد صياغة المسودة التالية بالعربية بأسلوب واضح في 4 جمل كحد أقصى لتجيب عن سؤال المستخدم. "
                  "استخدم الأرقام الواردة في المسودة أو النتائج فقط كما هي، ولا تضف أي رقم أو حقيقة أو درجة أو وسام. "
                  "الدرجة الكلية غير منشورة لأن المعايير غير معايرة. لا تستنتج الأمان أو الدخل أو الأسعار، "
                  "ولا تصف أي إشارة بنية بأنها مخالفة قانونية.")
        body = json.dumps({"model": self.model, "stream": False, "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": f"السؤال: {request}\nالمسودة: {draft}\nالنتائج: {json.dumps(facts, ensure_ascii=False)}"},
        ], "options": {"temperature": 0}}).encode()
        try:
            raw = self.fetch("POST", f"{self.ollama_url}/api/chat", body, {"Content-Type": "application/json"}, 60)
            text = json.loads(raw).get("message", {}).get("content", "")
        except (ApiError, json.JSONDecodeError, AttributeError):
            return None
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        return text[:1500] or None

    def static(self, path: str) -> tuple[bytes, str]:
        if path in {"/", ""}:
            path = "/index.html"
        if path == "/rubric.json":
            return self.rubric_path.read_bytes(), STATIC_TYPES[".json"]
        if path == "/badges.json":
            return BADGE_STANDARD_PATH.read_bytes(), STATIC_TYPES[".json"]
        if ".." in path or "\\" in path or "\x00" in path:
            raise ApiError(HTTPStatus.NOT_FOUND, "not found")
        target = (self.web_root / path.lstrip("/")).resolve()
        root = self.web_root.resolve()
        if root not in target.parents or not target.is_file() or target.suffix not in STATIC_TYPES:
            raise ApiError(HTTPStatus.NOT_FOUND, "not found")
        if any(part.startswith(".") for part in target.relative_to(root).parts):
            raise ApiError(HTTPStatus.NOT_FOUND, "not found")
        return target.read_bytes(), STATIC_TYPES[target.suffix]

    def mobility_summary(self, bbox: list[float] | None = None) -> dict[str, Any]:
        return self.mobility_center.get_mobility_summary(bbox=bbox)

    def mobility_live_flights(self, bbox: list[float] | None = None, icao24: str | None = None) -> list[dict[str, Any]]:
        return self.mobility_center.get_live_flights(bbox=bbox, icao24=icao24)

    def mobility_live_vessels(
        self,
        bbox: list[float] | None = None,
        mmsi: str | None = None,
        ship_type: str | None = None,
    ) -> list[dict[str, Any]]:
        return self.mobility_center.get_live_vessels(bbox=bbox, mmsi=mmsi, ship_type=ship_type)

    def mobility_vessel_track(self, identifier: str) -> dict[str, Any]:
        ident = _text(identifier or "403112001", "identifier", 2, 50)
        return self.mobility_center.get_vessel_track(ident)

    def mobility_flight_track(self, identifier: str) -> dict[str, Any]:
        ident = _text(identifier or "SVA1024", "identifier", 2, 50)
        return self.mobility_center.get_flight_track(ident)

    def mobility_sources_health(self) -> dict[str, Any]:
        return self.mobility_center.get_sources_health()

    def mobility_motion_alerts(
        self,
        category: str | None = None,
        severity: str | None = None,
        status: str | None = None,
        entity_id: str | None = None,
        entity_type: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        alerts = self.mobility_center.get_motion_alerts(
            category=category,
            severity=severity,
            status=status,
            entity_id=entity_id,
            entity_type=entity_type,
            limit=limit,
        )
        kpis = self.mobility_center.get_motion_kpis()
        return {
            "alerts": alerts,
            "kpis": kpis,
            "disclaimer": (
                "تنبيهات التحركات غير المعتادة مؤشرات إحصائية هندسية تتطلب التحقق "
                "التشغيلي، ولا تمثل إثباتاً على مخالفة أو سلوك عدائي بموجب معيار D-024."
            ),
        }

    def mobility_review_motion_alert(self, payload: dict[str, Any]) -> dict[str, Any]:
        alert_id = _text(payload.get("alert_id", ""), "alert_id", 3, 100)
        status = _text(payload.get("status", "acknowledged"), "status", 3, 50)
        notes = payload.get("notes")
        if notes is not None and isinstance(notes, str):
            notes = _text(notes, "notes", 0, 500)
        updated = self.mobility_center.review_motion_alert(alert_id, status, notes)
        if not updated:
            raise ApiError(HTTPStatus.NOT_FOUND, "alert not found")
        return {"ok": True, "alert": updated}

    def mobility_analyze_motion(self, payload: dict[str, Any]) -> dict[str, Any]:
        entity_id = _text(payload.get("entity_id", "CUSTOM"), "entity_id", 1, 100)
        entity_type = _text(payload.get("entity_type", "aircraft"), "entity_type", 3, 20)
        raw_obs = payload.get("observations")
        if not isinstance(raw_obs, list) or not raw_obs:
            raise ApiError(HTTPStatus.BAD_REQUEST, "observations must be a non-empty list")
        from .motion_analysis import MotionObservation
        parsed_obs: list[MotionObservation] = []
        for o in raw_obs:
            if isinstance(o, dict):
                obs = MotionObservation.from_dict(o, default_id=entity_id)
                if obs:
                    parsed_obs.append(obs)
        if not parsed_obs:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no valid observations found")
        alerts = self.mobility_center.motion_engine.evaluate_trajectory(
            entity_id=entity_id,
            entity_type=entity_type,
            observations=parsed_obs,
        )
        self.mobility_center.motion_ledger.record_alerts(alerts)
        return {
            "entity_id": entity_id,
            "entity_type": entity_type,
            "observations_count": len(parsed_obs),
            "alerts": [a.to_dict() for a in alerts],
        }

    def mobility_evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        flights = payload.get("flights") if isinstance(payload.get("flights"), list) else None
        vessels = payload.get("vessels") if isinstance(payload.get("vessels"), list) else None
        return self.mobility_center.get_mobility_summary(flights=flights, vessels=vessels)

    def data_quality_summary(self) -> dict[str, Any]:
        return self.data_quality_diagnostician.run_full_diagnosis()

    def data_quality_sources(self) -> list[dict[str, Any]]:
        return [s.to_dict() for s in self.data_quality_diagnostician.get_source_health_matrix()]

    def data_quality_evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        source_id = _text(payload.get("source_id", "aircraft_adsb"), "source_id", 2, 50)
        records = payload.get("records") if isinstance(payload.get("records"), list) else []
        expected_fields = payload.get("expected_fields") if isinstance(payload.get("expected_fields"), list) else None
        expected_bbox = payload.get("expected_bbox") if isinstance(payload.get("expected_bbox"), list) else None
        cadence_str = payload.get("cadence", "live")
        try:
            cadence = CadenceCategory(cadence_str)
        except ValueError:
            cadence = CadenceCategory.LIVE
        dq = DataQualityEngine.evaluate_quality(
            source_id=source_id,
            records=records,
            expected_fields=expected_fields,
            expected_bbox=expected_bbox,
            cadence=cadence,
        )
        return dq.to_dict()

    def satellite_analyze_change(self, payload: dict[str, Any]) -> dict[str, Any]:
        bbox_raw = payload.get("bbox")
        if not isinstance(bbox_raw, (list, tuple)) or len(bbox_raw) < 4:
            bbox = [46.66, 24.68, 46.72, 24.74]
        else:
            bbox = [
                _number(bbox_raw[0], "min_lon", -180, 180),
                _number(bbox_raw[1], "min_lat", -90, 90),
                _number(bbox_raw[2], "max_lon", -180, 180),
                _number(bbox_raw[3], "max_lat", -90, 90),
            ]
        date_before = _text(payload.get("date_before", "2025-10-14"), "date_before", 4, 30)
        date_after = _text(payload.get("date_after", "2026-10-14"), "date_after", 4, 30)
        sensor_type = _text(payload.get("sensor_type", "sentinel-2"), "sensor_type", 2, 50)
        return self.satellite_center.analyze_bitemporal_change(
            bbox=bbox, date_before=date_before, date_after=date_after, sensor_type=sensor_type
        )

    def satellite_passes(self, lat: Any, lon: Any, days: int = 5) -> dict[str, Any]:
        lat_f = _number(lat, "lat", -90, 90)
        lon_f = _number(lon, "lon", -180, 180)
        days_i = int(_number(days, "days", 1, 30))
        passes = self.orbit_tracker.predict_passes(lat_f, lon_f, days=days_i)
        return {
            "lat": lat_f,
            "lon": lon_f,
            "predicted_passes": [
                {
                    "satellite_name": p.satellite_name,
                    "sensor_type": p.sensor_type,
                    "norad_id": p.norad_id,
                    "pass_start_utc": p.predicted_pass_start_utc,
                    "pass_end_utc": p.predicted_pass_end_utc,
                    "max_elevation_deg": p.max_elevation_deg,
                    "ground_track": p.ground_track_coordinates,
                }
                for p in passes
            ],
            "note": "Keplerian orbit pass estimation; actual acquisition depends on mission tasking and cloud cover.",
        }

    def change_observer_list(self, category: str | None = None, min_confidence: float = 0.5) -> dict[str, Any]:
        cat_enum = None
        if category:
            try:
                cat_enum = ChangeCategory(category)
            except ValueError:
                pass
        cards = self.change_observer.list_observations(category=cat_enum, min_confidence=min_confidence)
        return {
            "total_count": len(cards),
            "observations": [
                {
                    "observation_id": c.observation_id,
                    "category": c.category.value,
                    "classification": c.classification.value,
                    "district_name": c.district_name,
                    "location_name": c.location_name,
                    "coordinates": c.coordinates,
                    "polygon_geojson": c.polygon_geojson,
                    "date_previous": c.date_previous,
                    "date_current": c.date_current,
                    "estimated_area_m2": c.estimated_area_m2,
                    "confidence_score": c.confidence_score,
                    "regulatory_rule_id": c.regulatory_rule_id,
                    "regulatory_rule_description": c.regulatory_rule_description,
                    "regulatory_source_reference": c.regulatory_source_reference,
                    "unverified_limitations": c.unverified_limitations,
                    "suggested_action": c.suggested_action,
                    "evidence_images": c.evidence_images,
                    "created_at_utc": c.created_at_utc,
                }
                for c in cards
            ],
            "disclaimer": "رصد التغيرات الفضائية مؤشر استكشافي يتطلب تدقيقاً رسمياً من الجهات المختصة ولا يمثل إدانة أو مخالفة نظامية قطعية.",
        }

    def urban_index_standards(self) -> dict[str, Any]:
        badges = [
            {
                "badge_id": b.badge_id,
                "name_ar": b.name_ar,
                "name_en": b.name_en,
                "icon": b.icon,
                "domain": b.domain,
                "required_min_score": b.required_min_score,
                "eligibility_conditions": b.eligibility_conditions,
                "evidence_indicators": b.evidence_indicators,
                "audit_rule": b.audit_rule,
            }
            for b in self.urban_index.BADGE_REGISTRY
        ]
        return {
            "methodology_version": self.urban_index.METHODOLOGY_VERSION,
            "weights": self.urban_index.DEFAULT_WEIGHTS,
            "badges": badges,
            "iso_standards": ["ISO 37120", "ISO 37122", "ISO 37123", "ISO 37124"],
            "principles": "UN-Habitat New Urban Agenda & D-024 non-zero gap preservation",
        }

    def urban_index_scorecard(self, payload: dict[str, Any]) -> dict[str, Any]:
        district_id = _text(payload.get("district_id", "dist-01"), "district_id", 1, 100)
        district_name = _text(payload.get("district_name", "حي غير محدد"), "district_name", 1, 200)
        city = _text(payload.get("city", "غير محدد"), "city", 1, 100)
        country = _text(payload.get("country", "المملكة العربية السعودية"), "country", 1, 100)
        raw_indicators = payload.get("raw_indicators") if isinstance(payload.get("raw_indicators"), dict) else {}
        custom_weights = payload.get("custom_weights") if isinstance(payload.get("custom_weights"), dict) else None
        cycle = _text(payload.get("cycle", "annual_certified"), "cycle", 1, 50)

        card = self.urban_index.compute_scorecard(
            district_id=district_id,
            district_name=district_name,
            city=city,
            country=country,
            raw_indicators=raw_indicators,
            custom_weights=custom_weights,
            cycle=cycle,
        )
        return {
            "district_id": card.district_id,
            "district_name": card.district_name,
            "city": card.city,
            "country": card.country,
            "overall_score": card.overall_score,
            "rating_tier": card.rating_tier,
            "confidence_grade": card.confidence_grade.value,
            "data_completeness_pct": card.data_completeness_pct,
            "methodology_version": card.methodology_version,
            "evaluation_cycle": card.evaluation_cycle,
            "assessment_year": card.assessment_year,
            "pillar_scores": card.pillar_scores,
            "pillar_weights": card.pillar_weights,
            "badges_earned": card.badges_earned,
            "data_gaps": card.data_gaps,
            "audit_trail": card.audit_trail,
        }

    def urban_problems_domains(self) -> dict[str, Any]:
        return {"domains": DOMAINS_TAXONOMY}

    def urban_problems_sample(self, district_id: str = "SAMPLE-DISTRICT") -> dict[str, Any]:
        problems = self.urban_problems.generate_benchmark_sample(district_id)
        summary = self.urban_problems.calculate_problem_index(problems)
        return {
            "district_id": district_id,
            "total_problems": len(problems),
            "problems": [p.to_dict() for p in problems],
            "summary": summary,
        }

    def urban_problems_evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        district_id = _text(payload.get("district_id", "DIST"), "district_id", 1, 50)
        problems = self.urban_problems.evaluate_district(payload)
        summary = self.urban_problems.calculate_problem_index(problems)
        return {
            "district_id": district_id,
            "total_problems": len(problems),
            "problems": [p.to_dict() for p in problems],
            "summary": summary,
        }

    def awards_catalog(self) -> dict[str, Any]:
        return {
            "total_badges": len(BADGES_CATALOG),
            "catalog": self.awards_engine.get_catalog(),
        }

    def awards_evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        district_id = _text(payload.get("district_id", "DIST-01"), "district_id", 1, 50)
        district_name_ar = _text(payload.get("district_name_ar", "الحي النموذجي"), "district_name_ar", 1, 100)
        district_name_en = _text(payload.get("district_name_en", "Model District"), "district_name_en", 1, 100)
        city = _text(payload.get("city", "الرياض"), "city", 1, 50)
        country = _text(payload.get("country", "المملكة العربية السعودية"), "country", 1, 50)
        metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {}
        completeness = _number(payload.get("completeness_pct", 85.0), "completeness_pct", 0, 100)
        confidence = _text(payload.get("confidence_grade", "high"), "confidence_grade", 1, 20)
        period = _text(payload.get("evaluation_period", "دورة 2026 المعتمدة"), "evaluation_period", 1, 50)

        return self.awards_engine.evaluate_district_awards(
            district_id=district_id,
            district_name_ar=district_name_ar,
            district_name_en=district_name_en,
            city=city,
            country=country,
            metrics=metrics,
            completeness_pct=completeness,
            confidence_grade=confidence,
            evaluation_period=period,
        )

    def awards_verify(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.awards_engine.verify_certificate(payload)

    def egie_timeline(self, timestamp: str | None = None, min_lon: Any = None, min_lat: Any = None,
                      max_lon: Any = None, max_lat: Any = None, entity_types: str | None = None) -> dict[str, Any]:
        ts = str(timestamp) if timestamp else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        bbox = None
        if min_lon is not None and min_lat is not None and max_lon is not None and max_lat is not None:
            bbox = (_number(min_lon, "min_lon", -180, 180), _number(min_lat, "min_lat", -90, 90),
                    _number(max_lon, "max_lon", -180, 180), _number(max_lat, "max_lat", -90, 90))
        types_list = [t.strip() for t in entity_types.split(",")] if entity_types else None
        return self.egie_center.get_timeline_snapshot(ts, bbox=bbox, entity_types=types_list)

    def egie_correlate(self, payload: dict[str, Any]) -> dict[str, Any]:
        target_id = _text(payload.get("target_id", "TGT-01"), "target_id", 1, 100)
        target_name = _text(payload.get("target_name", "Target Observation"), "target_name", 1, 200)
        coords_raw = payload.get("target_coords")
        if not isinstance(coords_raw, (list, tuple)) or len(coords_raw) < 2:
            raise ApiError(HTTPStatus.BAD_REQUEST, "target_coords must be [lat, lon]")
        target_coords = (_number(coords_raw[0], "lat", -90, 90), _number(coords_raw[1], "lon", -180, 180))
        target_ts = _text(payload.get("target_timestamp_utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), "target_timestamp_utc", 5, 50)
        readings = payload.get("readings") if isinstance(payload.get("readings"), list) else []
        return self.egie_center.evaluate_evidence_correlation(target_id, target_name, target_coords, target_ts, readings)

    def egie_rd_status(self) -> dict[str, Any]:
        return self.egie_center.get_rd_status()

    def egie_rd_experiment(self, payload: dict[str, Any]) -> dict[str, Any]:
        hypothesis = _text(payload.get("hypothesis_title", "Candidate Experiment"), "hypothesis_title", 1, 300)
        candidate_id = _text(payload.get("candidate_model_id", "CANDIDATE-v1"), "candidate_model_id", 1, 100)
        benchmark = _text(payload.get("benchmark_suite", "benchmark_kinematics_v1"), "benchmark_suite", 1, 100)
        metrics = payload.get("simulated_metrics") if isinstance(payload.get("simulated_metrics"), dict) else None
        return self.egie_center.run_rd_experiment(hypothesis, candidate_id, benchmark, simulated_metrics=metrics)

    def egie_rd_rollback(self, payload: dict[str, Any]) -> dict[str, Any]:
        target_id = _text(payload.get("target_model_id", "MADAR-EGIE-PROD-v1.4"), "target_model_id", 1, 100)
        try:
            return self.egie_center.rollback_production_model(target_id)
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc)) from exc

    def district_sync_summary(self) -> dict[str, Any]:
        return self.district_sync_store.get_coverage_summary()

    def district_sync_hierarchy(self, country_code: str | None = None) -> dict[str, Any]:
        with self.district_sync_store._connect() as conn:
            countries = [dict(r) for r in conn.execute("SELECT * FROM geo_countries").fetchall()]
            regions = [dict(r) for r in conn.execute("SELECT * FROM geo_regions").fetchall()]
            cities = [dict(r) for r in conn.execute("SELECT * FROM geo_cities").fetchall()]
            return {
                "countries": countries,
                "regions": regions,
                "cities": cities,
            }

    def district_sync_districts(self, city_id: str | None = None, status: str | None = None,
                                boundary_type: str | None = None, limit: int = 100, offset: int = 0) -> dict[str, Any]:
        districts = self.district_sync_store.list_districts(
            city_id=city_id, status=status, boundary_type=boundary_type, limit=limit, offset=offset
        )
        return {
            "total": len(districts),
            "limit": limit,
            "offset": offset,
            "districts": [d.to_dict() for d in districts],
        }

    def district_sync_district(self, district_id: str) -> dict[str, Any]:
        d = self.district_sync_store.get_district(district_id)
        if not d:
            raise ApiError(HTTPStatus.NOT_FOUND, "district not found")
        return d.to_dict()

    def district_sync_start(self, payload: dict[str, Any]) -> dict[str, Any]:
        city_id = _text(payload.get("city_id", "riyadh"), "city_id", 2, 50)
        try:
            job = self.district_sync_pipeline.create_or_resume_city_job(city_id)
            job = self.district_sync_pipeline.run_sync_step(job.job_id)
            return job.to_dict()
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc)) from exc

    def district_sync_step(self, payload: dict[str, Any]) -> dict[str, Any]:
        job_id = _text(payload.get("job_id", ""), "job_id", 3, 100)
        try:
            job = self.district_sync_pipeline.run_sync_step(job_id)
            return job.to_dict()
        except KeyError as exc:
            raise ApiError(HTTPStatus.NOT_FOUND, str(exc)) from exc

    def district_sync_pause(self, payload: dict[str, Any]) -> dict[str, Any]:
        job_id = _text(payload.get("job_id", ""), "job_id", 3, 100)
        try:
            job = self.district_sync_pipeline.pause_sync(job_id)
            return job.to_dict()
        except KeyError as exc:
            raise ApiError(HTTPStatus.NOT_FOUND, str(exc)) from exc

    def district_sync_jobs(self, area_id: str | None = None) -> dict[str, Any]:
        jobs = self.district_sync_store.list_jobs(area_id=area_id)
        return {"jobs": [j.to_dict() for j in jobs]}

    def imagery_neighborhood(self, district_id: str, preferred_type: str | None = None) -> dict[str, Any]:
        district_id = _text(district_id, "district_id", 1, 100)
        d = self.district_sync_store.get_district(district_id)
        center = d.center if d else None
        bbox = d.bbox if d else None
        known_coords: dict[str, tuple[tuple[float, float], tuple[float, float, float, float]]] = {
            "riyadh-olaya": ((46.6854, 24.6972), (46.667, 24.679, 46.706, 24.716)),
            "riyadh-narjis": ((46.662, 24.835), (46.635, 24.810, 46.690, 24.860)),
            "jeddah-rawdah": ((39.145, 21.575), (39.125, 21.555, 39.165, 21.595)),
            "mecca-ajyad": ((39.826, 21.418), (39.815, 21.410, 39.835, 21.430)),
            "medina-markazia": ((39.611, 24.468), (39.600, 24.460, 39.620, 24.475)),
            "dammam-shati": ((50.118, 26.462), (50.095, 26.445, 50.140, 26.480)),
            "dubai-downtown": ((55.274, 25.197), (55.260, 25.185, 55.290, 25.210)),
            "cairo-maadi": ((31.265, 29.960), (31.245, 29.940, 31.285, 29.980)),
            "casablanca-maarif": ((-7.635, 33.582), (-7.650, 33.570, -7.620, 33.595)),
            "london-camden": ((-0.1425, 51.539), (-0.170, 51.520, -0.115, 51.560)),
            "paris-marais": ((2.361, 48.857), (2.350, 48.850, 2.375, 48.865)),
            "tokyo-shibuya": ((139.701, 35.658), (139.680, 35.640, 139.725, 35.680)),
            "ny-greenwich": ((-74.002, 40.733), (-74.015, 40.725, -73.990, 40.742)),
        }
        if center is None and district_id in known_coords:
            center, bbox = known_coords[district_id]
        opt_img = self.imagery_service.get_optimal_image(
            district_id=district_id,
            preferred_type=preferred_type,
            district_center=center,
            district_bbox=bbox,
        )
        all_imgs = self.imagery_service.get_images_for_neighborhood(district_id)
        return {
            "selected_image": opt_img.to_dict(),
            "available_images": [im.to_dict() for im in all_imgs],
            "total_assets": len(all_imgs),
        }

    def imagery_search(self, bbox: list[float], asset_type: str | None = None,
                       max_cloud: float = 30.0, limit: int = 10) -> dict[str, Any]:
        if not isinstance(bbox, list) or len(bbox) != 4:
            raise ApiError(HTTPStatus.BAD_REQUEST, "bbox must be 4 numbers: [min_lon, min_lat, max_lon, max_lat]")
        images = self.imagery_service.search_imagery(
            bbox=tuple(bbox),
            asset_type=asset_type,
            max_cloud=max_cloud,
            limit=limit,
        )
        return {
            "total": len(images),
            "results": [img.to_dict() for img in images],
        }

    def imagery_register(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            img = NeighborhoodImage.from_dict(payload)
            self.imagery_service.register_image(img)
            return {"status": "SUCCESS", "registered_image": img.to_dict()}
        except Exception as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"invalid image payload: {exc}") from exc

    def scoring_standards(self) -> dict[str, Any]:
        return {
            "version": "scientific-eval-v2.0",
            "publish_threshold_pct": 50.0,
            "default_weights": self.scientific_evaluator.DEFAULT_CRITERIA_WEIGHTS,
            "criteria": [
                {
                    "id": "parks_green",
                    "name_ar": "القرب من الحدائق والمساحات الخضراء",
                    "name_en": "Parks & Green Spaces Proximity",
                    "domain": "environment",
                    "weight": 20.0,
                    "unit": "%",
                    "decay_formula": "f(d) = 1.0 (ضمن 300 م)، وتناقص خطي حتى 900 م",
                    "reference": "WHO Urban Green Spaces Standard (300m threshold)",
                },
                {
                    "id": "essential_services",
                    "name_ar": "الوصول للمدارس والصحة والأسواق اليومية",
                    "name_en": "Access to Schools, Healthcare & Daily Markets",
                    "domain": "services",
                    "weight": 25.0,
                    "unit": "%",
                    "decay_formula": "مدينة الـ15 دقيقة: تغطية 800 م مع تناقص خطي حتى 1600 م",
                    "reference": "Carlos Moreno (2021) 15-Minute City Framework",
                },
                {
                    "id": "transit_mobility",
                    "name_ar": "الوصول لوسائل النقل العام",
                    "name_en": "Public Transit Accessibility",
                    "domain": "transit",
                    "weight": 20.0,
                    "unit": "%",
                    "decay_formula": "f(d) = 1.0 (ضمن 500 م)، وتناقص خطي حتى 1000 م",
                    "reference": "UN Sustainable Development Goal 11.2.1",
                },
                {
                    "id": "walkability_network",
                    "name_ar": "إمكانية المشي واتصال شبكة الطرق",
                    "name_en": "Walkability & Street Network Connectivity",
                    "domain": "mobility",
                    "weight": 15.0,
                    "unit": "نقطة",
                    "decay_formula": "مؤشر فرانك لقابلية المشي (كثافة التقاطعات + استمرارية الأرصفة)",
                    "reference": "Frank et al. (2010) Walkability Index",
                },
                {
                    "id": "service_distribution",
                    "name_ar": "توازن وتنوع توزيع الخدمات الأساسية",
                    "name_en": "Essential Services Distribution & Mix",
                    "domain": "services",
                    "weight": 10.0,
                    "unit": "H",
                    "decay_formula": "Shannon-Wiener Entropy: H = -sum(p_i * ln(p_i)) / ln(k)",
                    "reference": "Shannon-Wiener Amenity Diversity Index",
                },
                {
                    "id": "environmental_urban",
                    "name_ar": "المؤشرات البيئية وجودة المحيط الحضري",
                    "name_en": "Environmental Indicators & Cleanliness",
                    "domain": "environment",
                    "weight": 10.0,
                    "unit": "نقطة",
                    "decay_formula": "الرصد الطيفي الفضائي NDVI (40%) + كفاءة إغلاق بلاغات النظافة والتشوه (60%)",
                    "reference": "Copernicus Sentinel-2 NDVI + ISO 37120",
                },
            ],
            "badges": self.scientific_evaluator.BADGE_DEFINITIONS,
        }

    def scoring_evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        district_id = _text(payload.get("district_id", "sample"), "district_id", 1, 100)
        district_name = _text(payload.get("district_name", district_id), "district_name", 1, 100)
        city = _text(payload.get("city", "الرياض"), "city", 1, 100)
        country = _text(payload.get("country", "المملكة العربية السعودية"), "country", 1, 100)
        area_km2 = payload.get("area_km2")
        area_val = float(area_km2) if isinstance(area_km2, (int, float)) and area_km2 > 0 else None
        polygon_geom = payload.get("polygon_geometry") if isinstance(payload.get("polygon_geometry"), dict) else None
        raw_indicators = payload.get("raw_indicators") if isinstance(payload.get("raw_indicators"), dict) else payload.get("indicators")
        reports = payload.get("reports") if isinstance(payload.get("reports"), list) else None
        issues = payload.get("issues") if isinstance(payload.get("issues"), list) else None
        custom_weights = payload.get("custom_weights") if isinstance(payload.get("custom_weights"), dict) else None

        result = self.scientific_evaluator.evaluate_district(
            district_id=district_id,
            district_name=district_name,
            city=city,
            country=country,
            area_km2=area_val,
            polygon_geometry=polygon_geom,
            raw_indicators=raw_indicators,
            reports=reports,
            issues=issues,
            custom_weights=custom_weights,
        )
        return result.to_dict()

    def scoring_unassessed_report(self) -> dict[str, Any]:
        catalog: list[dict[str, Any]] = []
        if self.district_sync_store:
            districts = self.district_sync_store.list_districts(limit=500)
            catalog = [d.to_dict() for d in districts]
        report = self.scientific_evaluator.generate_unassessed_districts_report(catalog)
        return report.to_dict()

    def scoring_districts(self) -> dict[str, Any]:
        catalog: list[dict[str, Any]] = []
        if self.district_sync_store:
            districts = self.district_sync_store.list_districts(limit=500)
            catalog = [d.to_dict() for d in districts]
        report = self.scientific_evaluator.generate_unassessed_districts_report(catalog)
        return {
            "total": report.total_catalog_districts,
            "evaluated_count": report.evaluated_districts_count,
            "unassessed_count": report.unassessed_districts_count,
            "coverage_rate_pct": report.evaluation_coverage_rate_pct,
            "districts": report.evaluated_districts,
        }


# -- validation and grounding helpers ------------------------------------------

def _text(value: Any, name: str, min_len: int, max_len: int) -> str:
    if not isinstance(value, str):
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{name} must be text")
    value = value.strip()
    if not min_len <= len(value) <= max_len or _CONTROL.search(value):
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{name} must be {min_len}-{max_len} printable characters")
    return value


def _number(value: Any, name: str, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{name} must be a number") from None
    if isinstance(value, bool) or not math.isfinite(number) or not low <= number <= high:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{name} must be between {low} and {high}")
    return number


def _area_ref(payload: dict[str, Any]) -> tuple[str, int]:
    osm_type, osm_id = payload.get("osm_type"), payload.get("osm_id")
    if osm_type not in {"relation", "way"}:
        raise ApiError(HTTPStatus.BAD_REQUEST, "osm_type must be relation or way")
    if not isinstance(osm_id, int) or isinstance(osm_id, bool) or not 0 < osm_id < 10**11:
        raise ApiError(HTTPStatus.BAD_REQUEST, "osm_id must be a positive integer")
    return osm_type, osm_id


def _has_area(row: dict[str, Any]) -> bool:
    geo = row.get("geojson") or {}
    return row.get("osm_type") in {"relation", "way"} and geo.get("type") in {"Polygon", "MultiPolygon"}


def _place(row: dict[str, Any]) -> dict[str, Any]:
    return {"osm_type": row["osm_type"], "osm_id": int(row["osm_id"]), "display_name": str(row.get("display_name", ""))[:300],
            "name": str(row.get("name") or "")[:120], "category": row.get("category"), "type": row.get("type"),
            "geojson": row["geojson"]}


def _num(value: Any) -> float | int | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _report_facts(report: dict[str, Any]) -> dict[str, Any]:
    """Keep only typed, bounded fields; badges are recomputed here, never taken from the client."""
    raw = report.get("indicators") if isinstance(report.get("indicators"), dict) else {}
    indicators = {}
    for key, value in list(raw.items())[:10]:
        if not isinstance(value, dict):
            continue
        radii = value.get("share_by_radius_m") if isinstance(value.get("share_by_radius_m"), dict) else {}
        indicators[str(key)[:40]] = {
            "label": str(value.get("label", ""))[:60],
            "mapped_count": _num(value.get("mapped_count")),
            "share_of_area_within_800m": _num(value.get("share_of_area_within_800m")),
            "share_by_radius_m": {r: _num(radii.get(r)) for r in ("300", "500", "800")},
        }
    badges = compute_badges(indicators)
    issues = []
    for item in (report.get("issues") if isinstance(report.get("issues"), list) else [])[:12]:
        if isinstance(item, dict) and _num(item.get("count")):
            issues.append({"label": str(item.get("label", ""))[:60], "severity": str(item.get("severity", ""))[:10],
                           "count": _num(item.get("count")), "reason": str(item.get("reason", ""))[:240]})
    return {
        "place": str(report.get("place", ""))[:200],
        "overall_score": None,
        "indicators": indicators,
        "badges": [{"label": b["label"], "tier": b["tier"], "tier_ar": TIER_AR[b["tier"]], "reason": b["reason"]} for b in badges],
        "badge_summary": badge_summary(badges),
        "issues": issues,
    }


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")


def _numbers(text: str) -> set[str]:
    out = set()
    for m in _NUMBER.findall(text.translate(_ARABIC_DIGITS)):
        m = m.replace(",", ".")
        if "." in m:
            m = m.rstrip("0").rstrip(".")
        out.add(m.lstrip("0") or "0")
    return out


def grounded(narration: str, facts: dict[str, Any]) -> bool:
    """Every number in the narration must appear in the measured facts (800 m is the method constant)."""
    allowed = _numbers(json.dumps(facts, ensure_ascii=False)) | {"800"}
    return _numbers(narration) <= allowed


_INTENTS = (
    ("issues", ("مشكل", "مشاكل", "مخالف", "عيوب", "عيب", "بنية", "رصيف", "أرصفة", "ارصفة", "إضاءة", "اضاءة", "معبر",
                "issue", "problem", "violation", "sidewalk")),
    ("reasons", ("لماذا", "ليش", "ليه", "سبب", "أسباب", "اسباب", "نزل", "انخفض", "أنزل", "why", "reason")),
    ("improve", ("تحسين", "يحسن", "تحسن", "يحتاج", "ينقص", "نحسن", "اقتراح", "تطوير", "نطور", "أطور", "طور", "ارتقاء", "improve", "fix", "better")),
    ("badges", ("وسام", "أوسمة", "اوسمة", "الأوسمة", "badge", "medal")),
    ("reports", ("بلاغ", "بلاغات", "سجل", "رصد", "reports", "report")),
    ("compare", ("مقارنة", "قارن", "compare", "vs")),
)
_IMPROVE_HINT = {
    "صحة قريبة": "عيادة أو صيدلية في الجزء غير المغطى",
    "تعليم قريب": "مدرسة أو روضة أقرب للأطراف",
    "احتياجات يومية": "بقالة أو مخبز داخل الأحياء السكنية",
    "نقل عام قريب": "محطة حافلات ضمن 500 م من المساكن",
    "أخضر قريب": "حديقة صغيرة ضمن 300 م من المساكن",
    "خريطة مكتملة": "رسم المعالم الناقصة في OpenStreetMap",
}


_ARABIC_MARKS = re.compile("[\u064b-\u065f\u0670\u0640]")  # harakat, dagger alef, tatweel
_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل")


def _stems(token: str) -> set[str]:
    out = {token}
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 2:
            out.add(token[len(prefix):])
    return out


def intent_of(request: str) -> str:
    """Word-start matching after stripping Arabic clitics, so 'عليها' never matches 'ليه'."""
    # Harakat (e.g. the shadda in "نحسّن") are not \w, so they would split a word in two.
    request = _ARABIC_MARKS.sub("", request)
    tokens = [stem for token in re.findall(r"\w+", request.lower()) for stem in _stems(token)]
    
    # Handle "أحسن" / "احسن": if "خدمة" is asked, it means "best service" -> lowest/ranking.
    # Otherwise if "كيف" or "حي" or standalone, it indicates improvement intent.
    if any(t in {"احسن", "أحسن"} for t in tokens) and not any(t.startswith("خدم") for t in tokens):
        return "improve"

    for name, words in _INTENTS:
        if any(t.startswith(word) for word in words for t in tokens):
            return name
    return "lowest"


def _template_answer(facts: dict[str, Any], intent: str = "lowest") -> str:
    """Deterministic answer built only from measured facts and recomputed badges."""
    note = "الدرجة الكلية غير منشورة لأن المعايير غير معايرة."
    summary, badges = facts["badge_summary"], facts["badges"]
    if intent == "badges":
        earned = [f"{b['label']} ({b['tier_ar']})" for b in badges if b["tier"] in {"gold", "silver", "bronze"}]
        other = [f"{b['label']} ({b['tier_ar']})" for b in badges if b["tier"] not in {"gold", "silver", "bronze"}]
        text = f"حصل الحي على {summary['earned']} من {summary['total']} أوسمة"
        text += f": {'، '.join(earned)}." if earned else "."
        if other:
            text += f" لم تُمنح: {'، '.join(other)}."
        return f"{text} {note}"
    if intent == "reasons":
        reasons = summary["reasons"][:5] + [i["reason"] for i in facts["issues"] if i["severity"] == "high"][:2]
        return ("أسباب نزول التقييم: " + " ".join(reasons) + f" {note}") if reasons else f"لم يُسجَّل سبب ينزل التقييم في البيانات المقاسة. {note}"
    if intent == "improve":
        weak = [b for b in badges if b["tier"] not in {"gold"} and b["label"] in _IMPROVE_HINT][:3]
        if not weak:
            return f"كل الأوسمة المقاسة ذهبية؛ لا توجد فجوة مقاسة. {note}"
        return "أكثر ما يرفع التقييم: " + "؛ ".join(f"{b['label']} ({b['tier_ar']}): {_IMPROVE_HINT[b['label']]}" for b in weak) + f". {note}"
    if intent == "issues":
        if not facts["issues"]:
            return "لم يُجرَ فحص البنية أو لم يرصد إشارات. شغّل «فحص البنية» أولاً. الإشارات تحتاج تحققاً ميدانياً وليست مخالفات قانونية."
        lines = [f"{i['label']}: {i['reason']}" for i in facts["issues"][:4]]
        return "إشارات البنية العامة (تحتاج تحققاً ميدانياً، وليست مخالفات قانونية): " + " ".join(lines)
    measured = [v for v in facts["indicators"].values() if isinstance(v.get("share_of_area_within_800m"), (int, float))]
    if not measured:
        return "لا توجد مؤشرات مقاسة في التقرير."
    measured.sort(key=lambda v: v["share_of_area_within_800m"])
    lowest = measured[0]
    parts = [f"{v['label']} {_fmt(v['share_of_area_within_800m'])}% ({_fmt(v['mapped_count'])} معلم)" for v in measured]
    return (f"أقل تغطية مقاسة: {lowest['label']}، إذ تقع {_fmt(lowest['share_of_area_within_800m'])}% فقط من مساحة الحي ضمن 800 م "
            f"من معلم مسجل. الترتيب من الأقل: " + "، ".join(parts) + ". "
            "الدرجة الكلية غير منشورة لأن المعايير غير معايرة، والتغطية تقيس القرب من معالم مسجلة في OpenStreetMap لا جودة الخدمة.")


# -- HTTP layer ----------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    platform: Platform
    server_version = "DistrictIntelligence"
    timeout = 15  # drop clients that send less body than they announce
    sys_version = ""

    def version_string(self) -> str:  # no Python version disclosure
        return self.server_version

    def log_message(self, fmt: str, *args: Any) -> None:  # keep request bodies and queries out of logs
        print(f"{self.command} {urlparse(self.path).path} -> {args[1] if len(args) > 1 else ''}")

    def _send(self, status: int, body: bytes, content_type: str, cache: str = "no-store") -> None:
        self.send_response(status)
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        if getattr(self, "close_connection", False):
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _guard(self) -> bool:
        host = urlparse("//" + (self.headers.get("Host") or "")).hostname
        if host not in {"localhost", "127.0.0.1", "::1"}:  # DNS-rebinding defence
            self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden host"})
            return False
        path = urlparse(self.path).path
        if not path.startswith("/api/") or path == "/api/health":
            return True  # static files are not rate limited, so other sites cannot lock the user out
        # Browsers label cross-site requests; refuse them before they count against the limit.
        if (self.headers.get("Sec-Fetch-Site") or "same-origin") not in {"same-origin", "none"}:
            self._json(HTTPStatus.FORBIDDEN, {"error": "cross-site request refused"})
            return False
        if not self.platform.limiter.allow(self.client_address[0]):
            self._json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "rate limit exceeded"})
            return False
        return True

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        if not self._guard():
            return
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query, max_num_fields=10).items()}
        try:
            if url.path == "/api/health":
                return self._json(200, {"ok": True, "policy": POLICY_VERSION})
            if url.path == "/api/search":
                return self._json(200, {"results": self.platform.search(query.get("q", ""))})
            if url.path == "/api/reverse":
                return self._json(200, {"result": self.platform.reverse(query.get("lat"), query.get("lon"))})
            if url.path == "/api/mobility/summary":
                raw_bbox = query.get("bbox")
                bbox = None
                if raw_bbox:
                    try:
                        parts = [float(x.strip()) for x in raw_bbox.split(",") if x.strip()]
                        if len(parts) == 4:
                            bbox = parts
                    except ValueError:
                        pass
                return self._json(200, self.platform.mobility_summary(bbox=bbox))
            if url.path == "/api/mobility/live_flights":
                raw_bbox = query.get("bbox")
                bbox = None
                if raw_bbox:
                    try:
                        parts = [float(x.strip()) for x in raw_bbox.split(",") if x.strip()]
                        if len(parts) == 4:
                            bbox = parts
                    except ValueError:
                        pass
                icao24 = query.get("icao24")
                return self._json(200, {"flights": self.platform.mobility_live_flights(bbox=bbox, icao24=icao24)})
            if url.path == "/api/mobility/live_vessels":
                raw_bbox = query.get("bbox")
                bbox = None
                if raw_bbox:
                    try:
                        parts = [float(x.strip()) for x in raw_bbox.split(",") if x.strip()]
                        if len(parts) == 4:
                            bbox = parts
                    except ValueError:
                        pass
                mmsi = query.get("mmsi")
                ship_type = query.get("ship_type")
                return self._json(200, {"vessels": self.platform.mobility_live_vessels(bbox=bbox, mmsi=mmsi, ship_type=ship_type)})
            if url.path == "/api/mobility/vessel_track":
                ident = query.get("mmsi") or query.get("name") or query.get("identifier", "")
                return self._json(200, self.platform.mobility_vessel_track(ident))
            if url.path == "/api/mobility/flight_track":
                ident = query.get("callsign") or query.get("icao24") or query.get("identifier", "")
                return self._json(200, self.platform.mobility_flight_track(ident))
            if url.path == "/api/mobility/sources_health":
                return self._json(200, self.platform.mobility_sources_health())
            if url.path == "/api/mobility/motion_alerts":
                cat = query.get("category")
                sev = query.get("severity")
                stat = query.get("status")
                eid = query.get("entity_id")
                etype = query.get("entity_type")
                try:
                    lim = int(query.get("limit", 100))
                except ValueError:
                    lim = 100
                return self._json(200, self.platform.mobility_motion_alerts(
                    category=cat,
                    severity=sev,
                    status=stat,
                    entity_id=eid,
                    entity_type=etype,
                    limit=lim,
                ))
            if url.path == "/api/satellite/passes":
                return self._json(200, self.platform.satellite_passes(query.get("lat"), query.get("lon"), int(query.get("days", 5))))
            if url.path == "/api/change_observer/list":
                min_c = float(query.get("min_confidence", 0.5))
                return self._json(200, self.platform.change_observer_list(query.get("category"), min_c))
            if url.path == "/api/urban_index/standards":
                return self._json(200, self.platform.urban_index_standards())
            if url.path == "/api/urban_problems/domains":
                return self._json(200, self.platform.urban_problems_domains())
            if url.path == "/api/urban_problems/sample":
                return self._json(200, self.platform.urban_problems_sample(query.get("district_id", "SAMPLE-DISTRICT")))
            if url.path == "/api/awards/catalog":
                return self._json(200, self.platform.awards_catalog())
            if url.path == "/api/egie/timeline":
                return self._json(200, self.platform.egie_timeline(
                    query.get("timestamp"),
                    query.get("min_lon"), query.get("min_lat"),
                    query.get("max_lon"), query.get("max_lat"),
                    query.get("entity_types")
                ))
            if url.path == "/api/egie/rd/status":
                return self._json(200, self.platform.egie_rd_status())
            if url.path == "/api/data_quality/summary":
                return self._json(200, self.platform.data_quality_summary())
            if url.path == "/api/data_quality/sources":
                return self._json(200, {"sources": self.platform.data_quality_sources()})
            if url.path == "/api/district_sync/summary":
                return self._json(200, self.platform.district_sync_summary())
            if url.path == "/api/district_sync/hierarchy":
                return self._json(200, self.platform.district_sync_hierarchy(query.get("country_code")))
            if url.path == "/api/district_sync/districts":
                lim = int(query.get("limit", 100))
                off = int(query.get("offset", 0))
                return self._json(200, self.platform.district_sync_districts(
                    city_id=query.get("city_id"),
                    status=query.get("status"),
                    boundary_type=query.get("boundary_type"),
                    limit=lim,
                    offset=off,
                ))
            if url.path == "/api/district_sync/district":
                dist_id = query.get("district_id") or query.get("id") or ""
                return self._json(200, self.platform.district_sync_district(dist_id))
            if url.path == "/api/district_sync/jobs":
                return self._json(200, self.platform.district_sync_jobs(query.get("area_id")))
            if url.path == "/api/imagery/neighborhood":
                dist_id = query.get("district_id") or query.get("id") or "riyadh-olaya"
                pref_type = query.get("preferred_type")
                return self._json(200, self.platform.imagery_neighborhood(dist_id, pref_type))
            if url.path == "/api/imagery/search":
                raw_bbox = query.get("bbox", "46.6,24.6,46.8,24.8").split(",")
                bbox = [float(x.strip()) for x in raw_bbox if x.strip()]
                pref_type = query.get("asset_type")
                max_cloud = float(query.get("max_cloud", 30.0))
                limit = int(query.get("limit", 10))
                return self._json(200, self.platform.imagery_search(bbox, asset_type=pref_type, max_cloud=max_cloud, limit=limit))
            if url.path == "/api/scoring/standards":
                return self._json(200, self.platform.scoring_standards())
            if url.path == "/api/scoring/unassessed_report":
                return self._json(200, self.platform.scoring_unassessed_report())
            if url.path == "/api/scoring/districts":
                return self._json(200, self.platform.scoring_districts())
            if url.path.startswith("/api/"):
                raise ApiError(HTTPStatus.NOT_FOUND, "not found")
            body, content_type = self.platform.static(url.path)
            self._send(200, body, content_type, cache="no-cache")
        except ApiError as exc:
            self._json(exc.status, {"error": exc.message})
        except Exception:  # never leak internals
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error"})

    def do_POST(self) -> None:
        if not self._guard():
            return
        try:
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                raise ApiError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "use application/json")
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise ApiError(HTTPStatus.FORBIDDEN, "cross-origin request refused")
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_BODY_BYTES:
                raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"body must be 1-{MAX_BODY_BYTES} bytes")
            try:
                payload = json.loads(self.rfile.read(length))
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise ApiError(HTTPStatus.BAD_REQUEST, "invalid JSON") from None
            if not isinstance(payload, dict):
                raise ApiError(HTTPStatus.BAD_REQUEST, "JSON object required")
            routes = {
                "/api/evidence": self.platform.evidence,
                "/api/infrastructure": self.platform.infrastructure,
                "/api/scenes": self.platform.scenes,
                "/api/ask": self.platform.ask,
                "/api/mobility/evaluate": self.platform.mobility_evaluate,
                "/api/mobility/motion_alerts/review": self.platform.mobility_review_motion_alert,
                "/api/mobility/motion_alerts/analyze": self.platform.mobility_analyze_motion,
                "/api/satellite/analyze_change": self.platform.satellite_analyze_change,
                "/api/urban_index/scorecard": self.platform.urban_index_scorecard,
                "/api/urban_problems/evaluate": self.platform.urban_problems_evaluate,
                "/api/awards/evaluate": self.platform.awards_evaluate,
                "/api/awards/verify": self.platform.awards_verify,
                "/api/egie/correlate": self.platform.egie_correlate,
                "/api/egie/rd/experiment": self.platform.egie_rd_experiment,
                "/api/egie/rd/rollback": self.platform.egie_rd_rollback,
                "/api/data_quality/evaluate": self.platform.data_quality_evaluate,
                "/api/district_sync/start": self.platform.district_sync_start,
                "/api/district_sync/step": self.platform.district_sync_step,
                "/api/district_sync/pause": self.platform.district_sync_pause,
                "/api/imagery/register": self.platform.imagery_register,
                "/api/scoring/evaluate": self.platform.scoring_evaluate,
            }
            handler = routes.get(urlparse(self.path).path)
            if handler is None:
                raise ApiError(HTTPStatus.NOT_FOUND, "not found")
            self._json(200, handler(payload))
        except ApiError as exc:
            self.close_connection = True
            self._json(exc.status, {"error": exc.message})
        except Exception:
            self.close_connection = True
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error"})


def make_server(platform: Platform, host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"platform": platform})
    return ThreadingHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="District Intelligence local web platform")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1", help="keep 127.0.0.1; the server has no authentication")
    parser.add_argument("--persist-cache", action="store_true",
                        help=f"keep upstream responses on disk ({CACHE_PATH.name}); off by default so nothing is stored")
    parser.add_argument("--user-agent", default=os.getenv("DISTRICT_AGENT_USER_AGENT", "DistrictIntelligence/1.0 (contact: admin@district-intelligence.local)"),
                        help="User-Agent with contact info for Nominatim / Overpass")
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("refusing to bind a non-loopback address; the server has no authentication")
    server = make_server(Platform(user_agent=args.user_agent, cache=TTLCache(CACHE_PATH if args.persist_cache else ":memory:")), args.host, args.port)
    print(f"District Intelligence: http://localhost:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
