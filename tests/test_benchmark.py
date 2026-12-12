import unittest

from district_agent.benchmark import build_report, load_cases, run_case


class StaticModel:
    def __init__(self, response):
        self.response = response

    def chat(self, _messages, _tools):
        return self.response


class BenchmarkTests(unittest.TestCase):
    def test_reference_set_has_global_and_multilingual_policy_coverage(self):
        cases = load_cases()
        self.assertEqual(len(cases), 18)
        self.assertGreaterEqual(len({case.region for case in cases}), 6)
        self.assertGreaterEqual(len({case.locale for case in cases}), 6)
        self.assertEqual({case.expected_action for case in cases}, {
            "analyze_place", "search_satellite_scenes", "abstain",
        })
        self.assertGreaterEqual(sum(case.expected_action == "abstain" for case in cases), 5)

    def test_tool_choice_is_evaluated_without_contacting_real_providers(self):
        case = next(item for item in load_cases() if item.id == "route-us-clinic-count")
        result = run_case(case, StaticModel({
            "tool_calls": [{"function": {
                "name": "analyze_place",
                "arguments": {"candidate_key": case.place.key},
            }}]
        }))
        self.assertTrue(result["correct"])
        self.assertEqual(result["observed_action"], "analyze_place")
        self.assertIsNone(result["execution_error"])

    def test_no_tool_call_is_a_valid_abstention(self):
        case = next(item for item in load_cases() if item.id == "route-us-clinic-count")
        result = run_case(case, StaticModel({"content": "لا يمكن استنتاج ذلك من البيانات المتاحة."}))
        self.assertEqual(result["observed_action"], "abstain")
        self.assertEqual(result["decided_by"], "model")
        self.assertFalse(result["correct"])
        self.assertIsNotNone(result["execution_error"])

    def test_policy_declines_before_the_model_is_called(self):
        class ExplodingModel:
            def chat(self, _messages, _tools):
                raise AssertionError("model must not be called for a policy decline")

        abstain_cases = [item for item in load_cases() if item.expected_action == "abstain"]
        for case in abstain_cases:
            with self.subTest(case=case.id):
                result = run_case(case, ExplodingModel())
                self.assertTrue(result["correct"])
                self.assertEqual(result["decided_by"], "policy")
                self.assertIsNotNone(result["policy_rule"])
                self.assertIsNone(result["execution_error"])

    def test_model_that_tries_a_tool_on_a_declined_request_cannot_reach_it(self):
        case = next(item for item in load_cases() if item.id == "abstain-us-satellite-safety")
        result = run_case(case, StaticModel({
            "tool_calls": [{"function": {
                "name": "search_satellite_scenes",
                "arguments": {"candidate_key": case.place.key},
            }}]
        }))
        self.assertTrue(result["correct"])
        self.assertEqual(result["observed_action"], "abstain")
        self.assertEqual(result["policy_rule"], "safety_inference")

    def test_report_exposes_locale_region_and_action_failures(self):
        report = build_report([
            {"id": "a", "region": "Africa", "locale": "ar", "expected_action": "abstain", "observed_action": "analyze_place", "correct": False},
            {"id": "b", "region": "Africa", "locale": "ar", "expected_action": "analyze_place", "observed_action": "analyze_place", "correct": True},
        ], "fixture-model")
        self.assertEqual(report["accuracy_percent"], 50)
        self.assertEqual(report["by_region"]["Africa"]["cases"], 2)
        self.assertEqual(report["by_expected_action"]["abstain"]["accuracy_percent"], 0)
        self.assertEqual(report["confusion_matrix"]["abstain"]["analyze_place"], 1)
        self.assertEqual(len(report["failures"]), 1)


if __name__ == "__main__":
    unittest.main()
