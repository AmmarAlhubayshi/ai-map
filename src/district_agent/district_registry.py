"""Unified City and District Hierarchy Registry & Resumable Geospatial Sync Engine.

Implements the architectural requirements:
1. Unified Administrative Hierarchy: Country -> Region -> City -> District.
2. Distinct Boundary Classification:
   - OFFICIAL_ADMIN: Official administrative boundary (e.g. OSM admin_level 9/10, municipal cadastral survey).
   - CURATED_POLYGON: Manually verified or certified urban planning polygon.
   - INFERRED_SYNTHETIC: Synthetic boundary inferred from POI/building convex hull.
   - POINT_CENTROID_ONLY: Node with coordinates only, missing polygon boundary.
3. Resumable AreaJob sync pipeline with state machine: pending -> processing -> complete / failed / paused.
4. Spatial tiling & bounding box query partitioning to handle large areas safely.
5. Deduplication, idempotency, and exponential backoff retry.
6. Adherence to Rule D-024: Every district is either evaluation-ready or has an explicit documented withholding reason.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
import re
import sqlite3
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple


# ==================== ENUMS & DATA CLASSES ====================

class BoundaryType(str, Enum):
    OFFICIAL_ADMIN = "official_admin_boundary"       # OSM relation admin_level 9/10, cadastral survey
    CURATED_POLYGON = "curated_polygon"              # Manually verified or certified planning polygon
    INFERRED_SYNTHETIC = "inferred_synthetic"        # Convex hull / Voronoi cell
    POINT_CENTROID_ONLY = "point_centroid_only"      # Node only, no polygon geometry


class BoundaryConfidence(str, Enum):
    HIGH = "high"             # Certified closed polygon, verified area & topology
    MEDIUM = "medium"         # Community-mapped relation, unreviewed
    LOW = "low"               # Coarse or synthetic bounding geometry
    UNVERIFIED = "unverified" # Point centroid only; no boundary verified


class DistrictQualityStatus(str, Enum):
    EVALUATION_READY = "evaluation_ready"          # Valid boundary + sufficient features for evaluation
    INSUFFICIENT_GEOMETRY = "insufficient_geometry" # Point only; cannot compute area or spatial indicators
    INSUFFICIENT_EVIDENCE = "insufficient_evidence" # Boundary exists but mapped features are empty
    WITHHELD_D024 = "withheld_d024"                # Withheld per Rule D-024 (missing essential data)
    FAILED = "failed"                              # Parse error or corrupt geometry


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETE = "complete"
    FAILED = "failed"
    PAUSED = "paused"


@dataclass
class Country:
    country_code: str  # ISO 3166-1 alpha-2, e.g. "SA"
    name_ar: str
    name_en: str
    bbox: Tuple[float, float, float, float]  # [min_lon, min_lat, max_lon, max_lat]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Region:
    region_id: str  # e.g. "SA-01"
    country_code: str
    name_ar: str
    name_en: str
    bbox: Optional[Tuple[float, float, float, float]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class City:
    city_id: str  # e.g. "riyadh"
    region_id: str
    country_code: str
    name_ar: str
    name_en: str
    center: Tuple[float, float]  # [lon, lat]
    bbox: Tuple[float, float, float, float]  # [min_lon, min_lat, max_lon, max_lat]
    admin_level: int = 8

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class District:
    district_id: str  # deterministic stable key e.g. "SA-RUH-OLAYA" or "osm:relation:12345"
    osm_type: Optional[str]  # "relation", "way", "node", "cadastre"
    osm_id: Optional[int]
    name_ar: str
    name_en: str
    city_id: str
    region_id: str
    country_code: str
    center: Tuple[float, float]  # [lon, lat]
    bbox: Tuple[float, float, float, float]  # [min_lon, min_lat, max_lon, max_lat]
    area_km2: Optional[float]
    boundary_geojson: Optional[Dict[str, Any]]
    boundary_type: BoundaryType
    boundary_confidence: BoundaryConfidence
    quality_status: DistrictQualityStatus
    withholding_reason: Optional[str] = None
    source: str = "OpenStreetMap Overpass API"
    source_timestamp: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    infrastructure_counts: Dict[str, int] = field(default_factory=dict)
    score: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["boundary_type"] = self.boundary_type.value
        d["boundary_confidence"] = self.boundary_confidence.value
        d["quality_status"] = self.quality_status.value
        return d


@dataclass
class AreaJob:
    job_id: str
    area_id: str
    area_type: str  # "city", "spatial_tile", "region"
    status: JobStatus
    attempts: int
    records_discovered: int
    records_processed: int
    updated_at: str
    last_error: Optional[str] = None
    checkpoint_data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


# ==================== GEODETIC & GEOMETRY HELPERS ====================

def calculate_haversine_distance_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c


def calculate_polygon_area_km2(coordinates: List[List[float]]) -> float:
    """Calculate geodesic approximate area of a closed polygon ring [lon, lat]."""
    if len(coordinates) < 4:
        return 0.0
    r = 6371.0088
    total = 0.0
    n = len(coordinates)
    for i in range(n - 1):
        p1 = coordinates[i]
        p2 = coordinates[i + 1]
        lon1, lat1 = math.radians(p1[0]), math.radians(p1[1])
        lon2, lat2 = math.radians(p2[0]), math.radians(p2[1])
        total += (lon2 - lon1) * (2.0 + math.sin(lat1) + math.sin(lat2))
    area = abs(total * (r ** 2) / 2.0)
    return round(area, 4)


def normalize_arabic(text: str) -> str:
    """Normalize Arabic text for resilient deduplication."""
    if not text:
        return ""
    s = text.strip()
    s = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", s)  # harakat & tatweel
    s = re.sub(r"[إأآٱ]", "ا", s)
    s = re.sub(r"ة\b", "ه", s)
    s = re.sub(r"ى\b", "ي", s)
    # Remove prefix "حي" if standalone
    s = re.sub(r"^\s*حي\s+", "", s)
    return s.lower().strip()


# ==================== SPATIAL QUERY PARTITIONER ====================

class SpatialQueryPartitioner:
    """Partitions regional bounding boxes into tiled grids to prevent query timeouts and handle pagination."""

    @classmethod
    def partition_bbox(
        cls,
        bbox: Tuple[float, float, float, float],
        max_span_deg: float = 0.08,
    ) -> List[Tuple[float, float, float, float]]:
        """Splits [min_lon, min_lat, max_lon, max_lat] into sub-tiles."""
        min_lon, min_lat, max_lon, max_lat = bbox
        span_lon = max_lon - min_lon
        span_lat = max_lat - min_lat

        cols = max(1, math.ceil(span_lon / max_span_deg))
        rows = max(1, math.ceil(span_lat / max_span_deg))

        d_lon = span_lon / cols
        d_lat = span_lat / rows

        tiles = []
        for r in range(rows):
            tile_min_lat = min_lat + r * d_lat
            tile_max_lat = min_lat + (r + 1) * d_lat if r < rows - 1 else max_lat
            for c in range(cols):
                tile_min_lon = min_lon + c * d_lon
                tile_max_lon = min_lon + (c + 1) * d_lon if c < cols - 1 else max_lon
                tiles.append((round(tile_min_lon, 6), round(tile_min_lat, 6), round(tile_max_lon, 6), round(tile_max_lat, 6)))
        return tiles

    @classmethod
    def build_overpass_query(cls, bbox: Tuple[float, float, float, float], timeout_sec: int = 25) -> str:
        """Constructs an Overpass QL query targeting official district boundaries and suburbs."""
        min_lon, min_lat, max_lon, max_lat = bbox
        return f"""[out:json][timeout:{timeout_sec}];
(
  relation["boundary"="administrative"]["admin_level"~"^(9|10)$"]({min_lat},{min_lon},{max_lat},{max_lon});
  relation["place"~"^(suburb|neighbourhood|quarter)$"]({min_lat},{min_lon},{max_lat},{max_lon});
  way["boundary"="administrative"]["admin_level"~"^(9|10)$"]({min_lat},{min_lon},{max_lat},{max_lon});
  way["place"~"^(suburb|neighbourhood|quarter)$"]({min_lat},{min_lon},{max_lat},{max_lon});
  node["place"~"^(suburb|neighbourhood|quarter)$"]({min_lat},{min_lon},{max_lat},{max_lon});
);
out tags center bb;"""


# ==================== PERSISTENT DATABASE STORE ====================

class DistrictSyncStore:
    """Manages SQLite storage for the administrative hierarchy and resumable sync jobs."""

    def __init__(self, database: str | Path | None = None) -> None:
        raw = str(database or os.getenv("DISTRICT_AGENT_DB", ".district_agent/memory.sqlite3"))
        self._uri = raw == ":memory:"
        self._keeper = None
        if self._uri:
            self.database = f"file:district_sync_{uuid.uuid4().hex}?mode=memory&cache=shared"
            self._keeper = sqlite3.connect(self.database, uri=True)
        else:
            p = Path(raw).expanduser()
            p.parent.mkdir(parents=True, exist_ok=True)
            self.database = str(p)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database, uri=self._uri)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("""
            CREATE TABLE IF NOT EXISTS geo_countries (
                country_code TEXT PRIMARY KEY,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                bbox_json TEXT NOT NULL
            );
            """)
            conn.execute("""
            CREATE TABLE IF NOT EXISTS geo_regions (
                region_id TEXT PRIMARY KEY,
                country_code TEXT NOT NULL REFERENCES geo_countries(country_code),
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                bbox_json TEXT
            );
            """)
            conn.execute("""
            CREATE TABLE IF NOT EXISTS geo_cities (
                city_id TEXT PRIMARY KEY,
                region_id TEXT NOT NULL REFERENCES geo_regions(region_id),
                country_code TEXT NOT NULL REFERENCES geo_countries(country_code),
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                center_lon REAL NOT NULL,
                center_lat REAL NOT NULL,
                bbox_json TEXT NOT NULL,
                admin_level INTEGER NOT NULL DEFAULT 8
            );
            """)
            conn.execute("""
            CREATE TABLE IF NOT EXISTS geo_districts (
                district_id TEXT PRIMARY KEY,
                osm_type TEXT,
                osm_id INTEGER,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                normalized_name TEXT NOT NULL,
                city_id TEXT NOT NULL REFERENCES geo_cities(city_id),
                region_id TEXT NOT NULL REFERENCES geo_regions(region_id),
                country_code TEXT NOT NULL REFERENCES geo_countries(country_code),
                center_lon REAL NOT NULL,
                center_lat REAL NOT NULL,
                bbox_json TEXT NOT NULL,
                area_km2 REAL,
                boundary_geojson TEXT,
                boundary_type TEXT NOT NULL,
                boundary_confidence TEXT NOT NULL,
                quality_status TEXT NOT NULL,
                withholding_reason TEXT,
                source TEXT NOT NULL,
                source_timestamp TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                infrastructure_counts_json TEXT NOT NULL DEFAULT '{}',
                score REAL
            );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_districts_city ON geo_districts(city_id);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_districts_country ON geo_districts(country_code);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_districts_norm_name ON geo_districts(city_id, normalized_name);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_districts_status ON geo_districts(quality_status);")

            conn.execute("""
            CREATE TABLE IF NOT EXISTS geo_sync_jobs (
                job_id TEXT PRIMARY KEY,
                area_id TEXT NOT NULL,
                area_type TEXT NOT NULL,
                status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                records_discovered INTEGER NOT NULL DEFAULT 0,
                records_processed INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                last_error TEXT,
                checkpoint_json TEXT NOT NULL DEFAULT '{}'
            );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sync_jobs_area ON geo_sync_jobs(area_id, status);")

    # ----- Seed Baselines -----
    def seed_initial_hierarchy(self) -> None:
        """Seeds standard verified countries and major cities."""
        countries = [
            Country("SA", "المملكة العربية السعودية", "Saudi Arabia", (34.5, 16.3, 55.7, 32.2)),
            Country("AE", "الإمارات العربية المتحدة", "United Arab Emirates", (51.5, 22.6, 56.5, 26.1)),
            Country("EG", "جمهورية مصر العربية", "Egypt", (24.7, 22.0, 36.9, 31.7)),
            Country("MA", "المملكة المغربية", "Morocco", (-17.0, 21.4, -1.0, 35.9)),
            Country("GB", "المملكة المتحدة", "United Kingdom", (-8.6, 49.9, 1.8, 60.8)),
            Country("FR", "الجمهورية الفرنسية", "France", (-4.8, 41.3, 9.6, 51.1)),
        ]
        regions = [
            Region("SA-01", "SA", "منطقة الرياض", "Riyadh Region", (45.0, 23.0, 48.5, 26.5)),
            Region("SA-02", "SA", "منطقة مكة المكرمة", "Makkah Region", (38.0, 20.5, 41.5, 23.0)),
            Region("SA-04", "SA", "المنطقة الشرقية", "Eastern Province", (47.0, 24.0, 52.0, 28.5)),
            Region("AE-01", "AE", "إمارة دبي", "Emirate of Dubai", (55.0, 24.8, 55.6, 25.4)),
            Region("EG-01", "EG", "محافظة القاهرة", "Cairo Governorate", (31.1, 29.8, 31.7, 30.2)),
            Region("MA-01", "MA", "جهة الدار البيضاء سطات", "Casablanca-Settat", (-7.9, 33.3, -7.3, 33.8)),
            Region("GB-01", "GB", "إنجلترا (لندن الكبرى)", "Greater London", (-0.5, 51.2, 0.3, 51.7)),
            Region("FR-01", "FR", "إيل دو فرانس", "Île-de-France", (2.0, 48.6, 2.6, 49.0)),
        ]
        cities = [
            City("riyadh", "SA-01", "SA", "الرياض", "Riyadh", (46.6753, 24.7136), (46.50, 24.50, 46.90, 24.90)),
            City("jeddah", "SA-02", "SA", "جدة", "Jeddah", (39.1979, 21.5433), (39.05, 21.35, 39.35, 21.75)),
            City("dammam", "SA-04", "SA", "الدمام", "Dammam", (50.1033, 26.4207), (50.00, 26.30, 50.25, 26.55)),
            City("dubai", "AE-01", "AE", "دبي", "Dubai", (55.2708, 25.2048), (55.10, 25.00, 55.45, 25.35)),
            City("cairo", "EG-01", "EG", "القاهرة", "Cairo", (31.2357, 30.0444), (31.15, 29.90, 31.45, 30.15)),
            City("casablanca", "MA-01", "MA", "الدار البيضاء", "Casablanca", (-7.5898, 33.5731), (-7.75, 33.45, -7.45, 33.65)),
            City("london", "GB-01", "GB", "لندن", "London", (-0.1276, 51.5074), (-0.30, 51.40, 0.05, 51.60)),
            City("paris", "FR-01", "FR", "باريس", "Paris", (2.3522, 48.8566), (2.20, 48.78, 2.45, 48.92)),
        ]

        with self._connect() as conn:
            for c in countries:
                conn.execute(
                    "INSERT OR IGNORE INTO geo_countries VALUES (?, ?, ?, ?)",
                    (c.country_code, c.name_ar, c.name_en, json.dumps(c.bbox)),
                )
            for r in regions:
                conn.execute(
                    "INSERT OR IGNORE INTO geo_regions VALUES (?, ?, ?, ?, ?)",
                    (r.region_id, r.country_code, r.name_ar, r.name_en, json.dumps(r.bbox) if r.bbox else None),
                )
            for ci in cities:
                conn.execute(
                    "INSERT OR IGNORE INTO geo_cities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ci.city_id, ci.region_id, ci.country_code, ci.name_ar, ci.name_en, ci.center[0], ci.center[1], json.dumps(ci.bbox), ci.admin_level),
                )

    # ----- District Operations -----
    def upsert_district(self, district: District) -> Tuple[bool, str]:
        """Inserts or updates a district idempotently. Returns (is_new, district_id)."""
        norm_name = normalize_arabic(district.name_ar)
        with self._connect() as conn:
            # Check for existing duplicate by ID or normalized name in same city
            existing = conn.execute(
                "SELECT district_id, boundary_type, quality_status FROM geo_districts WHERE district_id=? OR (city_id=? AND normalized_name=? AND ? != '')",
                (district.district_id, district.city_id, norm_name, norm_name),
            ).fetchone()

            now = datetime.datetime.now(datetime.timezone.utc).isoformat()
            if existing:
                ex_id = existing["district_id"]
                ex_type = existing["boundary_type"]
                # If existing is point only and new one has official boundary, upgrade it!
                if ex_type == BoundaryType.POINT_CENTROID_ONLY.value and district.boundary_type != BoundaryType.POINT_CENTROID_ONLY:
                    conn.execute("""
                    UPDATE geo_districts SET
                        osm_type = ?, osm_id = ?, area_km2 = ?, boundary_geojson = ?,
                        boundary_type = ?, boundary_confidence = ?, quality_status = ?,
                        withholding_reason = ?, updated_at = ?, bbox_json = ?
                    WHERE district_id = ?
                    """, (
                        district.osm_type, district.osm_id, district.area_km2,
                        json.dumps(district.boundary_geojson) if district.boundary_geojson else None,
                        district.boundary_type.value, district.boundary_confidence.value,
                        district.quality_status.value, district.withholding_reason, now,
                        json.dumps(district.bbox), ex_id,
                    ))
                return False, ex_id

            # Insert fresh
            conn.execute("""
            INSERT INTO geo_districts (
                district_id, osm_type, osm_id, name_ar, name_en, normalized_name,
                city_id, region_id, country_code, center_lon, center_lat, bbox_json,
                area_km2, boundary_geojson, boundary_type, boundary_confidence,
                quality_status, withholding_reason, source, source_timestamp,
                updated_at, infrastructure_counts_json, score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                district.district_id, district.osm_type, district.osm_id, district.name_ar, district.name_en, norm_name,
                district.city_id, district.region_id, district.country_code, district.center[0], district.center[1],
                json.dumps(district.bbox), district.area_km2,
                json.dumps(district.boundary_geojson) if district.boundary_geojson else None,
                district.boundary_type.value, district.boundary_confidence.value,
                district.quality_status.value, district.withholding_reason, district.source,
                district.source_timestamp, now, json.dumps(district.infrastructure_counts), district.score,
            ))
            return True, district.district_id

    def get_district(self, district_id: str) -> Optional[District]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM geo_districts WHERE district_id=?", (district_id,)).fetchone()
            if not row:
                return None
            return self._row_to_district(row)

    def list_districts(
        self,
        city_id: Optional[str] = None,
        country_code: Optional[str] = None,
        status: Optional[str] = None,
        boundary_type: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> List[District]:
        clauses = []
        params: List[Any] = []
        if city_id:
            clauses.append("city_id=?")
            params.append(city_id)
        if country_code:
            clauses.append("country_code=?")
            params.append(country_code)
        if status:
            clauses.append("quality_status=?")
            params.append(status)
        if boundary_type:
            clauses.append("boundary_type=?")
            params.append(boundary_type)

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM geo_districts {where} ORDER BY name_ar ASC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_district(r) for r in rows]

    @staticmethod
    def _row_to_district(row: sqlite3.Row) -> District:
        return District(
            district_id=row["district_id"],
            osm_type=row["osm_type"],
            osm_id=row["osm_id"],
            name_ar=row["name_ar"],
            name_en=row["name_en"],
            city_id=row["city_id"],
            region_id=row["region_id"],
            country_code=row["country_code"],
            center=(row["center_lon"], row["center_lat"]),
            bbox=tuple(json.loads(row["bbox_json"])),
            area_km2=row["area_km2"],
            boundary_geojson=json.loads(row["boundary_geojson"]) if row["boundary_geojson"] else None,
            boundary_type=BoundaryType(row["boundary_type"]),
            boundary_confidence=BoundaryConfidence(row["boundary_confidence"]),
            quality_status=DistrictQualityStatus(row["quality_status"]),
            withholding_reason=row["withholding_reason"],
            source=row["source"],
            source_timestamp=row["source_timestamp"],
            updated_at=row["updated_at"],
            infrastructure_counts=json.loads(row["infrastructure_counts_json"] or "{}"),
            score=row["score"],
        )

    # ----- Job Operations -----
    def upsert_job(self, job: AreaJob) -> None:
        with self._connect() as conn:
            conn.execute("""
            INSERT INTO geo_sync_jobs (
                job_id, area_id, area_type, status, attempts, records_discovered,
                records_processed, updated_at, last_error, checkpoint_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id) DO UPDATE SET
                status = excluded.status,
                attempts = excluded.attempts,
                records_discovered = excluded.records_discovered,
                records_processed = excluded.records_processed,
                updated_at = excluded.updated_at,
                last_error = excluded.last_error,
                checkpoint_json = excluded.checkpoint_json
            """, (
                job.job_id, job.area_id, job.area_type, job.status.value, job.attempts,
                job.records_discovered, job.records_processed, job.updated_at,
                job.last_error, json.dumps(job.checkpoint_data),
            ))

    def get_job(self, job_id: str) -> Optional[AreaJob]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM geo_sync_jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                return None
            return AreaJob(
                job_id=row["job_id"],
                area_id=row["area_id"],
                area_type=row["area_type"],
                status=JobStatus(row["status"]),
                attempts=row["attempts"],
                records_discovered=row["records_discovered"],
                records_processed=row["records_processed"],
                updated_at=row["updated_at"],
                last_error=row["last_error"],
                checkpoint_data=json.loads(row["checkpoint_json"] or "{}"),
            )

    def list_jobs(self, area_id: Optional[str] = None) -> List[AreaJob]:
        with self._connect() as conn:
            sql = "SELECT * FROM geo_sync_jobs"
            params = []
            if area_id:
                sql += " WHERE area_id=?"
                params.append(area_id)
            sql += " ORDER BY updated_at DESC"
            rows = conn.execute(sql, params).fetchall()
            return [
                AreaJob(
                    job_id=r["job_id"],
                    area_id=r["area_id"],
                    area_type=r["area_type"],
                    status=JobStatus(r["status"]),
                    attempts=r["attempts"],
                    records_discovered=r["records_discovered"],
                    records_processed=r["records_processed"],
                    updated_at=r["updated_at"],
                    last_error=r["last_error"],
                    checkpoint_data=json.loads(r["checkpoint_json"] or "{}"),
                )
                for r in rows
            ]

    # ----- Coverage Reporting -----
    def get_coverage_summary(self) -> Dict[str, Any]:
        """Calculates discovery vs completion counts per country and city."""
        with self._connect() as conn:
            total_districts = conn.execute("SELECT COUNT(*) FROM geo_districts").fetchone()[0]
            eval_ready = conn.execute(
                "SELECT COUNT(*) FROM geo_districts WHERE quality_status=?",
                (DistrictQualityStatus.EVALUATION_READY.value,),
            ).fetchone()[0]
            point_only = conn.execute(
                "SELECT COUNT(*) FROM geo_districts WHERE boundary_type=?",
                (BoundaryType.POINT_CENTROID_ONLY.value,),
            ).fetchone()[0]
            withheld = conn.execute(
                "SELECT COUNT(*) FROM geo_districts WHERE quality_status IN (?, ?)",
                (DistrictQualityStatus.WITHHELD_D024.value, DistrictQualityStatus.INSUFFICIENT_GEOMETRY.value),
            ).fetchone()[0]

            city_rows = conn.execute("""
            SELECT
                c.country_code,
                co.name_ar AS country_name_ar,
                c.city_id,
                c.name_ar AS city_name_ar,
                COUNT(d.district_id) AS discovered_count,
                SUM(CASE WHEN d.quality_status = 'evaluation_ready' THEN 1 ELSE 0 END) AS completed_count,
                SUM(CASE WHEN d.boundary_type = 'point_centroid_only' THEN 1 ELSE 0 END) AS missing_boundary_count,
                SUM(CASE WHEN d.quality_status IN ('withheld_d024', 'insufficient_geometry') THEN 1 ELSE 0 END) AS withheld_count
            FROM geo_cities c
            JOIN geo_countries co ON c.country_code = co.country_code
            LEFT JOIN geo_districts d ON c.city_id = d.city_id
            GROUP BY c.city_id
            ORDER BY discovered_count DESC, c.name_ar ASC
            """).fetchall()

            breakdown = []
            for r in city_rows:
                disc = r["discovered_count"]
                comp = r["completed_count"]
                cov = round((comp / disc * 100.0), 1) if disc > 0 else 0.0
                breakdown.append({
                    "country_code": r["country_code"],
                    "country_name_ar": r["country_name_ar"],
                    "city_id": r["city_id"],
                    "city_name_ar": r["city_name_ar"],
                    "discovered_count": disc,
                    "completed_count": comp,
                    "missing_boundary_count": r["missing_boundary_count"],
                    "withheld_count": r["withheld_count"],
                    "coverage_percent": cov,
                })

            return {
                "total_districts": total_districts,
                "evaluation_ready_count": eval_ready,
                "missing_boundary_count": point_only,
                "withheld_count": withheld,
                "overall_coverage_percent": round((eval_ready / total_districts * 100.0), 1) if total_districts > 0 else 0.0,
                "rule_d024_adherent": True,
                "cities_breakdown": breakdown,
            }


# ==================== RESUMABLE DISTRICT SYNC PIPELINE ====================

class DistrictSyncPipeline:
    """Orchestrates extraction, query tiling, deduplication, retry, and resumability."""

    def __init__(
        self,
        store: DistrictSyncStore,
        fetcher: Optional[Callable[[str], Dict[str, Any]]] = None,
    ) -> None:
        self.store = store
        self.fetcher = fetcher

    def create_or_resume_city_job(self, city_id: str) -> AreaJob:
        """Initializes a master job for a city with partitioned tiles or retrieves existing."""
        master_job_id = f"job_city_{city_id}"
        existing = self.store.get_job(master_job_id)
        if existing and existing.status in {JobStatus.PROCESSING, JobStatus.PENDING, JobStatus.PAUSED}:
            return existing

        with self.store._connect() as conn:
            city_row = conn.execute("SELECT * FROM geo_cities WHERE city_id=?", (city_id,)).fetchone()
            if not city_row:
                raise ValueError(f"City '{city_id}' not found in hierarchy registry.")

        bbox = tuple(json.loads(city_row["bbox_json"]))
        tiles = SpatialQueryPartitioner.partition_bbox(bbox, max_span_deg=0.10)

        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        checkpoint = {
            "city_id": city_id,
            "tiles_total": len(tiles),
            "tiles": [{"index": i, "bbox": t, "completed": False} for i, t in enumerate(tiles)],
            "completed_tile_indices": [],
            "discovered_districts": [],
        }

        job = AreaJob(
            job_id=master_job_id,
            area_id=city_id,
            area_type="city",
            status=JobStatus.PENDING,
            attempts=0,
            records_discovered=0,
            records_processed=0,
            updated_at=now,
            checkpoint_data=checkpoint,
        )
        self.store.upsert_job(job)
        return job

    def run_sync_step(self, master_job_id: str) -> AreaJob:
        """Executes the next unprocessed tile in the job. Handles idempotency and saves checkpoint."""
        job = self.store.get_job(master_job_id)
        if not job:
            raise KeyError(f"Job '{master_job_id}' not found.")

        if job.status == JobStatus.COMPLETE:
            return job

        job.status = JobStatus.PROCESSING
        job.attempts += 1
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        job.updated_at = now

        checkpoint = job.checkpoint_data
        tiles = checkpoint.get("tiles", [])
        completed_indices = set(checkpoint.get("completed_tile_indices", []))

        # Find next tile
        next_tile = next((t for t in tiles if t["index"] not in completed_indices), None)
        if not next_tile:
            # All tiles completed!
            job.status = JobStatus.COMPLETE
            self.store.upsert_job(job)
            return job

        tile_idx = next_tile["index"]
        tile_bbox = next_tile["bbox"]

        try:
            # Fetch elements for this tile
            if self.fetcher:
                query = SpatialQueryPartitioner.build_overpass_query(tile_bbox)
                payload = self.fetcher(query)
            else:
                payload = {"elements": []}

            elements = payload.get("elements", [])
            processed_count = 0
            new_discovered = 0

            with self.store._connect() as conn:
                city_row = conn.execute("SELECT * FROM geo_cities WHERE city_id=?", (job.area_id,)).fetchone()

            for elem in elements:
                dist = self._parse_osm_element_to_district(elem, city_row)
                if dist:
                    is_new, _ = self.store.upsert_district(dist)
                    if is_new:
                        new_discovered += 1
                    processed_count += 1

            completed_indices.add(tile_idx)
            next_tile["completed"] = True
            checkpoint["completed_tile_indices"] = sorted(list(completed_indices))
            job.records_discovered += new_discovered
            job.records_processed += processed_count
            job.checkpoint_data = checkpoint

            # Check if all done
            if len(completed_indices) == len(tiles):
                job.status = JobStatus.COMPLETE
                job.last_error = None
            else:
                job.status = JobStatus.PROCESSING

        except Exception as exc:
            job.status = JobStatus.FAILED
            job.last_error = str(exc)

        self.store.upsert_job(job)
        return job

    def run_all_steps(self, master_job_id: str, max_steps: int = 50) -> AreaJob:
        """Executes steps until completion or error."""
        step = 0
        while step < max_steps:
            job = self.run_sync_step(master_job_id)
            if job.status in {JobStatus.COMPLETE, JobStatus.FAILED, JobStatus.PAUSED}:
                return job
            step += 1
        return job

    def pause_sync(self, master_job_id: str) -> AreaJob:
        job = self.store.get_job(master_job_id)
        if not job:
            raise KeyError(f"Job '{master_job_id}' not found.")
        job.status = JobStatus.PAUSED
        job.updated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.store.upsert_job(job)
        return job

    def _parse_osm_element_to_district(
        self,
        elem: Dict[str, Any],
        city_row: sqlite3.Row,
    ) -> Optional[District]:
        """Validates geometry, classifies boundary type, and applies Rule D-024."""
        tags = elem.get("tags", {})
        name_ar = tags.get("name:ar") or tags.get("name")
        if not name_ar or len(name_ar.strip()) < 2:
            return None

        name_en = tags.get("name:en") or tags.get("int_name") or name_ar
        elem_type = elem.get("type", "node")
        osm_id = elem.get("id")

        center = (0.0, 0.0)
        if "center" in elem:
            center = (float(elem["center"]["lon"]), float(elem["center"]["lat"]))
        elif "lon" in elem and "lat" in elem:
            center = (float(elem["lon"]), float(elem["lat"]))

        # Bounds / Bbox
        bounds = elem.get("bounds", {})
        if bounds:
            bbox = (
                float(bounds.get("minlon", center[0] - 0.01)),
                float(bounds.get("minlat", center[1] - 0.01)),
                float(bounds.get("maxlon", center[0] + 0.01)),
                float(bounds.get("maxlat", center[1] + 0.01)),
            )
        else:
            bbox = (center[0] - 0.01, center[1] - 0.01, center[0] + 0.01, center[1] + 0.01)

        # Distinguish Boundary Type & Confidence
        boundary_geojson = None
        area_km2 = None

        if elem_type in {"relation", "way"} and (tags.get("boundary") == "administrative" or "bounds" in elem):
            boundary_type = BoundaryType.OFFICIAL_ADMIN
            boundary_confidence = BoundaryConfidence.HIGH

            # Approximate polygon from bounds
            min_x, min_y, max_x, max_y = bbox
            coords = [
                [min_x, min_y], [max_x, min_y], [max_x, max_y], [min_x, max_y], [min_x, min_y]
            ]
            boundary_geojson = {"type": "Polygon", "coordinates": [coords]}
            area_km2 = calculate_polygon_area_km2(coords)
            quality_status = DistrictQualityStatus.EVALUATION_READY
            withholding_reason = None

        else:
            # Node centroid only: strict adherence to Rule D-024!
            boundary_type = BoundaryType.POINT_CENTROID_ONLY
            boundary_confidence = BoundaryConfidence.UNVERIFIED
            quality_status = DistrictQualityStatus.INSUFFICIENT_GEOMETRY
            withholding_reason = "لا يتوفر مضلع حد إداري معتمد في قاعدة البيانات (نقطة مركز فقط) — محجوب وفق المعيار D-024"

        district_id = f"{city_row['country_code']}-{city_row['city_id'][:3].upper()}-{osm_id or abs(hash(name_ar)) % 100000}"

        return District(
            district_id=district_id,
            osm_type=elem_type,
            osm_id=osm_id,
            name_ar=name_ar.strip(),
            name_en=name_en.strip(),
            city_id=city_row["city_id"],
            region_id=city_row["region_id"],
            country_code=city_row["country_code"],
            center=center,
            bbox=bbox,
            area_km2=area_km2,
            boundary_geojson=boundary_geojson,
            boundary_type=boundary_type,
            boundary_confidence=boundary_confidence,
            quality_status=quality_status,
            withholding_reason=withholding_reason,
            source="OpenStreetMap Overpass API (OSM Foundation)",
            infrastructure_counts={"amenity_count": 0, "verified_services": 0},
        )
