"""Run the Muaalem teacher model on a folder of recordings, on this computer only.

    python fast_test/run_muaalem.py recordings/fast scores_muaalem

Writes the same files as run_hisnlabs.py: vocab.json, <clip>.npy, transcripts_<folder>.csv.
These are the model's raw sounds. It is never shown the ayah.

Get the model first (2.4 GB). The long number pins the exact version:
    hf download obadx/muaalem-model-v3_2 config.json vocab.json preprocessor_config.json
        model.safetensors LICENSE NOTICE
        --revision c878d76cacfe82adba0ca345fcac8f852c11a517 --local-dir models/muaalem-v3_2
Its licence is QML 1.1: Apache-2.0 plus extra conditions. Read LICENSE before shipping it.

Needs torch and transformers. Uses the GPU if there is one.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from run_hisnlabs import RATE, read_wav, transcript

MODEL = Path(__file__).resolve().parent.parent / "models/muaalem-v3_2"


def symbols_in_order(vocab, size):
    """The phoneme symbols by number, with the CTC blank as an empty string at 0."""
    by_id = {i: s for s, i in vocab["phonemes"].items()}
    if sorted(by_id) != list(range(size)) or by_id[0] != "[PAD]":
        raise ValueError("vocab.json does not match the model's phoneme output")
    return [""] + [by_id[i] for i in range(1, size)]


def load(folder, device):
    """The model's encoder and its phoneme head. Its ten other heads describe how
    each sound is made (sifat), and we don't use them."""
    import torch
    from safetensors import safe_open
    from transformers import AutoFeatureExtractor, Wav2Vec2BertConfig, Wav2Vec2BertModel

    config = Wav2Vec2BertConfig.from_dict(json.loads((folder / "config.json").read_text(encoding="utf-8")))
    with torch.device("meta"):                   # shapes only: the weights come from the file
        encoder = Wav2Vec2BertModel(config)
        head = torch.nn.Linear(config.output_hidden_size, config.level_to_vocab_size["phonemes"])
    parts = {"wav2vec2_bert.": {}, "level_to_lm_head.phonemes.": {}}
    with safe_open(str(folder / "model.safetensors"), "pt", device=device) as f:
        for name in f.keys():
            for start, weights in parts.items():
                if name.startswith(start):
                    weights[name[len(start):]] = f.get_tensor(name)
    # Strict: a missing or unexpected weight is an error.
    for module, weights in zip((encoder, head), parts.values()):
        module.load_state_dict(weights, strict=True, assign=True)
        module.eval()
    return AutoFeatureExtractor.from_pretrained(folder), encoder, head


def log_probs(audio, extractor, encoder, head):
    """Natural-log probabilities, one row per 40 ms."""
    import torch
    with torch.inference_mode():
        inputs = extractor(audio, sampling_rate=RATE, return_tensors="pt").to(head.weight.device)
        return head(encoder(**inputs).last_hidden_state)[0].log_softmax(-1).cpu().numpy()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wavs", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--model", type=Path, default=MODEL)
    args = ap.parse_args()
    clips = sorted(args.wavs.glob("*.wav"))
    if not clips:
        raise SystemExit(f"No .wav files in {args.wavs}")

    import torch  # here, so the tests don't need it
    parts = load(args.model, "cuda" if torch.cuda.is_available() else "cpu")
    vocab = json.loads((args.model / "vocab.json").read_text(encoding="utf-8"))
    symbols = symbols_in_order(vocab, parts[-1].out_features)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "vocab.json").write_text(
        json.dumps({"symbols": symbols, "blank": 0}, ensure_ascii=False), encoding="utf-8")
    rows = []
    for path in clips:
        lp = log_probs(read_wav(path), *parts)
        np.save(args.out / f"{path.stem}.npy", lp)
        rows.append((path.stem, transcript(lp, symbols)))
    # Named after the input folder, so a second run doesn't overwrite the first.
    table = args.out / f"transcripts_{args.wavs.resolve().name}.csv"
    with table.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([("clip", "text"), *rows])
    print(f"{len(rows)} clips -> {args.out}")


if __name__ == "__main__":
    main()
