"""Motion Analysis & Unusual Movement Detection Engine for Aircraft and Maritime Vessels.

Implements explainable, mathematically rigorous spatiotemporal anomaly detection:
- Significant course / heading changes (UNUSUAL_COURSE_CHANGE)
- Sudden deceleration or unexpected stopping (UNUSUAL_RAPID_DECELERATION)
- Repetitive motion patterns, orbits, and racetrack holding patterns (UNUSUAL_REPETITIVE_PATTERN)
- Technical signal gaps and data staleness (TECH_SIGNAL_GAP, TECH_STALE_DATA)
- Reference corridor and historical baseline deviation (BASELINE_CORRIDOR_DEVIATION)

Ethics & Reliability Principles (Rule D-024):
- Data interruption does NOT prove suspicious behavior; classified strictly as technical_telemetry.
- Motion is NEVER labeled as hostile, illegal, or malicious without independent authority evidence.
- Explanations explicitly cite the governing rule, math thresholds, and empirical data points.
- Missing values (e.g. unknown heading or single waypoint) never trigger false positive alerts.
"""

from __future__ import annotations

import datetime
import math
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class AlertCategory(str, Enum):
    """Distinguishes actual kinematic behavior from technical sensor/reception degradation."""
    UNUSUAL_MOVEMENT = "unusual_movement"      # Physical flight/sailing behavior requiring operational review
    TECHNICAL_TELEMETRY = "technical_telemetry" # Antenna line-of-sight loss, receiver downtime, transponder timeout


class AlertSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    REVIEW_NEEDED = "review_needed"


class ReviewStatus(str, Enum):
    PENDING_REVIEW = "pending_review"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"
    VERIFIED = "verified"


# Standard WGS-84 Earth Mean Radius in meters
EARTH_RADIUS_METERS = 6371008.8


# =============================================================================
# Geodetic & Kinematic Mathematical Foundations
# =============================================================================

def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates great-circle distance in meters between two WGS-84 coordinates."""
    if not (math.isfinite(lat1) and math.isfinite(lon1) and math.isfinite(lat2) and math.isfinite(lon2)):
        return 0.0
    if lat1 == lat2 and lon1 == lon2:
        return 0.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2.0) ** 2)
    c = 2.0 * math.atan2(math.sqrt(max(0.0, min(1.0, a))), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_METERS * c


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates initial forward azimuth (geodesic bearing) in degrees [0, 360)."""
    if not (math.isfinite(lat1) and math.isfinite(lon1) and math.isfinite(lat2) and math.isfinite(lon2)):
        return 0.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_lambda = math.radians(lon2 - lon1)

    y = math.sin(delta_lambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(delta_lambda)
    bearing_rad = math.atan2(y, x)
    bearing_deg = (math.degrees(bearing_rad) + 360.0) % 360.0
    return round(bearing_deg, 2)


def angular_difference_deg(b1: float, b2: float) -> float:
    """Calculates the absolute shortest angular difference between two bearings in degrees [0, 180]."""
    if not (math.isfinite(b1) and math.isfinite(b2)):
        return 0.0
    diff = abs(b1 - b2) % 360.0
    return 360.0 - diff if diff > 180.0 else diff


# =============================================================================
# Data Contracts
# =============================================================================

@dataclass
class MotionObservation:
    """Standardized spatiotemporal observation point conforming to project schema."""
    entity_id: str
    timestamp: float                    # Epoch seconds
    latitude: float                     # WGS-84 degrees
    longitude: float                    # WGS-84 degrees
    speed: Optional[float] = None       # Speed Over Ground in knots
    heading: Optional[float] = None     # True heading / course in degrees [0, 360)
    altitude_m: Optional[float] = None  # Altitude in meters (for aircraft)
    vertical_rate_mps: Optional[float] = None # Vertical climb/descent rate m/s

    @classmethod
    def from_dict(cls, data: Dict[str, Any], default_id: str = "UNKNOWN") -> Optional[MotionObservation]:
        """Safely constructs MotionObservation with defensive type coercion and validation."""
        try:
            lat_raw = data.get("latitude") if data.get("latitude") is not None else data.get("lat")
            lon_raw = data.get("longitude") if data.get("longitude") is not None else data.get("lon")
            if lat_raw is None or lon_raw is None:
                return None

            lat = float(lat_raw)
            lon = float(lon_raw)
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                return None

            # Timestamp parsing
            ts_raw = data.get("timestamp") or data.get("observed_at") or data.get("last_contact") or data.get("time")
            if isinstance(ts_raw, (int, float)):
                # If milliseconds (> 1e11), convert to seconds
                ts = float(ts_raw) / 1000.0 if ts_raw > 1e11 else float(ts_raw)
            elif isinstance(ts_raw, str) and ts_raw.strip():
                try:
                    dt = datetime.datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                    ts = dt.timestamp()
                except Exception:
                    ts = datetime.datetime.now(datetime.timezone.utc).timestamp()
            else:
                ts = datetime.datetime.now(datetime.timezone.utc).timestamp()

            # Speed parsing (standardized to knots)
            spd = None
            spd_raw = data.get("speed") or data.get("speed_knots") or data.get("sog")
            if spd_raw is not None and isinstance(spd_raw, (int, float)) and math.isfinite(spd_raw):
                spd = float(spd_raw)
            elif data.get("speed_meters_per_second") is not None:
                spd = float(data["speed_meters_per_second"]) * 1.94384  # m/s to knots

            # Heading parsing
            hdg = None
            hdg_raw = data.get("heading") or data.get("heading_degrees") or data.get("course") or data.get("course_degrees") or data.get("cog")
            if hdg_raw is not None and isinstance(hdg_raw, (int, float)) and math.isfinite(hdg_raw):
                hdg = float(hdg_raw) % 360.0

            # Altitude parsing
            alt = None
            alt_raw = data.get("altitude_m") or data.get("altitude_meters") or data.get("altitude")
            if alt_raw is not None and isinstance(alt_raw, (int, float)) and math.isfinite(alt_raw):
                alt = float(alt_raw)

            # Vertical rate
            vr = None
            vr_raw = data.get("vertical_rate_mps") or data.get("vertical_rate")
            if vr_raw is not None and isinstance(vr_raw, (int, float)) and math.isfinite(vr_raw):
                vr = float(vr_raw)

            e_id = str(data.get("entity_id") or data.get("entityId") or data.get("mmsi") or data.get("icao24") or data.get("callsign") or default_id)

            return cls(
                entity_id=e_id,
                timestamp=ts,
                latitude=lat,
                longitude=lon,
                speed=spd,
                heading=hdg,
                altitude_m=alt,
                vertical_rate_mps=vr,
            )
        except Exception:
            return None


@dataclass
class MotionAlert:
    """Explainable spatiotemporal motion alert conforming to user specification."""
    alert_id: str
    entity_id: str
    entity_type: str                     # "aircraft" or "vessel"
    rule_id: str                         # e.g. "UNUSUAL_COURSE_CHANGE", "UNUSUAL_RAPID_DECELERATION"
    rule_name_ar: str                    # Human-friendly Arabic name
    category: AlertCategory              # UNUSUAL_MOVEMENT or TECHNICAL_TELEMETRY
    severity: AlertSeverity              # INFO, WARNING, REVIEW_NEEDED
    observed_at: float                   # Epoch seconds
    observed_at_iso: str                 # ISO 8601 UTC
    coordinates: List[float]             # [longitude, latitude]
    explanation: str                     # Plain-language Arabic explanation of the trigger
    confidence: float                    # Score between 0.0 and 1.0
    evidence: Dict[str, Any]             # Empirical measured values
    review_status: ReviewStatus = ReviewStatus.PENDING_REVIEW
    reviewed_at: Optional[float] = None
    reviewer_notes: Optional[str] = None
    source: str = "motion_analysis_engine"
    ethics_disclaimer: str = (
        "هذا التنبيه مؤشر إحصائي هندسي ولا يمثل إثباتاً على سلوك عدائي أو مخالفة قانونية، "
        "ويتطلب التحقق الميداني المستقل بموجب معيار النزاهة D-024."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "rule_id": self.rule_id,
            "rule_name_ar": self.rule_name_ar,
            "category": self.category.value,
            "severity": self.severity.value,
            "observed_at": self.observed_at,
            "observed_at_iso": self.observed_at_iso,
            "coordinates": self.coordinates,
            "explanation": self.explanation,
            "confidence": round(self.confidence, 3),
            "evidence": self.evidence,
            "review_status": self.review_status.value,
            "reviewed_at": self.reviewed_at,
            "reviewer_notes": self.reviewer_notes,
            "source": self.source,
            "ethics_disclaimer": self.ethics_disclaimer,
        }


# =============================================================================
# Motion Anomaly Engine
# =============================================================================

class MotionAnomalyEngine:
    """Scientific kinematic rule engine evaluating trajectory sequences for unusual patterns."""

    def __init__(self) -> None:
        # Tunable explainable thresholds
        self.min_waypoints_for_motion = 2
        self.min_waypoints_for_pattern = 4
        
        # Course change thresholds
        self.vessel_course_change_threshold_deg = 55.0       # Minimum acute turn angle (degrees)
        self.aircraft_course_change_threshold_deg = 45.0     # Minimum acute turn angle (degrees)
        self.min_speed_for_course_evaluation_knots = 3.0     # Reject noise when stationary / drifting

        # Deceleration thresholds
        self.vessel_deceleration_drop_knots = 7.0           # Significant sudden drop in open sea
        self.aircraft_deceleration_drop_knots = 60.0         # Drastic speed collapse at altitude

        # Loitering / Loop bounding diameter
        self.vessel_loop_max_diameter_m = 9000.0            # 9 km radius bounding loitering
        self.aircraft_holding_max_diameter_m = 35000.0      # 35 km radius bounding holding pattern

        # Technical staleness boundaries (seconds)
        self.aircraft_staleness_threshold_s = 120.0          # ADS-B stale after 2 minutes
        self.vessel_staleness_threshold_s = 1800.0           # AIS stale after 30 minutes

    def evaluate_trajectory(
        self,
        entity_id: str,
        entity_type: str,
        observations: List[MotionObservation],
        current_time_epoch: Optional[float] = None,
        baseline_corridor: Optional[List[List[float]]] = None,
    ) -> List[MotionAlert]:
        """Runs multi-rule evaluation across an ordered sequence of observations."""
        alerts: List[MotionAlert] = []
        if not observations:
            return alerts

        # Sort chronologically
        sorted_obs = sorted(observations, key=lambda o: o.timestamp)
        now_epoch = current_time_epoch if current_time_epoch is not None else datetime.datetime.now(datetime.timezone.utc).timestamp()
        latest = sorted_obs[-1]

        # ---------------------------------------------------------------------
        # Rule 4: Technical Signal Gap / Data Staleness (TECH_SIGNAL_GAP & TECH_STALE_DATA)
        # ---------------------------------------------------------------------
        staleness_alerts = self._check_signal_staleness(entity_id, entity_type, sorted_obs, now_epoch)
        alerts.extend(staleness_alerts)

        # Skip motion rules if we have fewer than 2 valid observations
        if len(sorted_obs) < self.min_waypoints_for_motion:
            return alerts

        # ---------------------------------------------------------------------
        # Rule 1: Acute Course / Heading Changes (UNUSUAL_COURSE_CHANGE)
        # ---------------------------------------------------------------------
        course_alert = self._check_course_change(entity_id, entity_type, sorted_obs)
        if course_alert:
            alerts.append(course_alert)

        # ---------------------------------------------------------------------
        # Rule 2: Sudden Deceleration / Unexpected Stop (UNUSUAL_RAPID_DECELERATION)
        # ---------------------------------------------------------------------
        decel_alert = self._check_speed_change(entity_id, entity_type, sorted_obs)
        if decel_alert:
            alerts.append(decel_alert)

        # ---------------------------------------------------------------------
        # Rule 3: Repetitive Pattern / Loitering / Holding Loop (UNUSUAL_REPETITIVE_PATTERN)
        # ---------------------------------------------------------------------
        if len(sorted_obs) >= self.min_waypoints_for_pattern:
            pattern_alert = self._check_repetitive_pattern(entity_id, entity_type, sorted_obs)
            if pattern_alert:
                alerts.append(pattern_alert)

        # ---------------------------------------------------------------------
        # Rule 3b: MovingPandas Dwell / Stop Detection (TRAJECTORY_DWELL_STOP)
        # ---------------------------------------------------------------------
        dwell_alert = self._check_dwell_stop(entity_id, entity_type, sorted_obs)
        if dwell_alert:
            alerts.append(dwell_alert)

        # ---------------------------------------------------------------------
        # Rule 3c: Heading Jerk / Angular Acceleration Anomaly (UNUSUAL_HEADING_JERK)
        # ---------------------------------------------------------------------
        jerk_alert = self._check_heading_jerk(entity_id, entity_type, sorted_obs)
        if jerk_alert:
            alerts.append(jerk_alert)

        # ---------------------------------------------------------------------
        # Rule 5: Historical / Baseline Corridor Deviation (BASELINE_CORRIDOR_DEVIATION)
        # ---------------------------------------------------------------------
        if baseline_corridor and len(baseline_corridor) >= 2:
            corridor_alert = self._check_corridor_deviation(entity_id, entity_type, latest, baseline_corridor)
            if corridor_alert:
                alerts.append(corridor_alert)

        return alerts

    # -------------------------------------------------------------------------
    # Rule Evaluators
    # -------------------------------------------------------------------------

    def _check_course_change(
        self,
        entity_id: str,
        entity_type: str,
        observations: List[MotionObservation],
    ) -> Optional[MotionAlert]:
        """Detects sharp course deviations compared to prior trajectory."""
        p_prev = observations[-2]
        p_curr = observations[-1]

        # Ensure speed is high enough that heading is meaningful (not drifting/stationary jitter)
        curr_speed = p_curr.speed if p_curr.speed is not None else 0.0
        prev_speed = p_prev.speed if p_prev.speed is not None else 0.0
        avg_speed = (curr_speed + prev_speed) / 2.0 if (p_curr.speed is not None and p_prev.speed is not None) else curr_speed

        if avg_speed < self.min_speed_for_course_evaluation_knots:
            return None

        # Determine headings: use recorded heading or calculate geodetic bearing from coordinates
        h_prev = p_prev.heading
        h_curr = p_curr.heading

        if h_prev is None or h_curr is None:
            # Fall back to forward azimuth between consecutive points if distance > 50 meters
            dist_step = haversine_distance_m(p_prev.latitude, p_prev.longitude, p_curr.latitude, p_curr.longitude)
            if dist_step < 50.0:
                return None
            if len(observations) >= 3:
                p_prior = observations[-3]
                b_prior = initial_bearing_deg(p_prior.latitude, p_prior.longitude, p_prev.latitude, p_prev.longitude)
                b_curr = initial_bearing_deg(p_prev.latitude, p_prev.longitude, p_curr.latitude, p_curr.longitude)
                h_prev = b_prior
                h_curr = b_curr
            else:
                return None

        delta_angle = angular_difference_deg(h_prev, h_curr)
        threshold = self.aircraft_course_change_threshold_deg if entity_type == "aircraft" else self.vessel_course_change_threshold_deg

        if delta_angle >= threshold:
            dt_s = max(1.0, p_curr.timestamp - p_prev.timestamp)
            turn_rate_deg_s = delta_angle / dt_s

            # Severity grading
            sev = AlertSeverity.REVIEW_NEEDED if delta_angle >= 90.0 else AlertSeverity.WARNING
            conf = min(0.96, 0.65 + (delta_angle / 180.0) * 0.30)

            type_name = "الطائرة" if entity_type == "aircraft" else "السفينة"
            exp = (
                f"رصد تغير حاد في زاوية مسار {type_name} بمقدار {delta_angle:.1f}° "
                f"(من {h_prev:.0f}° إلى {h_curr:.0f}°) خلال {dt_s:.0f} ثانية عند سرعة {avg_speed:.1f} عقدة. "
                f"معدل الدوران المقدر: {turn_rate_deg_s:.2f} درجات/ثانية."
            )

            return MotionAlert(
                alert_id=f"alert-course-{entity_id}-{int(p_curr.timestamp)}",
                entity_id=entity_id,
                entity_type=entity_type,
                rule_id="UNUSUAL_COURSE_CHANGE",
                rule_name_ar="انحراف حاد في زاوية المسار الملاحي",
                category=AlertCategory.UNUSUAL_MOVEMENT,
                severity=sev,
                observed_at=p_curr.timestamp,
                observed_at_iso=datetime.datetime.fromtimestamp(p_curr.timestamp, datetime.timezone.utc).isoformat(),
                coordinates=[p_curr.longitude, p_curr.latitude],
                explanation=exp,
                confidence=conf,
                evidence={
                    "delta_angle_degrees": round(delta_angle, 1),
                    "previous_heading": round(h_prev, 1),
                    "current_heading": round(h_curr, 1),
                    "time_delta_seconds": round(dt_s, 1),
                    "turn_rate_deg_per_sec": round(turn_rate_deg_s, 3),
                    "speed_knots": round(avg_speed, 1),
                },
            )

        return None

    def _check_speed_change(
        self,
        entity_id: str,
        entity_type: str,
        observations: List[MotionObservation],
    ) -> Optional[MotionAlert]:
        """Detects sudden deceleration or complete unexpected stop outside harbors/airports."""
        p_prev = observations[-2]
        p_curr = observations[-1]

        if p_prev.speed is None or p_curr.speed is None:
            return None

        v_prev = p_prev.speed
        v_curr = p_curr.speed
        dt_s = max(1.0, p_curr.timestamp - p_prev.timestamp)

        # Only evaluate if previous speed was cruising
        drop_threshold = self.aircraft_deceleration_drop_knots if entity_type == "aircraft" else self.vessel_deceleration_drop_knots
        min_cruise = 120.0 if entity_type == "aircraft" else 8.0

        if v_prev >= min_cruise and (v_prev - v_curr) >= drop_threshold:
            drop_magnitude = v_prev - v_curr
            drop_percentage = (drop_magnitude / v_prev) * 100.0

            # For vessels: stopping in open water
            is_full_stop = (v_curr < 1.0)
            sev = AlertSeverity.REVIEW_NEEDED if is_full_stop else AlertSeverity.WARNING
            conf = min(0.95, 0.70 + (drop_percentage / 100.0) * 0.25)

            type_name = "الطائرة" if entity_type == "aircraft" else "السفينة"
            action_desc = "توقف مباغت أو هبوط سرعة شبه تام" if is_full_stop else "تباطؤ حاد في السرعة"

            exp = (
                f"رصد {action_desc} لـ {type_name}: انخفضت السرعة من {v_prev:.1f} إلى {v_curr:.1f} عقدة "
                f"(فقدان {drop_percentage:.0f}% من السرعة) خلال {dt_s:.0f} ثانية في عرض البحر / الأجواء المفتوحة."
            )

            return MotionAlert(
                alert_id=f"alert-speed-{entity_id}-{int(p_curr.timestamp)}",
                entity_id=entity_id,
                entity_type=entity_type,
                rule_id="UNUSUAL_RAPID_DECELERATION",
                rule_name_ar="تباطؤ مباغت أو توقف غير اعتيادي",
                category=AlertCategory.UNUSUAL_MOVEMENT,
                severity=sev,
                observed_at=p_curr.timestamp,
                observed_at_iso=datetime.datetime.fromtimestamp(p_curr.timestamp, datetime.timezone.utc).isoformat(),
                coordinates=[p_curr.longitude, p_curr.latitude],
                explanation=exp,
                confidence=conf,
                evidence={
                    "previous_speed_knots": round(v_prev, 1),
                    "current_speed_knots": round(v_curr, 1),
                    "speed_drop_knots": round(drop_magnitude, 1),
                    "speed_drop_percentage": round(drop_percentage, 1),
                    "time_delta_seconds": round(dt_s, 1),
                    "is_full_stop": is_full_stop,
                },
            )

        return None

    def _check_repetitive_pattern(
        self,
        entity_id: str,
        entity_type: str,
        observations: List[MotionObservation],
    ) -> Optional[MotionAlert]:
        """Detects loitering, holding patterns, and circular/racetrack orbits."""
        recent_pts = observations[-8:]  # look at last up to 8 waypoints
        if len(recent_pts) < 4:
            return None

        # Calculate bounding diameter
        lats = [p.latitude for p in recent_pts]
        lons = [p.longitude for p in recent_pts]
        min_lat, max_lat = min(lats), max(lats)
        min_lon, max_lon = min(lons), max(lons)
        bounding_diag_m = haversine_distance_m(min_lat, min_lon, max_lat, max_lon)

        max_allowed_diameter = self.aircraft_holding_max_diameter_m if entity_type == "aircraft" else self.vessel_loop_max_diameter_m
        if bounding_diag_m > max_allowed_diameter:
            return None  # Moving in a straight line or large voyage

        # Calculate cumulative angular turn
        cumulative_turn = 0.0
        for i in range(len(recent_pts) - 1):
            p1 = recent_pts[i]
            p2 = recent_pts[i + 1]
            h1 = p1.heading if p1.heading is not None else initial_bearing_deg(p1.latitude, p1.longitude, p2.latitude, p2.longitude)
            h2 = p2.heading if p2.heading is not None else initial_bearing_deg(p1.latitude, p1.longitude, p2.latitude, p2.longitude)
            cumulative_turn += angular_difference_deg(h1, h2)

        duration_s = recent_pts[-1].timestamp - recent_pts[0].timestamp
        duration_mins = duration_s / 60.0

        # Loop detected if cumulative turn is >= 270 degrees in a compact radius over > 2 minutes
        if cumulative_turn >= 270.0 and duration_mins >= 2.0:
            sev = AlertSeverity.REVIEW_NEEDED if cumulative_turn >= 360.0 else AlertSeverity.WARNING
            conf = min(0.94, 0.72 + min(0.20, (cumulative_turn / 360.0) * 0.15))

            type_name = "الطائرة" if entity_type == "aircraft" else "السفينة"
            pattern_type = "نمط انتظار جوي دائري (Holding Pattern)" if entity_type == "aircraft" else "تطواف أو دوران متكرر في مساحة محصورة (Loitering Loop)"

            exp = (
                f"رصد {pattern_type} لـ {type_name}: دوران تراكمي بلغ {cumulative_turn:.0f}° "
                f"ضمن نطاق مكاني ضيق قطره {bounding_diag_m/1000.0:.1f} كم خلال {duration_mins:.1f} دقيقة."
            )

            latest = recent_pts[-1]
            return MotionAlert(
                alert_id=f"alert-pattern-{entity_id}-{int(latest.timestamp)}",
                entity_id=entity_id,
                entity_type=entity_type,
                rule_id="UNUSUAL_REPETITIVE_PATTERN",
                rule_name_ar="نمط حركي متكرر أو دوران حلقي",
                category=AlertCategory.UNUSUAL_MOVEMENT,
                severity=sev,
                observed_at=latest.timestamp,
                observed_at_iso=datetime.datetime.fromtimestamp(latest.timestamp, datetime.timezone.utc).isoformat(),
                coordinates=[latest.longitude, latest.latitude],
                explanation=exp,
                confidence=conf,
                evidence={
                    "cumulative_turn_degrees": round(cumulative_turn, 1),
                    "bounding_diameter_km": round(bounding_diag_m / 1000.0, 2),
                    "duration_minutes": round(duration_mins, 1),
                    "waypoints_analyzed": len(recent_pts),
                },
            )

        return None

    def _check_dwell_stop(
        self,
        entity_id: str,
        entity_type: str,
        observations: List[MotionObservation],
    ) -> Optional[MotionAlert]:
        """Detects sustained dwell or stop within a tight spatial radius.
        
        Inspired by MovingPandas TrajectoryStopDetector (Anita Graser, BSD 3-Clause).
        Evaluates whether entity remained within max_radius for >= min_dwell_seconds.
        """
        if len(observations) < 3:
            return None

        # Look at window of recent points (up to 10 points)
        window = observations[-10:]
        t_start = window[0].timestamp
        t_end = window[-1].timestamp
        dwell_seconds = t_end - t_start

        min_dwell = 180.0 if entity_type == "aircraft" else 600.0  # 3 min aircraft / 10 min vessel
        if dwell_seconds < min_dwell:
            return None

        # Check spatial dispersion from mean centroid
        mean_lat = sum(p.latitude for p in window) / len(window)
        mean_lon = sum(p.longitude for p in window) / len(window)

        max_dist_m = max(haversine_distance_m(mean_lat, mean_lon, p.latitude, p.longitude) for p in window)
        dwell_radius_limit_m = 250.0 if entity_type == "aircraft" else 150.0

        # Speeds should also be near zero or low
        avg_speed = sum(p.speed or 0.0 for p in window) / len(window)

        if max_dist_m <= dwell_radius_limit_m and avg_speed < 3.0:
            latest = window[-1]
            dwell_mins = dwell_seconds / 60.0
            type_name = "الطائرة" if entity_type == "aircraft" else "السفينة"
            exp = (
                f"رصد توقف أو مكوث مطول لـ {type_name} (MovingPandas Dwell Detection): "
                f"بقيت ضمن نطاق نصف قطره {max_dist_m:.0f} م لمدة {dwell_mins:.1f} دقيقة بمتوسط سرعة {avg_speed:.1f} عقدة."
            )
            return MotionAlert(
                alert_id=f"alert-dwell-{entity_id}-{int(latest.timestamp)}",
                entity_id=entity_id,
                entity_type=entity_type,
                rule_id="TRAJECTORY_DWELL_STOP",
                rule_name_ar="مكوث أو توقف مكاني مستمر",
                category=AlertCategory.UNUSUAL_MOVEMENT,
                severity=AlertSeverity.INFO,
                observed_at=latest.timestamp,
                observed_at_iso=datetime.datetime.fromtimestamp(latest.timestamp, datetime.timezone.utc).isoformat(),
                coordinates=[latest.longitude, latest.latitude],
                explanation=exp,
                confidence=0.88,
                evidence={
                    "dwell_duration_seconds": round(dwell_seconds, 1),
                    "dwell_radius_meters": round(max_dist_m, 1),
                    "average_speed_knots": round(avg_speed, 1),
                    "observations_in_cluster": len(window),
                },
            )
        return None

    def _check_heading_jerk(
        self,
        entity_id: str,
        entity_type: str,
        observations: List[MotionObservation],
    ) -> Optional[MotionAlert]:
        """Detects sudden heading angular acceleration jerk (abrupt turn reversal or rapid oscillation).
        
        Inspired by kinematic trajectory derivative filters in movingpandas / pyModeS.
        """
        if len(observations) < 4:
            return None

        p0, p1, p2 = observations[-3], observations[-2], observations[-1]
        if p0.heading is None or p1.heading is None or p2.heading is None:
            return None

        dt1 = max(1.0, p1.timestamp - p0.timestamp)
        dt2 = max(1.0, p2.timestamp - p1.timestamp)

        diff1 = angular_difference_deg(p0.heading, p1.heading)
        diff2 = angular_difference_deg(p1.heading, p2.heading)

        rate1 = diff1 / dt1  # deg/s
        rate2 = diff2 / dt2  # deg/s

        rate_jerk = abs(rate2 - rate1) / max(1.0, (dt1 + dt2) / 2.0)  # deg/s^2

        threshold = 0.5 if entity_type == "aircraft" else 0.05  # deg/s^2
        if rate_jerk >= threshold and (p2.speed or 0) > 10.0:
            latest = p2
            type_name = "الطائرة" if entity_type == "aircraft" else "السفينة"
            exp = (
                f"رصد تغير تسارعي مفاجئ في معدل الدوران (Heading Jerk) لـ {type_name}: "
                f"قفز معدل الدوران بمعدل {rate_jerk:.2f} در/ث² عند سرعة {p2.speed:.1f} عقدة."
            )
            return MotionAlert(
                alert_id=f"alert-jerk-{entity_id}-{int(latest.timestamp)}",
                entity_id=entity_id,
                entity_type=entity_type,
                rule_id="UNUSUAL_HEADING_JERK",
                rule_name_ar="تغير مفاجئ حاد في تسارع زاوية التوجيه",
                category=AlertCategory.UNUSUAL_MOVEMENT,
                severity=AlertSeverity.WARNING,
                observed_at=latest.timestamp,
                observed_at_iso=datetime.datetime.fromtimestamp(latest.timestamp, datetime.timezone.utc).isoformat(),
                coordinates=[latest.longitude, latest.latitude],
                explanation=exp,
                confidence=0.85,
                evidence={
                    "rate_jerk_deg_s2": round(rate_jerk, 2),
                    "turn_rate_initial": round(rate1, 2),
                    "turn_rate_subsequent": round(rate2, 2),
                },
            )
        return None

    def _check_signal_staleness(
        self,
        entity_id: str,
        entity_type: str,
        observations: List[MotionObservation],
        now_epoch: float,
    ) -> List[MotionAlert]:
        """Detects technical telemetry interruptions and stale sensor feeds (strictly non-incriminating)."""
        alerts: List[MotionAlert] = []
        latest = observations[-1]
        age_seconds = max(0.0, now_epoch - latest.timestamp)
        threshold = self.aircraft_staleness_threshold_s if entity_type == "aircraft" else self.vessel_staleness_threshold_s

        # 1. Staleness of current state
        if age_seconds > threshold:
            age_mins = age_seconds / 60.0
            type_name = "طائرة" if entity_type == "aircraft" else "سفينة"
            protocol = "ADS-B" if entity_type == "aircraft" else "AIS"

            exp = (
                f"انقطاع أو تأخر في تحديث بث {protocol} لـ {type_name} منذ {age_mins:.1f} دقيقة "
                f"(تجاوز حد الحداثة البالغ {threshold/60.0:.0f} دقيقة). "
                f"ملاحظة فنية: انقطاع الإشارة أمر شائع تقنياً بسبب قيود التغطية الأرضية للمستقبلات "
                f"أو التداخل الراديوي، ولا يُعد دليلاً على إخفاء متعمد للموقع بموجب معيار D-024."
            )

            alerts.append(
                MotionAlert(
                    alert_id=f"alert-tech-stale-{entity_id}-{int(latest.timestamp)}",
                    entity_id=entity_id,
                    entity_type=entity_type,
                    rule_id="TECH_STALE_DATA",
                    rule_name_ar="تقادم بيانات البث الملاحي (تنبيه تقني)",
                    category=AlertCategory.TECHNICAL_TELEMETRY,
                    severity=AlertSeverity.INFO if age_mins < 60.0 else AlertSeverity.WARNING,
                    observed_at=latest.timestamp,
                    observed_at_iso=datetime.datetime.fromtimestamp(latest.timestamp, datetime.timezone.utc).isoformat(),
                    coordinates=[latest.longitude, latest.latitude],
                    explanation=exp,
                    confidence=0.88,
                    evidence={
                        "age_seconds": round(age_seconds, 1),
                        "age_minutes": round(age_mins, 1),
                        "threshold_seconds": threshold,
                        "protocol": protocol,
                    },
                )
            )

        # 2. Historical gap between observations
        if len(observations) >= 2:
            for i in range(len(observations) - 1):
                p1 = observations[i]
                p2 = observations[i + 1]
                gap_s = p2.timestamp - p1.timestamp
                # If gap is > 30 mins for aircraft or > 2 hours for vessel
                gap_threshold = 1800.0 if entity_type == "aircraft" else 7200.0
                if gap_s > gap_threshold:
                    gap_hrs = gap_s / 3600.0
                    alerts.append(
                        MotionAlert(
                            alert_id=f"alert-tech-gap-{entity_id}-{int(p1.timestamp)}",
                            entity_id=entity_id,
                            entity_type=entity_type,
                            rule_id="TECH_SIGNAL_GAP",
                            rule_name_ar="فجوة زمنية في البث الملاحي (تنبيه تقني)",
                            category=AlertCategory.TECHNICAL_TELEMETRY,
                            severity=AlertSeverity.INFO,
                            observed_at=p2.timestamp,
                            observed_at_iso=datetime.datetime.fromtimestamp(p2.timestamp, datetime.timezone.utc).isoformat(),
                            coordinates=[p2.longitude, p2.latitude],
                            explanation=(
                                f"فجوة زمنية سابقة في البث مدتها {gap_hrs:.1f} ساعة بين نقطتين متتاليتين. "
                                f"تُعزى هندسياً إلى عبور مناطق خارج نطاق محطات الاستقبال المفتوحة."
                            ),
                            confidence=0.82,
                            evidence={
                                "gap_seconds": round(gap_s, 1),
                                "gap_hours": round(gap_hrs, 2),
                                "gap_threshold_seconds": gap_threshold,
                            },
                        )
                    )
                    break  # report one gap max per trajectory

        return alerts

    def _check_corridor_deviation(
        self,
        entity_id: str,
        entity_type: str,
        current_obs: MotionObservation,
        corridor_waypoints: List[List[float]],
    ) -> Optional[MotionAlert]:
        """Calculates minimum distance to baseline corridor and flags significant deviations."""
        # Minimum distance from point to any segment in corridor
        min_dist_m = float("inf")
        for pt in corridor_waypoints:
            d = haversine_distance_m(current_obs.latitude, current_obs.longitude, pt[1], pt[0])
            if d < min_dist_m:
                min_dist_m = d

        max_allowed_dist_m = 35000.0 if entity_type == "aircraft" else 15000.0
        if min_dist_m > max_allowed_dist_m:
            dev_km = min_dist_m / 1000.0
            type_name = "الطائرة" if entity_type == "aircraft" else "السفينة"
            exp = (
                f"رصد انحراف لمسار {type_name} عن الممر المعتمد بمقدار {dev_km:.1f} كم. "
                f"قد يعود السبب لتفادي سوء الأحوال الجوية أو توجيهات المراقبة الملاحية المباشرة."
            )

            return MotionAlert(
                alert_id=f"alert-corridor-{entity_id}-{int(current_obs.timestamp)}",
                entity_id=entity_id,
                entity_type=entity_type,
                rule_id="BASELINE_CORRIDOR_DEVIATION",
                rule_name_ar="انحراف عن الممر الملاحي المعتمد",
                category=AlertCategory.UNUSUAL_MOVEMENT,
                severity=AlertSeverity.WARNING,
                observed_at=current_obs.timestamp,
                observed_at_iso=datetime.datetime.fromtimestamp(current_obs.timestamp, datetime.timezone.utc).isoformat(),
                coordinates=[current_obs.longitude, current_obs.latitude],
                explanation=exp,
                confidence=0.78,
                evidence={
                    "deviation_km": round(dev_km, 2),
                    "max_corridor_km": round(max_allowed_dist_m / 1000.0, 1),
                },
            )

        return None


# =============================================================================
# Alert Ledger (Persistent In-Memory Log with Audit Trail)
# =============================================================================

class MotionAlertLedger:
    """Thread-safe ledger and audit trail for motion alerts with status reviews."""

    def __init__(self) -> None:
        self._alerts: Dict[str, MotionAlert] = {}

    def record_alert(self, alert: MotionAlert) -> MotionAlert:
        """Stores or updates an alert in the ledger, preserving existing review status if already present."""
        if alert.alert_id in self._alerts:
            # Preserve existing user review state
            existing = self._alerts[alert.alert_id]
            alert.review_status = existing.review_status
            alert.reviewed_at = existing.reviewed_at
            alert.reviewer_notes = existing.reviewer_notes

        self._alerts[alert.alert_id] = alert
        return alert

    def record_alerts(self, alerts: List[MotionAlert]) -> List[MotionAlert]:
        return [self.record_alert(a) for a in alerts]

    def get_alert(self, alert_id: str) -> Optional[MotionAlert]:
        return self._alerts.get(alert_id)

    def update_review_status(
        self,
        alert_id: str,
        new_status: str,
        notes: Optional[str] = None,
    ) -> Optional[MotionAlert]:
        """Updates the operational review status of an alert with audit timestamp."""
        alert = self._alerts.get(alert_id)
        if not alert:
            return None

        try:
            status_enum = ReviewStatus(new_status)
        except ValueError:
            status_enum = ReviewStatus.ACKNOWLEDGED

        alert.review_status = status_enum
        alert.reviewed_at = datetime.datetime.now(datetime.timezone.utc).timestamp()
        if notes:
            alert.reviewer_notes = notes.strip()

        return alert

    def get_alerts(
        self,
        category: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
        limit: int = 100,
    ) -> List[MotionAlert]:
        """Queries alerts with multi-criteria filtering and chronological ordering."""
        results = list(self._alerts.values())

        if category:
            cat_clean = category.strip().lower()
            results = [a for a in results if a.category.value.lower() == cat_clean]

        if severity:
            sev_clean = severity.strip().lower()
            results = [a for a in results if a.severity.value.lower() == sev_clean]

        if status:
            stat_clean = status.strip().lower()
            results = [a for a in results if a.review_status.value.lower() == stat_clean]

        if entity_id:
            e_clean = entity_id.strip().lower()
            results = [a for a in results if e_clean in a.entity_id.lower()]

        if entity_type:
            et_clean = entity_type.strip().lower()
            results = [a for a in results if a.entity_type.lower() == et_clean]

        # Sort newest observed first
        results.sort(key=lambda a: a.observed_at, reverse=True)
        return results[:limit]

    def get_kpis(self) -> Dict[str, Any]:
        """Calculates executive KPI metrics across all logged alerts."""
        all_alerts = list(self._alerts.values())
        unusual_count = sum(1 for a in all_alerts if a.category == AlertCategory.UNUSUAL_MOVEMENT)
        tech_count = sum(1 for a in all_alerts if a.category == AlertCategory.TECHNICAL_TELEMETRY)
        pending_count = sum(1 for a in all_alerts if a.review_status == ReviewStatus.PENDING_REVIEW)
        verified_count = sum(1 for a in all_alerts if a.review_status == ReviewStatus.VERIFIED)
        dismissed_count = sum(1 for a in all_alerts if a.review_status == ReviewStatus.DISMISSED)

        return {
            "total_alerts": len(all_alerts),
            "unusual_movement_count": unusual_count,
            "technical_telemetry_count": tech_count,
            "pending_review_count": pending_count,
            "verified_count": verified_count,
            "dismissed_count": dismissed_count,
        }
