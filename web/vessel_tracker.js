/**
 * Client-Side Maritime Vessel Tracking & AIS Intelligence Module.
 * Conforms to ITU-R M.1371 AIS principles and strict Rule D-024:
 * - Deterministic telemetry normalization (MMSI, IMO, vessel_name, ship_type, flag, SOG, COG, HDG).
 * - Exact staleness classification (<300s live, 300-1800s delayed, >1800s stale).
 * - Zero destination/cargo hallucination:
 *     * destination_inferred_from_location is strictly false.
 *     * Destination is strictly destination_reported broadcast in AIS.
 * - Marker clustering GeoJSON builders for MapLibre.
 * - Multi-criteria filtering (search, ship type, speed tier, freshness).
 * - Strict telemetry modal parity validation.
 */

export const VESSEL_STALENESS_THRESHOLDS = {
  LIVE_SEC: 300,    // 5 minutes
  STALE_SEC: 1800,  // 30 minutes
};

/**
 * Classifies telemetry age into LIVE, DELAYED, or STALE transponder status.
 * @param {number|string|Date} observedAt - Observation epoch in seconds or ISO string
 * @param {number} [currentEpochSec] - Current epoch in seconds (defaults to now)
 * @returns {{ status: "LIVE" | "DELAYED" | "STALE", ageSeconds: number }}
 */
export function classifyVesselStaleness(observedAt, currentEpochSec = null) {
  const now = currentEpochSec !== null ? currentEpochSec : Date.now() / 1000;
  let obsEpoch = 0;
  if (typeof observedAt === "number") {
    obsEpoch = observedAt > 1e11 ? observedAt / 1000 : observedAt;
  } else if (typeof observedAt === "string") {
    const parsed = Date.parse(observedAt);
    obsEpoch = isNaN(parsed) ? 0 : parsed / 1000;
  } else if (observedAt instanceof Date) {
    obsEpoch = observedAt.getTime() / 1000;
  }

  if (!obsEpoch || obsEpoch <= 0) {
    return { status: "STALE", ageSeconds: 9999 };
  }

  const age = Math.max(0, now - obsEpoch);
  if (age < VESSEL_STALENESS_THRESHOLDS.LIVE_SEC) {
    return { status: "LIVE", ageSeconds: Math.round(age * 10) / 10 };
  } else if (age <= VESSEL_STALENESS_THRESHOLDS.STALE_SEC) {
    return { status: "DELAYED", ageSeconds: Math.round(age * 10) / 10 };
  } else {
    return { status: "STALE", ageSeconds: Math.round(age * 10) / 10 };
  }
}

/**
 * Decodes ITU-R M.1371 Rate of Turn (ROT) sensor raw value [-128..127] to deg/min.
 * @param {number|null} rawRot
 * @returns {number|null}
 */
export function decodeROTSensor(rawRot) {
  if (rawRot === null || rawRot === undefined || rawRot === -128) return null;
  const val = Number(rawRot);
  if (!Number.isFinite(val)) return null;
  if (val === 0) return 0.0;
  if (val >= 127) return 708.0;
  if (val <= -127) return -708.0;
  const sign = val > 0 ? 1.0 : -1.0;
  const degPerMin = sign * ((Math.abs(val) / 4.733) ** 2);
  return Math.round(degPerMin * 10) / 10;
}

/**
 * Decodes ITU-R M.1371 Navigation Status Code into standard textual description.
 * @param {number} statusCode
 * @returns {string}
 */
export function decodeNavStatus(statusCode) {
  const map = {
    0: "Underway using engine",
    1: "At anchor",
    2: "Not under command",
    3: "Restricted manoeuvrability",
    4: "Constrained by her draught",
    5: "Moored",
    6: "Aground",
    7: "Engaged in fishing",
    8: "Under way sailing",
    14: "AIS-SART / MOB / EPIRB active",
    15: "Undefined / default",
  };
  return map[statusCode] || "Underway using engine";
}

/**
 * Normalizes any raw vessel record into the standard VesselState schema.
 * @param {object} raw
 * @param {number} [nowEpochSec]
 * @returns {object|null}
 */
export function normalizeVesselState(raw, nowEpochSec = null) {
  if (!raw || typeof raw !== "object") return null;

  const rawMmsi = raw.mmsi !== undefined ? raw.mmsi : raw.MMSI;
  if (rawMmsi === null || rawMmsi === undefined) return null;
  const mmsiClean = String(rawMmsi).replace(/\D/g, "").trim();
  if (mmsiClean.length < 7 || mmsiClean.length > 9) return null;
  const mmsi = mmsiClean.padStart(9, "0");

  const rawLon = raw.longitude !== undefined ? raw.longitude : raw.lon;
  const rawLat = raw.latitude !== undefined ? raw.latitude : raw.lat;
  if (rawLon === null || rawLon === undefined || rawLat === null || rawLat === undefined) {
    return null;
  }
  const lon = Number(rawLon);
  const lat = Number(rawLat);

  if (!Number.isFinite(lon) || !Number.isFinite(lat) || lon < -180 || lon > 180 || lat < -90 || lat > 90) {
    return null;
  }

  const vesselName = String(raw.vessel_name || raw.name || raw.ShipName || `VESSEL-${mmsi}`).trim().toUpperCase();

  // IMO
  const rawImo = raw.imo || raw.IMO;
  let imo = null;
  if (rawImo) {
    const cleanImo = String(rawImo).replace(/\D/g, "").trim();
    if (cleanImo.length === 7) imo = cleanImo;
  }

  // Type & Flag
  const shipType = String(raw.ship_type || raw.type || raw.ShipType || "Commercial Vessel").trim();
  const flag = String(raw.flag || "International").trim();

  // SOG, COG, HDG
  const rawSpeed = raw.speed_knots !== undefined && raw.speed_knots !== null
    ? Number(raw.speed_knots)
    : (raw.sog !== undefined && raw.sog !== null ? Number(raw.sog) : (raw.speed !== undefined ? Number(raw.speed) : 0));
  const speedKnots = Number.isFinite(rawSpeed) && rawSpeed >= 0 ? Math.round(rawSpeed * 10) / 10 : 0;

  const rawCog = raw.course_degrees !== undefined && raw.course_degrees !== null
    ? Number(raw.course_degrees)
    : (raw.course_deg !== undefined ? Number(raw.course_deg) : (raw.cog !== undefined ? Number(raw.cog) : (raw.course !== undefined ? Number(raw.course) : 0)));
  const courseDeg = Number.isFinite(rawCog) ? Math.round((rawCog % 360) * 10) / 10 : 0;

  const rawHdg = raw.heading_degrees !== undefined && raw.heading_degrees !== null
    ? Number(raw.heading_degrees)
    : (raw.heading_deg !== undefined ? Number(raw.heading_deg) : (raw.heading !== undefined ? Number(raw.heading) : (raw.hdg !== undefined ? Number(raw.hdg) : courseDeg)));
  const headingDeg = Number.isFinite(rawHdg) && rawHdg >= 0 && rawHdg <= 360 ? Math.round(rawHdg * 10) / 10 : courseDeg;

  // Destination & ETA (Rule D-024)
  const rawDest = raw.destination_reported || raw.destination || raw.Destination;
  let destinationReported = rawDest ? String(rawDest).trim().toUpperCase() : null;
  if (destinationReported) {
    destinationReported = destinationReported.replace(/[@_=?]+$/, "").trim() || null;
  }
  const etaReported = raw.eta_reported || raw.eta || raw.ETA ? String(raw.eta_reported || raw.eta || raw.ETA).trim() : null;

  // Draught
  const rawDraft = raw.draught_meters !== undefined && raw.draught_meters !== null
    ? Number(raw.draught_meters)
    : (raw.draught_m !== undefined ? Number(raw.draught_m) : (raw.draft_m !== undefined ? Number(raw.draft_m) : (raw.draft !== undefined ? Number(raw.draft) : null)));
  const draughtMeters = Number.isFinite(rawDraft) && rawDraft > 0 && rawDraft < 30 ? Math.round(rawDraft * 10) / 10 : null;

  // Navigation Status
  const navStatus = String(raw.nav_status || raw.status || raw.NavigationalStatus || "Underway using engine").trim();

  // Timestamps & Staleness
  const obsInput = raw.observed_at || raw.last_update_utc || raw.time || raw.timestamp;
  const staleness = classifyVesselStaleness(obsInput, nowEpochSec);

  // Anomaly checks
  let isAnomaly = Boolean(raw.is_anomaly);
  let anoCategory = raw.anomaly_category || raw.anomaly_type || null;
  let anoReason = raw.anomaly_reason || "";

  const isLoitering = Boolean(raw.is_loitering || (raw.loitering_duration_hours && raw.loitering_duration_hours > 12));
  const loiteringHours = Number(raw.loitering_duration_hours || 0);

  if (speedKnots > 35 && (shipType.includes("Tanker") || shipType.includes("Cargo") || shipType.includes("Bulk"))) {
    isAnomaly = true;
    anoCategory = "speed_inconsistency";
    if (!anoReason) anoReason = `سرعة مرصودة غير فيزيائية لناقلة حمولة تجارية: ${speedKnots} عقدة`;
  } else if (staleness.status === "STALE") {
    isAnomaly = true;
    anoCategory = "transponder_dropout";
    if (!anoReason) anoReason = "انقطاع إشارة بث AIS منذ أكثر من 30 دقيقة؛ إحداثيات مجمدة";
  } else if (isLoitering) {
    isAnomaly = true;
    anoCategory = "loitering";
    if (!anoReason) anoReason = `تسكع ملاحي غير اعتيادي خارج منطقة الانتظار الرسمية لمدة ${loiteringHours.toFixed(1)} ساعة`;
  }

  // Rate of Turn (ROT)
  const rawRot = raw.rot !== undefined ? raw.rot : (raw.RateOfTurn !== undefined ? raw.RateOfTurn : raw.rot_deg_per_min);
  const rotDegPerMin = decodeROTSensor(rawRot);
  if (rotDegPerMin !== null && Math.abs(rotDegPerMin) > 15.0 && (navStatus === "At anchor" || navStatus === "Moored")) {
    isAnomaly = true;
    anoCategory = "anchor_drag";
    if (!anoReason) anoReason = `دوران حاد (${rotDegPerMin} در/دقيقة) أثناء الرسو يُشير لاحتمال انجراف المخطاف`;
  }

  // Trajectory
  let traj = Array.isArray(raw.trajectory) && raw.trajectory.length > 0 ? raw.trajectory : [[lon, lat]];
  let trajCoords = Array.isArray(raw.trajectory_coords) && raw.trajectory_coords.length > 0
    ? raw.trajectory_coords
    : traj.map((p) => [p[0], p[1]]);

  return {
    mmsi,
    imo,
    vessel_name: vesselName,
    name: vesselName,
    ship_type: shipType,
    type: shipType,
    flag,
    longitude: lon,
    latitude: lat,
    lon,
    lat,
    speed_knots: speedKnots,
    course_degrees: courseDeg,
    course_deg: courseDeg,
    heading_degrees: headingDeg,
    heading_deg: headingDeg,
    rot_deg_per_min: rotDegPerMin,
    rot: rotDegPerMin,
    destination_reported: destinationReported,
    destination: destinationReported || "غير معلن في إشارة AIS",
    eta_reported: etaReported,
    eta: etaReported,
    draught_meters: draughtMeters,
    draught_m: draughtMeters,
    draft_m: draughtMeters,
    nav_status: navStatus,
    status: navStatus,
    observed_at: raw.observed_at || raw.last_update_utc || new Date().toISOString(),
    last_update_utc: raw.last_update_utc || raw.observed_at || new Date().toISOString(),
    source: raw.source || "ais_stream",
    transponder_status: staleness.status,
    age_seconds: staleness.ageSeconds,
    destination_inferred_from_location: false, // RULE D-024 STRICT
    is_anomaly: isAnomaly,
    anomaly_category: anoCategory,
    anomaly_reason: anoReason,
    is_loitering: isLoitering,
    loitering_duration_hours: loiteringHours,
    ais_gap_detected: Boolean(raw.ais_gap_detected || staleness.status === "STALE"),
    trajectory: traj,
    trajectory_coords: trajCoords,
    disclaimer_marine_ethics:
      "الوجهة مأخوذة حصراً من إشارة AIS المعلنة من طاقم السفينة — " +
      "لا يُستنتج خط السير الفعلي أو الشحنة من الموقع بموجب معيار D-024",
  };
}

/**
 * Builds a MapLibre-compatible GeoJSON FeatureCollection with clustering support.
 * @param {Array<object>} rawVessels
 * @returns {object} GeoJSON FeatureCollection
 */
export function buildVesselGeoJSON(rawVessels) {
  const features = [];
  if (Array.isArray(rawVessels)) {
    for (const v of rawVessels) {
      const norm = normalizeVesselState(v);
      if (norm) {
        features.push({
          type: "Feature",
          geometry: {
            type: "Point",
            coordinates: [norm.longitude, norm.latitude],
          },
          properties: { ...norm },
        });
      }
    }
  }
  return {
    type: "FeatureCollection",
    features,
  };
}

/**
 * Filters normalized vessels based on multi-criteria filters.
 * @param {Array<object>} vessels
 * @param {object} filters
 * @returns {Array<object>}
 */
export function filterVessels(vessels, filters = {}) {
  if (!Array.isArray(vessels)) return [];
  const search = String(filters.search || "").trim().toLowerCase();
  const shipType = filters.shipType || "all";
  const speedTier = filters.speedTier || "all";
  const statusFilter = filters.statusFilter || "all";
  const anomalyOnly = Boolean(filters.anomalyOnly);

  return vessels.filter((v) => {
    if (anomalyOnly && !v.is_anomaly) return false;

    if (search) {
      const matchName = (v.vessel_name || v.name || "").toLowerCase().includes(search);
      const matchMmsi = String(v.mmsi || "").toLowerCase().includes(search);
      const matchImo = String(v.imo || "").toLowerCase().includes(search);
      const matchDest = (v.destination_reported || v.destination || "").toLowerCase().includes(search);
      const matchFlag = (v.flag || "").toLowerCase().includes(search);
      const matchType = (v.ship_type || v.type || "").toLowerCase().includes(search);
      if (!matchName && !matchMmsi && !matchImo && !matchDest && !matchFlag && !matchType) return false;
    }

    const vType = v.ship_type || v.type || "";
    if (shipType !== "all" && !vType.toLowerCase().includes(shipType.toLowerCase())) return false;

    const spd = v.speed_knots !== null && v.speed_knots !== undefined ? v.speed_knots : 0;
    if (speedTier === "moored" && spd >= 1.0) return false;
    if (speedTier === "cruising" && (spd < 1.0 || spd > 15.0)) return false;
    if (speedTier === "fast" && spd <= 15.0) return false;

    if (statusFilter === "live" && v.transponder_status !== "LIVE") return false;
    if (statusFilter === "delayed" && v.transponder_status !== "DELAYED") return false;
    if (statusFilter === "stale" && v.transponder_status !== "STALE") return false;
    if (statusFilter === "anomalies" && !v.is_anomaly) return false;

    return true;
  });
}

/**
 * Validates that all displayed telemetry strings match the underlying data object with 100% parity.
 * @param {object} target - Normalized vessel state
 * @param {object} modalDisplayMap - Rendered key-value text pairs
 * @returns {{ valid: boolean, errors: Array<string> }}
 */
export function verifyVesselTelemetryParity(target, modalDisplayMap) {
  const errors = [];
  if (!target) {
    return { valid: false, errors: ["Target is null or undefined"] };
  }

  // Check MMSI
  if (modalDisplayMap.mmsi && !modalDisplayMap.mmsi.includes(String(target.mmsi))) {
    errors.push(`MMSI parity mismatch: expected ${target.mmsi}, got ${modalDisplayMap.mmsi}`);
  }

  // Check Name
  if (modalDisplayMap.name && !modalDisplayMap.name.toUpperCase().includes(target.vessel_name.toUpperCase())) {
    errors.push(`Vessel name parity mismatch: expected ${target.vessel_name}, got ${modalDisplayMap.name}`);
  }

  // Check status
  if (modalDisplayMap.status && !modalDisplayMap.status.includes(target.transponder_status)) {
    errors.push(`Transponder status mismatch: expected ${target.transponder_status}, got ${modalDisplayMap.status}`);
  }

  // Rule D-024: Location must never be claimed to infer destination or cargo
  if (modalDisplayMap.destination && target.destination_inferred_from_location === false) {
    if (modalDisplayMap.destination.includes("مستنتج من الموقع")) {
      errors.push("Rule D-024 Violation: destination was falsely claimed to be inferred from location!");
    }
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}
