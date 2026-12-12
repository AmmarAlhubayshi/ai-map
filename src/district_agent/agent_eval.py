"""Benchmark for the platform agent's answers about badges, reasons and issues.

Each case pairs a question with a badge fixture (data/evaluation/badge_cases_v1.json) and checks
the policy decision, the detected intent, required phrases, forbidden phrases, and that every
number in the answer exists in the measured facts. Run with the deterministic template (default)
or with a local Ollama model to measure how far the model's narration can be trusted.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "data/evaluation/agent_badges_v1.jsonl"
BADGE_CASES = ROOT / "data/evaluation/badge_cases_v1.json"
LABELS = {"health": "الصحة", "education": "التعليم", "food": "الغذاء والمتاجر اليومية", "parks": "الحدائق", "transit": "محطات النقل العام"}


def _report(badge_case: dict[str, Any], issues: list[dict[str, Any]]) -> dict[str, Any]:
    indicators = {k: {**v, "label": LABELS.get(k, k), "share_of_area_within_800m": (v.get("share_by_radius_m") or {}).get("800")}
                  for k, v in badge_case["indicators"].items()}
    return {"place": badge_case["id"], "indicators": indicators, "issues": issues}


def run(platform: Any) -> dict[str, Any]:
    from .server import _report_facts, grounded

    fixtures = {c["id"]: c for c in json.loads(BADGE_CASES.read_text(encoding="utf-8"))["cases"]}
    results = []
    for line in CASES.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        report = _report(fixtures[case["badge_case"]], case["issues"])
        out = platform.ask({"request": case["request"], "report": report})
        answer = out["answer"]
        failures = []
        if out["action"] != case["expected_action"]:
            failures.append(f"action {out['action']} != {case['expected_action']}")
        if case["expected_intent"] and out.get("intent") != case["expected_intent"]:
            failures.append(f"intent {out.get('intent')} != {case['expected_intent']}")
        failures += [f"missing «{p}»" for p in case["must_include"] if p not in answer]
        failures += [f"forbidden «{p}»" for p in case["must_not_include"] if p in answer]
        if out["action"] == "proceed" and not grounded(answer, _report_facts(report)):
            failures.append("answer contains a number that is not in the measured facts")
        results.append({"id": case["id"], "passed": not failures, "failures": failures, "source": out.get("source"), "answer": answer})
    passed = sum(r["passed"] for r in results)
    return {"cases": len(results), "passed": passed, "pass_rate": round(100 * passed / len(results), 1) if results else 0.0,
            "results": results}
