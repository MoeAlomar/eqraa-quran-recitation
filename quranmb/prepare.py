"""Turn the QuranMB download into WAV files and a references.csv, on this computer only.

    python quranmb/prepare.py recordings/quranmb

Get the two open files first (220 MB and 21 KB):
    hf download IqraEval/QuranMB.v2 data/test-00000-of-00001.parquet --repo-type dataset
        --revision 060c74be96b2e947aa5eb4c39eed1b7a16b0a80b --local-dir recordings/quranmb/source/clips
    hf download IqraEval/test_references --repo-type dataset --local-dir recordings/quranmb/source/references

The clips are already 16,000 samples a second, 16 bits. A few have two channels, which are averaged.
Needs numpy and pyarrow.
"""
import csv
import io
import sys
import wave
from pathlib import Path

import numpy as np


def mono(data):
    """One WAV file's bytes -> 16-bit samples, one channel."""
    with wave.open(io.BytesIO(data)) as f:
        if (f.getframerate(), f.getsampwidth()) != (16000, 2):
            raise ValueError(f"need 16000 Hz and 2 bytes, but got {f.getframerate()} and {f.getsampwidth()}")
        x = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, f.getnchannels())
    return np.round(x.mean(axis=1)).astype("<i2")


def main(home):
    import pyarrow.parquet as pq  # here, so the tests don't need it
    clips = pq.read_table(home / "source/clips/data/test-00000-of-00001.parquet").to_pylist()
    refs = pq.read_table(home / "source/references/data/test-00000-of-00001.parquet").to_pylist()
    (home / "clips").mkdir(exist_ok=True)
    failed = []
    for c in clips:
        try:
            samples = mono(c["audio"]["bytes"])
        except (ValueError, wave.Error, EOFError) as e:
            failed.append(f"{c['ID']}: {e}")
            continue
        with wave.open(str(home / "clips" / f"{c['ID']}.wav"), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(samples.tobytes())
    with (home / "references.csv").open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([("ID", "Reference_phn"), *((r["ID"], r["Reference_phn"]) for r in refs)])
    print(f"{len(clips) - len(failed)} clips, {len(refs)} references", *failed, sep="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
