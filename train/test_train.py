"""python train/test_train.py      Everything except the last class runs without torch."""
import contextlib
import csv
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

import common
import prepare
import train

SYMBOLS = ["[PAD]", "[EOS]", *common.compare.CONSONANTS, *"اۥۦَُِ"]
IDS = {s: i for i, s in enumerate(SYMBOLS)}


class Prepare(unittest.TestCase):
    def row(self, first, last, **more):
        return {"has_quran": True, "phonemes": "بَ", "duration_seconds": 5,
                "start_span": {"sura_idx": first[0], "aya_idx": first[1], "word": 0},
                "end_span": {"sura_idx": last[0], "aya_idx": last[1], "word": 3}, **more}

    def test_test_ayat_are_held_out(self):
        blocked = prepare.held_out()
        self.assertEqual(len(blocked), 31)
        self.assertTrue({(5, 109), (79, 16), (93, 1)} <= blocked)

    def test_a_clip_that_contains_a_held_out_ayah_is_refused(self):
        blocked = {(93, 1)}
        self.assertFalse(prepare.usable(self.row((93, 1), (93, 1)), blocked, 15))
        self.assertFalse(prepare.usable(self.row((92, 20), (93, 3)), blocked, 15))
        self.assertTrue(prepare.usable(self.row((93, 2), (93, 3)), blocked, 15))

    def test_clips_we_cannot_place_or_that_are_too_long_are_refused(self):
        ok = self.row((2, 5), (2, 5))
        for change in ({"start_span": None}, {"duration_seconds": 16}, {"has_quran": False}, {"phonemes": ""}):
            self.assertFalse(prepare.usable({**ok, **change}, set(), 15))

    def test_development_reciters_are_fixed_and_the_right_number(self):
        ids = [str(i) for i in range(22)]
        self.assertEqual(prepare.pick_dev(ids, 3), prepare.pick_dev(ids[::-1], 3))
        self.assertEqual(len(prepare.pick_dev(ids, 3)), 3)


class Pieces(unittest.TestCase):
    def test_edits(self):
        self.assertEqual(common.edits([1, 2, 3], [1, 3]), 1)
        self.assertEqual(common.edits([1, 2, 3], [1, 4, 3, 5]), 2)
        self.assertEqual(common.edits([], [1]), 1)

    def test_rows_needed_counts_the_gap_between_equal_sounds(self):
        self.assertEqual(common.rows_needed([5, 5, 5, 6]), 6)

    def test_unknown_sound_is_an_error(self):
        with self.assertRaises(KeyError):
            common.encode("ب?", IDS)

    def test_batches_use_every_clip_once_and_respect_the_limit(self):
        rows = [{"file": i, "seconds": str(1 + i % 9)} for i in range(100)]
        got = train.batches(rows, 20, np.random.default_rng(0))
        self.assertEqual(sorted(r["file"] for b in got for r in b), list(range(100)))
        self.assertTrue(all(len(b) * max(float(r["seconds"]) for r in b) <= 20 for b in got))

    def test_vary_never_makes_a_clip_too_short_for_its_label(self):
        rng = np.random.default_rng(0)
        audio, target = np.ones(640 * 12, np.float32) * .1, list(range(2, 11))
        with mock.patch.object(train, "faster", lambda a, r: a[:int(len(a) / r)]):
            for _ in range(200):
                self.assertGreater(len(train.vary(audio, target, rng)) / 640, common.rows_needed(target))

    def test_choosing_a_version_punishes_false_alarms_and_hidden_mistakes(self):
        def result(**change):
            return {"dev": {**dict(sounds=100, wrong=5, judged=100, unsure=5, flag=0, caught=100), **change}}
        self.assertGreater(train.goal(result(flag=1, unsure=0)), train.goal(result()))
        self.assertTrue(train.still_strict(result(caught=97), result()))
        self.assertFalse(train.still_strict(result(caught=96), result()))


class Judge(unittest.TestCase):
    """evaluate() with made-up scores in place of a model."""

    def run_with(self, heard, label):
        import torch
        lp = np.full((2 * len(heard) + 1, len(SYMBOLS)), 1e-6)
        lp[:, 0] = 1
        for t, s in enumerate(heard):
            lp[2 * t + 1] = 1e-6
            lp[2 * t + 1, IDS[s]] = 1
        fake = torch.from_numpy(np.log(lp))[None], torch.tensor([len(lp)])
        vocab = common.compare.Vocab([""] + SYMBOLS[2:], 0)
        with mock.patch.object(common, "logits", lambda *a: fake):
            return common.evaluate(None, [(np.zeros(9), label)], vocab, "cpu")

    def test_right_sounds_pass_and_a_swapped_expectation_is_caught(self):
        n = self.run_with("بَصَر", "بَصَر")
        self.assertEqual((n["wrong"], n["flag"], n["unsure"], n["swaps"], n["caught"]), (0, 0, 0, 1, 1))

    def test_a_misheard_sound_is_a_false_alarm(self):
        n = self.run_with("بَسَر", "بَصَر")
        self.assertEqual((n["wrong"], n["flag"], n["caught"]), (1, 1, 0))


@unittest.skipUnless(importlib.util.find_spec("nemo"), "needs the packages in train/requirements.txt")
class WholeRun(unittest.TestCase):
    """A tiny model learns a made-up language where every sound is a tone. No Quran audio."""

    def test_learns_saves_and_loads(self):
        import torch
        from quran_muaalem.modeling_fastconformer_cache_aware import (
            FastConformerCacheAwareMultilevelCTC as Model, FastConformerCacheAwareMultilevelCTCConfig as Config)
        torch.manual_seed(0)
        torch.set_num_threads(4)
        rng = np.random.default_rng(0)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "source").mkdir()
            (tmp / "data/wav").mkdir(parents=True)
            config = Config(level_to_vocab_size={"phonemes": len(SYMBOLS), "other": 4},
                            level_to_loss_weight={"phonemes": 1.0}, n_layers=2, d_model=96, n_heads=4,
                            subsampling_conv_channels=32, att_context_size=[78, 12], dropout=0.0,
                            dropout_pre_encoder=0.0, dropout_att=0.0)
            (tmp / "source/config.json").write_text(json.dumps(config.to_dict()), encoding="utf-8")
            (tmp / "source/vocab.json").write_text(json.dumps({"phonemes": IDS}), encoding="utf-8")
            common.save_model(Model(config), tmp / "source", tmp / "base")
            rows = [("job", "file", "reciter", "speed", "seconds", "sounds")]
            used = "بصسضظ"
            for i in range(72):
                job = "train" if i < 60 else "dev" if i < 66 else "qdat"
                # Training clips are longer than the others, so the position table grows while training.
                said = [used[k] for k in rng.integers(len(used), size=rng.integers(4, 9) if i < 60 else 4)]
                t = np.arange(3200) / 16000
                tones = [np.concatenate([np.sin(2 * np.pi * (300 + 700 * used.index(s)) * t) * .3,
                                         np.zeros(1600)]) for s in said]
                x = (np.concatenate([np.zeros(1600), *tones]) * 32767).astype("<i2")
                with wave.open(str(tmp / f"data/wav/{i}.wav"), "wb") as f:
                    f.setnchannels(1), f.setsampwidth(2), f.setframerate(16000), f.writeframes(x.tobytes())
                rows.append((job, f"wav/{i}.wav", job, "", f"{len(x) / 16000:.2f}", "".join(said)))
            with (tmp / "data/manifest.csv").open("w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows(rows)

            argv = ["train.py", str(tmp / "data"), str(tmp / "run"), "--model", str(tmp / "base"), "--steps", "450",
                    "--every", "225", "--rate", "3e-3", "--join", "1", "--seconds", "20"]
            out = io.StringIO()
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out):
                train.main()
            print(out.getvalue())
            log = [json.loads(line) for line in (tmp / "run/log.jsonl").read_text().splitlines()]
            self.assertLess(log[-1]["dev"]["wrong"], 0.3 * log[0]["dev"]["wrong"])

            last = common.load_model(tmp / "run/last")
            self.assertFalse(torch.equal(last.level_to_lm_head["phonemes"].weight,
                                         common.load_model(tmp / "base").level_to_lm_head["phonemes"].weight))

            # The saved model gives the same answers after loading. The unused head must not change.
            saved, base = common.load_model(tmp / "run/best"), common.load_model(tmp / "base")
            _, vocab = common.load_vocab(tmp / "run/best")
            from run_hisnlabs import read_wav
            clips = [(read_wav(tmp / "data" / r[1]), r[5]) for r in rows[1:] if r[0] == "dev"]
            best = min(log, key=lambda r: r["goal"])
            self.assertEqual(common.evaluate(saved, clips, vocab, "cpu"), best["dev"])
            self.assertTrue(torch.equal(saved.level_to_lm_head["other"].weight, base.level_to_lm_head["other"].weight))


if __name__ == "__main__":
    unittest.main()
