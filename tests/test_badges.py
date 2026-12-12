import json
import unittest
from pathlib import Path

from district_agent.badges import badge_summary, compute_badges, load_standard

CASES = json.loads((Path(__file__).resolve().parents[1] / "data/evaluation/badge_cases_v1.json").read_text(encoding="utf-8"))


class BadgeCaseTests(unittest.TestCase):
    def test_every_case(self):
        standard = load_standard()
        for case in CASES["cases"]:
            with self.subTest(case=case["id"]):
                badges = {b["id"]: b for b in compute_badges(case["indicators"], standard)}
                for badge_id, tier in case["expected"].items():
                    self.assertEqual(badges[badge_id]["tier"], tier, f"{case['id']} {badge_id}")
                if "first_reason_contains" in case:
                    self.assertIn(case["first_reason_contains"], badge_summary(list(badges.values()))["reasons"][0])

    def test_standard_is_consistent(self):
        standard = load_standard()
        self.assertEqual(CASES["standard"], standard["version"])
        mins = [t["min_share"] for t in standard["tiers"]]
        self.assertEqual(mins, sorted(mins, reverse=True))
        ids = [b["id"] for b in standard["badges"]]
        self.assertEqual(len(ids), len(set(ids)))
        for badge in standard["badges"]:
            self.assertTrue(badge.get("reference"), badge["id"])

    def test_gold_has_no_reason_and_failure_reason_names_the_threshold(self):
        badges = compute_badges(CASES["cases"][2]["indicators"])
        gold = [b for b in badges if b["tier"] == "gold"]
        self.assertTrue(all(b["reason"] is None for b in gold))
        failed = next(b for b in badges if b["tier"] == "none")
        self.assertIn("50%", failed["reason"])


if __name__ == "__main__":
    unittest.main()


class CrossLanguageParityTests(unittest.TestCase):
    """The browser and server engines must produce identical badges, reasons included."""

    def test_python_and_javascript_agree(self):
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        root = Path(__file__).resolve().parents[1]
        script = (
            "import {computeBadges} from './web/badges.js';"
            "import {readFileSync} from 'node:fs';"
            "const s=JSON.parse(readFileSync('src/district_agent/badge_standard_v1.json','utf8'));"
            "const c=JSON.parse(readFileSync('data/evaluation/badge_cases_v1.json','utf8')).cases;"
            "console.log(JSON.stringify(c.map(x=>computeBadges(x.indicators,s))));"
        )
        out = subprocess.run([node, "--input-type=module", "-e", script], cwd=root, capture_output=True, check=True)
        # Windows' active ANSI code page may decode Node's UTF-8 JSON incorrectly.
        js = json.loads(out.stdout.decode("utf-8"))
        py = [compute_badges(c["indicators"]) for c in CASES["cases"]]
        self.assertEqual(js, json.loads(json.dumps(py)))
