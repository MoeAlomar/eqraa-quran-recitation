"""python -m unittest discover sifat_test   (made-up scores, no model). Needs numpy and quran-transcript."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import listen  # noqa: E402
from compare import CONSONANTS, load_clips  # noqa: E402

SYMBOLS = ["[PAD]", *CONSONANTS, "ا", "ۦ", "ۥ", "َ", "ُ", "ِ", "ں", "۾", "ڇ"]
LEVELS = {"phonemes": {s: i for i, s in enumerate(SYMBOLS)},
          "tikraar": {"[PAD]": 0, "[مكرر]": 1, "[لا تكرار]": 2},
          "istitala": {"[PAD]": 0, "[مستطيل]": 1, "[لا إستطالة]": 2}}


def scores(ids, size, sure=0.9):
    """Each answer for one row, with a silent row after it."""
    rows = np.full((2 * len(ids), size), (1 - sure) / (size - 1))
    for t, i in enumerate(ids):
        rows[2 * t, i] = rows[2 * t + 1, 0] = sure
    return np.log(rows)


def clip(sounds, letter_heard=None, sifa_heard=None):
    """A clip said as written. letter_heard and sifa_heard change what an output hears for ر."""
    text = "".join(sounds.split())
    lp = {"phonemes": scores([LEVELS["phonemes"][letter_heard if letter_heard and c == "ر" else c] for c in text], len(SYMBOLS))}
    for k, (letter, _, _) in listen.SIFAT.items():
        flip = sifa_heard if k == "tikraar" else None
        lp[k] = scores([1 if (g == letter) != bool(flip and g == flip) else 2 for g in listen.groups(sounds)], 3)
    return lp


class Listen(unittest.TestCase):
    sounds = "بِرَبِضَ"

    def got(self, **kw):
        return {w: (h, {k: v > 0 for k, v in g.items()}) for w, h, g in listen.judge(clip(self.sounds, **kw), self.sounds, LEVELS)}

    def test_agrees_when_all_is_right(self):
        for w, (h, objects) in self.got().items():
            self.assertEqual((h, objects), (w, {"tikraar": False, "istitala": False}))

    def test_objects_when_takrar_is_missing(self):
        got = self.got(sifa_heard="ر")
        self.assertEqual(got["ر"], ("ر", {"tikraar": True, "istitala": False}))
        self.assertFalse(got["ض"][1]["tikraar"] or got["ب"][1]["tikraar"])

    def test_objects_when_another_letter_gets_takrar(self):
        self.assertTrue(self.got(sifa_heard="ض")["ض"][1]["tikraar"])

    def test_the_letter_output_is_read_separately(self):
        self.assertEqual(self.got(letter_heard="ل")["ر"], ("ل", {"tikraar": False, "istitala": False}))

    def test_every_real_text_splits_the_same_way(self):
        for name, c in load_clips().items():
            lp = clip(c["sounds"])
            got = listen.judge(lp, c["sounds"], LEVELS)
            self.assertIsNotNone(got, name)
            self.assertFalse([w for w, h, g in got if h != w or max(g.values()) > 0], name)

    def test_the_sifat_follow_the_letter_in_the_package(self):
        """takrar is on every ر and nothing else, istitala on every ض and nothing else."""
        from quran_transcript import Aya, MoshafAttributes, quran_phonetizer
        m = MoshafAttributes(rewaya="hafs", madd_monfasel_len=4, madd_mottasel_len=4, madd_mottasel_waqf=4, madd_aared_len=4)
        for sura in range(78, 115):
            for aya in range(1, Aya(sura, 1).get().num_ayat_in_sura + 1):
                out = quran_phonetizer(Aya(sura, aya).get().uthmani, m, remove_spaces=True)
                self.assertEqual([s.phonemes[0] for s in out.sifat], listen.groups(out.phonemes))
                for s in out.sifat:
                    self.assertEqual((s.tikraar == "mokarar", s.istitala == "mostateel"), (s.phonemes[0] == "ر", s.phonemes[0] == "ض"))

    def test_pairs(self):
        """The two outputs are read separately, and the text's own letter doesn't decide the answer."""
        for text in ("بَضَر", "بَظَر"):
            target = text[2]
            for heard in "ضظ":
                for sifa in (True, False):
                    lp = clip(text)
                    lp["phonemes"] = scores([LEVELS["phonemes"][heard if c == target else c] for c in text], len(SYMBOLS))
                    lp["istitala"] = scores([1 if g == target and sifa else 2 for g in listen.groups(text)], 3)
                    letter, istitala = listen.lean(lp, text, LEVELS, target)
                    self.assertEqual((letter > 0, istitala > 0), (heard == "ض", sifa))

    def test_pairs_report(self):
        items = {c: v for c, v in load_clips().items() if v["kind"] in ("ok", "swap") and v["from"] in "ضظ"}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "levels.json").write_text(json.dumps(LEVELS, ensure_ascii=False), encoding="utf-8")
            for name, c in items.items():      # a model that always hears the text: right for ok, wrong for swap
                np.savez(Path(d) / f"{name}.npz", **clip(c["sounds"]))
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                listen.pairs(d)
        n = len(items) // 2
        self.assertIn(f"{n} phrases", text.getvalue())
        self.assertIn(f"wrong: {n}; istitala is right in 0 of them", text.getvalue())

    def test_heavy(self):
        """A model that listens notices every flipped ر. One that repeats the rule notices none."""
        from build import MOSHAF
        from quran_transcript import Aya, quran_phonetizer
        weights = {"[PAD]": 0, "[مفخم]": 1, "[مرقق]": 2, "[أدنى المفخم]": 3}
        plan = json.loads((Path(listen.__file__).parent / "heavy.json").read_text(encoding="utf-8"))
        for listens, noticed in ((True, 10), (False, 0)):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "levels.json").write_text(json.dumps({**LEVELS, "tafkheem_or_taqeeq": weights}), encoding="utf-8")
                for p in plan:
                    out = quran_phonetizer(Aya(p["sura"], p["aya"]).get().uthmani, MOSHAF, remove_spaces=True)
                    for kind in ("right", "flipped"):
                        ids = [weights[listen.WEIGHT[s.tafkheem_or_taqeeq]] for s in out.sifat]
                        [i] = [i for i, s in enumerate(out.sifat) if s.phonemes[0] == "ر"]
                        self.assertEqual(ids[i], 1 if p["right"] == "heavy" else 2)
                        if listens and kind == "flipped":
                            ids[i] = 3 - ids[i]
                        np.savez(Path(d) / f"{p['id']}_{kind}.npz", tafkheem_or_taqeeq=scores(ids, 4),
                                 phonemes=scores([LEVELS["phonemes"]["ر"]], len(SYMBOLS)))
                text = io.StringIO()
                with contextlib.redirect_stdout(text):
                    listen.heavy(d)
            self.assertIn(f"flipped ر noticed: {noticed} of 10", text.getvalue())
            self.assertIn("right ر objected to: 0 of 10", text.getvalue())
            self.assertIn("letter output wrote ر: right 10, flipped 10, of 10", text.getvalue())

    def test_report(self):
        text = io.StringIO()
        rows = [("ر", "ر", "ر", {"tikraar": 1.0, "istitala": -1}), ("ر", "l", "ر", {"tikraar": 2.0, "istitala": -1}),
                ("ب", "ب", "ب", {"tikraar": -1, "istitala": -1})]
        with contextlib.redirect_stdout(text):
            listen.report([rows, None])
        self.assertIn("1 clips scored, 1 left out, 3 consonants", text.getvalue())
        self.assertEqual(text.getvalue().count("wrote ر: 1 objections, 0 none"), 2)
        self.assertIn("ر's sifa in 0 of 1", text.getvalue())


if __name__ == "__main__":
    unittest.main()
