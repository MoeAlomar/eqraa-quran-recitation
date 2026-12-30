"""Run with: python -m unittest discover -s word_test"""
import json
import unittest

from follow import ROOT, judge_written, written
from similar import forms_of, judge, load, replace, variants

TEXTS = {i["id"]: i for i in json.loads((ROOT / "fast_test/items.json").read_text(encoding="utf-8"))}
FORMS = load()


def case(ayah):
    t = TEXTS[ayah]
    want, word = written(t["text"], t["sounds"])
    return want, word, forms_of(t["text"].split(), want, word)


class MadeUp(unittest.TestCase):
    """Made-up sounds, not Quran text."""
    want, word, correct = "بتثجحخدرز", [0, 0, 0, 1, 1, 1, 2, 2, 2], [{"بتث"}, {"جحخ", "جحخن"}, {"درز"}]

    def marks(self, said, *forms):
        m = judge(self.want, self.word, said, self.correct, set(forms))
        return m.wrong | m.swapped, m.letters

    def test_a_wrong_letter_marks_the_word_only_if_it_makes_another_word(self):
        self.assertEqual(self.marks("بتثجفخدرز"), (set(), {1: 1}))
        self.assertEqual(self.marks("بتثجفخدرز", "جفخ"), ({1}, {}))

    def test_extra_letters(self):
        self.assertEqual(self.marks("بتثجحفخدرز"), (set(), {}))              # today nothing is marked
        self.assertEqual(self.marks("بتثجحفخدرز", "جحفخ"), ({1}, {}))
        self.assertEqual(self.marks("بتثفجحخدرز", "بتثف"), ({0}, {}))         # one mark, not two
        self.assertEqual(self.marks("بتثفجحخدرز", "بتثف", "فجحخ"), ({0}, {}))
        self.assertEqual(self.marks("بتثفجحخدرز", "فجحخ"), ({1}, {}))

    def test_a_noon_said_plainly_is_not_a_mistake(self):
        self.assertEqual(self.marks("بتثجحخندرز", "جحخن", "ندرز"), (set(), {}))

    def test_a_correction_is_not_marked(self):
        self.assertEqual(self.marks("بتثجفخبتثجحخدرز", "جفخ"), (set(), {}))


class Quran(unittest.TestCase):
    def test_correct_recitation_has_no_mark(self):
        for k in TEXTS:
            want, word, correct = case(k)
            m = judge(want, word, want, correct, FORMS)
            self.assertFalse(m.wrong or m.swapped or m.added or m.letters, k)

    def test_the_word_rule_is_unchanged(self):
        for k in TEXTS:
            want, word, correct = case(k)
            for said in (want[::2], want[4:], want[:6] + want, want[:3] + want[8:]):
                a, b = judge_written(want, word, said), judge(want, word, said, correct, FORMS)
                self.assertEqual((a.wrong, a.added), (b.wrong, b.added))

    def test_similar_words_with_a_perfect_ear(self):
        for k, w, said in (("f20", 2, "ربه"), ("f18", 1, "يفعل"), ("f13", 4, "عليهم"), ("f15", 1, "جعلن"), ("f06", 3, "ذلكم")):
            want, word, correct = case(k)
            m = judge(want, word, replace(want, word, w, said)[0], correct, FORMS)
            self.assertEqual((m.wrong | m.swapped, m.letters), ({w}, {}), k)

    def test_variants(self):
        self.assertLessEqual({"نظره", "نظرت", "نظرتن"}, variants("نظره", "نظرةٌ"))


if __name__ == "__main__":
    unittest.main()
