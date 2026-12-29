"""Run HisnLabs tajweed-v2 on a folder of recordings, on this computer only.

    python fast_test/run_hisnlabs.py recordings/swap scores_hisnlabs

Reads every .wav in the first folder (16 kHz, mono, 16-bit) and writes to the second:
    vocab.json                 the model's symbols, for compare.py
    <clip>.npy                 natural-log probabilities, frames x symbols, for compare.py
    transcripts_<folder>.csv   what the model heard, for swap_test/score.py

Get the model first (23 MB, Apache-2.0). The long number pins the exact version:
    hf download Hisnlabs/tajweed-v2 config.json onnx/model-int8.onnx
        --revision b3b0503d32b4d9a8a0447880b4564fd3e9d69c15 --local-dir models/hisnlabs-tajweed-v2

Needs numpy and onnxruntime.
"""
import argparse
import csv
import json
import wave
from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parent.parent / "models/hisnlabs-tajweed-v2"
RATE = 16000
SILENCE = np.zeros(int(RATE * 0.4), np.float32)  # training clips start and end with silence
MAX_MEL = 3000                                   # 30 s, the longest input the model takes


def read_wav(path):
    with wave.open(str(path)) as f:
        got = (f.getframerate(), f.getnchannels(), f.getsampwidth())
        if got != (RATE, 1, 2):
            raise ValueError(f"{path.name}: need 16000 Hz, 1 channel, 2 bytes, but got {got}")
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768


def mel_filters(n_mels=80, n_fft=400):
    """Triangles that group sound frequencies the way hearing does (Slaney mel scale)."""
    mels = np.linspace(0, 45.245640471924965, n_mels + 2)
    hz = np.where(mels < 15, mels * 200 / 3, 1000 * np.exp(np.log(6.4) / 27 * (mels - 15)))
    ramps = hz[:, None] - np.fft.rfftfreq(n_fft, 1 / RATE)[None, :]
    width = np.diff(hz)[:, None]
    weights = np.maximum(0, np.minimum(-ramps[:-2] / width[:-1], ramps[2:] / width[1:]))
    return (weights * (2 / (hz[2:] - hz[:-2]))[:, None]).astype(np.float32)


def log_mel(audio, n_fft=400, hop=160):
    """Whisper's spectrogram: 80 bands, one column every 10 ms.

    The same steps as faster-whisper's FeatureExtractor, which the model's authors use.
    Written out here to avoid installing that package for one function.
    """
    x = np.pad(audio, n_fft // 2, mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(x, n_fft)[::hop][:-1]
    window = np.hanning(n_fft + 1)[:-1].astype(np.float32)
    power = np.abs(np.fft.rfft(frames * window)) ** 2
    log = np.log10(np.maximum(mel_filters() @ power.T, 1e-10))
    return ((np.maximum(log, log.max() - 8) + 4) / 4).astype(np.float32)


def transcript(lp, symbols, blank=0):
    """Best symbol in each frame, with repeats merged and blanks dropped."""
    best = lp.argmax(axis=1)
    return "".join(symbols[k] for t, k in enumerate(best)
                   if k != blank and (t == 0 or best[t-1] != k))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wavs", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--model", type=Path, default=MODEL)
    args = ap.parse_args()

    import onnxruntime as ort  # here, so the tests don't need it
    config = json.loads((args.model / "config.json").read_text(encoding="utf-8"))
    symbols = [""] + config["phonemes"]          # 0 is the CTC blank
    hafs = np.array([config["riwayat"].index("hafs")], np.int64)
    model = ort.InferenceSession(str(args.model / "onnx/model-int8.onnx"),
                                 providers=["CPUExecutionProvider"])
    clips = sorted(args.wavs.glob("*.wav"))
    if not clips:
        raise SystemExit(f"No .wav files in {args.wavs}")

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "vocab.json").write_text(
        json.dumps({"symbols": symbols, "blank": 0}, ensure_ascii=False), encoding="utf-8")
    rows = []
    for path in clips:
        mel = log_mel(np.concatenate([SILENCE, read_wav(path), SILENCE]))
        mel = mel[:, :mel.shape[1] // 2 * 2]     # the model needs an even number of columns
        if mel.shape[1] > MAX_MEL:
            raise ValueError(f"{path.name}: longer than 29 seconds")
        lp = model.run(["logprobs"], {"mel": mel[None], "riwaya": hafs})[0][0]
        np.save(args.out / f"{path.stem}.npy", lp)
        rows.append((path.stem, transcript(lp, symbols)))
    # Named after the input folder, so a second run doesn't overwrite the first.
    table = args.out / f"transcripts_{args.wavs.resolve().name}.csv"
    with table.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([("clip", "text"), *rows])
    print(f"{len(rows)} clips -> {args.out}")


if __name__ == "__main__":
    main()
