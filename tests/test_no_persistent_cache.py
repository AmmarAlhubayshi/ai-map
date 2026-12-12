import sqlite3
import unittest

from district_agent.server import Platform, TTLCache


class NoPersistentCacheTests(unittest.TestCase):
    def test_default_platform_cache_is_memory_only(self):
        # PRAGMA database_list reports an empty file name for an in-memory database.
        files = [row[2] for row in Platform().cache._db.execute("PRAGMA database_list")]
        self.assertEqual(files, [""])

    def test_cache_still_serves_repeat_requests_within_a_run(self):
        cache = TTLCache(":memory:")
        cache.put("k", b"v", 60)
        self.assertEqual(cache.get("k"), b"v")


if __name__ == "__main__":
    unittest.main()
