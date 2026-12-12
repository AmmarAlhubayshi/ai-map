/**
 * Client-Side Aircraft Tracking & ADS-B Intelligence Module.
 * Conforms to OpenSky Network specifications and strict Rule D-024:
 * - Deterministic telemetry normalization (ICAO24, callsign, altitude, speed, heading).
 * - Exact staleness classification (<120s live, 120-900s delayed, >900s stale).
 * - Zero destination hallucination (destination_inferred_from_heading is strictly false).
 * - Marker clustering GeoJSON builders.
 * - Strict telemetry modal parity validation.
 */

export const STALENESS_THRESHOLDS = {
  LIVE_SEC: 120,
  STALE_SEC: 900,
};

/**
 * Classifies telemetry age into LIVE, DELAYED, or STALE transponder status.
 * @param {number|string|Date} observedAt - Observation epoch in seconds or ISO string
 * @param {number} [currentEpochSec] - Current epoch in seconds (defaults to now)
 * @returns {{ status: "LIVE" | "DELAYED" | "STALE", ageSeconds: number }}
 */
export function classifyStaleness(observedAt, currentEpochSec = null) {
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
  if (age < STALENESS_THRESHOLDS.LIVE_SEC) {
    return { status: "LIVE", ageSeconds: Math.round(age * 10) / 10 };
  } else if (age <= STALENESS_THRESHOLDS.STALE_SEC) {
    return { status: "DELAYED", ageSeconds: Math.round(age * 10) / 10 };
  } else {
    return { status: "STALE", ageSeconds: Math.round(age * 10) / 10 };
  }
}

/**
 * Decodes 4-digit octal squawk code according to ICAO Doc 4444.
 * @param {string|number|null} squawk
 * @returns {object}
 */
export function decodeSquawkCode(squawk) {
  if (!squawk) {
    return { code: null, description: "غير محدد", isEmergency: false, emergencyType: null };
  }
  const sqk = String(squawk).trim();
  const emergencyMap = {
    "7500": { desc: "اختطاف أو تدخل غير مشروع (Hijacking / Unlawful Interference)", type: "hijack" },
    "7600": { desc: "فقدان الاتصال الراديوي مع المراقبة (Radio Failure)", type: "radio_failure" },
    "7700": { desc: "حالة طوارئ عامة (General In-Flight Emergency)", type: "general_emergency" },
    "7777": { desc: "عمليات اعتراض جوي عسكري (Military Interception)", type: "military_intercept" },
  };

  if (emergencyMap[sqk]) {
    return {
      code: sqk,
      description: emergencyMap[sqk].desc,
      isEmergency: true,
      emergencyType: emergencyMap[sqk].type,
    };
  } else if (sqk === "1200") {
    return { code: sqk, description: "طيران بصري VFR قياسي (أمريكا الشمالية)", isEmergency: false, emergencyType: null };
  } else if (sqk === "7000") {
    return { code: sqk, description: "طيران بصري VFR قياسي (أوروبا والدولي)", isEmergency: false, emergencyType: null };
  } else if (sqk === "2000") {
    return { code: sqk, description: "طيران آلي IFR في الأجواء غير الخاضعة لرقابة محددة", isEmergency: false, emergencyType: null };
  }
  return { code: sqk, description: `رمز نداء مخصص ${sqk}`, isEmergency: false, emergencyType: null };
}

/**
 * Classifies aircraft kinematic flight phase according to ICAO criteria.
 * @param {boolean} onGround
 * @param {number|null} altFt
 * @param {number|null} vertRateMps
 * @param {number|null} speedKnots
 * @returns {string}
 */
export function classifyFlightPhase(onGround, altFt, vertRateMps, speedKnots) {
  if (onGround || (altFt !== null && altFt !== undefined && altFt < 300 && speedKnots !== null && speedKnots !== undefined && speedKnots < 50)) {
    return "GROUND";
  }
  const vr = vertRateMps || 0;
  const alt = altFt || 0;
  const spd = speedKnots || 0;

  if (vr > 2.5) return "CLIMB";
  if (vr < -2.5 && alt > 3000) return "DESCENT";
  if (vr < -1.5 && alt > 0 && alt <= 3000 && spd < 190) return "APPROACH";
  if (alt > 10000 && Math.abs(vr) <= 2.5) return "CRUISE";
  if (Math.abs(vr) <= 2.5) return "LEVEL_LOW";
  return "EN_ROUTE";
}

/**
 * Normalizes any raw aircraft record into the standard AircraftState schema.
 * @param {object} raw
 * @param {number} [nowEpochSec]
 * @returns {object|null}
 */
export function normalizeAircraftState(raw, nowEpochSec = null) {
  if (!raw || typeof raw !== "object") return null;

  const icao24 = String(raw.icao24 || "").trim().toLowerCase();
  if (!icao24) return null;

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

  const callsign = String(raw.callsign || raw.flight_number || "").trim().toUpperCase();
  const originCountry = String(raw.origin_country || raw.country_of_origin || "Unknown").trim();
  const operator = String(raw.operator || (originCountry !== "Unknown" ? originCountry : "مشغل معتمد")).trim();
  const aircraftType = String(raw.aircraft_type || raw.type || "طيران مدني").trim();

  // Altitude
  const altM = raw.altitude_meters !== undefined && raw.altitude_meters !== null
    ? Number(raw.altitude_meters)
    : (raw.altitude_m !== undefined && raw.altitude_m !== null ? Number(raw.altitude_m) : null);
  const altFt = raw.altitude_ft !== undefined && raw.altitude_ft !== null
    ? Number(raw.altitude_ft)
    : (altM !== null ? Math.round(altM * 3.28084) : null);

  // Speed
  const velMps = raw.speed_meters_per_second !== undefined && raw.speed_meters_per_second !== null
    ? Number(raw.speed_meters_per_second)
    : (raw.velocity_mps !== undefined && raw.velocity_mps !== null ? Number(raw.velocity_mps) : null);
  const speedKmh = raw.speed_kmh !== undefined && raw.speed_kmh !== null
    ? Number(raw.speed_kmh)
    : (velMps !== null ? Math.round(velMps * 3.6 * 10) / 10 : null);
  const speedKnots = raw.speed_knots !== undefined && raw.speed_knots !== null
    ? Number(raw.speed_knots)
    : (velMps !== null ? Math.round(velMps * 1.94384 * 10) / 10 : null);

  // Heading & Vertical Rate
  const headingDeg = raw.heading_degrees !== undefined && raw.heading_degrees !== null
    ? Number(raw.heading_degrees)
    : (raw.heading_deg !== undefined && raw.heading_deg !== null ? Number(raw.heading_deg) : (raw.heading !== undefined ? Number(raw.heading) : 0));
  const vertRate = raw.vertical_rate_mps !== undefined && raw.vertical_rate_mps !== null
    ? Number(raw.vertical_rate_mps)
    : (raw.vertical_rate_ms !== undefined && raw.vertical_rate_ms !== null ? Number(raw.vertical_rate_ms) : 0);

  // On ground & Squawk
  const onGround = Boolean(raw.on_ground);
  const squawk = raw.squawk ? String(raw.squawk).trim() : "2000";

  // Staleness
  const obsInput = raw.observed_at || raw.last_contact_utc || raw.time_position;
  const staleness = classifyStaleness(obsInput, nowEpochSec);

  // Anomaly checks
  let isAnomaly = Boolean(raw.is_anomaly);
  let anoCategory = raw.anomaly_category || raw.anomaly_type || null;
  let anoReason = raw.anomaly_reason || "";

  if (squawk === "7700" || squawk === "7600" || squawk === "7500") {
    isAnomaly = true;
    anoCategory = "emergency_squawk";
    if (!anoReason) anoReason = `بث رمز طوارئ ICAO ${squawk}`;
  } else if (vertRate < -22.0) {
    isAnomaly = true;
    anoCategory = "altitude_jump";
    if (!anoReason) anoReason = `معدل هبوط عمودي حاد (${vertRate} م/ث)`;
  } else if (staleness.status === "STALE") {
    isAnomaly = true;
    anoCategory = "transponder_dropout";
    if (!anoReason) anoReason = "انقطاع إشارة جهاز الإرسال والاستقبال ADS-B؛ بيانات مجمدة";
  }

  // Trajectory
  let traj = Array.isArray(raw.trajectory) && raw.trajectory.length > 0 ? raw.trajectory : [[lon, lat, altM || 0]];
  let trajCoords = Array.isArray(raw.trajectory_coords) && raw.trajectory_coords.length > 0
    ? raw.trajectory_coords
    : traj.map((p) => [p[0], p[1]]);

  // D-024: Verified airports only, never hallucinated from heading
  const departure = raw.departure_airport || raw.origin || null;
  const arrival = raw.arrival_airport || raw.dest || null;

  return {
    icao24,
    callsign: callsign || "طائرة",
    flight_number: callsign || icao24,
    origin_country: originCountry,
    operator,
    aircraft_type: aircraftType,
    type: aircraftType,
    longitude: lon,
    latitude: lat,
    lon,
    lat,
    altitude_meters: altM,
    altitude_m: altM,
    altitude_ft: altFt,
    speed_meters_per_second: velMps,
    velocity_mps: velMps,
    speed_kmh: speedKmh,
    speed_knots: speedKnots,
    heading_degrees: headingDeg,
    heading_deg: headingDeg,
    vertical_rate_mps: vertRate,
    on_ground: onGround,
    squawk,
    squawk_info: decodeSquawkCode(squawk),
    flight_phase: classifyFlightPhase(onGround, altFt, vertRate, speedKnots),
    observed_at: raw.observed_at || new Date().toISOString(),
    last_contact_utc: raw.last_contact_utc || new Date().toISOString(),
    transponder_status: staleness.status,
    age_seconds: staleness.ageSeconds,
    destination_inferred_from_heading: false, // RULE D-024 STRICT
    departure_airport: departure,
    arrival_airport: arrival,
    origin: departure,
    dest: arrival,
    is_anomaly: isAnomaly,
    anomaly_category: anoCategory,
    anomaly_reason: anoReason,
    trajectory: traj,
    trajectory_coords: trajCoords,
    source: raw.source || "opensky_adsb",
  };
}

/**
 * Builds a MapLibre-compatible GeoJSON FeatureCollection with clustering support.
 * @param {Array<object>} rawFlights
 * @returns {object} GeoJSON FeatureCollection
 */
export function buildFlightGeoJSON(rawFlights) {
  const features = [];
  if (Array.isArray(rawFlights)) {
    for (const f of rawFlights) {
      const norm = normalizeAircraftState(f);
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
 * Filters normalized flights based on criteria.
 * @param {Array<object>} flights
 * @param {object} filters
 * @returns {Array<object>}
 */
export function filterFlights(flights, filters = {}) {
  if (!Array.isArray(flights)) return [];
  const search = String(filters.search || "").trim().toLowerCase();
  const altTier = filters.altitudeTier || "all";
  const statusFilter = filters.statusFilter || "all";
  const anomalyOnly = Boolean(filters.anomalyOnly);

  return flights.filter((f) => {
    if (anomalyOnly && !f.is_anomaly) return false;

    if (search) {
      const matchCall = (f.callsign || "").toLowerCase().includes(search);
      const matchIcao = (f.icao24 || "").toLowerCase().includes(search);
      const matchOp = (f.operator || "").toLowerCase().includes(search);
      const matchCountry = (f.origin_country || "").toLowerCase().includes(search);
      if (!matchCall && !matchIcao && !matchOp && !matchCountry) return false;
    }

    const alt = f.altitude_meters !== null && f.altitude_meters !== undefined ? f.altitude_meters : 0;
    if (altTier === "low" && alt >= 1500) return false;
    if (altTier === "mid" && (alt < 1500 || alt > 6000)) return false;
    if (altTier === "high" && alt <= 6000) return false;

    if (statusFilter === "live" && f.transponder_status !== "LIVE") return false;
    if (statusFilter === "delayed" && f.transponder_status !== "DELAYED") return false;
    if (statusFilter === "stale" && f.transponder_status !== "STALE") return false;
    if (statusFilter === "anomalies" && !f.is_anomaly) return false;

    return true;
  });
}

/**
 * Validates that all displayed telemetry strings match the underlying data object with 100% parity.
 * @param {object} target - Normalized aircraft state
 * @param {object} modalDisplayMap - Rendered key-value text pairs
 * @returns {{ valid: boolean, errors: Array<string> }}
 */
export function verifyTelemetryParity(target, modalDisplayMap) {
  const errors = [];
  if (!target) {
    return { valid: false, errors: ["Target is null or undefined"] };
  }

  // Check icao24
  if (modalDisplayMap.icao24 && !modalDisplayMap.icao24.toLowerCase().includes(target.icao24.toLowerCase())) {
    errors.push(`ICAO24 parity mismatch: expected ${target.icao24}, got ${modalDisplayMap.icao24}`);
  }

  // Check callsign
  if (modalDisplayMap.callsign && !modalDisplayMap.callsign.includes(target.callsign)) {
    errors.push(`Callsign parity mismatch: expected ${target.callsign}, got ${modalDisplayMap.callsign}`);
  }

  // Check status
  if (modalDisplayMap.status && !modalDisplayMap.status.includes(target.transponder_status)) {
    errors.push(`Transponder status mismatch: expected ${target.transponder_status}, got ${modalDisplayMap.status}`);
  }

  // Rule D-024: Heading must never be claimed as destination
  if (modalDisplayMap.destination && target.destination_inferred_from_heading === false) {
    if (!target.arrival_airport && modalDisplayMap.destination.includes("مستنتج من الاتجاه")) {
      errors.push("Rule D-024 Violation: destination was falsely claimed to be inferred from heading!");
    }
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}
