"""Score a folder of recordings with a full-precision model, for fast_test/compare.py.

    python train/score.py runs/first/best recordings/fast scores_first
    python fast_test/compare.py scores_first

Use it once per finished version. Our own test clips must not be used to choose between versions.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from common import drop_eos, load_model, load_vocab, logits


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("model", type=Path)
    ap.add_argument("wavs", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    import torch
    from run_hisnlabs import read_wav
    clips = sorted(args.wavs.glob("*.wav"))
    if not clips:
        raise SystemExit(f"No .wav files in {args.wavs}")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, (_, vocab) = load_model(args.model, device), load_vocab(args.model)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "vocab.json").write_text(
        json.dumps({"symbols": vocab.symbols, "blank": vocab.blank}, ensure_ascii=False), encoding="utf-8")
    for path in clips:
        with torch.no_grad():
            scores, rows = logits(model, [read_wav(path)], device)
        np.save(args.out / f"{path.stem}.npy", drop_eos(scores[0, :rows[0]].float().cpu().numpy()))
    print(f"{len(clips)} clips -> {args.out}")


if __name__ == "__main__":
    main()
