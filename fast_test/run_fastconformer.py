"""Run Muaalem's browser-size model on a folder of recordings, on this computer only.

    python fast_test/run_fastconformer.py recordings/fast scores_fastconformer_int8
    python fast_test/run_fastconformer.py recordings/fast scores_fastconformer_full --full

The first is the compressed version (120 MB), which is what a browser runs. --full is
the uncompressed one (431 MB). Both run on the processor, not the GPU.
Writes the same files as run_hisnlabs.py: vocab.json, <clip>.npy, transcripts_<folder>.csv.

Get the model first. The long number pins the exact version:
    hf download obadx/muaalem-fastconformer-base-v1 vocab.json LICENSE NOTICE
        fastconformer_streaming_processor_f32.tflite fastconformer_streaming_int8.tflite
        fastconformer_streaming_f32.tflite
        --revision 6fe7b3ad531f202e5e0f828277fa24b67d061e08
        --local-dir models/muaalem-fastconformer-base-v1
Its licence is QML 1.1: Apache-2.0 plus extra conditions. Read LICENSE before shipping it.

Needs numpy and ai-edge-litert.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from run_hisnlabs import read_wav, transcript

MODEL = Path(__file__).resolve().parent.parent / "models/muaalem-fastconformer-base-v1"
# The model listens in fixed pieces, and carries its memory from one piece to the next.
# These sizes come from its LITERT_STREAMING.md.
HOP, FRONT = 160, 120                # samples per spectrogram column; zeros before each piece
PIECE, STEP = 8560, 8320             # samples per piece; samples between the starts of two pieces
FIRST, NEW, OVERLAP = 49, 52, 5      # columns: in the first model step; new in later ones; repeated
WIDTH = NEW + OVERLAP                # columns per model step
PHONEMES, CACHES = 4, slice(12, 15)  # places in the model's list of outputs


def spectrogram(audio, processor):
    """80 bands, one column every 10 ms, made piece by piece as the browser does."""
    n = max(1, (len(audio) - PIECE) // STEP + 2)
    parts = []
    for i in range(n):
        piece = audio[i * STEP:i * STEP + PIECE]
        x = np.zeros((1, FRONT + PIECE), np.float32)
        x[0, FRONT:FRONT + len(piece)] = piece
        mel = processor(x, np.array([x.shape[1]], np.int32))[0][0]
        # Columns at the edges of a piece are incomplete. The next piece has them whole.
        parts.append(mel[:, :-1] if i == 0 else mel[:, 2:] if i == n - 1 else mel[:, 2:-1])
    return np.concatenate(parts, axis=1)[:, :(len(audio) + FRONT) // HOP + 1]


def model_steps(mel):
    """Cut the spectrogram into what the model takes at each step, with zeros at the ends."""
    padded = np.pad(mel, ((0, 0), (WIDTH - FIRST, WIDTH)))
    starts = [0] + list(range(FIRST - OVERLAP, mel.shape[1], NEW))
    return [padded[None, :, s + (WIDTH - FIRST if s else 0):][:, :, :WIDTH] for s in starts]


def drop_eos(logits):
    """Natural-log probabilities, with the model's extra [EOS] symbol counted as blank.

    The model's own decoder drops both. This leaves the same symbols as the other models.
    """
    x = logits.astype(np.float64)
    lp = x - np.logaddexp.reduce(x, axis=1, keepdims=True)
    return np.column_stack([np.logaddexp(lp[:, 0], lp[:, 1]), lp[:, 2:]]).astype(np.float32)


def symbols_in_order(vocab):
    """The symbols by number, without [EOS], and with the blank as an empty string at 0."""
    by_id = [s for s, _ in sorted(vocab["phonemes"].items(), key=lambda x: x[1])]
    if by_id[:2] != ["[PAD]", "[EOS]"] or sorted(vocab["phonemes"].values()) != list(range(len(by_id))):
        raise ValueError("vocab.json is not what this script expects")
    return [""] + by_id[2:]


def load(path, threads):
    """A function that runs one LiteRT file: inputs in order -> list of outputs in order."""
    from ai_edge_litert.interpreter import Interpreter
    net = Interpreter(model_path=str(path), num_threads=threads)
    net.allocate_tensors()
    ins, outs = net.get_input_details(), net.get_output_details()

    def run(*inputs):
        for d, x in zip(ins, inputs, strict=True):
            net.set_tensor(d["index"], x)
        net.invoke()
        return [net.get_tensor(d["index"]) for d in outs]
    run.empty_caches = lambda: [np.zeros(d["shape"], d["dtype"]) for d in ins[1:]]
    return run


def raw_scores(audio, processor, model):
    """The phoneme scores before drop_eos, one row per 40 ms."""
    mel = spectrogram(audio, processor)
    caches, rows = model.empty_caches(), []
    for step in model_steps(mel):
        out = model(step, *caches)
        rows.append(out[PHONEMES][0])
        caches = out[CACHES]
    # The last step is padded. Keep only the rows that cover real sound.
    return np.concatenate(rows)[:(mel.shape[1] // 2 + 1) // 2 + 1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wavs", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--full", action="store_true", help="use the uncompressed version")
    ap.add_argument("--model", type=Path, default=MODEL)
    args = ap.parse_args()
    clips = sorted(args.wavs.glob("*.wav"))
    if not clips:
        raise SystemExit(f"No .wav files in {args.wavs}")
    symbols = symbols_in_order(json.loads((args.model / "vocab.json").read_text(encoding="utf-8")))
    processor = load(args.model / "fastconformer_streaming_processor_f32.tflite", 1)
    model = load(args.model / f"fastconformer_streaming_{'f32' if args.full else 'int8'}.tflite", 4)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "vocab.json").write_text(
        json.dumps({"symbols": symbols, "blank": 0}, ensure_ascii=False), encoding="utf-8")
    rows = []
    for path in clips:
        lp = drop_eos(raw_scores(read_wav(path), processor, model))
        np.save(args.out / f"{path.stem}.npy", lp)
        rows.append((path.stem, transcript(lp, symbols)))
    # Named after the input folder, so a second run doesn't overwrite the first.
    table = args.out / f"transcripts_{args.wavs.resolve().name}.csv"
    with table.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([("clip", "text"), *rows])
    print(f"{len(rows)} clips -> {args.out}")


if __name__ == "__main__":
    main()
