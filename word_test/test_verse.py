"""Run with: python -m unittest discover -s word_test"""
import json
import unittest

from follow import ROOT, judge_written, written
from similar import forms_of
from verse import judge, really_wrong
from vowels import pair_vowels

A, U, I = "\u064e\u064f\u0650"
TEXTS = {i["id"]: i for i in json.loads((ROOT / "fast_test/items.json").read_text(encoding="utf-8"))}


def case(k):
    t = TEXTS[k]
    letters, word = written(t["text"], t["sounds"])
    return pair_vowels(t["sounds"].replace(" ", "")), word, forms_of(t["text"].split(), letters, word)


class MadeUp(unittest.TestCase):
    """Made-up sounds, not Quran text."""
    want, word = pair_vowels(f"ب{A}ت{U}ث{A}ج{A}ح{I}خ{A}د{A}ر{A}ز"), [0, 0, 0, 1, 1, 1, 2, 2, 2]
    correct = [{"بتث"}, {"جحخ", "جحخن"}, {"درز"}]

    def kinds(self, said):
        m = judge(self.want, self.word, pair_vowels(said), self.correct)
        return {w: [(x.kind, x.want, x.heard) for x in f] for w, f in m.words.items()}

    def test_each_kind(self):
        right = f"ب{A}ت{U}ث{A}ج{A}ح{I}خ{A}د{A}ر{A}ز"
        self.assertEqual(self.kinds(right), {})
        self.assertEqual(self.kinds(right.replace("ح", "ف")), {1: [("letter", "ح", "ف")]})
        self.assertEqual(self.kinds(right.replace("ت" + U, "ت" + I)), {0: [("vowel", "ت" + U, "ت" + I)]})
        self.assertEqual(self.kinds(right.replace("ت" + U, "ت")), {})                     # the model didn't hear it
        self.assertEqual(self.kinds(right.replace("ح" + I, "ح" + I + "ف")), {1: [("extra", "", "ف")]})
        self.assertEqual(self.kinds(right.replace("خ" + A, "")), {1: [("letter", "خ", "")]})

    def test_extra_sound_between_words(self):
        right = f"ب{A}ت{U}ث{A}%sج{A}ح{I}خ{A}%sد{A}ر{A}ز"
        self.assertEqual(list(self.kinds(right % ("ه", ""))), [0])
        self.assertEqual(list(self.kinds(right % ("و", ""))), [1])
        self.assertEqual(self.kinds(right % ("", "ن")), {})                               # a noon said plainly

    def test_a_correction_is_not_marked(self):
        self.assertEqual(self.kinds(f"ب{A}ت{U}ث{A}ج{A}ف{I}خ{A}ب{A}ت{U}ث{A}ج{A}ح{I}خ{A}د{A}ر{A}ز"), {})


class Quran(unittest.TestCase):
    def test_correct_recitation_and_the_old_rule(self):
        for k in TEXTS:
            want, word, correct = case(k)
            m = judge(want, word, want, correct)
            self.assertFalse(m.words or m.added, k)
            for said in (want[::2], want[4:], want[:6] + want, want[:3] + want[8:]):
                letters = ["".join(c for c, _ in x) for x in (want, said)]
                if any(a == b for a, b in zip(letters[1], letters[1][1:])):
                    continue
                a, b = judge_written(letters[0], word, letters[1]), judge(want, word, said, correct)
                self.assertEqual((a.wrong, a.added), (b.old, b.added))

    def test_similar_words_in_this_ayah(self):
        for k, w, said in (("f20", 2, "ربه"), ("f18", 1, "يفعل"), ("f13", 4, "عليهم"), ("f19", 1, "ءطعمكم"), ("f04", 3, "ضرك")):
            want, word, correct = case(k)
            new = [p for p, x in zip(want, word) if x < w] + [(c, "") for c in said] + [p for p, x in zip(want, word) if x > w]
            self.assertEqual(list(judge(want, word, new, correct).words), [w], k)


class Labels(unittest.TestCase):
    def test_words_that_the_experts_marked(self):
        should = ["b", "a", "t", "a", "j", "a", "d", "a"]
        def of(*said):
            return really_wrong(should, said, "بتجد", [0, 0, 1, 2])
        self.assertEqual(of(*should), ({}, set()))
        self.assertEqual(of("b", "i", "t", "a", "j", "a", "d", "a"), ({0: {"vowel"}}, set()))
        self.assertEqual(of("b", "a", "t", "a", "d", "a", "d", "a"), ({1: {"letter"}}, set()))
        self.assertEqual(of("b", "aa", "t", "a", "j", "a", "d", "a"), ({}, {0}))


if __name__ == "__main__":
    unittest.main()
