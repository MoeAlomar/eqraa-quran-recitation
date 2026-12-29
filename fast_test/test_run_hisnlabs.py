import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from run_hisnlabs import log_mel, read_wav, transcript


class RunHisnlabs(unittest.TestCase):
    def test_transcript_merges_repeats_and_drops_blanks(self):
        frames = [0, 1, 1, 0, 1, 2, 2, 0]        # a blank between two 1s keeps both
        self.assertEqual(transcript(np.eye(3)[frames], ["", "a", "b"]), "aab")

    def test_log_mel_has_80_bands_and_a_column_every_10_ms(self):
        tone = np.sin(2 * np.pi * 1000 * np.arange(16000) / 16000).astype(np.float32)
        mel = log_mel(tone)
        self.assertEqual(mel.shape, (80, 100))
        # A 1000 Hz tone sits at 15 on the mel scale, which runs to 45.2 over 81 steps.
        self.assertAlmostEqual(mel[:, 50].argmax(), 15 / 45.2456 * 81 - 1, delta=1)

    def test_wrong_sample_rate_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.wav"
            with wave.open(str(path), "wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(44100)
                f.writeframes(b"\0\0" * 100)
            with self.assertRaises(ValueError):
                read_wav(path)


if __name__ == "__main__":
    unittest.main()
