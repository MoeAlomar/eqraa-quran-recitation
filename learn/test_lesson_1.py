"""Run: python learn/test_lesson_1.py       The syllables are made up. They aren't from the Quran."""
import unittest

from lesson_1_vowels import VOWELS, pair_vowels, wrong_vowels

A, U, I = VOWELS


class Lesson1(unittest.TestCase):
    def test_1_each_consonant_gets_its_vowel(self):
        self.assertEqual(pair_vowels(f"ب{A}يل{U}"), [("ب", A), ("ي", ""), ("ل", U)])

    def test_2_other_signs_are_skipped(self):
        self.assertEqual(pair_vowels(f"ب{A}اا ت{I}"), [("ب", A), ("ت", I)])

    def test_3_a_long_consonant_counts_once(self):
        self.assertEqual(pair_vowels(f"ب{A}لل{A}"), [("ب", A), ("ل", A)])
        self.assertEqual(pair_vowels(f"ب{A}ل{A}ل{A}"), [("ب", A), ("ل", A), ("ل", A)])

    def test_4_a_vowel_with_nothing_before_it(self):
        self.assertEqual(pair_vowels(f"{A}ب"), [("ب", "")])

    def test_5_the_mistake_that_the_app_missed(self):
        self.assertEqual(wrong_vowels(pair_vowels(f"ب{A}يل{U}"), pair_vowels(f"ب{A}يل{A}")), [2])

    def test_6_a_missing_vowel_is_not_marked(self):
        self.assertEqual(wrong_vowels(pair_vowels(f"ب{A}ل{U}"), pair_vowels(f"ب{A}ل")), [])


if __name__ == "__main__":
    unittest.main()
