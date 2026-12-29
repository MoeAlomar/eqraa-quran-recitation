"""Run with: python -m unittest discover -s word_test"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from words import CONSONANTS, Change, Vocab, Word, changes, distance, expected, heard, judge, letters, result, similar

VOCAB = Vocab(["", *CONSONANTS], 0)
AYAH = ["بتث", "جحخد", "رز", "صضطظ"]           # made-up sounds, not Quran text


def marks(words, said):
    return judge(*expected(words, VOCAB), said)


class Judge(unittest.TestCase):
    def test_correct(self):
        self.assertEqual(marks(AYAH, "بتثجحخدرزصضطظ"), (set(), []))

    def test_forgotten_and_swapped(self):
        self.assertEqual(marks(AYAH, "بتثرزصضطظ"), ({1}, []))
        self.assertEqual(marks(AYAH, "بتثفقكلرزصضطظ"), ({1}, []))

    def test_added(self):
        self.assertEqual(marks(AYAH, "بتثفقكجحخدرزصضطظ"), (set(), [3]))
        self.assertEqual(marks(AYAH, "بتثفقجحخدرزصضطظ"), (set(), []))       # two extra consonants are too few
        self.assertEqual(marks(AYAH, "بتثجحخدرزصضطظفقك"), (set(), [13]))    # after the end

    def test_half_is_not_over_half(self):
        self.assertEqual(marks(AYAH, "بتثجحفقرزصضطظ")[0], set())
        self.assertEqual(marks(AYAH, "بتثجفقكرزصضطظ")[0], {1})

    def test_one_consonant_is_not_judged(self):
        self.assertEqual(marks(["بتث", "ل", "جحخ"], "بتثجحخ"), (set(), []))

    def test_silence(self):
        self.assertEqual(marks(AYAH, ""), ({0, 1, 2, 3}, []))


class Sounds(unittest.TestCase):
    def test_letters(self):
        self.assertEqual(letters("ببَتتثب"), "بتثب")
        self.assertEqual(letters("مَمِن"), "ممن")      # two sounds: a vowel stands between them

    def test_heard(self):
        lp = np.log(np.full((5, len(VOCAB.symbols)), 1e-3))
        for t, k in enumerate([0, 1, 1, 0, 2]):
            lp[t, k] = 0
        self.assertEqual(heard(lp, VOCAB), CONSONANTS[:2])

    def test_a_shared_consonant_belongs_to_the_first_word(self):
        self.assertEqual(expected(["بت", "تث"], VOCAB), ("بتث", [0, 0, 1]))


class Changes(unittest.TestCase):
    surah = [Word("فقك", "فقك", False), Word("لمن", "لمن", True), Word("هوي", "هوي", False)]
    quran = [*surah, Word("جحخر", "جحخر", False)]

    def test_similar(self):
        self.assertEqual((distance("بتث", "بث"), distance("بتث", "جحخ")), (1, 3))
        self.assertTrue(similar("بتث", "بتج"))
        self.assertFalse(similar("بتث", "بتث") or similar("بت", "بث") or similar("بتث", "جحخ"))

    def test_kinds(self):
        got = changes(AYAH, self.surah, self.quran, "x")
        self.assertEqual([c.kind for c in got], ["forgotten", "added", "swapped", "similar"])
        self.assertEqual([len(c.words) for c in got], [5, 3, 4, 4])
        self.assertEqual((got[3].at, got[3].words[1]), (1, "جحخر"))
        self.assertEqual(got, changes(AYAH, self.surah, self.quran, "x"))
        self.assertIsNone(changes(AYAH[:1], self.surah, self.quran, "x")[1])

    def test_result(self):
        said, none = "".join(AYAH), (set(), [])
        self.assertEqual(result(Change("forgotten", [*AYAH[:2], "فقك", *AYAH[2:]], 2, "فقك"), VOCAB, said, none), "right place")
        self.assertEqual(result(Change("added", AYAH[:1] + AYAH[2:], 1, "جحخد"), VOCAB, said, none), "right place")
        self.assertEqual(result(Change("added", AYAH[:2] + AYAH[3:], 2, "رز"), VOCAB, said, none), "missed")
        self.assertEqual(result(Change("swapped", [*AYAH[:3], "فقكل"], 3, "فقكل"), VOCAB, said, none), "right place")

    def test_an_old_mark_is_not_a_catch(self):
        said = "بتثفقكلرزصضطظ"                 # word 1 was already marked before the change
        before = marks(AYAH, said)
        change = Change("swapped", [*AYAH[:2], "رز", "صضطف"], 3, "صضطف")
        self.assertEqual(result(change, VOCAB, said, before), "missed")


if __name__ == "__main__":
    unittest.main()
