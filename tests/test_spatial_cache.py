"""Comprehensive unit tests for BoundedSpatialCache and SpatialGridIndex."""

import time
import unittest
from threading import Thread

from district_agent.spatial_cache import BoundedSpatialCache, CacheEntry, SpatialGridIndex


class TestCacheEntry(unittest.TestCase):
    def test_cache_entry_freshness_and_age(self):
        t0 = 1000.0
        entry = CacheEntry(value="test_data", fetched_at=t0, expires_at=t0 + 60.0, source="test_source")
        self.assertTrue(entry.is_fresh(now=t0 + 30.0))
        self.assertFalse(entry.is_fresh(now=t0 + 65.0))
        self.assertEqual(entry.age_seconds(now=t0 + 25.0), 25.0)
        self.assertEqual(entry.source, "test_source")


class TestBoundedSpatialCache(unittest.TestCase):
    def test_basic_put_get(self):
        cache = BoundedSpatialCache(max_entries=10, default_ttl_s=50.0)
        cache.put("key1", {"name": "district_1"}, source="district_service")
        val = cache.get("key1")
        self.assertIsNotNone(val)
        self.assertEqual(val["name"], "district_1")

        # Missing key
        self.assertIsNone(cache.get("non_existent"))

    def test_lru_eviction(self):
        cache = BoundedSpatialCache(max_entries=3, default_ttl_s=100.0)
        cache.put("k1", 1)
        cache.put("k2", 2)
        cache.put("k3", 3)
        self.assertEqual(len(cache._cache), 3)

        # Access k1 to make k2 the oldest
        _ = cache.get("k1")

        # Insert k4, should evict k2
        cache.put("k4", 4)
        self.assertEqual(len(cache._cache), 3)
        self.assertIsNone(cache.get("k2"))
        self.assertIsNotNone(cache.get("k1"))
        self.assertIsNotNone(cache.get("k3"))
        self.assertIsNotNone(cache.get("k4"))
        stats = cache.get_stats()
        self.assertGreaterEqual(stats["evictions"], 1)

    def test_expiration(self):
        cache = BoundedSpatialCache(max_entries=10, default_ttl_s=1.0)
        t_now = 2000.0
        cache.put("exp_key", "hello", ttl_s=2.0, now=t_now)
        self.assertEqual(cache.get("exp_key", now=t_now + 1.0), "hello")
        self.assertIsNone(cache.get("exp_key", now=t_now + 3.0))

    def test_single_flight_deduplication(self):
        cache = BoundedSpatialCache(max_entries=10, default_ttl_s=60.0)
        call_count = 0

        def slow_fetch():
            nonlocal call_count
            time.sleep(0.05)
            call_count += 1
            return {"result": "success"}

        results = []

        def worker():
            res = cache.get_or_fetch("shared_key", slow_fetch, ttl_s=30.0)
            results.append(res)

        threads = [Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(results), 5)
        for r in results:
            self.assertEqual(r, {"result": "success"})
        self.assertEqual(call_count, 1)
        stats = cache.get_stats()
        self.assertGreaterEqual(stats["deduped_requests"], 1)


class TestSpatialGridIndex(unittest.TestCase):
    def test_insert_and_query_bbox(self):
        idx = SpatialGridIndex(cell_size_deg=1.0)
        idx.insert({"id": "d1", "latitude": 24.7136, "longitude": 46.6753})  # Riyadh
        idx.insert({"id": "d2", "latitude": 21.4858, "longitude": 39.1925})  # Jeddah
        idx.insert({"id": "d3", "latitude": 26.4207, "longitude": 50.0888})  # Dammam

        # Query around Riyadh
        riyadh_results = idx.query_bbox(min_lon=46.0, min_lat=24.0, max_lon=47.0, max_lat=25.0)
        self.assertEqual(len(riyadh_results), 1)
        self.assertEqual(riyadh_results[0]["id"], "d1")

        # Query around Red Sea
        red_sea_results = idx.query_bbox(min_lon=38.0, min_lat=20.0, max_lon=40.0, max_lat=22.0)
        self.assertEqual(len(red_sea_results), 1)
        self.assertEqual(red_sea_results[0]["id"], "d2")

        # Empty bbox
        empty = idx.query_bbox(min_lon=10.0, min_lat=10.0, max_lon=11.0, max_lat=11.0)
        self.assertEqual(len(empty), 0)

    def test_find_nearby_pairs(self):
        idx = SpatialGridIndex(cell_size_deg=0.5)
        # Two vessels very close (within ~200 meters)
        v1 = {"mmsi": 111, "latitude": 24.7100, "longitude": 46.6700}
        v2 = {"mmsi": 222, "latitude": 24.7110, "longitude": 46.6710}
        # One vessel far away (100km away)
        v3 = {"mmsi": 333, "latitude": 25.5000, "longitude": 47.5000}

        idx.build_from_list([v1, v2, v3])
        pairs = idx.find_nearby_pairs(max_distance_km=0.5)
        self.assertEqual(len(pairs), 1)
        pair_mmsis = {pairs[0][0]["mmsi"], pairs[0][1]["mmsi"]}
        self.assertEqual(pair_mmsis, {111, 222})

    def test_calculate_velocity_adaptive_ttl(self):
        from district_agent.spatial_cache import calculate_velocity_adaptive_ttl
        # High speed aircraft (250 m/s) -> low TTL (15s minimum)
        ttl_plane = calculate_velocity_adaptive_ttl(250.0, entity_type="aircraft", displacement_tolerance_m=2000.0)
        self.assertEqual(ttl_plane, 15.0)

        # Slow vessel (5 m/s) -> TTL = 2000 / 5 = 400s (clamped to max 300s)
        ttl_vessel = calculate_velocity_adaptive_ttl(5.0, entity_type="vessel", displacement_tolerance_m=2000.0)
        self.assertEqual(ttl_vessel, 300.0)

        # Stationary vessel (0.0 m/s) -> max TTL
        ttl_stat = calculate_velocity_adaptive_ttl(0.0, entity_type="vessel")
        self.assertEqual(ttl_stat, 300.0)


if __name__ == "__main__":
    unittest.main()

