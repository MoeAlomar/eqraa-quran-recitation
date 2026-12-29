"""Made-up words and labels only: no Quran text, and nothing from QuranMB."""
import contextlib
import csv
import io
import random
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import listen_or_guess
from against_expected import merged, nearest, paused
from listen_or_guess import all_sounds, align, challenge_counts, errors, f1, kind, spelled
from marks import mark, word_of_each
from match import consonants, same
from prepare import mono
from symbols import CANT_TELL, INVENTORY, from_muaalem, from_spelling
from way2 import positions, truth
from compare import CONSONANTS, Vocab, expected_sounds  # noqa: E402  (way2 adds its folder)

A, U, I = "\u064e", "\u064f", "\u0650"


def results(rows):
    return [r for pair, r in rows if pair[0] != pair[1]]


class Symbols(unittest.TestCase):
    def test_the_challenge_has_68_symbols(self):
        self.assertEqual(len(INVENTORY), 68)

    def test_length_becomes_long_or_short(self):
        self.assertEqual(from_muaalem(f"ب{A}ب{A}اب{A}اااا"), "b a b aa b aa".split())
        self.assertEqual(from_muaalem(f"ب{I}ۦۦب{U}ۥۥ"), "b ii b uu".split())

    def test_doubling(self):
        self.assertEqual(from_muaalem(f"ب{A}ددم{A}نننن{A}"), "b a dd m a nn a".split())
        self.assertEqual(from_muaalem(f"ب{A}يي{A}ب{I}يي{A}ب{U}وو{A}"), "b a yy a b ii y a b uu w a".split())

    def test_vowels_near_heavy_consonants(self):
        self.assertEqual(from_muaalem(f"ص{A}ب{A}ط{I}س{A}خ{U}"), "S A b A T I s a x U".split())

    def test_tajweed_signs(self):
        self.assertEqual(from_muaalem(f"م{I}ںںںب{A}دڇ"), "m i n b a d".split())
        self.assertEqual(from_muaalem("ر\u06eaـ"), ["r", "?a", "?aa"])
        self.assertRaises(ValueError, from_muaalem, "x")

    def test_spelling(self):
        self.assertEqual(from_spelling("السبت والمدرسة"), ["s", "b", "t", "m", "d", "r", "s", CANT_TELL])


class Outcomes(unittest.TestCase):
    should, said = "b a s a d a".split(), "b a S A d a".split()

    def one(self, pred, said=None):
        return results(all_sounds(self.should, said or self.said, pred.split()))

    def test_substitution(self):
        self.assertEqual(self.one("b a S A d a"), ["said"])
        self.assertEqual(self.one("b a s a d a"), ["expected"])
        self.assertEqual(self.one("b a z a d a"), ["other"])
        self.assertEqual(self.one("b a a d a"), ["other"])

    def test_deletion(self):
        self.assertEqual(self.one("b a s a", "b a s a".split()), ["said", "said"])
        self.assertEqual(self.one("b a s a d a", "b a s a".split()), ["expected", "expected"])

    def test_insertion(self):
        said = "b a s t a d a".split()
        self.assertEqual(self.one("b a s t a d a", said), ["said"])
        self.assertEqual(self.one("b a s a d a", said), ["expected"])
        self.assertEqual(self.one("b a s k a d a", said), ["other"])

    def test_a_correct_sound_got_wrong(self):
        rows = all_sounds(self.should, self.should, "b a z a d a".split())
        self.assertEqual([r for _, r in rows].count("false alarm"), 1)

    def test_kinds(self):
        self.assertEqual(kind(("s", "S")), ("substitution", "consonant"))
        self.assertEqual(kind(("aa", "a")), ("substitution", "vowel"))
        self.assertEqual(kind(("a", None)), ("deletion", "vowel"))
        self.assertEqual(kind((None, "n")), ("insertion", "consonant"))
        self.assertEqual(kind(("n", "a")), ("substitution", "mixed"))

    def test_copying_and_listening_on_random_mistakes(self):
        """Whatever the mistakes, a copier only ever guesses and a perfect listener never does."""
        rng, some = random.Random(1), sorted(INVENTORY)
        for _ in range(200):
            should = rng.choices(some, k=20)
            said = [rng.choice(some) if rng.random() < .1 else s for s in should if rng.random() > .05]
            self.assertLessEqual(set(results(all_sounds(should, said, should))), {"expected"})
            rows = all_sounds(should, said, said)
            self.assertLessEqual({r for _, r in rows}, {"said", "right"})


class Spelled(unittest.TestCase):
    def test_same_places_for_both_models(self):
        should, said = "b a s a n t aa".split(), "b a S A y t a".split()
        (one, two), left_out = spelled(should, said, [list("bSt"), list("bst")])
        self.assertEqual((results(one), results(two)), (["said"], ["expected"]))
        self.assertEqual(left_out, 2)                     # n for y, and the short vowel

    def test_doubling_cannot_be_seen(self):
        (rows,), left_out = spelled("b a dd a".split(), "b a d a".split(), [list("bd")])
        self.assertEqual((results(rows), left_out), ([], 1))

    def test_ta_marbuta_is_left_out_for_both(self):
        (one, two), left_out = spelled("b a t a".split(), "b a d a".split(), [list("bd"), ["b", CANT_TELL]])
        self.assertEqual((len(one), len(two), left_out), (1, 1, 1))


class Challenge(unittest.TestCase):
    should, said = "b a s a d a".split(), "b a S a d".split()        # one swap, one drop

    def test_counts_by_hand(self):
        def count(pred):
            c = challenge_counts(self.should, self.said, pred.split())
            return c["TR"], c["FA"], c["TA"], c["FR"]
        self.assertEqual(count("b a S a d"), (2, 0, 4, 0))
        self.assertEqual(count("b a s a d a"), (0, 2, 4, 0))
        self.assertEqual(count("b a z a d a"), (1, 1, 4, 0))
        self.assertEqual(count("b u S a d"), (2, 0, 3, 1))

    def test_f1_and_per(self):
        self.assertEqual(f1({"TR": 2, "FR": 2, "FA": 0}), (0.5, 1.0, 2 / 3))
        self.assertEqual(f1({"TR": 0, "FR": 0, "FA": 3}), (0.0, 0.0, 0.0))
        self.assertEqual(errors(self.said, self.should), 2)

    def test_ties_fall_like_the_challenge(self):
        self.assertEqual(align(["a"], ["a", "a"]), [(None, "a"), ("a", "a")])
        self.assertEqual(align(["a", "b"], ["c"]), [("a", None), ("b", "c")])


class Wavs(unittest.TestCase):
    def wav(self, channels, rate, *samples):
        out = io.BytesIO()
        with wave.open(out, "wb") as f:
            f.setparams((channels, 2, rate, 0, "NONE", ""))
            f.writeframes(b"".join(s.to_bytes(2, "little", signed=True) for s in samples))
        return out.getvalue()

    def test_two_channels_are_averaged(self):
        self.assertEqual(mono(self.wav(2, 16000, 100, 300, -8, -4)).tolist(), [200, -6])
        self.assertEqual(mono(self.wav(1, 16000, 5, -7)).tolist(), [5, -7])

    def test_another_rate_is_refused(self):
        self.assertRaises(ValueError, mono, self.wav(1, 44100, 1))


class Unfair(unittest.TestCase):
    def test_joining(self):
        self.assertEqual(merged("m a n y a b".split()), "m a yy a b".split())
        self.assertEqual(merged("m i n y a b".split()), "m ii y a b".split())
        self.assertEqual(merged("m i n b a k u l r a".split()), "m i m b a k u rr a".split())
        self.assertEqual(merged("k a m m a l n a n t a a".split()), "k a mm a l n a n t a a".split())

    def test_stopping(self):
        self.assertEqual(paused("b a d a n".split()), "b a d aa".split())
        self.assertEqual(paused("b a d u n".split()), "b a d".split())
        self.assertEqual(paused("b a d i".split()), "b a d".split())
        self.assertEqual(paused("b a d ii".split()), "b a d ii".split())
        self.assertEqual(nearest(["b a d i".split(), "b a d".split()], "b a t".split()), "b a d".split())


class Matching(unittest.TestCase):
    def test_joining_and_doubling(self):
        self.assertEqual(consonants("m i n mm a".split()), consonants("m i mm a".split()))
        self.assertEqual(consonants("b a n y a".split()), consonants("b a yy a".split()))
        self.assertEqual(consonants("q a d tt a".split()), "qt")
        self.assertEqual(consonants("m i n b a".split()), "mmb")
        self.assertEqual(consonants("m a n a b".split()), "mnb")

    def test_start_and_stop(self):
        self.assertTrue(same("bdt", "bdh") and same("bdn", "bd") and same("lbd", "<lbd") and same("bd", "bd"))
        self.assertFalse(same("bdh", "bdt") or same("bd", "bdn") or same("<bd", "bd") or same("bsd", "bSd"))


class Checker(unittest.TestCase):
    def test_truth(self):
        self.assertEqual([truth("s", y) for y in ("s", "S", "z", None, "a", "ss")],
                         ["right", "swap it can warn about", "other swap", "left out", "left out", "doubling"])

    def test_positions(self):
        rows = positions("m a n y a s a d u".split(), "m a n y a S a".split(), list("mysd"))
        self.assertEqual(rows, [(0, "m", "m", False, False), (1, "y", "y", True, False),
                                (2, "s", "S", False, False), (3, "d", None, False, True)])

    def test_a_sound_that_only_one_side_has(self):
        rows = positions("b a t u".split(), "b a t u".split(), list("bh"))     # t in the text, h when stopping
        self.assertEqual([r[0] for r in rows], [0])


class Marks(unittest.TestCase):
    def test_the_rule(self):
        self.assertEqual([mark(a, b) for a in ("flag", "correct") for b in ("flag", "unsure", "correct")],
                         ["red", "yellow", "nothing", "red", "nothing", "nothing"])

    def test_words(self):
        vocab = Vocab(["", *CONSONANTS, A, I, "ا"], 0)
        for text, words in ((f"ب{A}د ك{A}اا", [0, 0, 1]), (f"م{I}ن نن{A}", [0, 0]), (f"ب{A}ب د", [0, 0, 1])):
            self.assertEqual(word_of_each(text, vocab), words)
            self.assertEqual(len(words), len(expected_sounds(text, vocab).judged))


class Files(unittest.TestCase):
    def test_a_whole_run(self):
        with tempfile.TemporaryDirectory() as d:
            def save(name, *rows):
                with (Path(d) / name).open("w", encoding="utf-8", newline="") as f:
                    csv.writer(f).writerows(rows)
                return str(Path(d) / name)
            files = [save("r.csv", ("ID", "Reference_phn"), ("c1", "b a s a d a")),
                     save("l.csv", ("ID", "Annotation_phn"), ("c1", "b a S A d a")),
                     save("m.csv", ("clip", "text"), ("c1", f"ب{A}ص{A}د{A}")),
                     save("t.csv", ("clip", "text"), ("c1", "بسد"))]
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["listen_or_guess.py", *files]), contextlib.redirect_stdout(out):
                listen_or_guess.main()
        text = out.getvalue()
        self.assertIn("TinyASR, visible consonants only: 1 of 1", text)
        self.assertIn("120 MB model: 0 of 1", text)


if __name__ == "__main__":
    unittest.main()
