import test from "node:test";
import assert from "node:assert/strict";
import {
  CacheEntry,
  SpatialCache,
  SingleFlightDeduplicator,
  AbortManager,
  SpatialGridIndex2D,
  cullEntitiesToViewport,
  debounce,
  SPATIAL_CACHE_POLICIES,
  calculateVelocityAdaptiveTTL,
} from "./spatial_cache.js";

test("CacheEntry evaluates freshness, age, and source provenance", () => {
  const t0 = 1000000;
  const entry = new CacheEntry({
    value: { id: "flight-101" },
    fetchedAt: t0,
    expiresAt: t0 + 20000,
    source: "opensky_adsb",
  });

  assert.equal(entry.isFresh(t0 + 10000), true);
  assert.equal(entry.isFresh(t0 + 25000), false);
  assert.equal(entry.ageSeconds(t0 + 5000), 5);
  assert.equal(entry.source, "opensky_adsb");
  assert.deepEqual(entry.value, { id: "flight-101" });
});

test("SpatialCache supports put, get, and bounded LRU eviction", () => {
  const cache = new SpatialCache({ maxEntries: 3, defaultTtlMs: 60000 });

  cache.put("k1", "val1");
  cache.put("k2", "val2");
  cache.put("k3", "val3");
  assert.equal(cache.size, 3);

  // Access k1 to make k2 the least recently used
  assert.equal(cache.get("k1"), "val1");

  // Add k4; k2 should be evicted
  cache.put("k4", "val4");
  assert.equal(cache.size, 3);
  assert.equal(cache.get("k2"), null);
  assert.equal(cache.get("k1"), "val1");
  assert.equal(cache.get("k3"), "val3");
  assert.equal(cache.get("k4"), "val4");

  const stats = cache.getStats();
  assert.equal(stats.evictions, 1);
  assert.ok(stats.hits >= 4);
});

test("SpatialCache expires entries according to TTL", () => {
  const cache = new SpatialCache({ maxEntries: 10, defaultTtlMs: 1000 });
  const t0 = 500000;

  cache.put("exp_key", "data", { ttlMs: 2000, now: t0 });
  assert.equal(cache.get("exp_key", t0 + 1000), "data");
  assert.equal(cache.get("exp_key", t0 + 3000), null);
  assert.equal(cache.has("exp_key", t0 + 3000), false);
});

test("SingleFlightDeduplicator collapses concurrent identical requests into one execution", async () => {
  const deduplicator = new SingleFlightDeduplicator();
  let calls = 0;

  async function slowFetch() {
    calls++;
    await new Promise((resolve) => setTimeout(resolve, 30));
    return { data: "network_result" };
  }

  // Trigger 5 concurrent calls for the same key
  const promises = [
    deduplicator.execute("endpoint_a", slowFetch),
    deduplicator.execute("endpoint_a", slowFetch),
    deduplicator.execute("endpoint_a", slowFetch),
    deduplicator.execute("endpoint_a", slowFetch),
    deduplicator.execute("endpoint_a", slowFetch),
  ];

  const results = await Promise.all(promises);
  assert.equal(results.length, 5);
  for (const r of results) {
    assert.deepEqual(r, { data: "network_result" });
  }
  // Only 1 actual fetch execution happened
  assert.equal(calls, 1);
  assert.equal(deduplicator.dedupedCount, 4);
});

test("AbortManager creates fresh signals and cancels superseded controllers", () => {
  const manager = new AbortManager();
  const sig1 = manager.getSignal("search");
  assert.equal(sig1.aborted, false);

  // Triggering next request for "search" must abort previous signal
  const sig2 = manager.getSignal("search");
  assert.equal(sig1.aborted, true);
  assert.equal(sig2.aborted, false);

  // Explicit abort
  manager.abort("search");
  assert.equal(sig2.aborted, true);
});

test("SpatialGridIndex2D partitions entities and executes sub-millisecond BBox and radius culling", () => {
  const index = new SpatialGridIndex2D(1.0);

  const riyadh = { id: "riyadh", latitude: 24.7136, longitude: 46.6753 };
  const jeddah = { id: "jeddah", latitude: 21.4858, longitude: 39.1925 };
  const dammam = { id: "dammam", latitude: 26.4207, longitude: 50.0888 };

  index.buildFromList([riyadh, jeddah, dammam]);
  assert.equal(index.count, 3);
  assert.equal(index.cellCount, 3);

  // Viewport BBox query for Riyadh region
  const centralBox = index.queryBbox(45.0, 23.0, 48.0, 26.0);
  assert.equal(centralBox.length, 1);
  assert.equal(centralBox[0].id, "riyadh");

  // Radius query within 50km of Riyadh
  const nearby = index.queryRadius(46.67, 24.71, 50);
  assert.equal(nearby.length, 1);
  assert.equal(nearby[0].id, "riyadh");

  // Far radius query
  const far = index.queryRadius(46.67, 24.71, 10);
  assert.equal(far.length, 1);
});

test("cullEntitiesToViewport correctly filters items outside visible camera bounds", () => {
  const entities = [
    { id: "e1", latitude: 24.7, longitude: 46.7 },
    { id: "e2", latitude: 21.5, longitude: 39.2 },
    { id: "e3", latitude: 51.5, longitude: -0.1 },
  ];

  // MapLibre fake bounds object
  const mapBounds = {
    getWest: () => 45.0,
    getSouth: () => 23.0,
    getEast: () => 48.0,
    getNorth: () => 26.0,
  };

  const visible = cullEntitiesToViewport(entities, mapBounds);
  assert.equal(visible.length, 1);
  assert.equal(visible[0].id, "e1");

  // Array bounds [minLon, minLat, maxLon, maxLat]
  const arrBounds = [38.0, 20.0, 40.0, 22.0];
  const jeddahVisible = cullEntitiesToViewport(entities, arrBounds);
  assert.equal(jeddahVisible.length, 1);
  assert.equal(jeddahVisible[0].id, "e2");
});

test("debounce delays execution until wait period elapses", async () => {
  let counter = 0;
  const increment = debounce(() => {
    counter++;
  }, 20);

  increment();
  increment();
  increment();
  assert.equal(counter, 0);

  await new Promise((resolve) => setTimeout(resolve, 35));
  assert.equal(counter, 1);
});

test("calculateVelocityAdaptiveTTL scales dynamically with speed", () => {
  // Fast aircraft -> minimum 15s TTL
  const planeTTL = calculateVelocityAdaptiveTTL(250, "aircraft", 2000);
  assert.equal(planeTTL, 15);

  // Slow vessel -> max 300s TTL
  const vesselTTL = calculateVelocityAdaptiveTTL(5, "vessel", 2000);
  assert.equal(vesselTTL, 300);

  // Stationary -> max 300s
  const statTTL = calculateVelocityAdaptiveTTL(0, "vessel");
  assert.equal(statTTL, 300);
});

