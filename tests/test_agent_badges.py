import unittest

from district_agent import agent_eval
from district_agent.server import Platform, RateLimiter, TTLCache, ApiError


def offline(*args):
    raise ApiError(502, "upstream unreachable")


class AgentBadgeBenchmarkTests(unittest.TestCase):
    def test_template_agent_passes_every_case(self):
        platform = Platform(fetch=offline, cache=TTLCache(":memory:"), limiter=RateLimiter(sleep=lambda s: None), user_agent="x (contact: x)")
        report = agent_eval.run(platform)
        failed = [(r["id"], r["failures"], r["answer"]) for r in report["results"] if not r["passed"]]
        self.assertEqual(failed, [])
        self.assertEqual(report["cases"], 20)


if __name__ == "__main__":
    unittest.main()
