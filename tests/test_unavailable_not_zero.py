import unittest

from district_agent.server import _report_facts, _template_answer


def _ind(label, count, share):
    radii = {r: share for r in ("300", "500", "800")}
    return {"label": label, "mapped_count": count, "share_of_area_within_800m": share, "share_by_radius_m": radii}


class UnavailableNotZeroTests(unittest.TestCase):
    """An indicator with no mapped feature is unavailable (null), never a measured 0%."""

    def setUp(self):
        self.facts = _report_facts({"indicators": {
            "health": _ind("الصحة", 0, None),
            "food": _ind("الغذاء", 12, 64.0),
        }})

    def test_null_share_survives_fact_extraction(self):
        health = self.facts["indicators"]["health"]
        self.assertIsNone(health["share_of_area_within_800m"])
        self.assertEqual(health["share_by_radius_m"], {"300": None, "500": None, "800": None})

    def test_badge_is_insufficient_data_not_failure(self):
        health = next(b for b in self.facts["badges"] if b["label"] == "صحة قريبة")
        self.assertEqual(health["tier"], "insufficient_data")

    def test_answer_never_reports_unavailable_as_zero_percent(self):
        answer = _template_answer(self.facts, "lowest")
        self.assertNotIn("الصحة 0", answer)
        self.assertIn("الغذاء", answer)

    def test_all_unavailable_says_no_measured_indicator(self):
        facts = _report_facts({"indicators": {"health": _ind("الصحة", 0, None)}})
        self.assertEqual(_template_answer(facts, "lowest"), "لا توجد مؤشرات مقاسة في التقرير.")


if __name__ == "__main__":
    unittest.main()
