"""High-Performance Spatial Cache, LRU Eviction & 2D Spatial Grid Index.

Architecture:
Data Sources -> Independent Adapters -> Validation & Normalization ->
Bounded Cache & Spatial Indexing -> Internal APIs -> Globe & Panes.

Conforms to:
- User-specified CacheEntry[T] with fetched_at, expires_at, source, is_fresh()
- Bounded memory limit (max_entries, LRU eviction)
- SingleFlight in-flight request deduplication (prevents thundering herd on upstreams)
- SpatialGridIndex for O(1) cell lookup and O(N) spatial proximity & rendezvous
- Graceful degradation: individual connector timeouts do not stall or crash the platform
"""

from __future__ import annotations

import datetime
import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Dict, Generic, List, Optional, Tuple, TypeVar

T = TypeVar("T")


# =============================================================================
# Standard Cache Entry (Conforms to User Specification)
# =============================================================================

@dataclass
class CacheEntry(Generic[T]):
    """Standardized cached entity with empirical expiration and source provenance."""
    value: T
    fetched_at: float     # Epoch seconds
    expires_at: float     # Epoch seconds
    source: str           # e.g. "opensky_adsb", "marine_ais", "stac_sentinel", "overpass"

    def is_fresh(self, now: Optional[float] = None) -> bool:
        """Returns True if the entry has not exceeded its empirical expiration time."""
        current = now if now is not None else time.time()
        return current < self.expires_at

    def age_seconds(self, now: Optional[float] = None) -> float:
        current = now if now is not None else time.time()
        return max(0.0, current - self.fetched_at)


def calculate_velocity_adaptive_ttl(
    velocity_mps: Optional[float],
    entity_type: str = "generic",
    displacement_tolerance_m: float = 2000.0,
) -> float:
    """Calculates dynamic cache TTL based on kinematic speed to prevent spatial drift.
    
    Principles:
    - High-velocity aircraft (e.g. 250 m/s / 500 kts): TTL ~ 15-30s to bound error < 2km.
    - Low-speed vessel (e.g. 5 m/s / 10 kts): TTL ~ 120-180s.
    - Stationary/Moored vessel (< 0.5 m/s): TTL up to 300s.
    """
    if entity_type == "aircraft":
        min_ttl, max_ttl = 15.0, 60.0
    elif entity_type == "vessel":
        min_ttl, max_ttl = 30.0, 300.0
    else:
        min_ttl, max_ttl = 30.0, 180.0

    if velocity_mps is None or velocity_mps <= 0.1:
        return max_ttl

    ideal_ttl = displacement_tolerance_m / velocity_mps
    clamped_ttl = max(min_ttl, min(max_ttl, ideal_ttl))
    return round(clamped_ttl, 1)


# =============================================================================
# Bounded Thread-Safe LRU Spatial Memory Cache
# =============================================================================

class BoundedSpatialCache:
    """Thread-safe bounded in-memory cache with LRU eviction and SingleFlight deduplication."""

    def __init__(self, max_entries: int = 2000, default_ttl_s: float = 60.0) -> None:
        self.max_entries = max_entries
        self.default_ttl_s = default_ttl_s
        self._cache: OrderedDict[str, CacheEntry[Any]] = OrderedDict()
        self._lock = threading.RLock()
        self._in_flight: Dict[str, threading.Event] = {}
        self._stats = {
            "hits": 0,
            "misses": 0,
            "evictions": 0,
            "deduped_requests": 0,
        }

    def get(self, key: str, now: Optional[float] = None) -> Optional[Any]:
        """Retrieves cached value if present and fresh, updating LRU recency."""
        current = now if now is not None else time.time()
        with self._lock:
            entry = self._cache.get(key)
            if entry is not None:
                if entry.is_fresh(current):
                    self._cache.move_to_end(key)
                    self._stats["hits"] += 1
                    return entry.value
                else:
                    # Expired: remove immediately
                    del self._cache[key]
            self._stats["misses"] += 1
            return None

    def put(
        self,
        key: str,
        value: Any,
        ttl_s: Optional[float] = None,
        source: str = "generic",
        now: Optional[float] = None,
    ) -> None:
        """Stores a value with bounded memory eviction."""
        current = now if now is not None else time.time()
        duration = ttl_s if ttl_s is not None else self.default_ttl_s
        entry = CacheEntry(
            value=value,
            fetched_at=current,
            expires_at=current + duration,
            source=source,
        )

        with self._lock:
            if key in self._cache:
                del self._cache[key]
            elif len(self._cache) >= self.max_entries:
                # Evict oldest entry (LRU)
                self._cache.popitem(last=False)
                self._stats["evictions"] += 1

            self._cache[key] = entry

    def get_or_fetch(
        self,
        key: str,
        fetch_fn: Callable[[], Any],
        ttl_s: Optional[float] = None,
        source: str = "generic",
        stale_fallback: bool = True,
    ) -> Any:
        """SingleFlight pattern: deduplicates concurrent requests for the same key."""
        hit = self.get(key)
        if hit is not None:
            return hit

        # Check if already in-flight by another thread
        event: Optional[threading.Event] = None
        is_initiator = False

        with self._lock:
            # Recheck after acquiring lock in case another thread just populated it
            entry = self._cache.get(key)
            if entry is not None and entry.is_fresh():
                self._stats["hits"] += 1
                return entry.value

            if key in self._in_flight:
                event = self._in_flight[key]
                self._stats["deduped_requests"] += 1
            else:
                event = threading.Event()
                self._in_flight[key] = event
                is_initiator = True

        if not is_initiator:
            # Wait for initiator to finish
            assert event is not None
            event.wait(timeout=15.0)
            return self.get(key)

        # Initiator executes the fetch
        try:
            result = fetch_fn()
            self.put(key, result, ttl_s=ttl_s, source=source)
            return result
        except Exception as exc:
            # If fetch fails and stale fallback is enabled, check for expired entry
            if stale_fallback:
                with self._lock:
                    stale_entry = self._cache.get(key)
                    if stale_entry is not None:
                        return stale_entry.value
            raise exc
        finally:
            with self._lock:
                if key in self._in_flight:
                    self._in_flight[key].set()
                    del self._in_flight[key]

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self._stats["hits"] + self._stats["misses"]
            hit_ratio = (self._stats["hits"] / total) if total > 0 else 0.0
            return {
                "size": len(self._cache),
                "max_entries": self.max_entries,
                "hits": self._stats["hits"],
                "misses": self._stats["misses"],
                "evictions": self._stats["evictions"],
                "deduped_requests": self._stats["deduped_requests"],
                "hit_ratio": round(hit_ratio, 3),
            }


# =============================================================================
# 2D Spatial Grid Index (O(1) Spatial Binning & Bounding Box Culling)
# =============================================================================

class SpatialGridIndex:
    """Fast 2D grid index that partitions geospatial entities into discrete geographic cells.
    
    Transforms expensive O(N^2) global distance checks into local O(1) adjacent-bucket checks.
    Also provides sub-millisecond BBox viewport culling.
    """

    def __init__(self, cell_size_deg: float = 1.0) -> None:
        self.cell_size_deg = cell_size_deg
        # (cell_x, cell_y) -> list of entities
        self._grid: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
        self._count = 0

    def _cell_coords(self, lat: float, lon: float) -> Tuple[int, int]:
        cx = int(math.floor(lon / self.cell_size_deg))
        cy = int(math.floor(lat / self.cell_size_deg))
        return (cx, cy)

    def insert(self, entity: Dict[str, Any], lat_key: str = "latitude", lon_key: str = "longitude") -> bool:
        """Inserts an entity into the grid bucket corresponding to its coordinates."""
        lat = entity.get(lat_key) if entity.get(lat_key) is not None else entity.get("lat")
        lon = entity.get(lon_key) if entity.get(lon_key) is not None else entity.get("lon")
        if lat is None or lon is None:
            return False

        try:
            flat = float(lat)
            flon = float(lon)
            if not (-90.0 <= flat <= 90.0 and -180.0 <= flon <= 180.0):
                return False
        except (ValueError, TypeError):
            return False

        cell = self._cell_coords(flat, flon)
        if cell not in self._grid:
            self._grid[cell] = []
        self._grid[cell].append(entity)
        self._count += 1
        return True

    def build_from_list(self, entities: List[Dict[str, Any]], lat_key: str = "latitude", lon_key: str = "longitude") -> None:
        """Clears and re-indexes a collection of spatial entities."""
        self._grid.clear()
        self._count = 0
        for e in entities:
            self.insert(e, lat_key=lat_key, lon_key=lon_key)

    def query_bbox(self, min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> List[Dict[str, Any]]:
        """Fast viewport culling: returns only entities residing within the query bounding box."""
        results: List[Dict[str, Any]] = []
        min_cx = int(math.floor(min_lon / self.cell_size_deg))
        max_cx = int(math.floor(max_lon / self.cell_size_deg))
        min_cy = int(math.floor(min_lat / self.cell_size_deg))
        max_cy = int(math.floor(max_lat / self.cell_size_deg))

        for cx in range(min_cx, max_cx + 1):
            for cy in range(min_cy, max_cy + 1):
                cell_entities = self._grid.get((cx, cy))
                if not cell_entities:
                    continue
                for e in cell_entities:
                    lat = float(e.get("latitude") if e.get("latitude") is not None else e.get("lat", 0.0))
                    lon = float(e.get("longitude") if e.get("longitude") is not None else e.get("lon", 0.0))
                    if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
                        results.append(e)

        return results

    def find_nearby_pairs(self, max_distance_km: float = 1.0) -> List[Tuple[Dict[str, Any], Dict[str, Any], float]]:
        """Finds all pairs of entities within max_distance_km with O(N) complexity instead of O(N^2)."""
        pairs: List[Tuple[Dict[str, Any], Dict[str, Any], float]] = []
        # Radius in approximate degrees (1 deg ~ 111 km)
        cell_radius = int(math.ceil(max_distance_km / (self.cell_size_deg * 111.0)))

        visited_cells: set[Tuple[int, int]] = set()

        for (cx, cy), entities in self._grid.items():
            visited_cells.add((cx, cy))

            # Internal cell comparisons
            for i in range(len(entities)):
                e1 = entities[i]
                lat1 = float(e1.get("latitude") if e1.get("latitude") is not None else e1.get("lat", 0.0))
                lon1 = float(e1.get("longitude") if e1.get("longitude") is not None else e1.get("lon", 0.0))

                for j in range(i + 1, len(entities)):
                    e2 = entities[j]
                    lat2 = float(e2.get("latitude") if e2.get("latitude") is not None else e2.get("lat", 0.0))
                    lon2 = float(e2.get("longitude") if e2.get("longitude") is not None else e2.get("lon", 0.0))
                    d = self._haversine_km(lat1, lon1, lat2, lon2)
                    if d <= max_distance_km:
                        pairs.append((e1, e2, d))

            # Adjacent neighbor cells
            for dx in range(-cell_radius, cell_radius + 1):
                for dy in range(-cell_radius, cell_radius + 1):
                    if dx == 0 and dy == 0:
                        continue
                    neighbor_cell = (cx + dx, cy + dy)
                    if neighbor_cell in visited_cells:
                        continue
                    neighbor_entities = self._grid.get(neighbor_cell)
                    if not neighbor_entities:
                        continue

                    for e1 in entities:
                        lat1 = float(e1.get("latitude") if e1.get("latitude") is not None else e1.get("lat", 0.0))
                        lon1 = float(e1.get("longitude") if e1.get("longitude") is not None else e1.get("lon", 0.0))
                        for e2 in neighbor_entities:
                            lat2 = float(e2.get("latitude") if e2.get("latitude") is not None else e2.get("lat", 0.0))
                            lon2 = float(e2.get("longitude") if e2.get("longitude") is not None else e2.get("lon", 0.0))
                            d = self._haversine_km(lat1, lon1, lat2, lon2)
                            if d <= max_distance_km:
                                pairs.append((e1, e2, d))

        return pairs

    @staticmethod
    def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = math.sin(dlat / 2.0) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * (math.sin(dlon / 2.0) ** 2)
        return 6371.0 * (2.0 * math.atan2(math.sqrt(max(0.0, min(1.0, a))), math.sqrt(max(0.0, 1.0 - a))))

    @property
    def total_entities(self) -> int:
        return self._count

    @property
    def total_cells(self) -> int:
        return len(self._grid)
