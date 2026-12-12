"""Synthetic tests for source failure, licence terms, and freshness in the evidence contract.

No network is used; every source, date and failure here is invented.
"""
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from district_agent.evidence import (
    EvidenceSource,
    EvidenceState,
    FailureKind,
    FreshnessPolicy,
    IndicatorEvidence,
    ObservationPeriod,
    apply_freshness,
    publication_blockers,
    unavailable_from_failure,
)
from district_agent.models import PlaceCandidate
from district_agent.providers import OverpassEvidenceProvider, ProviderError

NOW = datetime(2026, 10, 12, 12, 0, tzinfo=timezone.utc)


def source(**terms):
    return EvidenceSource(
        source_id="synthetic", name="Synthetic source", publisher="Test publisher",
        url="https://example.com/terms", license="Test licence", attribution="Test attribution", **terms,
    )


def evidence(**overrides):
    values = {
        "indicator_id": "synthetic.indicator", "status": EvidenceState.AVAILABLE, "value": 3,
        "unit": "mapped_feature", "transformation": "Count of synthetic records.", "source": source(),
        "retrieved_at": "2026-10-12T11:00:00Z", "period": ObservationPeriod(end="2026-10-01"),
    }
    values.update(overrides)
    return IndicatorEvidence(**values)


class RequestFailureTests(unittest.TestCase):
    candidate = PlaceCandidate("relation", 1, "Synthetic", "suburb", bbox=(10.0, 10.0, 10.02, 10.02), has_boundary=True)

    def test_failure_record_is_unavailable_and_never_zero(self):
        for kind in FailureKind:
            record = unavailable_from_failure("synthetic.health", "mapped_feature", "Count records.", kind)
            payload = record.to_dict()
            self.assertEqual(payload["status"], "unavailable")
            self.assertIsNone(payload["value"])
            self.assertIsNone(payload["coverage_fraction"])
            self.assertIn(kind.value, payload["limitations"][0])
            self.assertIn("does not show the feature is absent", payload["limitations"][1])

    def test_unknown_failure_kind_is_rejected(self):
        with self.assertRaises(ValueError):
            unavailable_from_failure("x", "u", "t", "gremlins")

    def test_provider_failures_raise_instead_of_returning_a_zero_report(self):
        failures = {
            "timeout": TimeoutError("timed out"),
            "http": HTTPError("https://example.com", 504, "Gateway Timeout", {}, io.BytesIO(b"")),
            "network": URLError("unreachable"),
        }
        provider = OverpassEvidenceProvider(user_agent="Test/1.0 (contact: test@example.com)")
        for name, error in failures.items():
            with self.subTest(failure=name), patch("district_agent.providers.urlopen", side_effect=error):
                with self.assertRaises(ProviderError):
                    provider.analyze(self.candidate)

    def test_provider_rejects_a_non_json_response(self):
        class Garbage:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b"<html>rate limited</html>"
        provider = OverpassEvidenceProvider(user_agent="Test/1.0 (contact: test@example.com)")
        with patch("district_agent.providers.urlopen", return_value=Garbage()):
            with self.assertRaises(ProviderError):
                provider.analyze(self.candidate)


class LicenceTermsTests(unittest.TestCase):
    def test_terms_default_to_unknown_and_unknown_blocks(self):
        record = evidence()
        self.assertEqual(record.source.redistribution, "unknown")
        self.assertEqual(record.source.commercial_use, "unknown")
        blockers = publication_blockers(record, redistribute=True, commercial=False)
        self.assertEqual(len(blockers), 1)
        self.assertIn("not reviewed", blockers[0])

    def test_unrequested_uses_do_not_block(self):
        self.assertEqual(publication_blockers(evidence(), redistribute=False, commercial=False), [])

    def test_restricted_blocks_only_the_restricted_use(self):
        record = evidence(source=source(redistribution="allowed", commercial_use="restricted"))
        self.assertEqual(publication_blockers(record, redistribute=True, commercial=False), [])
        blockers = publication_blockers(record, redistribute=True, commercial=True)
        self.assertEqual(len(blockers), 1)
        self.assertIn("commercial use is restricted", blockers[0])

    def test_conditional_terms_do_not_block_but_are_not_unconditional(self):
        record = evidence(source=source(redistribution="conditional", commercial_use="conditional"))
        self.assertEqual(publication_blockers(record, redistribute=True, commercial=True), [])

    def test_missing_source_blocks(self):
        record = evidence(status=EvidenceState.UNAVAILABLE, value=None, source=None, retrieved_at=None, period=None)
        self.assertEqual(publication_blockers(record, redistribute=True, commercial=False), ["no source declared"])

    def test_invalid_term_value_is_rejected_and_serialised_terms_round_trip(self):
        with self.assertRaisesRegex(ValueError, "redistribution"):
            source(redistribution="yes")
        payload = evidence(source=source(redistribution="allowed", commercial_use="restricted")).to_dict()
        self.assertEqual(payload["source"]["redistribution"], "allowed")
        self.assertEqual(payload["source"]["commercial_use"], "restricted")

    def test_osm_provider_source_declares_conditional_terms(self):
        import inspect
        from district_agent import providers
        text = inspect.getsource(providers.OverpassEvidenceProvider.analyze)
        self.assertIn('redistribution="conditional"', text)
        self.assertIn('commercial_use="conditional"', text)


class FreshnessTests(unittest.TestCase):
    policy = FreshnessPolicy(max_age_days=30)

    def test_recent_evidence_is_unchanged(self):
        record = evidence(period=ObservationPeriod(end="2026-10-01"))
        self.assertIs(apply_freshness(record, NOW, self.policy), record)

    def test_old_observation_becomes_stale_and_keeps_its_value(self):
        record = evidence(period=ObservationPeriod(end="2026-08-01"))
        result = apply_freshness(record, NOW, self.policy)
        self.assertEqual(result.status, EvidenceState.STALE)
        self.assertEqual(result.value, 3)
        self.assertIn("30-day freshness policy", result.limitations[-1])

    def test_age_uses_the_period_end_not_the_retrieval_time(self):
        record = evidence(period=ObservationPeriod(end="2026-01-01"), retrieved_at="2026-10-12T11:59:00Z")
        self.assertEqual(apply_freshness(record, NOW, self.policy).status, EvidenceState.STALE)

    def test_retrieval_time_is_used_when_no_period_is_known(self):
        old = evidence(period=None, retrieved_at="2026-06-01T00:00:00Z")
        new = evidence(period=None, retrieved_at="2026-10-11T00:00:00Z")
        self.assertEqual(apply_freshness(old, NOW, self.policy).status, EvidenceState.STALE)
        self.assertEqual(apply_freshness(new, NOW, self.policy).status, EvidenceState.AVAILABLE)

    def test_boundary_age_is_not_stale(self):
        record = evidence(period=ObservationPeriod(end="2026-09-12T12:00:00Z"))
        self.assertEqual(apply_freshness(record, NOW, self.policy).status, EvidenceState.AVAILABLE)

    def test_partial_becomes_stale_keeping_its_coverage(self):
        record = evidence(status="partial", coverage_fraction=0.5, period=ObservationPeriod(end="2026-01-01"))
        result = apply_freshness(record, NOW, self.policy)
        self.assertEqual(result.status, EvidenceState.STALE)
        self.assertEqual(result.coverage_fraction, 0.5)

    def test_unavailable_and_conflict_are_never_rewritten(self):
        missing = evidence(status="unavailable", value=None, source=None, retrieved_at=None, period=None)
        conflict = evidence(status="conflict", value=None, conflicting_source_ids=("a", "b"), period=ObservationPeriod(end="2020-01-01"))
        self.assertIs(apply_freshness(missing, NOW, self.policy), missing)
        self.assertIs(apply_freshness(conflict, NOW, self.policy), conflict)

    def test_future_evidence_and_naive_now_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "future"):
            apply_freshness(evidence(period=ObservationPeriod(end="2026-12-01")), NOW, self.policy)
        with self.assertRaisesRegex(ValueError, "timezone"):
            apply_freshness(evidence(), datetime(2026, 10, 12), self.policy)

    def test_policy_requires_an_explicit_positive_integer(self):
        for bad in (0, -5, 1.5, True, None):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                FreshnessPolicy(max_age_days=bad)
        with self.assertRaises(TypeError):
            FreshnessPolicy()


if __name__ == "__main__":
    unittest.main()
