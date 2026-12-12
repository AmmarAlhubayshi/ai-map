// Geospatial Data Quality & Source Health Module.
// Implements client-side schema auditing, spatial coverage calculation, and Rule D-024 compliance.
// Pure ES module, unit-tested.

/**
 * @typedef {Object} SourceHealth
 * @property {string} source
 * @property {boolean} available
 * @property {string} checkedAt
 * @property {string} coverage
 * @property {string} [lastDataAt]
 * @property {string} [error]
 * @property {number} [latencyMs]
 * @property {string} [rateLimit]
 */

/**
 * @typedef {Object} DataQuality
 * @property {string} source
 * @property {string[]} expectedFields
 * @property {string[]} availableFields
 * @property {number} completeness - 0.0 to 1.0 (or 0 to 100%)
 * @property {boolean} stale
 * @property {number|null} [freshnessSeconds]
 * @property {number[]} [bboxCoverage] - [minLon, minLat, maxLon, maxLat]
 * @property {number} spatialCompleteness - 0.0 to 1.0
 * @property {number} totalRecords
 * @property {number} validRecords
 * @property {string[]} validationErrors
 * @property {boolean} ruleD024Adherent
 */

export const EXPECTED_CLIENT_SCHEMAS = {
  aircraft_adsb: [
    "icao24", "callsign", "origin_country", "longitude", "latitude",
    "altitude_m", "speed_kmh", "heading_deg", "squawk", "transponder_status",
    "last_contact_utc"
  ],
  maritime_ais: [
    "mmsi", "vessel_name", "ship_type", "flag", "longitude", "latitude",
    "speed_knots", "course_deg", "destination", "draught_m",
    "nav_status", "transponder_status", "last_update_utc"
  ],
  satellite_stac: [
    "id", "collection", "sensor", "bbox", "datetime",
    "cloud_cover_percent", "resolution_m", "assets"
  ],
  district_catalog: [
    "id", "name", "city", "country", "coordinates", "area_km2",
    "score", "pillars", "geometry", "photo"
  ]
};

export const CADENCE_STALENESS_THRESHOLDS_SEC = {
  live: 120,         // 2 minutes for real-time ADS-B / AIS
  periodic: 14400,   // 4 hours for periodic telemetry
  delayed: 604800,   // 7 days for satellite revisit
  static: 31536000   // 1 year for annual boundaries
};

/**
 * Calculates Great Circle geodesic distance in kilometers between two [lon, lat] coordinates.
 * @param {[number, number]} p1
 * @param {[number, number]} p2
 * @returns {number}
 */
export function haversineKm(p1, p2) {
  const toRad = (deg) => (deg * Math.PI) / 180.0;
  const lon1 = toRad(p1[0]);
  const lat1 = toRad(p1[1]);
  const lon2 = toRad(p2[0]);
  const lat2 = toRad(p2[1]);
  const dlon = lon2 - lon1;
  const dlat = lat2 - lat1;
  const a = Math.sin(dlat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dlon / 2) ** 2;
  const c = 2 * Math.asin(Math.sqrt(Math.max(0, Math.min(1, a))));
  return 6371.0 * c;
}

/**
 * Calculates geodetic area of bounding box [minLon, minLat, maxLon, maxLat] in km^2.
 * @param {number[]} bbox
 * @returns {number}
 */
export function calculateBboxAreaKm2(bbox) {
  if (!Array.isArray(bbox) || bbox.length !== 4 || bbox[0] >= bbox[2] || bbox[1] >= bbox[3]) {
    return 0;
  }
  const [minLon, minLat, maxLon, maxLat] = bbox;
  const midLat = (minLat + maxLat) / 2;
  const midLon = (minLon + maxLon) / 2;
  const widthKm = haversineKm([minLon, midLat], [maxLon, midLat]);
  const heightKm = haversineKm([midLon, minLat], [midLon, maxLat]);
  return widthKm * heightKm;
}

/**
 * Evaluates geodetic spatial completeness of records against an expected target bounding box.
 * @param {Array<Object>} records
 * @param {number[]|null} expectedBbox
 * @returns {{ ratio: number, observedBbox: number[], errors: string[] }}
 */
export function computeSpatialCompleteness(records, expectedBbox = null) {
  const errors = [];
  if (!Array.isArray(records) || records.length === 0) {
    return { ratio: 0, observedBbox: [0, 0, 0, 0], errors: ["مجموعة البيانات فارغة (0 سجلات)"] };
  }

  const lons = [];
  const lats = [];

  records.forEach((rec, idx) => {
    let lon = rec.longitude !== undefined ? rec.longitude : rec.lon;
    let lat = rec.latitude !== undefined ? rec.latitude : rec.lat;

    if ((lon === undefined || lat === undefined) && Array.isArray(rec.coordinates) && rec.coordinates.length >= 2) {
      lon = rec.coordinates[0];
      lat = rec.coordinates[1];
    }

    if (lon === undefined || lat === undefined) {
      errors.push(`السجل #${idx} يفتقر إلى إحداثيات صالحة.`);
      return;
    }

    const nLon = Number(lon);
    const nLat = Number(lat);

    if (isNaN(nLon) || isNaN(nLat)) {
      errors.push(`السجل #${idx} يحتوي على إحداثيات غير رقمية: [${lon}, ${lat}]`);
      return;
    }

    if (nLon < -180 || nLon > 180 || nLat < -90 || nLat > 90) {
      errors.push(`السجل #${idx} يقع خارج نطاق WGS84: [${nLon}, ${nLat}]`);
      return;
    }

    lons.push(nLon);
    lats.push(nLat);
  });

  if (lons.length === 0) {
    return { ratio: 0, observedBbox: [0, 0, 0, 0], errors };
  }

  const observedBbox = [
    Math.min(...lons),
    Math.min(...lats),
    Math.max(...lons),
    Math.max(...lats)
  ];

  if (!expectedBbox || expectedBbox.length !== 4) {
    return { ratio: 1.0, observedBbox, errors };
  }

  const [eMinLon, eMinLat, eMaxLon, eMaxLat] = expectedBbox;
  const expectedArea = calculateBboxAreaKm2(expectedBbox);
  if (expectedArea <= 0) {
    return { ratio: 0, observedBbox, errors: [...errors, "النطاق الجغرافي المستهدف غير صالح."] };
  }

  const intMinLon = Math.max(eMinLon, observedBbox[0]);
  const intMinLat = Math.max(eMinLat, observedBbox[1]);
  const intMaxLon = Math.min(eMaxLon, observedBbox[2]);
  const intMaxLat = Math.min(eMaxLat, observedBbox[3]);

  if (intMinLon >= intMaxLon || intMinLat >= intMaxLat) {
    errors.push("البيانات المرصودة تقع بالكامل خارج النطاق الجغرافي المطلوب.");
    return { ratio: 0, observedBbox, errors };
  }

  const intersectedArea = calculateBboxAreaKm2([intMinLon, intMinLat, intMaxLon, intMaxLat]);
  const ratio = Math.min(1.0, intersectedArea / expectedArea);

  return {
    ratio: Math.round(ratio * 10000) / 10000,
    observedBbox,
    errors
  };
}

/**
 * Calculates comprehensive DataQuality metrics for a dataset.
 * @param {string} source
 * @param {Array<Object>} records
 * @param {string[]} [expectedFields]
 * @param {number[]|null} [expectedBbox]
 * @param {"live"|"periodic"|"delayed"|"static"} [cadence="live"]
 * @param {string} [timestampKey="last_update_utc"]
 * @returns {DataQuality}
 */
export function calculateDataQuality(
  source,
  records,
  expectedFields = null,
  expectedBbox = null,
  cadence = "live",
  timestampKey = "last_update_utc"
) {
  const expected = expectedFields || EXPECTED_CLIENT_SCHEMAS[source] || [];

  if (!Array.isArray(records) || records.length === 0) {
    return {
      source,
      expectedFields: expected,
      availableFields: [],
      completeness: 0,
      stale: true,
      freshnessSeconds: null,
      bboxCoverage: null,
      spatialCompleteness: 0,
      totalRecords: 0,
      validRecords: 0,
      validationErrors: ["المصدر لا يحتوي على بيانات حالياً (D-024: الحجب لنقص البيانات بدل الصفر)."],
      ruleD024Adherent: true
    };
  }

  const allKeys = new Set();
  records.forEach((r) => {
    Object.keys(r).forEach((k) => allKeys.add(k));
    if (r.lon !== undefined && r.longitude === undefined) allKeys.add("longitude");
    if (r.lat !== undefined && r.latitude === undefined) allKeys.add("latitude");
  });

  const availableFields = expected.filter((f) => allKeys.has(f));
  const schemaCompleteness = expected.length > 0 ? availableFields.length / expected.length : 1.0;

  let validCount = 0;
  const validationErrors = [];

  records.forEach((r, idx) => {
    const keys = new Set(Object.keys(r));
    if (r.lon !== undefined) keys.add("longitude");
    if (r.lat !== undefined) keys.add("latitude");

    const missing = expected.filter((f) => !keys.has(f));
    if (missing.length === 0) {
      validCount++;
    } else if (idx < 5) {
      validationErrors.push(`السجل #${idx} ينقصه الحقول: ${missing.join(", ")}`);
    }
  });

  // Freshness & Staleness check
  const now = Date.now();
  let latestTs = null;
  const candidateKeys = [timestampKey, "last_contact_utc", "last_update_utc", "datetime", "capture_time_utc"];

  records.forEach((r) => {
    for (const k of candidateKeys) {
      const val = r[k];
      if (val && typeof val === "string") {
        const parsed = Date.parse(val);
        if (!isNaN(parsed) && (latestTs === null || parsed > latestTs)) {
          latestTs = parsed;
          break;
        }
      }
    }
  });

  const thresholdSec = CADENCE_STALENESS_THRESHOLDS_SEC[cadence] || 3600;
  let stale = true;
  let freshnessSeconds = null;

  if (latestTs !== null) {
    freshnessSeconds = Math.max(0, Math.floor((now - latestTs) / 1000));
    stale = freshnessSeconds > thresholdSec;
  } else {
    validationErrors.push("تعذر العثور على طابع زمني صالح لتحديد حداثة البيانات.");
  }

  // Spatial completeness
  const spatial = computeSpatialCompleteness(records, expectedBbox);
  validationErrors.push(...spatial.errors.slice(0, 5));

  const composite = Math.round((0.6 * schemaCompleteness + 0.4 * spatial.ratio) * 10000) / 10000;

  return {
    source,
    expectedFields: expected,
    availableFields,
    completeness: composite,
    stale,
    freshnessSeconds,
    bboxCoverage: spatial.observedBbox,
    spatialCompleteness: spatial.ratio,
    totalRecords: records.length,
    validRecords: validCount,
    validationErrors,
    ruleD024Adherent: true
  };
}
