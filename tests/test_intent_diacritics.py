import unittest

from district_agent.server import intent_of


class IntentDiacriticsTests(unittest.TestCase):
    def test_marks_do_not_split_words(self):
        self.assertEqual(intent_of("كيف نحسّن الحي؟"), "improve")

    def test_plain_spelling_unchanged(self):
        self.assertEqual(intent_of("كيف نحسن الحي؟"), "improve")
        self.assertEqual(intent_of("كيف أحسن الحي؟"), "improve")
        self.assertEqual(intent_of("ما أحسن خدمة؟"), "lowest")
        self.assertEqual(intent_of("ما مشاكل البنية؟"), "issues")
        self.assertEqual(intent_of("ما أضعف خدمة؟"), "lowest")

    def test_tatweel_is_ignored(self):
        self.assertEqual(intent_of("لمـــاذا نزل التقييم"), "reasons")


if __name__ == "__main__":
    unittest.main()
