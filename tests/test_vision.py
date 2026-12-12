import base64
import json
import unittest

from district_agent.memory import KnowledgeStore
from district_agent.vision import ImageEvidenceMetadata, NeighborhoodImageAnalyzer


class FakeVisionModel:
    def __init__(self, content):
        self.content = content
        self.messages = None

    def chat(self, messages, tools):
        self.messages = messages
        return {"content": self.content}


def png_bytes():
    # The analyzer validates the container signature; image decoding belongs to the model/runtime.
    return b"\x89PNG\r\n\x1a\n" + b"test-pixels"


def metadata(**overrides):
    values = {
        "source_name": "Test licensed imagery",
        "source_url": "https://example.org/imagery/tile",
        "acquired_on": "2026-06-01",
        "resolution_m": 0.6,
        "bbox_wgs84": (-118.3, 34.0, -118.2, 34.1),
        "license": "Test license",
        "attribution": "Test provider",
    }
    values.update(overrides)
    return ImageEvidenceMetadata(**values)


class NeighborhoodImageAnalyzerTests(unittest.TestCase):
    def test_emits_only_traceable_unscored_visual_observations(self):
        model = FakeVisionModel(json.dumps({
            "observations": [{
                "feature": "vegetation_canopy",
                "state": "visible",
                "note": "غطاء نباتي ظاهر في الجزء الشمالي من الصورة",
            }],
            "limitations": ["لا تثبت الصورة إتاحة المكان للجمهور"],
        }))
        result = NeighborhoodImageAnalyzer(model).analyze(png_bytes(), "image/png", metadata())

        self.assertFalse(result["scoring_eligible"])
        self.assertEqual(result["review_status"], "unreviewed")
        self.assertEqual(len(result["image_sha256"]), 64)
        decoded_image = base64.b64decode(model.messages[0]["images"][0])
        self.assertTrue(decoded_image.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn("لا تضع درجات", model.messages[0]["content"])

    def test_rejects_invalid_image_and_unbounded_metadata(self):
        analyzer = NeighborhoodImageAnalyzer(FakeVisionModel("{}"))
        with self.assertRaisesRegex(ValueError, "correctly labeled"):
            analyzer.analyze(b"not an image", "image/png", metadata())
        with self.assertRaisesRegex(ValueError, "valid WGS84"):
            metadata(bbox_wgs84=(-181, 34, -118, 35)).validate()
        with self.assertRaisesRegex(ValueError, "positive"):
            metadata(resolution_m=float("nan")).validate()

    def test_rejects_model_output_that_smuggles_scores_or_features(self):
        unsafe = FakeVisionModel(json.dumps({
            "observations": [{
                "feature": "safety_score", "state": "visible", "note": "88"
            }],
            "limitations": [],
        }))
        with self.assertRaisesRegex(ValueError, "outside the observable allowlist"):
            NeighborhoodImageAnalyzer(unsafe).analyze(png_bytes(), "image/png", metadata())

        extra_field = FakeVisionModel(json.dumps({
            "observations": [], "limitations": [], "score": 88
        }))
        with self.assertRaisesRegex(ValueError, "unsupported top-level"):
            NeighborhoodImageAnalyzer(extra_field).analyze(png_bytes(), "image/png", metadata())

    def test_rejects_malformed_or_excessive_observation_payloads(self):
        analyzer = NeighborhoodImageAnalyzer(FakeVisionModel("[]"))
        with self.assertRaisesRegex(ValueError, "JSON object"):
            analyzer.analyze(png_bytes(), "image/png", metadata())

        duplicates = FakeVisionModel(json.dumps({
            "observations": [
                {"feature": "vegetation_canopy", "state": "visible", "note": "أ"},
                {"feature": "vegetation_canopy", "state": "visible", "note": "ب"},
            ],
            "limitations": [],
        }))
        with self.assertRaisesRegex(ValueError, "repeat an observable feature"):
            NeighborhoodImageAnalyzer(duplicates).analyze(png_bytes(), "image/png", metadata())

        oversized_note = FakeVisionModel(json.dumps({
            "observations": [{
                "feature": "vegetation_canopy", "state": "visible", "note": "x" * 501,
            }],
            "limitations": [],
        }))
        with self.assertRaisesRegex(ValueError, "at most 500"):
            NeighborhoodImageAnalyzer(oversized_note).analyze(png_bytes(), "image/png", metadata())

    def test_only_comparable_approved_history_is_added_as_context(self):
        model = FakeVisionModel(json.dumps({"observations": [], "limitations": []}))
        analyzer = NeighborhoodImageAnalyzer(model)
        approved = {
            "reviewer_note": "تم التحقق",
            "observation": {
                "metadata": {
                    "source_name": "Test licensed imagery",
                    "acquired_on": "2025-06-01",
                    "resolution_m": 0.6,
                    "bbox_wgs84": [-118.3, 34.0, -118.2, 34.1],
                },
                "observations": [{
                    "feature": "vegetation_canopy", "state": "visible", "note": "ملاحظة تاريخية"
                }],
            },
        }
        other_source = {
            "observation": {
                "metadata": {**approved["observation"]["metadata"], "source_name": "Different source"},
                "observations": [],
            }
        }
        analyzer.analyze(
            png_bytes(), "image/png", metadata(),
            prior_approved_observations=[approved, other_source],
        )
        prompt = model.messages[0]["content"]
        self.assertIn("ملاحظة تاريخية", prompt)
        self.assertNotIn("Different source", prompt)


class VisualKnowledgeStoreTests(unittest.TestCase):
    def test_only_human_approved_observations_enter_cumulative_context(self):
        model = FakeVisionModel(json.dumps({
            "observations": [{
                "feature": "street_network_pattern",
                "state": "visible",
                "note": "مسارات شوارع ظاهرة",
            }],
            "limitations": [],
        }))
        observation = NeighborhoodImageAnalyzer(model).analyze(
            png_bytes(), "image/png", metadata()
        )
        store = KnowledgeStore(":memory:")
        observation_id = store.record_visual_observation("tract/06037123400", observation)

        self.assertEqual(store.approved_visual_context("tract/06037123400"), [])
        self.assertEqual(store.visual_history("tract/06037123400")[0]["review_status"], "unreviewed")
        store.review_visual_observation(observation_id, "approved", "راجعت الصورة وحدودها")
        context = store.approved_visual_context("tract/06037123400")
        self.assertEqual(len(context), 1)
        self.assertEqual(context[0]["review_status"], "approved")
        self.assertFalse(context[0]["observation"]["scoring_eligible"])
        self.assertEqual(store.visual_history("tract/06037123400")[0]["review_status"], "approved")

    def test_store_rejects_preapproved_or_score_eligible_input(self):
        store = KnowledgeStore(":memory:")
        with self.assertRaisesRegex(ValueError, "unreviewed and not scoring-eligible"):
            store.record_visual_observation("tract/example", {
                "review_status": "approved", "scoring_eligible": True,
                "image_sha256": "a" * 64,
            })


if __name__ == "__main__":
    unittest.main()
