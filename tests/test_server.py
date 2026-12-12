import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from district_agent.server import (
    ApiError, Platform, RateLimiter, TTLCache, grounded, make_server,
)

UA = "DistrictIntelligence/test (contact: test@example.com)"
POLYGON = {"type": "Polygon", "coordinates": [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]]}


class FakeUpstream:
    def __init__(self):
        self.calls = []
        self.ollama_reply = None

    def __call__(self, method, url, body, headers, timeout):
        self.calls.append((method, url, body, headers))
        if "nominatim" in url and "/search" in url:
            return json.dumps([
                {"osm_type": "relation", "osm_id": 42, "display_name": "Al Olaya, Riyadh", "name": "Al Olaya",
                 "category": "boundary", "type": "administrative", "geojson": POLYGON},
                {"osm_type": "node", "osm_id": 7, "display_name": "A point", "geojson": {"type": "Point", "coordinates": [0, 0]}},
            ]).encode()
        if "nominatim" in url and "/reverse" in url:
            return json.dumps({"osm_type": "way", "osm_id": 9, "display_name": "Block", "geojson": POLYGON}).encode()
        if "overpass" in url:
            return json.dumps({"osm3s": {"timestamp_osm_base": "2026-10-01T00:00:00Z"}, "elements": [
                {"type": "node", "id": 1, "lat": 0.005, "lon": 0.005, "tags": {"amenity": "pharmacy", "name": "P", "phone": "123"}},
            ]}).encode()
        if "earth-search" in url:
            return json.dumps({"features": [
                {"id": "S2A_1", "properties": {"datetime": "2026-09-01T10:00:00Z", "eo:cloud_cover": 3.2, "platform": "sentinel-2a"},
                 "assets": {"thumbnail": {"href": "https://sentinel-cogs.s3.us-west-2.amazonaws.com/x/thumb.jpg"}}},
                {"id": "S2B_2", "properties": {"datetime": "2026-08-01T10:00:00Z"},
                 "assets": {"thumbnail": {"href": "https://evil.example/thumb.jpg"}}},
            ]}).encode()
        if "/api/chat" in url:
            if self.ollama_reply is None:
                raise ApiError(502, "upstream unreachable")
            return json.dumps({"message": {"content": self.ollama_reply}}).encode()
        raise AssertionError(url)


def platform(fetch=None, **kw):
    return Platform(fetch=fetch or FakeUpstream(), cache=TTLCache(":memory:"),
                    limiter=RateLimiter(per_minute=kw.pop("per_minute", 1000), sleep=lambda s: None),
                    user_agent=kw.pop("user_agent", UA), **kw)


REPORT = {"place": "Al Olaya", "area_km2": 1.234, "indicators": {
    "health": {"label": "الصحة", "mapped_count": 12, "share_of_area_within_800m": 87.5},
    "parks": {"label": "الحدائق", "mapped_count": 2, "share_of_area_within_800m": 40.0},
}}


class PlatformTests(unittest.TestCase):
    def test_search_filters_to_areas_and_sends_user_agent(self):
        fake = FakeUpstream()
        rows = platform(fake).search("  Al Olaya Riyadh ")
        self.assertEqual([r["osm_id"] for r in rows], [42])
        self.assertEqual(fake.calls[0][3]["User-Agent"], UA)

    def test_search_is_cached(self):
        fake = FakeUpstream()
        p = platform(fake)
        p.search("Olaya")
        p.search("Olaya")
        self.assertEqual(len(fake.calls), 1)

    def test_missing_contact_user_agent_refused(self):
        with self.assertRaises(ApiError) as ctx:
            platform(user_agent="").search("Olaya")
        self.assertEqual(ctx.exception.status, 503)

    def test_search_validation(self):
        p = platform()
        for bad in ["", "a", "x" * 201, "bad\x00q", 5]:
            with self.assertRaises(ApiError):
                p.search(bad)

    def test_reverse_validation(self):
        p = platform()
        self.assertEqual(p.reverse("0.005", "0.005")["osm_id"], 9)
        for lat, lon in [("91", "0"), ("0", "181"), ("nan", "0"), ("inf", "0"), (None, "0"), ("x", "0")]:
            with self.assertRaises(ApiError):
                p.reverse(lat, lon)

    def test_reverse_reduces_coordinate_precision_before_geocoder_request(self):
        fake = FakeUpstream()
        platform(fake).reverse("24.713987", "46.675321")
        query = parse_qs(urlparse(fake.calls[0][1]).query)
        self.assertEqual(query["lat"], ["24.7140"])
        self.assertEqual(query["lon"], ["46.6753"])

    def test_evidence_validates_and_strips_tags(self):
        fake = FakeUpstream()
        result = platform(fake).evidence({"osm_type": "relation", "osm_id": 42})
        self.assertIn(b"rel%2842%29%3Bmap_to_area", fake.calls[0][2])
        self.assertEqual(result["elements"][0]["tags"], {"amenity": "pharmacy", "name": "P"})
        for bad in [{"osm_type": "node", "osm_id": 1}, {"osm_type": "way", "osm_id": -1},
                    {"osm_type": "way", "osm_id": "1"}, {"osm_type": "way", "osm_id": True},
                    {"osm_type": "way", "osm_id": 10**12}]:
            with self.assertRaises(ApiError):
                platform().evidence(bad)

    def test_scenes_trims_and_allowlists_thumbnails(self):
        fake = FakeUpstream()
        result = platform(fake).scenes({"bbox": [46.6, 24.6, 46.7, 24.7], "days": 90, "max_cloud": 10})
        body = json.loads(fake.calls[0][2])
        self.assertEqual(body["query"], {"eo:cloud_cover": {"lte": 10.0}})
        self.assertEqual(result["scenes"][0]["thumbnail"], "https://sentinel-cogs.s3.us-west-2.amazonaws.com/x/thumb.jpg")
        self.assertIsNone(result["scenes"][1]["thumbnail"])

    def test_scenes_rejects_bad_bbox(self):
        for bbox in [None, [1, 2, 3], [10, 10, 5, 12], [0, 0, 5, 5], [0, 95, 1, 96], ["a", 0, 1, 1]]:
            with self.assertRaises(ApiError):
                platform().scenes({"bbox": bbox})
        with self.assertRaises(ApiError):
            platform().scenes({"bbox": [0, 0, 0.1, 0.1], "days": 5000})

    def test_ask_policy_declines_before_model(self):
        fake = FakeUpstream()
        out = platform(fake).ask({"request": "هل هذا الحي آمن؟", "report": REPORT})
        self.assertEqual(out["action"], "decline")
        self.assertEqual(out["source"], "policy")
        self.assertFalse(fake.calls)

    def test_ask_needs_report(self):
        out = platform().ask({"request": "اشرح نتائج الحي"})
        self.assertEqual(out["rule"], "needs_assessment")

    def test_ask_template_when_model_unavailable(self):
        out = platform().ask({"request": "اشرح نتائج الحي", "report": REPORT})
        self.assertEqual(out["source"], "deterministic_template")
        self.assertEqual(out["grounding"], "model_unavailable")
        self.assertIn("87.5%", out["answer"])
        self.assertTrue(out["answer"].startswith("أقل تغطية مقاسة: الحدائق"))
        self.assertIn("غير منشورة", out["answer"])

    def test_ask_accepts_grounded_narration(self):
        fake = FakeUpstream()
        fake.ollama_reply = "<think>x</think>تغطية الصحة 87.5% ضمن 800 م، مع 12 معلماً مسجلاً."
        out = platform(fake).ask({"request": "اشرح نتائج الحي", "report": REPORT})
        self.assertEqual(out["grounding"], "passed")
        self.assertNotIn("think", out["answer"])

    def test_ask_rejects_invented_numbers(self):
        fake = FakeUpstream()
        fake.ollama_reply = "درجة الحي 92 من 100."
        out = platform(fake).ask({"request": "اشرح نتائج الحي", "report": REPORT})
        self.assertEqual(out["grounding"], "rejected_ungrounded_numbers")
        self.assertEqual(out["source"], "deterministic_template")

    def test_ask_ignores_client_supplied_overall_score(self):
        fake = FakeUpstream()
        fake.ollama_reply = "الدرجة 75."
        out = platform(fake).ask({"request": "اشرح نتائج الحي", "report": {**REPORT, "overall_score": 75}})
        self.assertEqual(out["grounding"], "rejected_ungrounded_numbers")

    def test_template_skips_unmeasured_indicators(self):
        report = {"indicators": {"x": {"label": "س", "mapped_count": 0, "share_of_area_within_800m": None}}}
        out = platform().ask({"request": "اشرح نتائج الحي", "report": report})
        self.assertEqual(out["answer"], "لا توجد مؤشرات مقاسة في التقرير.")

    def test_grounding_handles_arabic_digits(self):
        facts = {"indicators": {"h": {"share_of_area_within_800m": 87.5}}}
        self.assertTrue(grounded("التغطية ٨٧٫٥٪", facts))
        self.assertFalse(grounded("التغطية ٩٠٪", facts))

    def test_grounding_does_not_strip_integer_zeros(self):
        facts = {"indicators": {"h": {"mapped_count": 1, "share_of_area_within_800m": 5}}}
        self.assertFalse(grounded("100 مستشفى", facts))
        self.assertFalse(grounded("10%", facts))
        self.assertTrue(grounded("5.0% و 1", facts))

    def test_upstream_error_payloads_not_cached(self):
        calls = []

        def busy(method, url, body, headers, timeout):
            calls.append(url)
            return json.dumps({"elements": [], "remark": "runtime error: Query timed out"}).encode()

        p = platform(busy)
        for _ in range(2):
            with self.assertRaises(ApiError):
                p.evidence({"osm_type": "way", "osm_id": 5})
        self.assertEqual(len(calls), 2)

    def test_scenes_tolerates_malformed_stac(self):
        def odd(method, url, body, headers, timeout):
            return json.dumps({"features": ["x", {"assets": {"thumbnail": {"href": 5}}, "properties": []}]}).encode()

        out = platform(odd).scenes({"bbox": [0, 0, 0.1, 0.1]})
        self.assertEqual(len(out["scenes"]), 1)
        self.assertIsNone(out["scenes"][0]["thumbnail"])

    def test_pacing_sleeps_outside_lock(self):
        now, slept = [0.0], []
        limiter = RateLimiter(clock=lambda: now[0], sleep=lambda s: (slept.append(s), self.assertFalse(limiter._lock.locked())))
        limiter.pace("n", 1.0)
        limiter.pace("n", 1.0)
        limiter.pace("n", 1.0)
        self.assertEqual(slept, [1.0, 2.0])

    def test_static_blocks_traversal_and_hidden_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "web"
            root.mkdir()
            (root / "index.html").write_text("<h1>ok</h1>")
            (root / ".secret.js").write_text("x")
            (root / "notes.txt").write_text("x")
            (Path(tmp) / "outside.js").write_text("x")
            p = platform(web_root=root)
            self.assertEqual(p.static("/")[0], b"<h1>ok</h1>")
            for bad in ["/../outside.js", "/.secret.js", "/notes.txt", "/missing.js", "/%2e%2e/outside.js", "/a\\b.js"]:
                with self.assertRaises(ApiError):
                    p.static(bad)

    def test_rate_limiter_window(self):
        now = [0.0]
        limiter = RateLimiter(per_minute=2, clock=lambda: now[0])
        self.assertTrue(limiter.allow("a"))
        self.assertTrue(limiter.allow("a"))
        self.assertFalse(limiter.allow("a"))
        self.assertTrue(limiter.allow("b"))
        now[0] = 61
        self.assertTrue(limiter.allow("a"))

    def test_upstream_pacing(self):
        now, slept = [10.0], []
        limiter = RateLimiter(clock=lambda: now[0], sleep=slept.append)
        limiter.pace("nominatim", 1.1)
        limiter.pace("nominatim", 1.1)
        self.assertAlmostEqual(slept[0], 1.1)

    def test_invalid_upstream_json_not_cached(self):
        calls = []

        def broken(*args):
            calls.append(1)
            return b"<html>busy</html>"

        p = platform(broken)
        for _ in range(2):
            with self.assertRaises(ApiError):
                p.search("Olaya")
        self.assertEqual(len(calls), 2)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = FakeUpstream()
        cls.server = make_server(platform(cls.fake, per_minute=100), port=0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        conn.request(method, path, body=body, headers={"Host": f"localhost:{self.port}", **(headers or {})})
        res = conn.getresponse()
        data = res.read()
        conn.close()
        return res, data

    def test_health_and_security_headers(self):
        res, data = self.request("GET", "/api/health")
        self.assertEqual(res.status, 200)
        self.assertTrue(json.loads(data)["ok"])
        csp = res.getheader("Content-Security-Policy")
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("'unsafe-inline'", csp)
        self.assertNotIn("'unsafe-eval'", csp)
        self.assertEqual(res.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.getheader("X-Frame-Options"), "DENY")
        self.assertEqual(res.getheader("Server"), "DistrictIntelligence")

    def test_serves_web_and_rubric(self):
        res, data = self.request("GET", "/")
        self.assertEqual(res.status, 200)
        self.assertIn(b"<html", data)
        res, data = self.request("GET", "/rubric.json")
        self.assertEqual(json.loads(data)["version"], "global-v0.2")

    def test_dns_rebinding_host_refused(self):
        res, _ = self.request("GET", "/api/health", headers={"Host": "attacker.example"})
        self.assertEqual(res.status, 403)

    def test_ipv6_loopback_host_allowed(self):
        res, _ = self.request("GET", "/api/health", headers={"Host": f"[::1]:{self.port}"})
        self.assertEqual(res.status, 200)

    def test_search_endpoint(self):
        res, data = self.request("GET", "/api/search?q=Olaya")
        self.assertEqual(res.status, 200)
        self.assertEqual(json.loads(data)["results"][0]["name"], "Al Olaya")
        res, data = self.request("GET", "/api/search?q=x")
        self.assertEqual(res.status, 400)

    def test_post_requires_json_and_size_limit(self):
        res, _ = self.request("POST", "/api/ask", body=b"request=x", headers={"Content-Type": "text/plain"})
        self.assertEqual(res.status, 415)
        res, _ = self.request("POST", "/api/ask", body=b"x" * 20000, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 413)
        res, _ = self.request("POST", "/api/ask", body=b"{bad", headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 400)
        res, _ = self.request("POST", "/api/ask", body=b"[1]", headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 400)

    def test_cross_origin_post_refused(self):
        body = json.dumps({"request": "اشرح", "report": REPORT}).encode()
        res, _ = self.request("POST", "/api/ask", body=body,
                              headers={"Content-Type": "application/json", "Origin": "https://evil.example"})
        self.assertEqual(res.status, 403)

    def test_ask_endpoint(self):
        body = json.dumps({"request": "اشرح نتائج الحي", "report": REPORT}).encode()
        res, data = self.request("POST", "/api/ask", body=body, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        self.assertEqual(json.loads(data)["source"], "deterministic_template")

    def test_cross_site_api_refused_and_static_never_rate_limited(self):
        res, _ = self.request("GET", "/api/search?q=Olaya", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(res.status, 403)
        for _ in range(60):
            res, _ = self.request("GET", "/index.html")
        self.assertEqual(res.status, 200)

    def test_unknown_api_is_json_404(self):
        res, data = self.request("GET", "/api/nope")
        self.assertEqual(res.status, 404)
        self.assertEqual(json.loads(data), {"error": "not found"})

    def test_mobility_endpoints(self):
        res, data = self.request("GET", "/api/mobility/summary")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertIn("aircraft_count", body)
        self.assertIn("disclaimer", body)

        payload = json.dumps({"flights": [], "vessels": []}).encode()
        res, data = self.request("POST", "/api/mobility/evaluate", body=payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertEqual(body["aircraft_count"], 0)

    def test_mobility_motion_alerts_endpoints(self):
        # 1. GET /api/mobility/motion_alerts
        res, data = self.request("GET", "/api/mobility/motion_alerts")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertIn("alerts", body)
        self.assertIn("kpis", body)
        self.assertIn("disclaimer", body)

        # 2. POST /api/mobility/motion_alerts/analyze
        now_epoch = 1770000000.0
        analyze_payload = json.dumps({
            "entity_id": "TEST_ALERT_AIR",
            "entity_type": "aircraft",
            "observations": [
                {"timestamp": now_epoch, "lat": 24.0, "lon": 46.0, "speed": 400.0, "heading": 90.0},
                {"timestamp": now_epoch + 60, "lat": 24.1, "lon": 46.2, "speed": 400.0, "heading": 220.0},
            ]
        }).encode()
        res, data = self.request("POST", "/api/mobility/motion_alerts/analyze", body=analyze_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        ana_body = json.loads(data)
        self.assertGreaterEqual(len(ana_body["alerts"]), 1)
        alert_id = ana_body["alerts"][0]["alert_id"]

        # 3. POST /api/mobility/motion_alerts/review
        review_payload = json.dumps({
            "alert_id": alert_id,
            "status": "verified",
            "notes": "تمت مراجعة انحراف المسار الملاحي"
        }).encode()
        res, data = self.request("POST", "/api/mobility/motion_alerts/review", body=review_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        rev_body = json.loads(data)
        self.assertTrue(rev_body["ok"])
        self.assertEqual(rev_body["alert"]["review_status"], "verified")

    def test_satellite_passes_endpoint(self):
        res, data = self.request("GET", "/api/satellite/passes?lat=24.7&lon=46.6&days=3")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertEqual(body["lat"], 24.7)
        self.assertEqual(body["lon"], 46.6)
        self.assertGreaterEqual(len(body["predicted_passes"]), 1)

    def test_change_observer_endpoint(self):
        res, data = self.request("GET", "/api/change_observer/list?min_confidence=0.1")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertIn("observations", body)
        self.assertGreaterEqual(body["total_count"], 1)

    def test_urban_index_standards_and_scorecard_endpoints(self):
        res, data = self.request("GET", "/api/urban_index/standards")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertIn("badges", body)
        self.assertEqual(len(body["badges"]), 6)

        sc_payload = json.dumps({
            "district_id": "d1",
            "district_name": "حي الياسمين",
            "city": "الرياض",
            "country": "المملكة العربية السعودية",
            "raw_indicators": {"services": {"score": 85.0}},
        }).encode()
        res, data = self.request("POST", "/api/urban_index/scorecard", body=sc_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        sc_body = json.loads(data)
        self.assertEqual(sc_body["district_name"], "حي الياسمين")
        self.assertIn("rating_tier", sc_body)

    def test_urban_problems_endpoints(self):
        res, data = self.request("GET", "/api/urban_problems/domains")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertIn("domains", body)
        self.assertEqual(len(body["domains"]), 7)

        res, data = self.request("GET", "/api/urban_problems/sample?district_id=SAMPLE-01")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertIn("problems", body)
        self.assertIn("summary", body)
        self.assertGreater(body["total_problems"], 5)

        eval_payload = json.dumps({
            "district_id": "TEST-PRB-01",
            "district_name_ar": "حي الاختبار",
            "walkability_score": 35.0,
            "heat_island_intensity_c": 3.5,
        }).encode()
        res, data = self.request("POST", "/api/urban_problems/evaluate", body=eval_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertIn("problems", body)
        self.assertTrue(any(p["domain"] == "roads_mobility" for p in body["problems"]))

    def test_awards_endpoints(self):
        res, data = self.request("GET", "/api/awards/catalog")
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertEqual(body["total_badges"], 36)
        self.assertEqual(len(body["catalog"]), 36)

        eval_payload = json.dumps({
            "district_id": "D-AWARD-01",
            "district_name_ar": "حي الفلاح",
            "district_name_en": "Al-Falah",
            "city": "الرياض",
            "country": "المملكة العربية السعودية",
            "metrics": {"environment_score": 92.0, "mobility_score": 90.0},
            "completeness_pct": 92.0,
            "confidence_grade": "high",
        }).encode()
        res, data = self.request("POST", "/api/awards/evaluate", body=eval_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        body = json.loads(data)
        self.assertGreater(body["badges_earned_count"], 0)
        self.assertTrue(len(body["certificates"]) > 0)

        # Test certificate verification endpoint
        cert = body["certificates"][0]
        verify_payload = json.dumps(cert).encode()
        res, data = self.request("POST", "/api/awards/verify", body=verify_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        v_body = json.loads(data)
        self.assertTrue(v_body["is_valid"])
        self.assertEqual(v_body["status"], "VERIFIED_AUTHENTIC")

    def test_egie_endpoints(self):
        # 1. Timeline endpoint
        res, data = self.request("GET", "/api/egie/timeline?timestamp=2026-06-01T12:00:00Z")
        self.assertEqual(res.status, 200)
        t_body = json.loads(data)
        self.assertIn("query_timestamp_utc", t_body)
        self.assertGreater(t_body["total_entities"], 0)

        # 2. Correlate endpoint
        corr_payload = json.dumps({
            "target_id": "TGT-CORR-01",
            "target_name": "موقع رصد العليا",
            "target_coords": [24.7110, 46.6850],
            "target_timestamp_utc": "2026-10-14T01:00:00Z",
            "readings": [
                {
                    "modality": "optical",
                    "sensor_name": "Sentinel-2",
                    "lat": 24.7110,
                    "lon": 46.6850,
                    "assertion_score": 1.0,
                    "raw_confidence": 0.90
                },
                {
                    "modality": "sar_radar",
                    "sensor_name": "Sentinel-1",
                    "lat": 24.7110,
                    "lon": 46.6850,
                    "assertion_score": 1.0,
                    "raw_confidence": 0.92
                }
            ]
        }).encode()
        res, data = self.request("POST", "/api/egie/correlate", body=corr_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        c_body = json.loads(data)
        self.assertEqual(c_body["verdict"], "CORROBORATED_CONFIDENT")
        self.assertGreaterEqual(c_body["composite_confidence"], 0.70)

        # 3. R&D Lab Status endpoint
        res, data = self.request("GET", "/api/egie/rd/status")
        self.assertEqual(res.status, 200)
        rd_body = json.loads(data)
        self.assertIn("active_production_model", rd_body)
        self.assertIn("benchmarks", rd_body)

        # 4. R&D Experiment endpoint
        exp_payload = json.dumps({
            "hypothesis_title": "تقطير معالم الحركة الملاحية",
            "candidate_model_id": "MADAR-EGIE-PROD-v1.5-distilled",
            "benchmark_suite": "benchmark_kinematics_v1"
        }).encode()
        res, data = self.request("POST", "/api/egie/rd/experiment", body=exp_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        e_body = json.loads(data)
        self.assertEqual(e_body["decision"], "PROMOTED")

        # 5. R&D Rollback endpoint
        roll_payload = json.dumps({
            "target_model_id": "MADAR-EGIE-PROD-v1.4"
        }).encode()
        res, data = self.request("POST", "/api/egie/rd/rollback", body=roll_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        r_body = json.loads(data)
        self.assertEqual(r_body["status"], "SUCCESS")
        self.assertEqual(r_body["active_model"], "MADAR-EGIE-PROD-v1.4")

        # 6. Data Quality Summary endpoint
        res, data = self.request("GET", "/api/data_quality/summary")
        self.assertEqual(res.status, 200)
        dq_body = json.loads(data)
        self.assertEqual(dq_body["overall_status"], "operational")
        self.assertIn("quality_reports", dq_body)
        self.assertIn("aviation", dq_body["quality_reports"])

        # 7. Data Quality Sources endpoint
        res, data = self.request("GET", "/api/data_quality/sources")
        self.assertEqual(res.status, 200)
        src_body = json.loads(data)
        self.assertIsInstance(src_body["sources"], list)
        self.assertTrue(len(src_body["sources"]) >= 5)

        # 8. Data Quality Evaluate endpoint
        eval_payload = json.dumps({
            "source_id": "aircraft_adsb",
            "records": [
                {
                    "icao24": "7102b1", "callsign": "SVA1024", "origin_country": "Saudi Arabia",
                    "longitude": 46.71, "latitude": 24.73, "altitude_m": 7800,
                    "speed_kmh": 770, "heading_deg": 135, "squawk": "2041",
                    "transponder_status": "LIVE", "last_contact_utc": "2026-10-14T12:00:00Z"
                }
            ],
            "cadence": "live"
        }).encode()
        res, data = self.request("POST", "/api/data_quality/evaluate", body=eval_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        eval_body = json.loads(data)
        self.assertEqual(eval_body["source"], "aircraft_adsb")
        self.assertEqual(eval_body["total_records"], 1)
        self.assertTrue(eval_body["completeness"] > 0.5)

        # 9. District Sync Summary endpoint
        res, data = self.request("GET", "/api/district_sync/summary")
        self.assertEqual(res.status, 200)
        sync_sum = json.loads(data)
        self.assertIn("cities_breakdown", sync_sum)
        self.assertTrue(sync_sum["rule_d024_adherent"])

        # 10. District Sync Hierarchy endpoint
        res, data = self.request("GET", "/api/district_sync/hierarchy")
        self.assertEqual(res.status, 200)
        hier_body = json.loads(data)
        self.assertIn("countries", hier_body)
        self.assertIn("cities", hier_body)
        self.assertTrue(len(hier_body["cities"]) >= 5)

        # 11. District Sync Start & Step endpoint
        start_payload = json.dumps({"city_id": "riyadh"}).encode()
        res, data = self.request("POST", "/api/district_sync/start", body=start_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        job_data = json.loads(data)
        self.assertIn("job_id", job_data)
        self.assertEqual(job_data["area_id"], "riyadh")

        # 12. District Sync Jobs listing
        res, data = self.request("GET", "/api/district_sync/jobs")
        self.assertEqual(res.status, 200)
        jobs_body = json.loads(data)
        self.assertIn("jobs", jobs_body)
        self.assertTrue(len(jobs_body["jobs"]) >= 1)

        # 13. District Sync Districts list
        res, data = self.request("GET", "/api/district_sync/districts?city_id=riyadh")
        self.assertEqual(res.status, 200)
        dist_list = json.loads(data)
        self.assertIn("districts", dist_list)

        # 14. Imagery Neighborhood endpoint
        res, data = self.request("GET", "/api/imagery/neighborhood?district_id=riyadh-olaya")
        self.assertEqual(res.status, 200)
        img_body = json.loads(data)
        self.assertIn("selected_image", img_body)
        self.assertEqual(img_body["selected_image"]["neighborhood_id"], "riyadh-olaya")

        # 15. Imagery Search endpoint
        res, data = self.request("GET", "/api/imagery/search?bbox=46.66,24.68,46.70,24.72&max_cloud=20")
        self.assertEqual(res.status, 200)
        search_body = json.loads(data)
        self.assertIn("results", search_body)
        self.assertTrue(len(search_body["results"]) >= 1)

        # 16. Imagery Register endpoint
        reg_payload = json.dumps({
            "neighborhood_id": "test-suburb",
            "source_name": "Test Sentinel",
            "source_url": "https://example.com/test.jpg",
            "retrieved_at": "2026-10-14T12:00:00Z",
            "status": "available",
            "asset_type": "satellite",
            "attribution": "ESA Test",
        }).encode()
        res, data = self.request("POST", "/api/imagery/register", body=reg_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        reg_body = json.loads(data)
        self.assertEqual(reg_body["status"], "SUCCESS")

        # 17. Scientific Scoring Standards endpoint
        res, data = self.request("GET", "/api/scoring/standards")
        self.assertEqual(res.status, 200)
        standards_body = json.loads(data)
        self.assertEqual(standards_body["version"], "scientific-eval-v2.0")
        self.assertEqual(standards_body["publish_threshold_pct"], 50.0)
        self.assertEqual(len(standards_body["criteria"]), 6)
        self.assertTrue(len(standards_body["badges"]) >= 6)

        # 18. Scientific Scoring Evaluate endpoint
        eval_payload = json.dumps({
            "district_id": "test-eval-district",
            "district_name": "حي النموذج العلمي",
            "city": "الرياض",
            "area_km2": 4.5,
            "polygon_geometry": POLYGON,
            "raw_indicators": {
                "parks": {"mapped_count": 5, "share_within_300m": 80.0},
                "health": {"mapped_count": 6, "share_within_800m": 85.0},
                "education": {"mapped_count": 8, "share_within_800m": 90.0},
                "food": {"mapped_count": 12, "share_within_800m": 80.0},
                "transit": {"mapped_count": 10, "share_within_500m": 75.0},
            },
        }).encode()
        res, data = self.request("POST", "/api/scoring/evaluate", body=eval_payload, headers={"Content-Type": "application/json"})
        self.assertEqual(res.status, 200)
        eval_body = json.loads(data)
        self.assertTrue(eval_body["is_published"])
        self.assertIsInstance(eval_body["overall_score"], (int, float))
        self.assertTrue(len(eval_body["criteria"]) == 6)

        # 19. Scientific Scoring Unassessed Report endpoint
        res, data = self.request("GET", "/api/scoring/unassessed_report")
        self.assertEqual(res.status, 200)
        unassessed_body = json.loads(data)
        self.assertIn("total_catalog_districts", unassessed_body)
        self.assertIn("reasons_breakdown", unassessed_body)

        # 20. Scientific Scoring Districts list endpoint
        res, data = self.request("GET", "/api/scoring/districts")
        self.assertEqual(res.status, 200)
        districts_body = json.loads(data)
        # 21. Live Vessels endpoint
        res, data = self.request("GET", "/api/mobility/live_vessels")
        self.assertEqual(res.status, 200)
        vessels_body = json.loads(data)
        self.assertIn("vessels", vessels_body)
        self.assertTrue(len(vessels_body["vessels"]) >= 5)
        first_v = vessels_body["vessels"][0]
        self.assertIn("mmsi", first_v)
        self.assertIn("vessel_name", first_v)
        self.assertIn("destination_inferred_from_location", first_v)
        self.assertFalse(first_v["destination_inferred_from_location"])

        # 22. Vessel Track endpoint
        res, data = self.request("GET", "/api/mobility/vessel_track?mmsi=403112001")
        self.assertEqual(res.status, 200)
        track_body = json.loads(data)
        self.assertTrue(track_body["found"])
        self.assertEqual(track_body["vessel_name"], "BAHRI ABHA")
        self.assertFalse(track_body["destination_inferred_from_location"])
        self.assertTrue(len(track_body["trajectory"]) >= 2)


class BindTests(unittest.TestCase):
    def test_refuses_public_bind(self):
        from district_agent.server import main
        with self.assertRaises(SystemExit):
            main(["--host", "0.0.0.0"])


if __name__ == "__main__":
    unittest.main()
