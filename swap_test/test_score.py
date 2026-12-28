import json
import unittest
from pathlib import Path

from score import heard, outcome, summarise, wilson

ITEMS = json.loads((Path(__file__).parent / "items.json").read_text(encoding="utf-8"))
BY_ID = {i["id"]: i for i in ITEMS}


class Heard(unittest.TestCase):
    def test_every_phrase_read_correctly(self):
        for i in ITEMS:
            self.assertEqual(heard(i, i["text"]), i["from"], i["id"])

    def test_every_swap_is_found(self):
        # Built in memory only, to test the scorer. Never saved or shown.
        for i in ITEMS:
            self.assertEqual(heard(i, i["text"].replace(i["from"], i["to"])), i["to"], i["id"])

    def test_plain_spelling_without_diacritics(self):
        self.assertEqual(heard(BY_ID["w11"], "أقول ظل الآن."), "ظ")

    def test_missing_carrier_words(self):
        self.assertEqual(heard(BY_ID["w06"], "سيف"), "س")

    def test_repeated_phoneme_symbols(self):
        self.assertEqual(heard(BY_ID["w09"], "ءَقُۥۥلُ صَاارَ لءَاان"), "ص")

    def test_other_letter_or_nothing_is_not_a_guess(self):
        self.assertIsNone(heard(BY_ID["w12"], "أقول حفر الآن"))
        self.assertIsNone(heard(BY_ID["w12"], "أقول الآن"))
        self.assertIsNone(heard(BY_ID["w12"], ""))

    def test_same_letter_elsewhere_does_not_count(self):
        # An extra zaa in another word must not count as the swap.
        self.assertEqual(heard(BY_ID["w12"], "أقول حضر الآن ظ"), "ض")



class Outcomes(unittest.TestCase):
    def test_outcomes(self):
        i = BY_ID["w11"]
        self.assertEqual(outcome(i, "ok", "ض"), "right")
        self.assertEqual(outcome(i, "ok", "ظ"), "false_alarm")
        self.assertEqual(outcome(i, "swap", "ظ"), "caught")
        self.assertEqual(outcome(i, "swap", "ض"), "missed")
        self.assertEqual(outcome(i, "swap", None), "unclear")

    def test_missing_clips_are_reported_not_scored(self):
        rows, missing = summarise(ITEMS, {"w11_ok": "أقول ضل الآن"})
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(missing), 39)

    def test_unknown_clip_is_an_error(self):
        with self.assertRaises(ValueError):
            summarise(ITEMS, {"w01_ok": "x"})

    def test_wilson(self):
        lo, hi = wilson(18, 20)
        self.assertAlmostEqual(lo, 0.699, places=3)
        self.assertAlmostEqual(hi, 0.972, places=3)


if __name__ == "__main__":
    unittest.main()
