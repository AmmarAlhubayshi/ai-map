/**
 * High-Performance Spatial Cache, LRU Eviction, SingleFlight Deduplication & 2D Spatial Binning.
 * 
 * Target Architecture:
 * Data Sources -> Independent Adapters -> Validation & Normalization ->
 * Bounded Cache & Spatial Indexing -> Internal APIs -> Globe & Panes.
 * 
 * Conforms to:
 * - User-specified CacheEntry<T> with fetchedAt, expiresAt, source, isFresh()
 * - Bounded memory limit (maxEntries, LRU eviction)
 * - SingleFlight in-flight request deduplication (prevents thundering herd on upstreams)
 * - AbortManager for canceling stale queries when panning or changing filters
 * - 2D Spatial Grid Index for viewport culling and fast radius search
 * - Source-specific empirical TTL policies
 */

export const SPATIAL_EARTH_RADIUS_METERS = 6371008.8;
export const EARTH_RADIUS_METERS = SPATIAL_EARTH_RADIUS_METERS;

// Source-specific empirical TTL policies conforming to system domains
export const SPATIAL_CACHE_POLICIES = {
  FLIGHTS: { ttlMs: 20000, maxEntries: 200, source: "opensky_adsb" },
  VESSELS: { ttlMs: 60000, maxEntries: 300, source: "marine_ais" },
  ALERTS: { ttlMs: 30000, maxEntries: 100, source: "motion_analysis" },
  DISTRICTS: { ttlMs: 86400000, maxEntries: 500, source: "district_sync" },
  IMAGERY: { ttlMs: 86400000 * 7, maxEntries: 300, source: "stac_imagery" },
  TILES: { ttlMs: 86400000 * 30, maxEntries: 1000, source: "tile_cache" },
};

/**
 * Calculates dynamic cache TTL (in seconds) based on kinematic velocity.
 * @param {number|null} velocityMps - Velocity in meters/second
 * @param {string} [entityType="generic"] - "aircraft", "vessel", or "generic"
 * @param {number} [displacementToleranceM=2000.0] - Allowed drift before refresh
 * @returns {number} Dynamic TTL in seconds
 */
export function calculateVelocityAdaptiveTTL(
  velocityMps,
  entityType = "generic",
  displacementToleranceM = 2000.0
) {
  let minTTL = 30.0, maxTTL = 180.0;
  if (entityType === "aircraft") {
    minTTL = 15.0;
    maxTTL = 60.0;
  } else if (entityType === "vessel") {
    minTTL = 30.0;
    maxTTL = 300.0;
  }

  if (velocityMps === null || velocityMps === undefined || velocityMps <= 0.1) {
    return maxTTL;
  }

  const idealTTL = displacementToleranceM / velocityMps;
  const clamped = Math.max(minTTL, Math.min(maxTTL, idealTTL));
  return Math.round(clamped * 10) / 10;
}

/**
 * Standardized cached entity with empirical expiration and source provenance.
 */
export class CacheEntry {
  /**
   * @param {Object} options
   * @param {any} options.value
   * @param {number} [options.fetchedAt]
   * @param {number} [options.expiresAt]
   * @param {number} [options.ttlMs]
   * @param {string} [options.source]
   */
  constructor({ value, fetchedAt = Date.now(), expiresAt, ttlMs = 60000, source = "generic" }) {
    this.value = value;
    this.fetchedAt = fetchedAt;
    this.expiresAt = expiresAt !== undefined ? expiresAt : fetchedAt + ttlMs;
    this.source = source;
  }

  isFresh(now = Date.now()) {
    return now < this.expiresAt;
  }

  ageSeconds(now = Date.now()) {
    return Math.max(0, (now - this.fetchedAt) / 1000);
  }
}

/**
 * In-Flight Request Deduplicator (SingleFlight Pattern).
 * Deduplicates concurrent asynchronous calls for identical endpoints/keys.
 */
export class SingleFlightDeduplicator {
  constructor() {
    /** @type {Map<string, Promise<any>>} */
    this._inFlight = new Map();
    this._dedupedCount = 0;
  }

  /**
   * Executes or shares a promise for the given key.
   * @template T
   * @param {string} key
   * @param {() => Promise<T>} fetcher
   * @returns {Promise<T>}
   */
  async execute(key, fetcher) {
    if (this._inFlight.has(key)) {
      this._dedupedCount++;
      return this._inFlight.get(key);
    }

    const promise = (async () => {
      try {
        return await fetcher();
      } finally {
        this._inFlight.delete(key);
      }
    })();

    this._inFlight.set(key, promise);
    return promise;
  }

  get inFlightCount() {
    return this._inFlight.size;
  }

  get dedupedCount() {
    return this._dedupedCount;
  }

  clear() {
    this._inFlight.clear();
  }
}

export const requestDeduplicator = new SingleFlightDeduplicator();

/**
 * AbortController Manager.
 * Cancels previous in-flight requests when camera or filters change to prevent CPU waste.
 */
export class AbortManager {
  constructor() {
    /** @type {Map<string, AbortController>} */
    this._controllers = new Map();
  }

  /**
   * Returns a new AbortSignal for the given category, aborting any prior controller for that category.
   * @param {string} category
   * @returns {AbortSignal}
   */
  getSignal(category) {
    if (this._controllers.has(category)) {
      try {
        this._controllers.get(category).abort();
      } catch {
        // Ignored
      }
    }
    const controller = new AbortController();
    this._controllers.set(category, controller);
    return controller.signal;
  }

  /**
   * Aborts requests for the given category.
   * @param {string} category
   */
  abort(category) {
    if (this._controllers.has(category)) {
      try {
        this._controllers.get(category).abort();
      } catch {
        // Ignored
      }
      this._controllers.delete(category);
    }
  }

  abortAll() {
    for (const controller of this._controllers.values()) {
      try {
        controller.abort();
      } catch {
        // Ignored
      }
    }
    this._controllers.clear();
  }
}

export const abortManager = new AbortManager();

/**
 * Bounded LRU Spatial Memory Cache.
 */
export class SpatialCache {
  /**
   * @param {Object} [options]
   * @param {number} [options.maxEntries]
   * @param {number} [options.defaultTtlMs]
   */
  constructor({ maxEntries = 1000, defaultTtlMs = 60000 } = {}) {
    this.maxEntries = maxEntries;
    this.defaultTtlMs = defaultTtlMs;
    /** @type {Map<string, CacheEntry>} */
    this._cache = new Map();
    this._stats = {
      hits: 0,
      misses: 0,
      evictions: 0,
    };
  }

  /**
   * Retrieves fresh value if present, updating LRU recency.
   * @param {string} key
   * @param {number} [now]
   * @returns {any|null}
   */
  get(key, now = Date.now()) {
    const entry = this._cache.get(key);
    if (!entry) {
      this._stats.misses++;
      return null;
    }

    if (entry.isFresh(now)) {
      // Re-insert to refresh LRU recency
      this._cache.delete(key);
      this._cache.set(key, entry);
      this._stats.hits++;
      return entry.value;
    }

    // Expired
    this._cache.delete(key);
    this._stats.misses++;
    return null;
  }

  /**
   * Stores value with bounded memory eviction.
   * @param {string} key
   * @param {any} value
   * @param {Object} [options]
   * @param {number} [options.ttlMs]
   * @param {string} [options.source]
   * @param {number} [options.now]
   */
  put(key, value, { ttlMs, source = "generic", now = Date.now() } = {}) {
    const duration = ttlMs !== undefined ? ttlMs : this.defaultTtlMs;
    const entry = new CacheEntry({
      value,
      fetchedAt: now,
      expiresAt: now + duration,
      source,
    });

    if (this._cache.has(key)) {
      this._cache.delete(key);
    } else if (this._cache.size >= this.maxEntries) {
      // Evict oldest entry (first item in Map iterator)
      const oldestKey = this._cache.keys().next().value;
      if (oldestKey !== undefined) {
        this._cache.delete(oldestKey);
        this._stats.evictions++;
      }
    }

    this._cache.set(key, entry);
  }

  has(key, now = Date.now()) {
    const entry = this._cache.get(key);
    if (!entry) return false;
    if (entry.isFresh(now)) return true;
    this._cache.delete(key);
    return false;
  }

  delete(key) {
    return this._cache.delete(key);
  }

  clear() {
    this._cache.clear();
  }

  get size() {
    return this._cache.size;
  }

  getStats() {
    const total = this._stats.hits + this._stats.misses;
    return {
      size: this._cache.size,
      maxEntries: this.maxEntries,
      hits: this._stats.hits,
      misses: this._stats.misses,
      evictions: this._stats.evictions,
      hitRatio: total > 0 ? Number((this._stats.hits / total).toFixed(3)) : 0.0,
      dedupedRequests: requestDeduplicator.dedupedCount,
    };
  }

  /**
   * Combined SingleFlight and Cache lookup.
   * @template T
   * @param {string} key
   * @param {() => Promise<T>} fetcher
   * @param {Object} [options]
   * @param {number} [options.ttlMs]
   * @param {string} [options.source]
   * @returns {Promise<T>}
   */
  async getOrFetch(key, fetcher, { ttlMs, source = "generic" } = {}) {
    const cached = this.get(key);
    if (cached !== null) {
      return cached;
    }

    return requestDeduplicator.execute(key, async () => {
      // Recheck inside SingleFlight callback
      const doubleCheck = this.get(key);
      if (doubleCheck !== null) {
        return doubleCheck;
      }
      const freshValue = await fetcher();
      this.put(key, freshValue, { ttlMs, source });
      return freshValue;
    });
  }
}

/**
 * 2D Spatial Grid Index for sub-millisecond viewport culling and spatial searches.
 */
export class SpatialGridIndex2D {
  /**
   * @param {number} [cellSizeDeg] Grid bucket dimension in degrees (~111km at 1.0 deg).
   */
  constructor(cellSizeDeg = 1.0) {
    this.cellSizeDeg = cellSizeDeg;
    /** @type {Map<string, Array<any>>} */
    this._grid = new Map();
    this._count = 0;
  }

  _cellKey(lon, lat) {
    const cx = Math.floor(lon / this.cellSizeDeg);
    const cy = Math.floor(lat / this.cellSizeDeg);
    return `${cx}:${cy}`;
  }

  /**
   * Inserts an entity into the grid.
   * @param {any} entity
   * @param {Object} [keys]
   * @param {string} [keys.latKey]
   * @param {string} [keys.lonKey]
   */
  insert(entity, { latKey = "latitude", lonKey = "longitude" } = {}) {
    if (!entity || typeof entity !== "object") return false;
    const lat = entity[latKey] !== undefined ? entity[latKey] : entity.lat;
    const lon = entity[lonKey] !== undefined ? entity[lonKey] : entity.lon;
    if (lat === null || lat === undefined || lon === null || lon === undefined) return false;

    const flat = Number(lat);
    const flon = Number(lon);
    if (isNaN(flat) || isNaN(flon) || flat < -90 || flat > 90 || flon < -180 || flon > 180) {
      return false;
    }

    const key = this._cellKey(flon, flat);
    let bucket = this._grid.get(key);
    if (!bucket) {
      bucket = [];
      this._grid.set(key, bucket);
    }
    bucket.push(entity);
    this._count++;
    return true;
  }

  /**
   * Clears and indexes a collection of entities.
   * @param {Array<any>} entities
   * @param {Object} [keys]
   */
  buildFromList(entities, { latKey = "latitude", lonKey = "longitude" } = {}) {
    this._grid.clear();
    this._count = 0;
    if (!Array.isArray(entities)) return;
    for (const e of entities) {
      this.insert(e, { latKey, lonKey });
    }
  }

  /**
   * Viewport culling: returns entities residing inside [minLon, minLat, maxLon, maxLat].
   * @param {number} minLon
   * @param {number} minLat
   * @param {number} maxLon
   * @param {number} maxLat
   * @param {Object} [keys]
   * @returns {Array<any>}
   */
  queryBbox(minLon, minLat, maxLon, maxLat, { latKey = "latitude", lonKey = "longitude" } = {}) {
    const results = [];
    const minCx = Math.floor(minLon / this.cellSizeDeg);
    const maxCx = Math.floor(maxLon / this.cellSizeDeg);
    const minCy = Math.floor(minLat / this.cellSizeDeg);
    const maxCy = Math.floor(maxLat / this.cellSizeDeg);

    for (let cx = minCx; cx <= maxCx; cx++) {
      for (let cy = minCy; cy <= maxCy; cy++) {
        const bucket = this._grid.get(`${cx}:${cy}`);
        if (!bucket) continue;
        for (let i = 0; i < bucket.length; i++) {
          const e = bucket[i];
          const lat = Number(e[latKey] !== undefined ? e[latKey] : e.lat);
          const lon = Number(e[lonKey] !== undefined ? e[lonKey] : e.lon);
          if (lat >= minLat && lat <= maxLat && lon >= minLon && lon <= maxLon) {
            results.push(e);
          }
        }
      }
    }
    return results;
  }

  /**
   * Radius query: returns entities within radiusKm of center coordinates.
   * @param {number} centerLon
   * @param {number} centerLat
   * @param {number} radiusKm
   * @param {Object} [keys]
   * @returns {Array<any>}
   */
  queryRadius(centerLon, centerLat, radiusKm, { latKey = "latitude", lonKey = "longitude" } = {}) {
    const degDelta = radiusKm / 111.0;
    const candidates = this.queryBbox(
      centerLon - degDelta,
      centerLat - degDelta,
      centerLon + degDelta,
      centerLat + degDelta,
      { latKey, lonKey }
    );

    return candidates.filter((e) => {
      const lat = Number(e[latKey] !== undefined ? e[latKey] : e.lat);
      const lon = Number(e[lonKey] !== undefined ? e[lonKey] : e.lon);
      return SpatialGridIndex2D.haversineKm(centerLat, centerLon, lat, lon) <= radiusKm;
    });
  }

  /**
   * Geodetic Haversine distance in kilometers.
   */
  static haversineKm(lat1, lon1, lat2, lon2) {
    const toRad = Math.PI / 180;
    const dLat = (lat2 - lat1) * toRad;
    const dLon = (lon2 - lon1) * toRad;
    const a =
      Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(lat1 * toRad) * Math.cos(lat2 * toRad) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    return (SPATIAL_EARTH_RADIUS_METERS / 1000) * c;
  }

  get count() {
    return this._count;
  }

  get cellCount() {
    return this._grid.size;
  }
}

/**
 * Viewport entity culler helper for MapLibre or Leaflet camera bounds.
 * @param {Array<any>} entities
 * @param {any} bounds MapLibre LngLatBounds or array [w, s, e, n]
 * @param {Object} [keys]
 * @returns {Array<any>}
 */
export function cullEntitiesToViewport(entities, bounds, { latKey = "latitude", lonKey = "longitude" } = {}) {
  if (!Array.isArray(entities) || entities.length === 0) return [];
  if (!bounds) return entities;

  let minLon, minLat, maxLon, maxLat;
  if (Array.isArray(bounds) && bounds.length === 4) {
    [minLon, minLat, maxLon, maxLat] = bounds;
  } else if (typeof bounds.getWest === "function") {
    minLon = bounds.getWest();
    minLat = bounds.getSouth();
    maxLon = bounds.getEast();
    maxLat = bounds.getNorth();
  } else if (bounds._sw && bounds._ne) {
    minLon = bounds._sw.lng;
    minLat = bounds._sw.lat;
    maxLon = bounds._ne.lng;
    maxLat = bounds._ne.lat;
  } else {
    return entities;
  }

  return entities.filter((e) => {
    const lat = Number(e[latKey] !== undefined ? e[latKey] : e.lat);
    const lon = Number(e[lonKey] !== undefined ? e[lonKey] : e.lon);
    if (isNaN(lat) || isNaN(lon)) return true; // Keep entities without coordinates to avoid dropping them
    return lat >= minLat && lat <= maxLat && lon >= minLon && lon <= maxLon;
  });
}

/**
 * Creates a debounced version of a function with optional trailing execution.
 * @param {Function} fn
 * @param {number} waitMs
 * @returns {Function}
 */
export function spatialDebounce(fn, waitMs = 150) {
  let timer = null;
  return function (...args) {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      timer = null;
      fn.apply(this, args);
    }, waitMs);
  };
}
export const debounce = spatialDebounce;

// Global default spatial cache instances by domain
export const flightSpatialCache = new SpatialCache(SPATIAL_CACHE_POLICIES.FLIGHTS);
export const vesselSpatialCache = new SpatialCache(SPATIAL_CACHE_POLICIES.VESSELS);
export const alertSpatialCache = new SpatialCache(SPATIAL_CACHE_POLICIES.ALERTS);
export const districtSpatialCache = new SpatialCache(SPATIAL_CACHE_POLICIES.DISTRICTS);
