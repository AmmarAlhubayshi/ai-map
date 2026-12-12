"""Global Mobility Intelligence Center & Kinematic Anomaly Engine.

Covers:
- Aircraft Intelligence (ADS-B states, callsigns, flight tracks, squawk emergency codes)
- Maritime Intelligence (AIS tracks, loitering, AIS gaps, rendezvous, speed-vs-draft consistency)
- Land Transport & Logistics (Map-matching, route deviations, dwell times, corridor choke points)
- Kinematic Anomaly Engine (Multi-tier time series anomaly detection)
"""

from __future__ import annotations

import datetime
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class MobilityAnomaly:
    anomaly_id: str
    target_type: str         # "aircraft", "vessel", "truck_vehicle", "logistics_node"
    target_identifier: str   # icao24/callsign or mmsi or vehicle_id/node_id
    anomaly_category: str    # "loitering", "ais_gap", "altitude_jump", "turn_rate_anomaly", "emergency_squawk", "rendezvous", "speed_inconsistency", "route_deviation", "excessive_dwell", "choke_point"
    severity: str            # "info", "low", "medium", "high"
    coordinates: List[float]
    timestamp_utc: str
    observed_value: Any
    baseline_value: Any
    deviation_magnitude: str
    confidence_score: float
    evidence_summary: str
    alternative_explanations: List[str]
    non_inferrable_limitations: List[str]
    recommended_action: str


class KinematicAnomalyEngine:
    """Evaluates time-series trajectories for physical, spatial, and regulatory anomalies."""

    @staticmethod
    def haversine_km(p1: List[float], p2: List[float]) -> float:
        dlat = math.radians(p2[1] - p1[1])
        dlon = math.radians(p2[0] - p1[0])
        a = math.sin(dlat / 2)**2 + math.cos(math.radians(p1[1])) * math.cos(math.radians(p2[1])) * math.sin(dlon / 2)**2
        return 6371.0 * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

    # -------------------------------------------------------------------------
    # Vessel Intelligence
    # -------------------------------------------------------------------------
    def evaluate_vessel_track(self, vessel: Dict[str, Any]) -> Optional[MobilityAnomaly]:
        """Backward-compatible single-anomaly evaluator for maritime vessels."""
        anomalies = self.evaluate_vessel_anomalies(vessel)
        return anomalies[0] if anomalies else None

    def evaluate_vessel_anomalies(self, vessel: Dict[str, Any]) -> List[MobilityAnomaly]:
        """Detects loitering, AIS transmission gaps, teleportation/spoofing, and speed/draft physics."""
        anomalies: List[MobilityAnomaly] = []
        mmsi = vessel.get("mmsi", 0)
        vessel_name = vessel.get("vessel_name", "UNKNOWN")
        v_ident = f"{vessel_name} (MMSI: {mmsi})"
        lon = vessel.get("longitude", 0.0)
        lat = vessel.get("latitude", 0.0)
        now_iso = vessel.get("last_update_utc", datetime.datetime.now(datetime.timezone.utc).isoformat())

        # 1. Loitering
        is_loiter = vessel.get("is_loitering", False)
        loiter_hrs = vessel.get("loitering_duration_hours", 0.0)
        speed_kts = vessel.get("speed_knots", vessel.get("speed", 10.0))
        if is_loiter or (speed_kts < 2.0 and loiter_hrs > 4.0):
            hrs_val = loiter_hrs if loiter_hrs > 0 else 12.0
            sev = "medium" if hrs_val >= 12.0 else "low"
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-mar-loit-{mmsi}",
                target_type="vessel",
                target_identifier=v_ident,
                anomaly_category="loitering",
                severity=sev,
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"توقف / بطء حركي لمدة {hrs_val:.1f} ساعة",
                baseline_value="السرعة المعتادة لسفن البضائع في هذا الممر: 12-16 عقدة",
                deviation_magnitude="سرعة أقل من 2 عقدة خارج الموانئ الرسمية",
                confidence_score=0.88,
                evidence_summary="تباطؤ شديد وتطواف غير معتاد في عرض البحر قرب منطقة المخطاف.",
                alternative_explanations=[
                    "انتظار إذن الرسو أو تعليمات تفريغ الشحنة من إدارة الميناء.",
                    "صيانة ميكانيكية أو عطل تشغيلي في محركات السفينة.",
                    "تجنب سوء الأحوال الجوية وارتفاع الأمواج.",
                ],
                non_inferrable_limitations=[
                    "لا يمكن الجزم بوجود أي نشاط غير قانوني أو تهريب من مجرد التطواف.",
                    "يتطلب التحقق مراجعة الاتصال الرسمي مع برج مراقبة الموانئ.",
                ],
                recommended_action="مراجعة برج المراقبة البحري والتحقق من جدول الرسو المعتمد.",
            ))

        # 2. AIS Transmission Gap
        gap_detected = vessel.get("ais_gap_detected", False)
        gap_hrs = vessel.get("ais_gap_hours", 0.0)
        if gap_detected or gap_hrs > 2.0:
            hrs_val = gap_hrs if gap_hrs > 0 else 4.0
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-ais-gap-{mmsi}",
                target_type="vessel",
                target_identifier=f"MMSI: {mmsi}",
                anomaly_category="ais_gap",
                severity="low" if hrs_val < 6.0 else "medium",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"انقطاع بث إشارة AIS لمدة {hrs_val:.1f} ساعة",
                baseline_value="بث مستمر كل بضع دقائق بموجب اشتراطات SOLAS",
                deviation_magnitude=f"انقطاع {hrs_val:.1f} ساعات",
                confidence_score=0.75,
                evidence_summary="فجوة زمنية في استلام إشارات الموقع الساحلية أو الفضائية.",
                alternative_explanations=[
                    "فجوة تغطية في المحطات الساحلية أو حجب تضاريسي.",
                    "عطل كهربائي في جهاز الإرسال والاستقبال AIS.",
                    "ازدحام الترددات الراديوية وتداخل الحزم في الممرات المزدحمة.",
                ],
                non_inferrable_limitations=[
                    "انقطاع البث شائع تقنياً ولا يُعد إثباتاً على إخفاء السفينة لموقعها عمداً.",
                ],
                recommended_action="مقارنة الموقع بمسار الرادار الساحلي وصور الأقمار الصناعية المتزامنة.",
            ))

        # 3. Speed / Physics Inconsistency & Spoofing Jump
        vessel_type = str(vessel.get("type", vessel.get("vessel_type", "cargo"))).lower()
        if speed_kts > 60.0 or vessel.get("speed_jump_detected", False):
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-mar-spf-{mmsi}",
                target_type="vessel",
                target_identifier=v_ident,
                anomaly_category="speed_inconsistency",
                severity="high",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"سرعة مرصودة غير فيزيائية: {speed_kts:.1f} عقدة",
                baseline_value="السرعة القصوى المادية للسفن التجارية: 25-30 عقدة",
                deviation_magnitude="تجاوز فيزيائي غير واقعي أو قفزة إحداثية مشوهة",
                confidence_score=0.94,
                evidence_summary="تسجيل إحداثيات أو سرعة تتجاوز القدرات الهيدروديناميكية للسفينة.",
                alternative_explanations=[
                    "خطأ تشويه إشارات GPS (GNSS Multpath or Drift).",
                    "تضارب في معالجة مصفوفة رسائل AIS المجمعة من أقمار صناعية متعددة.",
                    "انتحال إحداثي غير دقيق (GNSS Spoofing) في المنطقة.",
                ],
                non_inferrable_limitations=[
                    "يجب عدم افتراض سلوك احتيالي قبل فحص صحة مستقبلات الملاحة وتأثيرات الطقس الفضائي.",
                ],
                recommended_action="مراجعة مطابقة المسار عبر الرادار البصري والتحقق من سجل المحطة الأرضية.",
            ))
        elif "tanker" in vessel_type and speed_kts > 26.0:
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-mar-spd-{mmsi}",
                target_type="vessel",
                target_identifier=v_ident,
                anomaly_category="speed_inconsistency",
                severity="low",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"سرعة ناقلة نفط: {speed_kts:.1f} عقدة",
                baseline_value="السرعة الاقتصادية لناقلات النفط: 12-16 عقدة",
                deviation_magnitude="سرعة مرتفعة لناقلة حمولة ثقيلة",
                confidence_score=0.72,
                evidence_summary="سرعة غير معتادة لناقلة خام أو مشتقات نفطية.",
                alternative_explanations=[
                    "تأثير تيار بحري خلفي شديد (Strong Tail Current).",
                    "إبحار السفينة خالية من الحمولة (Ballast Condition).",
                ],
                non_inferrable_limitations=[
                    "لا يعتبر مؤشراً سلبياً بحد ذاته دون معرفة حالة الحمولة ومسار التيارات.",
                ],
                recommended_action="التحقق من حالة الغاطس المعلن وبيانات التيارات البحرية.",
            ))

        return anomalies

    def evaluate_vessel_rendezvous(
        self,
        vessel_a: Dict[str, Any],
        vessel_b: Dict[str, Any],
        max_distance_km: float = 0.5,
        max_speed_kts: float = 3.0,
    ) -> Optional[MobilityAnomaly]:
        """Detects close proximity encounter between two vessels outside ports."""
        mmsi_a = vessel_a.get("mmsi", "A")
        mmsi_b = vessel_b.get("mmsi", "B")
        if mmsi_a == mmsi_b:
            return None

        coord_a = [vessel_a.get("longitude", 0.0), vessel_a.get("latitude", 0.0)]
        coord_b = [vessel_b.get("longitude", 0.0), vessel_b.get("latitude", 0.0)]
        dist_km = self.haversine_km(coord_a, coord_b)

        spd_a = vessel_a.get("speed_knots", vessel_a.get("speed", 0.0))
        spd_b = vessel_b.get("speed_knots", vessel_b.get("speed", 0.0))

        if dist_km <= max_distance_km and spd_a <= max_speed_kts and spd_b <= max_speed_kts:
            midpoint = [(coord_a[0] + coord_b[0]) / 2.0, (coord_a[1] + coord_b[1]) / 2.0]
            return MobilityAnomaly(
                anomaly_id=f"ano-mar-rndz-{mmsi_a}-{mmsi_b}",
                target_type="vessel",
                target_identifier=f"MMSI {mmsi_a} & MMSI {mmsi_b}",
                anomaly_category="rendezvous",
                severity="medium",
                coordinates=midpoint,
                timestamp_utc=vessel_a.get("last_update_utc", datetime.datetime.now(datetime.timezone.utc).isoformat()),
                observed_value=f"تقارب مكاني شديد لمسافة {dist_km*1000:.0f} متر بسرعة منخفضة",
                baseline_value="مسافة الأمان القياسية في البحر المفتوح: > 1.5 كم",
                deviation_magnitude=f"تقارب إلى {dist_km*1000:.0f} م",
                confidence_score=0.84,
                evidence_summary="سفينتان تسيران بسرعة ركود متزامنة في نطاق تقارب ملاصق خارج نطاق الموانئ.",
                alternative_explanations=[
                    "عمليات تزويد وقود بحرية مشروعة ومجدولة (Bunkering Operation).",
                    "نقل بحارة أو إمدادات فنية ومؤن بإشراف وكيل ملاحي.",
                    "تقديم مساعدة فنية أو قطر طارئ (Towing / Technical Assistance).",
                ],
                non_inferrable_limitations=[
                    "الاقتراب البحري لا يُعد دليلاً على تهريب أو شحن مخالف دون فحص إذن العمليات البحرية.",
                ],
                recommended_action="مقارنة سجل العمليات مع مركز العمليات البحرية ومراقبة الحدود الساحلية.",
            )
        return None

    # -------------------------------------------------------------------------
    # Aviation Intelligence
    # -------------------------------------------------------------------------
    def evaluate_aircraft_state(self, flight: Dict[str, Any]) -> Optional[MobilityAnomaly]:
        """Backward-compatible single-anomaly evaluator for aircraft."""
        anomalies = self.evaluate_aircraft_anomalies(flight)
        return anomalies[0] if anomalies else None

    def evaluate_aircraft_anomalies(self, flight: Dict[str, Any]) -> List[MobilityAnomaly]:
        """Detects abnormal plunge, severe turn rates, emergency squawk codes, and sensor cutoffs."""
        anomalies: List[MobilityAnomaly] = []
        icao24 = flight.get("icao24", "UNKNOWN")
        callsign = flight.get("callsign", "UNKNOWN")
        f_ident = f"{callsign} ({icao24})"
        lon = flight.get("longitude", 0.0)
        lat = flight.get("latitude", 0.0)
        now_iso = flight.get("last_contact_utc", datetime.datetime.now(datetime.timezone.utc).isoformat())

        # 1. Emergency Squawk Codes (ICAO 7500, 7600, 7700)
        squawk = str(flight.get("squawk", "")).strip()
        if squawk in ("7500", "7600", "7700"):
            desc_map = {
                "7500": ("رمز تدخل غير مشروع محتمل", "Unlawful Interference / Security Incident"),
                "7600": ("فقدان الاتصال الراديوي مع المراقبة الجوية", "Radio Communications Failure"),
                "7700": ("إعلان حالة طوارئ عامة من طاقم الرحلة", "General In-Flight Emergency"),
            }
            ar_desc, en_desc = desc_map.get(squawk, ("رمز طوارئ استثنائي", "Special Emergency Squawk"))
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-air-sqk-{icao24}",
                target_type="aircraft",
                target_identifier=f_ident,
                anomaly_category="emergency_squawk",
                severity="high",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"رمز الاستجابة الرادارية: {squawk} ({ar_desc})",
                baseline_value="الرموز المعتادة المخصصة لخطط الطيران المجدولة",
                deviation_magnitude=f"تفعيل رمز طوارئ ICAO {squawk}",
                confidence_score=0.99,
                evidence_summary=f"بث طاقم الطائرة لرمز الطوارئ الرسمي {squawk} عبر مستجيب النمط A/C.",
                alternative_explanations=[
                    "ضبط الرمز عن طريق الخطأ أثناء إدخال تعليمات المراقبة الجوية وتصحيحه لاحقاً.",
                    "إجراء احترازي معتمد وفق بروتوكولات الملاحة للتعامل مع عطل فني محدد.",
                ],
                non_inferrable_limitations=[
                    "بث الرمز إجراء إعلامي للمراقبة الجوية ولا يعني حتمية وقوع كارثة أو اختطاف.",
                ],
                recommended_action="تتبع اتصال مركز إدارة الحركة الجوية المباشر وتنسيق خدمات الإنقاذ الأرضية.",
            ))

        # 2. Extreme Vertical Plunge / Descent Rate
        raw_vr = flight.get("vertical_rate_mps")
        vertical_rate = float(raw_vr) if raw_vr is not None and isinstance(raw_vr, (int, float)) else 0.0
        if vertical_rate < -20.0:  # ~4000+ fpm
            sev = "high" if vertical_rate < -35.0 else "medium"
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-air-alt-{icao24}",
                target_type="aircraft",
                target_identifier=f_ident,
                anomaly_category="altitude_jump",
                severity=sev,
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"معدل هبوط عمودي: {vertical_rate:.1f} م/ث",
                baseline_value="معدل الهبوط المعتاد: -3 إلى -12 م/ث",
                deviation_magnitude="انحراف عمودي حاد يفوق المعدلات الطبيعية",
                confidence_score=0.91,
                evidence_summary="رصد انخفاض حاد في الارتفاع خلال فترة زمنية قصيرة.",
                alternative_explanations=[
                    "إجراء هبوط اضطراري مشروع نتيجة انخفاض ضغط الكابينة.",
                    "خطأ مؤقت في قياس مقياس الضغط الجوي (Barometric Sensor Error).",
                    "خلل في تتابع رسائل ADS-B الواردة من المستقبل الأرضي.",
                ],
                non_inferrable_limitations=[
                    "لا يدل بحد ذاته على حادث؛ إجراءات السلامة الجوية تتضمن هبوطاً سريعاً مدروساً.",
                ],
                recommended_action="متابعة تواصل مركز الملاحة الجوية (ATC) وسجل نداء الطوارئ.",
            ))

        # 3. Severe Turn Rate Anomaly at Cruise
        turn_rate = abs(flight.get("turn_rate_deg_per_sec", 0.0))
        speed_mps = flight.get("ground_speed_mps", 0.0)
        if turn_rate > 6.0 and speed_mps > 100.0:
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-air-turn-{icao24}",
                target_type="aircraft",
                target_identifier=f_ident,
                anomaly_category="turn_rate_anomaly",
                severity="medium",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"معدل دوران حاد: {turn_rate:.1f} درجات/ثانية عند سرعة {speed_mps:.0f} م/ث",
                baseline_value="معدل الدوران القياسي للطائرات التجارية: 1.5 - 3 درجات/ثانية",
                deviation_magnitude="دوران زاوي يتجاوز منحنى المناورة الآمنة القياسي",
                confidence_score=0.83,
                evidence_summary="تغير زاوية الاتجاه بمعدل تسارع جانبي غير اعتيادي.",
                alternative_explanations=[
                    "مناورة تجنب اصطدام جوي بتوجيه من نظام TCAS.",
                    "تجنب مفاجئ لخلايا ركامية رعدية عنيفة (Severe Weather Avoidance).",
                    "انحراف في معالجة إشارة اتجاه البوصلة الجيروسكوبية.",
                ],
                non_inferrable_limitations=[
                    "لا يعتبر دليلاً على خروج الطائرة عن السيطرة دون بيانات الصندوق الأسود وأجهزة القياس.",
                ],
                recommended_action="مقارنة المسار بخرائط الطقس الراداري وإرشادات TCAS الصادرة.",
            ))

        # 4. Route Corridor Deviation
        route_dev_km = flight.get("route_deviation_km", 0.0)
        if route_dev_km > 30.0:
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-air-dev-{icao24}",
                target_type="aircraft",
                target_identifier=f_ident,
                anomaly_category="route_deviation",
                severity="low",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"انحراف عن الممر المعتمد: {route_dev_km:.1f} كم",
                baseline_value="المسار الجوي المخطط وفق ممرات ATS الدولية",
                deviation_magnitude=f"انزياح جانبي {route_dev_km:.1f} كم",
                confidence_score=0.76,
                evidence_summary="خروج مسار الطائرة عن محور الممر الجوي الدولي المعتمد.",
                alternative_explanations=[
                    "توجيه ملاحي بديل من المراقبة الجوية لتقليل الازدحام (Radar Vectoring).",
                    "التفاف حول مناطق مطبات جوية أو اضطرابات مناخية.",
                ],
                non_inferrable_limitations=[
                    "انحراف المسار أمر روتيني في إدارة الأجواء ولا يعني خطأ ملاحياً فادحاً.",
                ],
                recommended_action="التحقق من خطة الطيران وتحديثات تحويل المسارات الصادرة من ATC.",
            ))

        return anomalies

    # -------------------------------------------------------------------------
    # Land Transport & Logistics Intelligence
    # -------------------------------------------------------------------------
    def evaluate_land_logistics(self, trip: Dict[str, Any]) -> Optional[MobilityAnomaly]:
        """Backward-compatible single anomaly for land logistics."""
        anomalies = self.evaluate_land_logistics_anomalies(trip)
        return anomalies[0] if anomalies else None

    def evaluate_land_logistics_anomalies(self, trip: Dict[str, Any]) -> List[MobilityAnomaly]:
        """Detects dwell time spikes, choke-point congestions, and freight corridor drift."""
        anomalies: List[MobilityAnomaly] = []
        target_id = trip.get("vehicle_id", trip.get("node_id", "TRK-UNKNOWN"))
        lon = trip.get("longitude", 0.0)
        lat = trip.get("latitude", 0.0)
        now_iso = trip.get("timestamp_utc", datetime.datetime.now(datetime.timezone.utc).isoformat())

        # 1. Excessive Dwell Time at Logistics Terminal / Crossing
        dwell_hrs = trip.get("dwell_time_hours", 0.0)
        max_dwell = trip.get("threshold_dwell_hours", 6.0)
        if dwell_hrs > max_dwell:
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-land-dwl-{target_id}",
                target_type="truck_vehicle",
                target_identifier=str(target_id),
                anomaly_category="excessive_dwell",
                severity="medium" if dwell_hrs < 18.0 else "high",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"زمن توقف / ركود: {dwell_hrs:.1f} ساعة",
                baseline_value=f"الحد الأقصى المعتاد لزمن الشحن والتفريغ: {max_dwell:.1f} ساعة",
                deviation_magnitude=f"تجاوز زمن الانتظار بـ {dwell_hrs - max_dwell:.1f} ساعة",
                confidence_score=0.86,
                evidence_summary="توقف مفرط للمركبة أو الشحنة في النقطة اللوجستية متجاوزاً الدورة التشغيلية.",
                alternative_explanations=[
                    "تأخر إجراءات الفسح الجمركي أو مطابقة الوثائق الرسمية.",
                    "انتظار أوقات تفريغ مجدولة لدى المستودع المستلم.",
                    "فترة راحة إلزامية لسائق الشاحنة بموجب اشتراطات السلامة المهنية.",
                ],
                non_inferrable_limitations=[
                    "لا يدل التوقف على عطل بالشحنة أو مخالفة لنظام النقل.",
                ],
                recommended_action="التواصل مع مركز إدارة الأسطول والتحقق من منصة التخليص اللوجستي.",
            ))

        # 2. Freight Choke Point Congestion
        choke_delay_mins = trip.get("choke_point_delay_minutes", 0.0)
        congestion_idx = trip.get("congestion_index", 0.0)
        if choke_delay_mins > 120.0 or congestion_idx > 0.85:
            anomalies.append(MobilityAnomaly(
                anomaly_id=f"ano-land-chk-{target_id}",
                target_type="logistics_node",
                target_identifier=f"ChokePoint: {trip.get('corridor_name', target_id)}",
                anomaly_category="choke_point",
                severity="high" if choke_delay_mins > 240 else "medium",
                coordinates=[lon, lat],
                timestamp_utc=now_iso,
                observed_value=f"تأخير مروي لوجستي: {choke_delay_mins:.0f} دقيقة (مؤشر الازدحام: {congestion_idx:.2f})",
                baseline_value="زمن العبور الحر للممر الشرياني: أقل من 30 دقيقة",
                deviation_magnitude="اختناق حاد في تدفق الشاحنات وسلاسل الإمداد",
                confidence_score=0.89,
                evidence_summary="تراكم طوابير الشاحنات وبطء شديد في معدل التدفق عبر الشريان التجاري.",
                alternative_explanations=[
                    "أعمال صيانة أو إغلاق مسارات هندسي مؤقت في الطريق الرئيسي.",
                    "تكدس ناتج عن ذروة موسمية في حركة الواردات والموانئ.",
                ],
                non_inferrable_limitations=[
                    "الاختناق ظاهرة سعة وبنية تحتية ولا يُعد دليلاً على خلل فردي في المركبات.",
                ],
                recommended_action="تفعيل مسارات شحن بديلة والتنسيق مع إدارة المرور لتخفيف الضغط.",
            ))

        return anomalies


class GlobalMobilityIntelligenceCenter:
    """Main facade for Aircraft, Maritime, and Land logistics mobility intelligence."""

    def __init__(self) -> None:
        self.anomaly_engine = KinematicAnomalyEngine()
        from .motion_analysis import (
            MotionAnomalyEngine,
            MotionAlertLedger,
            MotionObservation,
            MotionAlert,
            haversine_distance_m,
            initial_bearing_deg,
        )
        self.motion_engine = MotionAnomalyEngine()
        self.motion_ledger = MotionAlertLedger()
        self._haversine_distance_m = haversine_distance_m
        self._initial_bearing_deg = initial_bearing_deg

        from .connectors import OpenSkyFlightConnector, AISMaritimeConnector, SourcesHealthMonitor
        self.flight_connector = OpenSkyFlightConnector()
        self.vessel_connector = AISMaritimeConnector()
        self.health_monitor = SourcesHealthMonitor()

        from .spatial_cache import BoundedSpatialCache, SpatialGridIndex
        self.cache = BoundedSpatialCache(max_entries=2000, default_ttl_s=30.0)
        self.vessel_spatial_index = SpatialGridIndex(cell_size_deg=1.0)
        self.flight_spatial_index = SpatialGridIndex(cell_size_deg=1.0)

    def get_live_flights(
        self,
        bbox: Optional[List[float]] = None,
        icao24: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Queries active live aircraft transponder states with single-flight bounded caching."""
        key = f"live_flights_{bbox}_{icao24}"
        return self.cache.get_or_fetch(
            key,
            lambda: self.flight_connector.fetch_states(bbox=bbox, icao24=icao24),
            ttl_s=20.0,
            source="opensky_adsb",
        )

    def get_live_vessels(
        self,
        bbox: Optional[List[float]] = None,
        mmsi: Optional[str] = None,
        ship_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Queries active live maritime AIS vessel positions with single-flight bounded caching."""
        key = f"live_vessels_{bbox}_{mmsi}_{ship_type}"
        return self.cache.get_or_fetch(
            key,
            lambda: self.vessel_connector.fetch_vessels(bbox=bbox, mmsi=mmsi, ship_type=ship_type),
            ttl_s=60.0,
            source="marine_ais",
        )

    def get_vessel_track(self, identifier: str) -> Dict[str, Any]:
        """Returns historical trajectory trail for a vessel by MMSI, IMO, or name."""
        key = f"vessel_track_{identifier}"
        return self.cache.get_or_fetch(
            key,
            lambda: self.vessel_connector.fetch_vessel_track(identifier),
            ttl_s=120.0,
            source="marine_ais",
        )

    def get_flight_track(self, identifier: str) -> Dict[str, Any]:
        """Returns historical trajectory trail for a flight by callsign or icao24."""
        key = f"flight_track_{identifier}"
        return self.cache.get_or_fetch(
            key,
            lambda: self.flight_connector.fetch_flight_track(identifier),
            ttl_s=60.0,
            source="opensky_adsb",
        )

    def get_sources_health(self) -> Dict[str, Any]:
        """Returns diagnostic health across all geospatial connectors."""
        return self.health_monitor.get_all_sources_health()

    def reconstruct_observations(
        self,
        entity: Dict[str, Any],
        entity_type: str,
    ) -> List[Any]:
        """Reconstructs a sequence of MotionObservation points from entity telemetry and trajectory."""
        from .motion_analysis import MotionObservation
        e_id = str(entity.get("icao24") or entity.get("callsign") or entity.get("mmsi") or entity.get("name") or "UNKNOWN")
        curr_lon = float(entity.get("lon") if entity.get("lon") is not None else entity.get("longitude", 0.0))
        curr_lat = float(entity.get("lat") if entity.get("lat") is not None else entity.get("latitude", 0.0))

        # Parse current timestamp
        ts_raw = entity.get("last_contact_utc") or entity.get("last_update_utc") or entity.get("observed_at")
        curr_epoch = datetime.datetime.now(datetime.timezone.utc).timestamp()
        if isinstance(ts_raw, str) and ts_raw.strip():
            try:
                curr_epoch = datetime.datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).timestamp()
            except Exception:
                pass

        spd = entity.get("speed_knots")
        if spd is None and entity.get("speed_meters_per_second") is not None:
            spd = float(entity["speed_meters_per_second"]) * 1.94384
        elif spd is None and entity.get("speed") is not None:
            spd = float(entity["speed"])

        hdg = entity.get("heading_degrees") if entity.get("heading_degrees") is not None else entity.get("course_degrees")
        if hdg is None:
            hdg = entity.get("heading") if entity.get("heading") is not None else entity.get("course")

        alt = entity.get("altitude_meters") if entity.get("altitude_meters") is not None else entity.get("altitude_m")
        vr = entity.get("vertical_rate_mps")

        raw_traj = entity.get("trajectory") or entity.get("trajectory_coords") or []
        observations: List[MotionObservation] = []

        if raw_traj and len(raw_traj) > 1:
            speed_kts = float(spd) if spd is not None and spd > 1.0 else (400.0 if entity_type == "aircraft" else 14.0)
            speed_mps = speed_kts * 0.514444

            pts_rev = list(reversed(raw_traj))
            accum_t = curr_epoch
            t_stamps = [curr_epoch]

            for k in range(len(pts_rev) - 1):
                p_now = pts_rev[k]
                p_prior = pts_rev[k + 1]
                dist = self._haversine_distance_m(p_now[1], p_now[0], p_prior[1], p_prior[0])
                dt = max(2.0, dist / max(1.0, speed_mps))
                accum_t -= dt
                t_stamps.append(accum_t)

            t_stamps.reverse()
            for idx, pt in enumerate(raw_traj):
                pt_lon = float(pt[0])
                pt_lat = float(pt[1])
                pt_alt = float(pt[2]) if len(pt) >= 3 else alt
                pt_t = t_stamps[idx]

                if idx < len(raw_traj) - 1:
                    next_pt = raw_traj[idx + 1]
                    calc_hdg = self._initial_bearing_deg(pt_lat, pt_lon, next_pt[1], next_pt[0])
                else:
                    calc_hdg = float(hdg) if hdg is not None else None

                observations.append(
                    MotionObservation(
                        entity_id=e_id,
                        timestamp=pt_t,
                        latitude=pt_lat,
                        longitude=pt_lon,
                        speed=spd,
                        heading=calc_hdg,
                        altitude_m=pt_alt,
                        vertical_rate_mps=vr,
                    )
                )
        else:
            observations.append(
                MotionObservation(
                    entity_id=e_id,
                    timestamp=curr_epoch,
                    latitude=curr_lat,
                    longitude=curr_lon,
                    speed=spd,
                    heading=float(hdg) if hdg is not None else None,
                    altitude_m=alt,
                    vertical_rate_mps=vr,
                )
            )

        return observations

    def analyze_entity_motion(
        self,
        entity: Dict[str, Any],
        entity_type: str,
        current_time_epoch: Optional[float] = None,
    ) -> List[Any]:
        """Reconstructs observations and analyzes kinematic movement rules, storing in ledger."""
        observations = self.reconstruct_observations(entity, entity_type)
        e_id = observations[-1].entity_id if observations else str(entity.get("icao24") or entity.get("mmsi") or "UNKNOWN")
        alerts = self.motion_engine.evaluate_trajectory(
            entity_id=e_id,
            entity_type=entity_type,
            observations=observations,
            current_time_epoch=current_time_epoch,
        )
        self.motion_ledger.record_alerts(alerts)
        return alerts

    def get_motion_alerts(
        self,
        category: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Queries stored motion alerts from the ledger."""
        alerts = self.motion_ledger.get_alerts(
            category=category,
            severity=severity,
            status=status,
            entity_id=entity_id,
            entity_type=entity_type,
            limit=limit,
        )
        return [a.to_dict() for a in alerts]

    def get_motion_kpis(self) -> Dict[str, Any]:
        """Executive KPI stats for motion alerts."""
        return self.motion_ledger.get_kpis()

    def review_motion_alert(
        self,
        alert_id: str,
        new_status: str,
        notes: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Updates review status of an alert."""
        updated = self.motion_ledger.update_review_status(alert_id, new_status, notes)
        return updated.to_dict() if updated else None

    def get_mobility_summary(
        self,
        flights: Optional[List[Dict[str, Any]]] = None,
        vessels: Optional[List[Dict[str, Any]]] = None,
        land_trips: Optional[List[Dict[str, Any]]] = None,
        bbox: Optional[List[float]] = None,
    ) -> Dict[str, Any]:
        is_custom_call = (flights is not None or vessels is not None or land_trips is not None)
        cache_key = f"mobility_summary_{bbox}"
        if not is_custom_call:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        if flights is None:
            flights = self.flight_connector.fetch_states(bbox=bbox)
        if vessels is None:
            vessels = self.vessel_connector.fetch_vessels(bbox=bbox)
        land_trips = land_trips if land_trips is not None else []
        anomalies: List[MobilityAnomaly] = []

        # Viewport BBox culling if bbox provided
        if bbox and len(bbox) == 4:
            min_lon, min_lat, max_lon, max_lat = bbox
            self.flight_spatial_index.build_from_list(flights, lat_key="latitude", lon_key="longitude")
            flights = self.flight_spatial_index.query_bbox(min_lon, min_lat, max_lon, max_lat)

            self.vessel_spatial_index.build_from_list(vessels, lat_key="latitude", lon_key="longitude")
            vessels = self.vessel_spatial_index.query_bbox(min_lon, min_lat, max_lon, max_lat)

        # 1. Evaluate flights (viewport-constrained or capped to representative cohort for global overview)
        eval_flights = flights if (bbox or len(flights) <= 100) else flights[:100]
        for f in eval_flights:
            ano_list = self.anomaly_engine.evaluate_aircraft_anomalies(f)
            anomalies.extend(ano_list)
            self.analyze_entity_motion(f, "aircraft")

        # 2. Evaluate vessels individual
        for v in vessels:
            ano_list = self.anomaly_engine.evaluate_vessel_anomalies(v)
            anomalies.extend(ano_list)
            self.analyze_entity_motion(v, "vessel")

        # 3. Evaluate vessel pairwise rendezvous using SpatialGridIndex (O(N) instead of O(N^2))
        if len(vessels) >= 2:
            self.vessel_spatial_index.build_from_list(vessels, lat_key="latitude", lon_key="longitude")
            nearby_pairs = self.vessel_spatial_index.find_nearby_pairs(max_distance_km=0.5)
            for v1, v2, _d in nearby_pairs:
                rndz = self.anomaly_engine.evaluate_vessel_rendezvous(v1, v2)
                if rndz:
                    anomalies.append(rndz)

        # 4. Evaluate land logistics
        for lt in land_trips:
            ano_list = self.anomaly_engine.evaluate_land_logistics_anomalies(lt)
            anomalies.extend(ano_list)

        summary = {
            "aircraft_count": len(flights),
            "vessels_count": len(vessels),
            "land_trips_count": len(land_trips),
            "anomalies_detected": len(anomalies),
            "flights": eval_flights,
            "vessels": vessels,
            "motion_alerts": self.get_motion_alerts(limit=50),
            "motion_kpis": self.get_motion_kpis(),
            "anomalies": [
                {
                    "id": a.anomaly_id,
                    "target": a.target_identifier,
                    "target_type": a.target_type,
                    "category": a.anomaly_category,
                    "severity": a.severity,
                    "coordinates": a.coordinates,
                    "confidence": a.confidence_score,
                    "summary": a.evidence_summary,
                    "alternatives": a.alternative_explanations,
                    "recommended_action": a.recommended_action,
                }
                for a in anomalies
            ],
            "disclaimer": (
                "بيانات الحركة والنقل مجمعة من مصادر رصد مفتوحة ومرخصة؛ التنبيهات "
                "الحركية مؤشرات إحصائية تتطلب التحقق التشغيلي ولا تمثل اتهامات قانونية."
            ),
        }

        if not is_custom_call:
            self.cache.put(cache_key, summary, ttl_s=20.0, source="mobility_aggregator")

        return summary
