import unittest

import numpy as np

from run_fastconformer import drop_eos, model_steps, spectrogram, symbols_in_order


class RunFastConformer(unittest.TestCase):
    def test_eos_is_counted_as_blank(self):
        lp = drop_eos(np.log(np.array([[1., 2., 3., 4.]])))
        np.testing.assert_allclose(np.exp(lp), [[.3, .3, .4]], rtol=1e-6)

    def test_symbols_leave_out_eos(self):
        vocab = {"[EOS]": 1, "ب": 3, "[PAD]": 0, "ء": 2}
        self.assertEqual(symbols_in_order({"phonemes": vocab}), ["", "ء", "ب"])
        with self.assertRaises(ValueError):
            symbols_in_order({"phonemes": {"[PAD]": 0, "ء": 1}})

    def test_every_spectrogram_column_reaches_the_model_once_as_new(self):
        for n in (30, 49, 50, 101, 300):
            mel = np.arange(1, n + 1, dtype=np.float32)[None]
            steps = [s[0, 0] for s in model_steps(mel)]
            self.assertTrue(all(len(s) == 57 for s in steps))
            new = np.concatenate([steps[0][8:]] + [s[5:] for s in steps[1:]])
            np.testing.assert_array_equal(new[new > 0], mel[0])

    def test_spectrogram_pieces_join_without_a_gap(self):
        # A stand-in processor whose column t holds the sample at its centre.
        def processor(x, _):
            centres = np.minimum(np.arange(55) * 160, x.shape[1] - 1)
            return [np.repeat(x[:, None, centres], 80, axis=1)]
        for n in (5000, 8560, 8561, 40000):
            mel = spectrogram(np.arange(1, n + 1, dtype=np.float32), processor)
            self.assertEqual(mel.shape, (80, (n + 120) // 160 + 1))
            got = mel[0][mel[0] > 0]
            self.assertTrue((np.diff(got[:-1]) == 160).all())


if __name__ == "__main__":
    unittest.main()
