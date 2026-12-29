"""Parts shared by the training scripts: the model, its symbols, and the scores we report."""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "fast_test"))
import compare  # noqa: E402
from run_fastconformer import drop_eos, symbols_in_order  # noqa: E402

BASE = ROOT / "models/muaalem-fastconformer-base-v1"
RATE, FRAME = 16000, 640             # samples per second; samples per row of scores (40 ms)
BLANK, EOS = 0, 1
KEEP = ("config.json", "vocab.json", "processor_config.json", "tokenizer_config.json",
        "added_tokens.json", "LICENSE", "NOTICE")


def load_model(folder, device="cpu"):
    """The full-precision model. Every weight must match by name and shape, or it stops."""
    import torch
    from quran_muaalem.modeling_fastconformer_cache_aware import (
        FastConformerCacheAwareMultilevelCTC as Model, FastConformerCacheAwareMultilevelCTCConfig as Config)
    from quran_muaalem.modeling_fastconformer_cache_aware.modeling_fastconformer_cache_aware_ctc import (
        MuaalemConformerEncoder as Encoder)
    from safetensors.torch import load_file

    if not getattr(Encoder, "accepts_bypass", False):
        # Newer NeMo passes one extra argument that this package doesn't know. It is always False here.
        inner = Encoder.forward_internal

        def forward_internal(self, *args, bypass_pre_encode=False, **kwargs):
            if bypass_pre_encode:
                raise NotImplementedError("bypass_pre_encode")
            return inner(self, *args, **kwargs)
        Encoder.forward_internal, Encoder.accepts_bypass = forward_internal, True

        # Training runs in 16-bit, and a long clip makes the model rebuild its table of positions.
        # Keep the table 32-bit, or scoring (32-bit) fails afterwards.
        ensure = Encoder._ensure_pos_enc_pe
        Encoder._ensure_pos_enc_pe = lambda self, n, device, dtype: ensure(self, n, device, torch.float32)

    folder = Path(folder)
    model = Model(Config.from_dict(json.loads((folder / "config.json").read_text(encoding="utf-8"))))
    model.load_state_dict(load_file(str(folder / "model.safetensors")), strict=True)
    model.processor.to(device)
    return model.float().to(device).eval()


def save_model(model, base, out):
    from safetensors.torch import save_file
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    save_file({k: v.detach().cpu().contiguous().clone() for k, v in model.state_dict().items()},
              str(out / "model.safetensors"))
    for name in KEEP:
        if (Path(base) / name).exists():
            shutil.copy(Path(base) / name, out / name)


def load_vocab(folder):
    """(symbol -> the model's number, the vocabulary compare.py uses after drop_eos)"""
    vocab = json.loads((Path(folder) / "vocab.json").read_text(encoding="utf-8"))
    return vocab["phonemes"], compare.Vocab(symbols_in_order(vocab), BLANK)


def encode(text, ids):
    """The model's number for each sound. Fails on an unknown symbol instead of skipping it."""
    return [ids[c] for c in "".join(text.split())]


def rows_needed(target):
    """CTC gives at most one sound per row, and needs an empty row between two equal sounds."""
    return len(target) + sum(a == b for a, b in zip(target, target[1:]))


def logits(model, audios, device):
    """[clip][row, symbol] scores for a list of recordings, and how many rows are real."""
    import torch
    n = torch.tensor([len(a) for a in audios])
    x = torch.zeros(len(audios), int(n.max()))
    for i, a in enumerate(audios):
        x[i, :len(a)] = torch.from_numpy(np.asarray(a, np.float32))
    out = model(raw_audio=x.to(device), audio_length=n.to(device), selected_levels={"phonemes"})
    return out.logits["phonemes"], out.encoder_lengths.long()


def greedy(lp):
    best = lp.argmax(1)
    return [int(k) for t, k in enumerate(best) if k != BLANK and (t == 0 or best[t-1] != k)]


def edits(ref, hyp):
    """Fewest changes that turn one sequence into the other (Levenshtein distance)."""
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        last, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j-1] + 1, last + (r != h))
    return row[-1]


PAIRS = {"ض": "ظ", "ظ": "ض", "ص": "س", "س": "ص"}


def evaluate(model, clips, vocab, device, seed=0):
    """What matters for the app, on clips of (audio, sounds that were really said).

    per     wrong sounds out of all sounds, in a free transcript
    flag    consonants way 2 calls a mistake although they are right (false alarms)
    unsure  consonants way 2 can't decide
    caught  a check against a model that says yes to everything. The audio stays as it
            is. We pretend one ض, ظ, ص or س should have been its partner, so the
            checker should object. Only the expected symbol in memory changes.
    """
    import torch
    rng = np.random.default_rng(seed)
    n = dict(sounds=0, wrong=0, judged=0, flag=0, unsure=0, swaps=0, caught=0, swap_unsure=0)
    for audio, sounds in clips:
        with torch.no_grad():
            scores, rows = logits(model, [audio], device)
        lp = drop_eos(scores[0, :rows[0]].float().cpu().numpy())
        want = vocab.tokens(sounds)
        n["sounds"] += len(want)
        n["wrong"] += edits(want, greedy(lp))
        exp = compare.expected_sounds(sounds, vocab)
        got = [v for v, _ in compare.way2(lp, exp, vocab)]
        n["judged"] += len(got)
        n["flag"] += got.count("flag")
        n["unsure"] += got.count("unsure")
        places = [(j, i) for j, i in enumerate(exp.judged) if exp.names[i] in PAIRS]
        if places:
            j, i = places[rng.integers(len(places))]
            said, exp.names[i] = exp.names[i], PAIRS[exp.names[i]]
            exp.ids[i] = vocab.id[exp.names[i]]
            verdict = compare.way2(lp, exp, vocab)[j]
            n["swaps"] += 1
            n["caught"] += verdict == ("flag", said)
            n["swap_unsure"] += verdict[0] == "unsure"
    return n


def show(name, n):
    def pct(a, b):
        return f"{n[a]}/{n[b]} ({100 * n[a] / max(1, n[b]):.2f}%)"
    return (f"{name:<16} wrong sounds {pct('wrong', 'sounds')} | false alarms {pct('flag', 'judged')} | "
            f"unsure {pct('unsure', 'judged')} | swaps caught {pct('caught', 'swaps')}")
