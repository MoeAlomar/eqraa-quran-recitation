"""Run with: python -m unittest discover -s word_test"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from follow import Marks, alike, clean, events, judge_written, passage, verdict, written  # noqa: E402

WANT, WORD = "بتثجحخدرزصضطظل", [0, 0, 0, 1, 1, 1, 1, 2, 2, 3, 3, 3, 3, 4]      # made-up sounds, not Quran text


def marks(said, want=WANT, word=WORD):
    m = judge_written(want, word, said)
    return m.wrong, m.added


class Judge(unittest.TestCase):
    def test_correct_forgotten_and_swapped(self):
        self.assertEqual(marks(WANT), (set(), []))
        self.assertEqual(marks("بتثرزصضطظل"), ({1}, []))
        self.assertEqual(marks("بتثفقكهرزصضطظل"), ({1}, []))
        self.assertEqual(marks("جحخدرزصضطظل"), ({0}, []))              # the first word alone is forgotten, not a late start
        self.assertEqual(marks(""), ({0, 1, 2, 3, 4}, []))

    def test_one_consonant(self):
        self.assertEqual(marks("بتثجحخدرزصضطظ"), ({4}, []))              # nothing in its place
        self.assertEqual(marks("بتثجحخدرزصضطظن"), (set(), []))           # another sound: left to the letter rule

    def test_added(self):
        self.assertEqual(marks("بتثفقكجحخدرزصضطظل"), (set(), [1]))
        self.assertEqual(marks("بتثفقجحخدرزصضطظل"), (set(), []))
        self.assertEqual(marks(WANT + "فقك"), (set(), [5]))
        self.assertEqual(marks("بتثبتكجحخدرزصضطظل"), (set(), [1]))       # like the word before it, but not the same

    def test_repeats_are_not_mistakes(self):
        self.assertEqual(marks("بتثبتثجحخدرزصضطظل"), (set(), []))
        self.assertEqual(marks("بتثجحخدرزبتثجحخدرزصضطظل"), (set(), []))
        self.assertEqual(marks("بتثجحبتثجحخدرزصضطظل"), (set(), []))      # stops inside a word
        self.assertEqual(marks("بتثجحخدرزصضطظجحخدرزصضطظل"), (set(), []))

    def test_a_repeat_can_correct_a_mistake_but_not_hide_one(self):
        self.assertEqual(marks("بتثفقكهرزبتثجحخدرزصضطظل"), (set(), []))
        self.assertEqual(marks("بتثرزصضطظرزصضطظل"), ({1}, []))

    def test_late_start(self):
        self.assertEqual(marks("رزصضطظل"), (set(), []))
        self.assertEqual(marks("رزصفقكل"), ({3}, []))

    def test_stops_early_after_an_ayah(self):
        want, word = WANT + WANT[::-1], WORD + [w + 5 for w in WORD]             # two ayat
        for said, wrong in ((WANT, set()), ("بتثرزصضطظل", {1}), (WANT + WANT[::-1], set())):
            m = judge_written(want, word, said, [len(WANT)])
            self.assertEqual((m.wrong, m.added), (wrong, []))
        self.assertEqual(judge_written(want, word, "", [len(WANT)]).wrong, set(range(10)))       # silence


class Written(unittest.TestCase):
    def test_every_word_has_a_consonant(self):
        for i in json.loads((HERE.parent / "fast_test/items.json").read_text(encoding="utf-8")):
            want, word = written(i["text"], i["sounds"])
            self.assertEqual(sorted(set(word)), list(range(len(i["text"].split()))))
            self.assertEqual((word, len(want)), (sorted(word), len(word)))
            self.assertEqual(marks(want, want, word), (set(), []))


    def test_part_of_an_ayah(self):
        whole = json.loads((HERE.parent / "fast_test/items.json").read_text(encoding="utf-8"))[1]
        t = {"sura": int(whole["sura"]), "aya": int(whole["aya"]), "from_word": 1, "to_word": 4}
        self.assertEqual(passage(t), " ".join(whole["text"].split()[1:4]))

    def test_clean_words(self):
        said = ["b", "a", "t", "a", "j", "a", "d", "a"]
        self.assertEqual(clean((said, said), "بتجد", [0, 0, 1, 2]), {0: 2, 1: 1, 2: 1})
        self.assertEqual(clean((said, [*said[:2], "d", *said[3:]]), "بتجد", [0, 0, 1, 2]), {1: 1, 2: 1})


class Events(unittest.TestCase):
    def test_each_event(self):
        for seed in range(20):
            got = events(WANT, WORD, WANT, seed)
            self.assertEqual(len(got), 6)
            for name, (said, right) in got.items():
                self.assertEqual(right, marks(said)[0] if not name.startswith("no mistake: starts") else set(), name)

    def test_verdict(self):
        def of(kind, wrong, added):
            return verdict({"kind": kind, "word": 2}, Marks(wrong, added))
        self.assertEqual(of("forgotten", {2, 3}, []), (True, 1))
        self.assertEqual(of("added", set(), [3]), (True, 0))
        self.assertEqual(of("added", {2}, [5]), (False, 2))
        self.assertEqual(of("no mistake", {2}, []), (False, 1))

    def test_second_list_with_a_perfect_ear(self):
        """What the slips would look like if every consonant were heard. The skipped and repeated words only."""
        texts = {i["id"]: i for i in json.loads((HERE.parent / "fast_test/items.json").read_text(encoding="utf-8"))}
        order = {"t01": [0, 1, 2, 4, 5, 6], "t02": [0, 1, 2, 4, 5], "t03": [0, 2, 3, 4, 5, 6, 7, 8],
                 "t13": [0, 1, 2, 3, 2, 3, 4, 5], "t15": [0, 1, 2, 3, 5, 6, *range(9)], "t16": [3, 4, 5]}
        for s in json.loads((HERE.parent / "slip_test/slips_2.json").read_text(encoding="utf-8")):
            if s["id"] in order:
                want, word = written(texts[s["ayah"]]["text"], texts[s["ayah"]]["sounds"])
                said = "".join(c for w in order[s["id"]] for c, x in zip(want, word, strict=True) if x == w)
                self.assertEqual(verdict(s, judge_written(want, word, said)), (s["kind"] != "no mistake", 0), s["id"])

    def test_alike(self):
        self.assertTrue(alike("بتبت", [0, 0, 1, 1], 0, {1}))
        self.assertFalse(alike("بتثج", [0, 0, 1, 1], 0, {1}))


if __name__ == "__main__":
    unittest.main()
