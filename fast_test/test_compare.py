import itertools
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from compare import EXCEPTIONS, Vocab, check, expected_sounds, likelihoods, load_clips, way1, way2

SYMBOLS = ["_"] + sorted(set("ءبتثجحخدذرزسشصضطظعغفقكلمنهويا\u064e\u064f\u0650\u06e5\u06e6ڇں۾"))
VOCAB = Vocab(SYMBOLS, blank=0)


def scores(sounds, p=0.98, frames=2):
    """Fake model output: every symbol heard clearly, in order."""
    ids = []
    for ch in sounds.replace(" ", ""):
        ids += [SYMBOLS.index(ch)] * frames + [0]
    lp = np.full((len(ids), len(SYMBOLS)), (1 - p) / (len(SYMBOLS) - 1))
    lp[np.arange(len(ids)), ids] = p
    return np.log(lp)


def brute_force(lp, wanted):
    """Total probability of every frame path that spells `wanted`, by trying them all."""
    total = 0.0
    for path in itertools.product(range(lp.shape[1]), repeat=lp.shape[0]):
        if wanted([k for k, _ in itertools.groupby(path) if k != 0]):
            total += np.exp(sum(lp[t, k] for t, k in enumerate(path)))
    return np.log(total)


class Likelihoods(unittest.TestCase):
    def check(self, tokens, long, sub):
        rng = np.random.default_rng(0)
        lp = np.log(rng.dirichlet(np.ones(4), size=6))
        base, swapped, deleted = likelihoods(lp, tokens, long, [1, 2, 3], 0)

        def spells(seq):
            def ok(out):
                want = list(seq)
                pos = 0
                for tok, is_long in want:
                    if pos >= len(out) or out[pos] != tok:
                        return False
                    pos += 1
                    while is_long and pos < len(out) and out[pos] == tok:
                        pos += 1
                return pos == len(out)
            return ok

        seq = list(zip(tokens, long))
        self.assertAlmostEqual(base, brute_force(lp, spells(seq)), places=8)
        for i in range(len(seq)):
            for k, c in enumerate([1, 2, 3]):
                alt = seq[:i] + [(c, long[i])] + seq[i+1:]
                if any(alt[j][0] == alt[j+1][0] and (alt[j][1]) for j in range(len(alt) - 1)):
                    continue  # greedy checker above can't split these; covered by plain cases
                self.assertAlmostEqual(swapped[i, k], brute_force(lp, spells(alt)), places=8)
            cut = seq[:i] + seq[i+1:]
            if any(cut[j][0] == cut[j+1][0] and cut[j][1] for j in range(len(cut) - 1)):
                continue
            self.assertAlmostEqual(deleted[i], brute_force(lp, spells(cut)), places=8)

    def test_matches_brute_force(self):
        self.check([1, 2, 3], [False, False, False], None)

    def test_matches_brute_force_with_repeats_and_long_sounds(self):
        self.check([1, 2, 1], [False, True, False], None)
        self.check([2, 1], [True, False], None)


class Ways(unittest.TestCase):
    exp = expected_sounds("ضَررب هُوَ", VOCAB)

    def test_correct(self):
        lp = scores("ضَررب هُوَ")
        self.assertEqual(set(way1(lp, self.exp, VOCAB)), {"correct"})
        self.assertEqual({v for v, _ in way2(lp, self.exp, VOCAB)}, {"correct"})

    def test_length_is_not_judged(self):
        lp = scores("ضَرررررب هُوَ")
        self.assertEqual(set(way1(lp, self.exp, VOCAB)), {"correct"})
        self.assertEqual({v for v, _ in way2(lp, self.exp, VOCAB)}, {"correct"})

    def test_likely_mistake_is_flagged(self):
        lp = scores("ظَررب هُوَ")
        self.assertEqual(way1(lp, self.exp, VOCAB)[0], "flag")
        self.assertEqual(way2(lp, self.exp, VOCAB)[0], ("flag", "ظ"))

    def test_unlikely_sound_is_unsure_in_way2(self):
        lp = scores("مَررب هُوَ")
        self.assertEqual(way1(lp, self.exp, VOCAB)[0], "flag")
        self.assertEqual(way2(lp, self.exp, VOCAB)[0][0], "unsure")

    def test_missing_sound(self):
        lp = scores("ضَررب ُوَ")
        self.assertEqual(way1(lp, self.exp, VOCAB)[3], "flag")
        self.assertEqual(way2(lp, self.exp, VOCAB)[3][0], "unsure")

    def test_unclear_sound_is_not_flagged_by_way2(self):
        lp = scores("ظَررب هُوَ", frames=1)
        a, b = SYMBOLS.index("ض"), SYMBOLS.index("ظ")
        lp[0, a], lp[0, b] = np.log(0.45), np.log(0.53)
        self.assertEqual(way1(lp, self.exp, VOCAB)[0], "flag")
        self.assertEqual(way2(lp, self.exp, VOCAB)[0][0], "unsure")


class Exceptions(unittest.TestCase):
    SOUNDS = "لَستَ مُصَيطِر"      # a made-up line with one saad and one seen

    def verdicts(self, said, **place):
        res = check({"kind": "normal", "sounds": self.SOUNDS, **place}, scores(said), VOCAB)
        return set(res[1]), set(res[2])

    def test_both_sounds_are_correct_at_the_exceptions(self):
        self.assertEqual(set(EXCEPTIONS), {(88, 22), (52, 37)})
        for sura, aya in EXCEPTIONS:
            for said in (self.SOUNDS, self.SOUNDS.replace("ص", "س")):
                self.assertEqual(self.verdicts(said, sura=sura, aya=aya), ({"correct"}, {"correct"}))

    def test_other_sounds_are_still_noticed_there(self):
        one, two = self.verdicts(self.SOUNDS.replace("ص", "م"), sura=88, aya=22)
        self.assertIn("flag", one)
        self.assertIn("unsure", two)

    def test_the_other_seen_in_the_ayah_is_not_excused(self):
        one, two = self.verdicts(self.SOUNDS.replace("س", "ص"), sura=88, aya=22)
        self.assertIn("flag", one)
        self.assertIn("flag", two)

    def test_no_exception_elsewhere(self):
        one, two = self.verdicts(self.SOUNDS.replace("ص", "س"), sura=88, aya=21)
        self.assertIn("flag", one)
        self.assertIn("flag", two)


class Data(unittest.TestCase):
    def test_every_clip_is_readable(self):
        clips = load_clips()
        self.assertEqual(len(clips), 80 + 2 * 3160)   # both tests, and the volunteers' ayat at two speeds
        for c in clips.values():
            exp = expected_sounds(c["sounds"], VOCAB)
            self.assertTrue(exp.judged)
            if "from" in c:
                self.assertEqual(sum(exp.names[i] == c["from"] for i in exp.judged), 1)

    def test_unknown_symbol_is_an_error(self):
        with self.assertRaises(ValueError):
            expected_sounds("abc", VOCAB)


if __name__ == "__main__":
    unittest.main()
