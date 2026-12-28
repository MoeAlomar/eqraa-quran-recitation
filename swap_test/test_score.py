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
        self.assertEqual(heard(BY_ID["w01"], "أقول هرب الآن."), "ه")

    def test_missing_carrier_words(self):
        self.assertEqual(heard(BY_ID["w06"], "سيف"), "س")

    def test_repeated_phoneme_symbols(self):
        self.assertEqual(heard(BY_ID["w09"], "ءَقُۥۥلُ صَاارَ لءَاان"), "ص")

    def test_other_letter_or_nothing_is_not_a_guess(self):
        self.assertIsNone(heard(BY_ID["w01"], "أقول ضرب الآن"))
        self.assertIsNone(heard(BY_ID["w01"], "أقول الآن"))
        self.assertIsNone(heard(BY_ID["w01"], ""))

    def test_same_letter_elsewhere_does_not_count(self):
        # w04 has a seen too; only the haa/ha slot may decide.
        self.assertEqual(heard(BY_ID["w04"], "أقول صحر الآن"), "ح")

    def test_ta_marbuta_is_not_a_ha(self):
        self.assertIsNone(heard(BY_ID["w05"], "أقول رمة الآن"))


class Outcomes(unittest.TestCase):
    def test_outcomes(self):
        i = BY_ID["w01"]
        self.assertEqual(outcome(i, "ok", "ح"), "right")
        self.assertEqual(outcome(i, "ok", "ه"), "false_alarm")
        self.assertEqual(outcome(i, "swap", "ه"), "caught")
        self.assertEqual(outcome(i, "swap", "ح"), "missed")
        self.assertEqual(outcome(i, "swap", None), "unclear")

    def test_missing_clips_are_reported_not_scored(self):
        rows, missing = summarise(ITEMS, {"w01_ok": "أقول حرب الآن"})
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(missing), 39)

    def test_unknown_clip_is_an_error(self):
        with self.assertRaises(ValueError):
            summarise(ITEMS, {"w1_ok": "x"})

    def test_wilson(self):
        lo, hi = wilson(18, 20)
        self.assertAlmostEqual(lo, 0.699, places=3)
        self.assertAlmostEqual(hi, 0.972, places=3)


if __name__ == "__main__":
    unittest.main()
