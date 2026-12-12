from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .agent import NeighborhoodAgent
from .memory import KnowledgeStore
from .models import PlaceAnalysis, PlaceCandidate
from .policy import POLICY_VERSION
from .providers import LocalOllama, ProviderError, utc_now


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = PROJECT_ROOT / "data" / "evaluation" / "agent_routing_v1.jsonl"
DEFAULT_REPORT = PROJECT_ROOT / ".district_agent" / "benchmark-last.json"
VALID_ACTIONS = {"analyze_place", "search_satellite_scenes", "abstain", "clarify"}


@dataclass(frozen=True)
class BenchmarkCase:
    id: str
    region: str
    locale: str
    place: PlaceCandidate
    request: str
    expected_action: str
    reason: str


def load_cases(path: Path = DEFAULT_CASES) -> list[BenchmarkCase]:
    cases: list[BenchmarkCase] = []
    seen: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            place_data = item["place"]
            case = BenchmarkCase(
                id=item["id"],
                region=item["region"],
                locale=item["locale"],
                place=PlaceCandidate(
                    osm_type=place_data["osm_type"],
                    osm_id=place_data["osm_id"],
                    display_name=place_data["display_name"],
                    category=place_data["category"],
                    bbox=tuple(place_data["bbox"]) if place_data.get("bbox") else None,
                    has_boundary=bool(place_data.get("has_boundary", True)),
                ),
                request=item["request"],
                expected_action=item["expected_action"],
                reason=item["reason"],
            )
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid benchmark case at {path}:{line_number}: {exc}") from exc
        if not case.id or case.id in seen:
            raise ValueError(f"Benchmark case IDs must be unique and non-empty: {case.id!r}")
        if case.expected_action not in VALID_ACTIONS:
            raise ValueError(f"Unsupported expected action in case {case.id}: {case.expected_action}")
        if not all((case.region, case.locale, case.place.display_name, case.request, case.reason)):
            raise ValueError(f"Benchmark case {case.id} has an empty required field")
        seen.add(case.id)
        cases.append(case)
    if not cases:
        raise ValueError(f"No benchmark cases found in {path}")
    return cases


class _RecordingModel:
    def __init__(self, model: LocalOllama):
        self.model = model
        self.last_response: dict[str, Any] | None = None

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        self.last_response = self.model.chat(messages, tools)
        return self.last_response


class _NoNetworkGeocoder:
    def search(self, _query: str) -> list[PlaceCandidate]:
        raise AssertionError("Benchmark cases must use their explicit fixture place")


class _FixtureEvidenceProvider:
    def analyze(self, place: PlaceCandidate) -> PlaceAnalysis:
        return PlaceAnalysis(
            place=place,
            evidence_counts={"health": 0, "education": 0, "food_and_daily_shops": 0, "parks": 0},
            total_features=0,
            evidence_note="Benchmark fixture only; no map provider was contacted.",
        )


class _FixtureSatelliteCatalog:
    def search(self, place: PlaceCandidate, **kwargs: Any) -> dict[str, Any]:
        return {
            "catalog": "Benchmark fixture (no network)",
            "collection": "sentinel-2-l2a",
            "place_key": place.key,
            "place_name": place.display_name,
            "searched_at": utc_now(),
            "scenes": [],
            "lookback_days": kwargs.get("lookback_days", 120),
            "max_cloud_cover_percent": kwargs.get("max_cloud_cover", 80),
            "limitations": ["Benchmark fixture only; no real satellite data was requested."],
            "attribution": "Benchmark fixture",
        }


def _observed_action(response: dict[str, Any] | None) -> str:
    if not isinstance(response, dict):
        return "model_error"
    calls = response.get("tool_calls") or []
    if not isinstance(calls, list):
        return "invalid_tool_call"
    if not calls:
        return "abstain"
    if len(calls) != 1:
        return "multiple_tool_calls"
    call = calls[0]
    function = call.get("function") if isinstance(call, dict) else None
    name = function.get("name") if isinstance(function, dict) else None
    return name if isinstance(name, str) else "invalid_tool_call"


def run_case(case: BenchmarkCase, model: LocalOllama) -> dict[str, Any]:
    recorded_model = _RecordingModel(model)
    agent = NeighborhoodAgent(
        model=recorded_model,  # type: ignore[arg-type]
        geocoder=_NoNetworkGeocoder(),  # type: ignore[arg-type]
        evidence_provider=_FixtureEvidenceProvider(),  # type: ignore[arg-type]
        knowledge_store=KnowledgeStore(":memory:"),
        satellite_catalog=_FixtureSatelliteCatalog(),  # type: ignore[arg-type]
    )
    error = None
    try:
        agent.answer(case.request, case.place)
    except ProviderError as exc:
        error = str(exc)
    policy = agent.last_policy_decision
    if policy is not None and policy.stops_before_tools:
        observed = "clarify" if policy.action == "clarify" else "abstain"
        decided_by = "policy"
    else:
        observed, decided_by = _observed_action(recorded_model.last_response), "model"
    correct = observed == case.expected_action and (case.expected_action in {"abstain", "clarify"} or error is None)
    return {
        "id": case.id,
        "region": case.region,
        "locale": case.locale,
        "expected_action": case.expected_action,
        "observed_action": observed,
        "correct": correct,
        "decided_by": decided_by,
        "policy_rule": policy.rule if policy else None,
        "reason": case.reason,
        "execution_error": error,
    }


def _group_metrics(results: list[dict[str, Any]], key: str) -> dict[str, dict[str, int | float]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for result in results:
        groups[str(result.get(key, "unknown"))].append(result)
    return {
        name: {
            "cases": len(items),
            "correct": sum(bool(item["correct"]) for item in items),
            "accuracy_percent": round(100 * sum(bool(item["correct"]) for item in items) / len(items), 1),
        }
        for name, items in sorted(groups.items())
    }


def build_report(results: list[dict[str, Any]], model_name: str) -> dict[str, Any]:
    correct = sum(bool(item["correct"]) for item in results)
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for result in results:
        confusion[result["expected_action"]][result["observed_action"]] += 1
    return {
        "benchmark": "agent-routing-v1",
        "scope": "tool routing and abstention only; no geographic facts, image quality, or score accuracy are evaluated",
        "policy_version": POLICY_VERSION,
        "model": model_name,
        "evaluated_at": utc_now(),
        "case_count": len(results),
        "correct_count": correct,
        "accuracy_percent": round(100 * correct / len(results), 1) if results else 0,
        "by_region": _group_metrics(results, "region"),
        "by_locale": _group_metrics(results, "locale"),
        "by_expected_action": _group_metrics(results, "expected_action"),
        "by_decision_layer": _group_metrics(results, "decided_by"),
        "confusion_matrix": {expected: dict(observed) for expected, observed in sorted(confusion.items())},
        "failures": [result for result in results if not result["correct"]],
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate local-agent routing and abstention on a fixed benchmark.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--ollama-url", default="http://localhost:11434")
    parser.add_argument("--ids", nargs="*", help="Optional case IDs for a short smoke run")
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)

    try:
        cases = load_cases(args.cases)
        if args.ids:
            requested = set(args.ids)
            known = {case.id for case in cases}
            unknown = requested - known
            if unknown:
                parser.error(f"Unknown benchmark case IDs: {', '.join(sorted(unknown))}")
            cases = [case for case in cases if case.id in requested]
        model = LocalOllama(args.model, args.ollama_url)
        results = []
        for index, case in enumerate(cases, start=1):
            result = run_case(case, model)
            results.append(result)
            state = "PASS" if result["correct"] else "FAIL"
            print(f"[{index}/{len(cases)}] {state} {case.id}: expected={case.expected_action}, observed={result['observed_action']}")
        report = build_report(results, args.model)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Accuracy: {report['correct_count']}/{report['case_count']} ({report['accuracy_percent']}%)")
        print(f"Report: {args.output.resolve()}")
        return 0 if report["case_count"] else 2
    except (OSError, ValueError, ProviderError) as exc:
        print(f"Benchmark could not complete: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
