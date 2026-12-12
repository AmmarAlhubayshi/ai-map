/**
 * Motion Analysis & Unusual Movement Detection Engine (Client & Offline Engine).
 * 
 * Provides explainable, geodetically accurate kinematic anomaly evaluation:
 * - UNUSUAL_COURSE_CHANGE: Acute directional deviations at speed
 * - UNUSUAL_RAPID_DECELERATION: Abrupt speed collapses / unexpected full stops in open space
 * - UNUSUAL_REPETITIVE_PATTERN: Holding loops, circular orbits, and loitering patterns
 * - TECH_SIGNAL_GAP / TECH_STALE_DATA: Technical reception dropouts (strictly non-incriminating)
 * - BASELINE_CORRIDOR_DEVIATION: Cross-track drift from standard airway or sea lane
 * 
 * Conforms to Rule D-024 (Zero Hallucination & Objective Integrity).
 */

export const EARTH_RADIUS_METERS = 6371008.8;

export const MOTION_RULES = {
  UNUSUAL_COURSE_CHANGE: {
    id: "UNUSUAL_COURSE_CHANGE",
    nameAr: "انحراف حاد في زاوية المسار الملاحي",
    category: "unusual_movement",
    severity: "review_needed",
    minAngleDeg: 55.0,
    explanationTemplate: "رصد تغير حاد في الاتجاه بمقدار {delta}° عند سرعة {speed} عقدة مقارنة بالحركة السابقة.",
  },
  UNUSUAL_RAPID_DECELERATION: {
    id: "UNUSUAL_RAPID_DECELERATION",
    nameAr: "تباطؤ مباغت أو توقف غير اعتيادي",
    category: "unusual_movement",
    severity: "review_needed",
    explanationTemplate: "رصد تباطؤ شديد من {prevSpeed} إلى {currSpeed} عقدة في عرض البحر / الأجواء المفتوحة.",
  },
  UNUSUAL_REPETITIVE_PATTERN: {
    id: "UNUSUAL_REPETITIVE_PATTERN",
    nameAr: "نمط حركي متكرر أو دوران حلقي",
    category: "unusual_movement",
    severity: "review_needed",
    explanationTemplate: "رصد نمط دوران متكرر أو انتظار (دوران تراكمي {turn}° في نطاق {radius} كم).",
  },
  TRAJECTORY_DWELL_STOP: {
    id: "TRAJECTORY_DWELL_STOP",
    nameAr: "مكوث أو توقف مكاني مستمر",
    category: "unusual_movement",
    severity: "info",
    explanationTemplate: "رصد توقف أو مكوث مطول (MovingPandas) ضمن نطاق {radius} م لمدة {duration} دقيقة.",
  },
  UNUSUAL_HEADING_JERK: {
    id: "UNUSUAL_HEADING_JERK",
    nameAr: "تغير مفاجئ حاد في تسارع زاوية التوجيه",
    category: "unusual_movement",
    severity: "warning",
    explanationTemplate: "رصد قفزة حادة في تسارع معدل الدوران بمقدار {jerk} در/ث².",
  },
  TECH_STALE_DATA: {
    id: "TECH_STALE_DATA",
    nameAr: "تقادم بيانات البث الملاحي (تنبيه تقني)",
    category: "technical_telemetry",
    severity: "warning",
    explanationTemplate: "انقطاع أو تأخر في استلام إشارة البث منذ {age} دقيقة. ملاحظة: يعود عادة لقيود التغطية ولا يثبت أي سلوك غير نظامي.",
  },
  TECH_SIGNAL_GAP: {
    id: "TECH_SIGNAL_GAP",
    nameAr: "فجوة زمنية في البث الملاحي (تنبيه تقني)",
    category: "technical_telemetry",
    severity: "info",
    explanationTemplate: "فجوة زمنية سابقة مدتها {gap} دقيقة بين نقطتي رصد متتاليتين خارج نطاق المحطات الأرضية.",
  },
  BASELINE_CORRIDOR_DEVIATION: {
    id: "BASELINE_CORRIDOR_DEVIATION",
    nameAr: "انحراف عن الممر المعتمد",
    category: "unusual_movement",
    severity: "warning",
    explanationTemplate: "انحراف المسار عن الممر المرجعي المعتاد بمقدار {dist} كم.",
  },
};

/**
 * Calculates Great-Circle distance in meters using the Haversine formula.
 */
export function haversineDistanceM(lat1, lon1, lat2, lon2) {
  if (!Number.isFinite(lat1) || !Number.isFinite(lon1) || !Number.isFinite(lat2) || !Number.isFinite(lon2)) {
    return 0;
  }
  if (lat1 === lat2 && lon1 === lon2) return 0;

  const toRad = (deg) => (deg * Math.PI) / 180;
  const phi1 = toRad(lat1);
  const phi2 = toRad(lat2);
  const deltaPhi = toRad(lat2 - lat1);
  const deltaLambda = toRad(lon2 - lon1);

  const a = Math.sin(deltaPhi / 2) ** 2 + Math.cos(phi1) * Math.cos(phi2) * (Math.sin(deltaLambda / 2) ** 2);
  const c = 2 * Math.atan2(Math.sqrt(Math.max(0, Math.min(1, a))), Math.sqrt(Math.max(0, 1 - a)));
  return EARTH_RADIUS_METERS * c;
}

/**
 * Calculates initial geodesic bearing in degrees [0, 360).
 */
export function initialBearingDeg(lat1, lon1, lat2, lon2) {
  if (!Number.isFinite(lat1) || !Number.isFinite(lon1) || !Number.isFinite(lat2) || !Number.isFinite(lon2)) {
    return 0;
  }
  const toRad = (deg) => (deg * Math.PI) / 180;
  const phi1 = toRad(lat1);
  const phi2 = toRad(lat2);
  const deltaLambda = toRad(lon2 - lon1);

  const y = Math.sin(deltaLambda) * Math.cos(phi2);
  const x = Math.cos(phi1) * Math.sin(phi2) - Math.sin(phi1) * Math.cos(phi2) * Math.cos(deltaLambda);
  const bearingRad = Math.atan2(y, x);
  return (((bearingRad * 180) / Math.PI) + 360) % 360;
}

/**
 * Calculates the shortest acute angular difference between two bearings [0, 180].
 */
export function angularDifferenceDeg(b1, b2) {
  if (!Number.isFinite(b1) || !Number.isFinite(b2)) return 0;
  const diff = Math.abs(b1 - b2) % 360;
  return diff > 180 ? 360 - diff : diff;
}

/**
 * Evaluates an ordered sequence of motion observations and returns explainable alerts.
 */
export function evaluateMotionObservations(entityId, entityType, observations, options = {}) {
  const alerts = [];
  if (!Array.isArray(observations) || observations.length === 0) return alerts;

  const nowEpoch = typeof options.nowEpoch === "number" ? options.nowEpoch : (Date.now() / 1000);
  const sorted = [...observations].sort((a, b) => a.timestamp - b.timestamp);
  const latest = sorted[sorted.length - 1];

  // 1. Technical Staleness Rule (TECH_STALE_DATA)
  const thresholdSec = entityType === "aircraft" ? 120 : 1800;
  const ageSec = Math.max(0, nowEpoch - latest.timestamp);
  if (ageSec > thresholdSec) {
    const ageMins = Math.round((ageSec / 60) * 10) / 10;
    const protocol = entityType === "aircraft" ? "ADS-B" : "AIS";
    alerts.push({
      alert_id: `alert-tech-stale-${entityId}-${Math.floor(latest.timestamp)}`,
      entity_id: String(entityId),
      entity_type: entityType,
      rule_id: "TECH_STALE_DATA",
      rule_name_ar: MOTION_RULES.TECH_STALE_DATA.nameAr,
      category: "technical_telemetry",
      severity: ageMins > 60 ? "warning" : "info",
      observed_at: latest.timestamp,
      observed_at_iso: new Date(latest.timestamp * 1000).toISOString(),
      coordinates: [latest.longitude, latest.latitude],
      explanation: `انقطاع أو تأخر في تحديث بث ${protocol} منذ ${ageMins} دقيقة. انقطاع الإشارة أمر شائع تقنياً بسبب قيود التغطية ولا يُعد دليلاً على إخفاء متعمد للموقع (Rule D-024).`,
      confidence: 0.88,
      evidence: { age_seconds: ageSec, age_minutes: ageMins, protocol },
      review_status: "pending_review",
      source: "client_motion_engine",
      ethics_disclaimer: "هذا التنبيه مؤشر هندسي تقني ولا يمثل اتهاماً بموجب معيار D-024.",
    });
  }

  // 2. Minimum waypoints requirement for motion kinetics
  if (sorted.length < 2) return alerts;

  const pPrev = sorted[sorted.length - 2];
  const pCurr = sorted[sorted.length - 1];

  // 3. Acute Course Change (UNUSUAL_COURSE_CHANGE)
  const currSpd = typeof pCurr.speed === "number" ? pCurr.speed : 0;
  const prevSpd = typeof pPrev.speed === "number" ? pPrev.speed : 0;
  const avgSpd = (currSpd + prevSpd) / 2;

  // Ignore stationary jitter (< 3 knots)
  if (avgSpd >= 3.0) {
    let hPrev = typeof pPrev.heading === "number" ? pPrev.heading : null;
    let hCurr = typeof pCurr.heading === "number" ? pCurr.heading : null;

    if (hPrev === null || hCurr === null) {
      if (sorted.length >= 3) {
        const pPrior = sorted[sorted.length - 3];
        hPrev = initialBearingDeg(pPrior.latitude, pPrior.longitude, pPrev.latitude, pPrev.longitude);
        hCurr = initialBearingDeg(pPrev.latitude, pPrev.longitude, pCurr.latitude, pCurr.longitude);
      }
    }

    if (hPrev !== null && hCurr !== null) {
      const deltaAngle = angularDifferenceDeg(hPrev, hCurr);
      const angleThreshold = entityType === "aircraft" ? 45.0 : 55.0;

      if (deltaAngle >= angleThreshold) {
        const dtSec = Math.max(1, pCurr.timestamp - pPrev.timestamp);
        const typeLabel = entityType === "aircraft" ? "الطائرة" : "السفينة";
        alerts.push({
          alert_id: `alert-course-${entityId}-${Math.floor(pCurr.timestamp)}`,
          entity_id: String(entityId),
          entity_type: entityType,
          rule_id: "UNUSUAL_COURSE_CHANGE",
          rule_name_ar: MOTION_RULES.UNUSUAL_COURSE_CHANGE.nameAr,
          category: "unusual_movement",
          severity: deltaAngle >= 90 ? "review_needed" : "warning",
          observed_at: pCurr.timestamp,
          observed_at_iso: new Date(pCurr.timestamp * 1000).toISOString(),
          coordinates: [pCurr.longitude, pCurr.latitude],
          explanation: `رصد انحراف حاد في مسار ${typeLabel} بمقدار ${deltaAngle.toFixed(1)}° (من ${hPrev.toFixed(0)}° إلى ${hCurr.toFixed(0)}°) خلال ${dtSec.toFixed(0)} ثانية عند سرعة ${avgSpd.toFixed(1)} عقدة.`,
          confidence: Math.min(0.95, 0.68 + (deltaAngle / 180) * 0.28),
          evidence: {
            delta_angle_degrees: Math.round(deltaAngle * 10) / 10,
            previous_heading: Math.round(hPrev * 10) / 10,
            current_heading: Math.round(hCurr * 10) / 10,
            speed_knots: Math.round(avgSpd * 10) / 10,
            time_delta_seconds: dtSec,
          },
          review_status: "pending_review",
          source: "client_motion_engine",
          ethics_disclaimer: "هذا التنبيه مؤشر هندسي ولا يمثل إثباتاً على سلوك عدائي أو مخالفة بموجب معيار D-024.",
        });
      }
    }
  }

  // 4. Sudden Deceleration (UNUSUAL_RAPID_DECELERATION)
  if (typeof pPrev.speed === "number" && typeof pCurr.speed === "number") {
    const minCruise = entityType === "aircraft" ? 120.0 : 8.0;
    const dropThreshold = entityType === "aircraft" ? 60.0 : 7.0;

    if (pPrev.speed >= minCruise && (pPrev.speed - pCurr.speed) >= dropThreshold) {
      const dropMagnitude = pPrev.speed - pCurr.speed;
      const isFullStop = pCurr.speed < 1.0;
      const typeLabel = entityType === "aircraft" ? "الطائرة" : "السفينة";
      const descAction = isFullStop ? "توقف مباغت شبه تام" : "تباطؤ حاد";

      alerts.push({
        alert_id: `alert-speed-${entityId}-${Math.floor(pCurr.timestamp)}`,
        entity_id: String(entityId),
        entity_type: entityType,
        rule_id: "UNUSUAL_RAPID_DECELERATION",
        rule_name_ar: MOTION_RULES.UNUSUAL_RAPID_DECELERATION.nameAr,
        category: "unusual_movement",
        severity: isFullStop ? "review_needed" : "warning",
        observed_at: pCurr.timestamp,
        observed_at_iso: new Date(pCurr.timestamp * 1000).toISOString(),
        coordinates: [pCurr.longitude, pCurr.latitude],
        explanation: `رصد ${descAction} لـ ${typeLabel}: انخفضت السرعة من ${pPrev.speed.toFixed(1)} إلى ${pCurr.speed.toFixed(1)} عقدة في عرض البحر / الأجواء المفتوحة.`,
        confidence: Math.min(0.95, 0.72 + (dropMagnitude / pPrev.speed) * 0.24),
        evidence: {
          previous_speed_knots: Math.round(pPrev.speed * 10) / 10,
          current_speed_knots: Math.round(pCurr.speed * 10) / 10,
          speed_drop_knots: Math.round(dropMagnitude * 10) / 10,
          is_full_stop: isFullStop,
        },
        review_status: "pending_review",
        source: "client_motion_engine",
        ethics_disclaimer: "هذا التنبيه مؤشر هندسي ولا يمثل إثباتاً على سلوك عدائي أو مخالفة بموجب معيار D-024.",
      });
    }
  }

  // 5. Repetitive Pattern / Holding Loops (UNUSUAL_REPETITIVE_PATTERN)
  if (sorted.length >= 4) {
    const recent = sorted.slice(-8);
    const lats = recent.map((p) => p.latitude);
    const lons = recent.map((p) => p.longitude);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLon = Math.min(...lons);
    const maxLon = Math.max(...lons);
    const boundingDiaM = haversineDistanceM(minLat, minLon, maxLat, maxLon);
    const maxDiaM = entityType === "aircraft" ? 35000 : 9000;

    if (boundingDiaM <= maxDiaM) {
      let cumulativeTurn = 0;
      for (let i = 0; i < recent.length - 1; i++) {
        const p1 = recent[i];
        const p2 = recent[i + 1];
        const h1 = typeof p1.heading === "number" ? p1.heading : initialBearingDeg(p1.latitude, p1.longitude, p2.latitude, p2.longitude);
        const h2 = typeof p2.heading === "number" ? p2.heading : initialBearingDeg(p1.latitude, p1.longitude, p2.latitude, p2.longitude);
        cumulativeTurn += angularDifferenceDeg(h1, h2);
      }

      const durationMins = (recent[recent.length - 1].timestamp - recent[0].timestamp) / 60;
      if (cumulativeTurn >= 270 && durationMins >= 2) {
        const typeLabel = entityType === "aircraft" ? "الطائرة" : "السفينة";
        const patternName = entityType === "aircraft" ? "نمط انتظار جوي دائري (Holding Pattern)" : "تطواف أو دوران متكرر في مساحة محصورة (Loitering Loop)";

        alerts.push({
          alert_id: `alert-pattern-${entityId}-${Math.floor(latest.timestamp)}`,
          entity_id: String(entityId),
          entity_type: entityType,
          rule_id: "UNUSUAL_REPETITIVE_PATTERN",
          rule_name_ar: MOTION_RULES.UNUSUAL_REPETITIVE_PATTERN.nameAr,
          category: "unusual_movement",
          severity: cumulativeTurn >= 360 ? "review_needed" : "warning",
          observed_at: latest.timestamp,
          observed_at_iso: new Date(latest.timestamp * 1000).toISOString(),
          coordinates: [latest.longitude, latest.latitude],
          explanation: `رصد ${patternName} لـ ${typeLabel}: دوران تراكمي بلغ ${cumulativeTurn.toFixed(0)}° داخل نطاق قطره ${(boundingDiaM / 1000).toFixed(1)} كم خلال ${durationMins.toFixed(1)} دقيقة.`,
          confidence: Math.min(0.94, 0.75 + (cumulativeTurn / 360) * 0.15),
          evidence: {
            cumulative_turn_degrees: Math.round(cumulativeTurn),
            bounding_diameter_km: Math.round((boundingDiaM / 1000) * 10) / 10,
            duration_minutes: Math.round(durationMins * 10) / 10,
          },
          review_status: "pending_review",
          source: "client_motion_engine",
          ethics_disclaimer: "هذا التنبيه مؤشر هندسي ولا يمثل إثباتاً على سلوك عدائي أو مخالفة بموجب معيار D-024.",
        });
      }
    }
  }

  // 6. MovingPandas Dwell / Stop Detection (TRAJECTORY_DWELL_STOP)
  if (sorted.length >= 3) {
    const window = sorted.slice(-10);
    const tStart = window[0].timestamp;
    const tEnd = window[window.length - 1].timestamp;
    const dwellSeconds = tEnd - tStart;
    const minDwell = entityType === "aircraft" ? 180 : 600;

    if (dwellSeconds >= minDwell) {
      const meanLat = window.reduce((acc, p) => acc + p.latitude, 0) / window.length;
      const meanLon = window.reduce((acc, p) => acc + p.longitude, 0) / window.length;
      const maxDistM = Math.max(...window.map((p) => haversineDistanceM(meanLat, meanLon, p.latitude, p.longitude)));
      const dwellRadiusLimit = entityType === "aircraft" ? 250 : 150;
      const avgSpeed = window.reduce((acc, p) => acc + (p.speed || 0), 0) / window.length;

      if (maxDistM <= dwellRadiusLimit && avgSpeed < 3.0) {
        const typeLabel = entityType === "aircraft" ? "الطائرة" : "السفينة";
        const dwellMins = dwellSeconds / 60;
        alerts.push({
          alert_id: `alert-dwell-${entityId}-${Math.floor(latest.timestamp)}`,
          entity_id: String(entityId),
          entity_type: entityType,
          rule_id: "TRAJECTORY_DWELL_STOP",
          rule_name_ar: MOTION_RULES.TRAJECTORY_DWELL_STOP.nameAr,
          category: "unusual_movement",
          severity: "info",
          observed_at: latest.timestamp,
          observed_at_iso: new Date(latest.timestamp * 1000).toISOString(),
          coordinates: [latest.longitude, latest.latitude],
          explanation: `رصد توقف أو مكوث مطول لـ ${typeLabel} (MovingPandas Dwell): بقيت ضمن نطاق قطره ${maxDistM.toFixed(0)} م لمدة ${dwellMins.toFixed(1)} دقيقة.`,
          confidence: 0.88,
          evidence: {
            dwell_duration_seconds: Math.round(dwellSeconds),
            dwell_radius_meters: Math.round(maxDistM),
            average_speed_knots: Math.round(avgSpeed * 10) / 10,
          },
          review_status: "pending_review",
          source: "client_motion_engine",
          ethics_disclaimer: "هذا التنبيه مؤشر هندسي ولا يمثل إثباتاً على سلوك عدائي أو مخالفة بموجب معيار D-024.",
        });
      }
    }
  }

  // 7. Heading Jerk Anomaly (UNUSUAL_HEADING_JERK)
  if (sorted.length >= 4) {
    const p0 = sorted[sorted.length - 3];
    const p1 = sorted[sorted.length - 2];
    const p2 = sorted[sorted.length - 1];

    if (typeof p0.heading === "number" && typeof p1.heading === "number" && typeof p2.heading === "number") {
      const dt1 = Math.max(1, p1.timestamp - p0.timestamp);
      const dt2 = Math.max(1, p2.timestamp - p1.timestamp);
      const diff1 = angularDifferenceDeg(p0.heading, p1.heading);
      const diff2 = angularDifferenceDeg(p1.heading, p2.heading);
      const rate1 = diff1 / dt1;
      const rate2 = diff2 / dt2;
      const rateJerk = Math.abs(rate2 - rate1) / Math.max(1, (dt1 + dt2) / 2);

      const threshold = entityType === "aircraft" ? 0.5 : 0.05;
      if (rateJerk >= threshold && (p2.speed || 0) > 10.0) {
        const typeLabel = entityType === "aircraft" ? "الطائرة" : "السفينة";
        alerts.push({
          alert_id: `alert-jerk-${entityId}-${Math.floor(p2.timestamp)}`,
          entity_id: String(entityId),
          entity_type: entityType,
          rule_id: "UNUSUAL_HEADING_JERK",
          rule_name_ar: MOTION_RULES.UNUSUAL_HEADING_JERK.nameAr,
          category: "unusual_movement",
          severity: "warning",
          observed_at: p2.timestamp,
          observed_at_iso: new Date(p2.timestamp * 1000).toISOString(),
          coordinates: [p2.longitude, p2.latitude],
          explanation: `رصد تغير تسارعي مفاجئ في معدل الدوران (Heading Jerk) لـ ${typeLabel}: قفز بمعدل ${rateJerk.toFixed(2)} در/ث².`,
          confidence: 0.85,
          evidence: {
            rate_jerk_deg_s2: Math.round(rateJerk * 100) / 100,
            turn_rate_initial: Math.round(rate1 * 100) / 100,
            turn_rate_subsequent: Math.round(rate2 * 100) / 100,
          },
          review_status: "pending_review",
          source: "client_motion_engine",
          ethics_disclaimer: "هذا التنبيه مؤشر هندسي ولا يمثل إثباتاً على سلوك عدائي أو مخالفة بموجب معيار D-024.",
        });
      }
    }
  }

  return alerts;
}

/**
 * Multi-criteria filter for motion alerts.
 */
export function filterAlerts(alerts, criteria = {}) {
  if (!Array.isArray(alerts)) return [];
  const { category = "all", severity = "all", status = "all", search = "" } = criteria;
  const cleanSearch = search.trim().toLowerCase();

  return alerts.filter((a) => {
    if (category !== "all" && a.category !== category) return false;
    if (severity !== "all" && a.severity !== severity) return false;
    if (status !== "all" && a.review_status !== status) return false;
    if (cleanSearch) {
      const matchId = a.entity_id && a.entity_id.toLowerCase().includes(cleanSearch);
      const matchRule = a.rule_id && a.rule_id.toLowerCase().includes(cleanSearch);
      const matchExp = a.explanation && a.explanation.toLowerCase().includes(cleanSearch);
      if (!matchId && !matchRule && !matchExp) return false;
    }
    return true;
  });
}

/**
 * Calculates executive KPI metrics across alerts.
 */
export function calculateAlertKpis(alerts) {
  const list = Array.isArray(alerts) ? alerts : [];
  return {
    total: list.length,
    unusual: list.filter((a) => a.category === "unusual_movement").length,
    technical: list.filter((a) => a.category === "technical_telemetry").length,
    pending: list.filter((a) => a.review_status === "pending_review").length,
    verified: list.filter((a) => a.review_status === "verified").length,
    dismissed: list.filter((a) => a.review_status === "dismissed").length,
  };
}
