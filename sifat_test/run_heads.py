"""Save every output of Muaalem v3.2, letters and sifat, for a folder of recordings.

    python sifat_test/run_heads.py recordings/fast scores_sifat/fast

Writes <clip>.npz with one array per output: natural-log probabilities, one row per 40 ms.
The model never sees the ayah. Get the model as described in fast_test/run_muaalem.py.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fast_test"))
from run_hisnlabs import RATE, read_wav  # noqa: E402
from run_muaalem import MODEL, load  # noqa: E402


def load_heads(folder, sizes, device):
    """One small linear layer per output. All of them read the same encoder."""
    import torch
    from safetensors import safe_open
    heads = {}
    with safe_open(str(folder / "model.safetensors"), "pt", device=device) as f:
        for level, size in sizes.items():
            w, b = (f.get_tensor(f"level_to_lm_head.{level}.{part}") for part in ("weight", "bias"))
            if w.shape[0] != size:
                raise ValueError(f"{level}: {w.shape[0]} answers in the weights, {size} in vocab.json")
            head = torch.nn.Linear(w.shape[1], size, device="meta")
            head.load_state_dict({"weight": w, "bias": b}, strict=True, assign=True)
            heads[level] = head.eval()
    return heads


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wavs", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--model", type=Path, default=MODEL)
    a = ap.parse_args()
    clips = sorted(a.wavs.glob("*.wav"))
    if not clips:
        raise SystemExit(f"No .wav files in {a.wavs}")
    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"
    vocab = json.loads((a.model / "vocab.json").read_text(encoding="utf-8"))
    extractor, encoder, _ = load(a.model, device)
    heads = load_heads(a.model, {k: len(v) for k, v in vocab.items()}, device)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "levels.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")
    for path in clips:
        with torch.inference_mode():
            x = extractor(read_wav(path), sampling_rate=RATE, return_tensors="pt").to(device)
            hidden = encoder(**x).last_hidden_state
            np.savez(a.out / f"{path.stem}.npz",
                     **{k: h(hidden)[0].float().log_softmax(-1).cpu().numpy() for k, h in heads.items()})
    print(f"{len(clips)} clips, {len(heads)} outputs -> {a.out}")


if __name__ == "__main__":
    main()
