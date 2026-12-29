"""Fine-tune the 120 MB model on a small set, and compare it before and after.

    python train/train.py data/small runs/first --minutes 5      (a quick check)
    python train/train.py data/small runs/first --steps 1500     (the real first run)

It measures the untouched model first (step 0), then again every --every steps, always on
voices that were not trained on. The best version is saved in <run>/best, and the final one in <run>/last.
"""
import argparse
import csv
import json
import math
import time
from pathlib import Path

import numpy as np

from common import BASE, EOS, FRAME, RATE, encode, evaluate, load_model, load_vocab, logits, rows_needed, save_model, show


def read_manifest(folder):
    with (folder / "manifest.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def faster(audio, rate):
    """Speed up without raising the voice's pitch, as in fast recitation."""
    import librosa
    return librosa.effects.time_stretch(audio, rate=rate)


def vary(audio, target, rng):
    """A new version of the clip each time: faster, louder or quieter, sometimes noisy.

    The sounds stay the same, so the label stays right. If a fast version would leave
    fewer rows than CTC needs, the clip keeps its own speed.
    """
    if rng.random() < 0.5:
        rate = rng.uniform(1.0, 1.5)
        if len(audio) / rate / FRAME > rows_needed(target) * 1.1 + 2:
            audio = faster(audio, rate)
    audio = audio * 10 ** (rng.uniform(-12, 6) / 20)
    if rng.random() < 0.3:
        noise = rng.normal(size=len(audio)).astype(np.float32)
        audio = audio + noise * np.sqrt(np.mean(audio ** 2)) * 10 ** (-rng.uniform(10, 35) / 20)
    return np.clip(audio, -1, 1).astype(np.float32)


def batches(rows, seconds, rng):
    """Clips of similar length together, so little of a batch is padding. New order each time."""
    order = sorted(rows, key=lambda r: float(r["seconds"]) + rng.uniform(-1, 1))
    out, now = [], []
    for r in order:
        if now and (len(now) + 1) * max(float(x["seconds"]) for x in [*now, r]) > seconds:
            out.append(now)
            now = []
        now.append(r)
    out.append(now)
    rng.shuffle(out)
    return out


def ctc(model, audios, targets, device, eos):
    import torch
    scores, rows = logits(model, audios, device)
    targets = [t + [EOS] if eos else t for t in targets]
    lp = scores.float().log_softmax(-1).transpose(0, 1)
    return torch.nn.functional.ctc_loss(
        lp, torch.tensor([i for t in targets for i in t]).to(device), rows,
        torch.tensor([len(t) for t in targets]).to(device), blank=0, zero_infinity=True)


def score(sets, model, vocab, device):
    model.eval()
    return {name: evaluate(model, clips, vocab, device) for name, clips in sets.items()}


def goal(results):
    """One number to pick the best version. Lower is better. Chosen before the first run.

    Wrong sounds + unsure sounds + 10 x false alarms, each as a share, averaged over the sets.
    False alarms count most, because telling someone a right sound is wrong is our worst error.
    """
    return float(np.mean([n["wrong"] / n["sounds"] + (n["unsure"] + 10 * n["flag"]) / max(1, n["judged"])
                          for n in results.values()]))


def still_strict(results, first):
    """A version that hides mistakes doesn't count, however good its other numbers are."""
    caught, before = (sum(n["caught"] for n in r.values()) for r in (results, first))
    return caught >= 0.97 * before


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("data", type=Path)
    ap.add_argument("run", type=Path)
    ap.add_argument("--model", type=Path, default=BASE)
    ap.add_argument("--steps", type=int, default=1500)
    ap.add_argument("--minutes", type=float, default=1e9, help="stop learning after this long")
    ap.add_argument("--every", type=int, default=250)
    ap.add_argument("--rate", type=float, default=2e-5, help="learning rate")
    ap.add_argument("--seconds", type=float, default=60, help="audio in one batch")
    ap.add_argument("--join", type=int, default=2, help="batches added up before each step")
    ap.add_argument("--dev-limit", type=int, default=None, help="use fewer clips for comparing")
    args = ap.parse_args()

    import torch
    from run_hisnlabs import read_wav
    torch.manual_seed(1)
    rng = np.random.default_rng(1)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    ids, vocab = load_vocab(args.model)
    model = load_model(args.model, device)
    rows = read_manifest(args.data)

    def clips(job):
        return [(read_wav(args.data / r["file"]), r["sounds"])
                for r in rows if r["job"] == job][:args.dev_limit]
    train = [r for r in rows if r["job"] == "train"]
    voices = {r["reciter"] for r in train}
    if voices & {r["reciter"] for r in rows if r["job"] != "train"}:
        raise SystemExit("A voice is in both training and comparing. Run prepare.py again.")
    dev = clips("dev")
    sets = {"dev": dev, "dev, 1.3x faster": [(faster(a, 1.3), s) for a, s in dev], "learners (qdat)": clips("qdat")}

    # Some versions of the labels end with an [EOS] symbol. Ask the model which it was taught.
    with torch.no_grad():
        some = [([a], [encode(s, ids)]) for a, s in dev[:20]]
        plain, ending = (float(np.mean([ctc(model, a, t, device, e).item() for a, t in some])) for e in (False, True))
    eos = ending < plain
    print(f"{len(train)} training clips, {len(voices)} voices, on {device}. "
          f"Loss without [EOS] {plain:.4f}, with {ending:.4f}: {'with' if eos else 'without'}")

    for name, p in model.named_parameters():     # only the phoneme head is used
        p.requires_grad = not name.startswith("level_to_lm_head.") or name.startswith("level_to_lm_head.phonemes.")
    learn = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(learn, lr=args.rate, weight_decay=0.01)
    warm = max(1, min(100, args.steps // 10))
    plan = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(
        (s + 1) / warm, 0.5 * (1 + math.cos(math.pi * min(1, s / args.steps)))))

    args.run.mkdir(parents=True, exist_ok=True)
    log = (args.run / "log.jsonl").open("w", encoding="utf-8")

    def report(step, loss):
        results = score(sets, model, vocab, device)
        print(f"\nstep {step}, training loss {loss}, goal {goal(results):.4f}")
        for name, n in results.items():
            print("  " + show(name, n))
        log.write(json.dumps({"step": step, "loss": loss, "goal": goal(results), **results}) + "\n")
        log.flush()
        return results

    first, losses, queue, began, step = report(0, None), [], [], time.time(), 0
    best = started_at = goal(first)
    while step < args.steps and time.time() - began < args.minutes * 60:
        model.train()
        for _ in range(args.join):
            queue = queue or batches(train, args.seconds, rng)
            batch = queue.pop()
            targets = [encode(r["sounds"], ids) for r in batch]
            audios = [vary(read_wav(args.data / r["file"]), t, rng) for r, t in zip(batch, targets)]
            with torch.autocast(device, torch.bfloat16, enabled=device == "cuda"):
                loss = ctc(model, audios, targets, device, eos)
            if not torch.isfinite(loss):
                raise SystemExit(f"The loss is {loss.item()} at step {step}. Stopping.")
            (loss / args.join).backward()
            losses.append(loss.item())
        torch.nn.utils.clip_grad_norm_(learn, 1.0)
        opt.step()
        plan.step()
        opt.zero_grad(set_to_none=True)
        step += 1
        if step % args.every == 0 or step == args.steps:
            now = report(step, round(float(np.mean(losses)), 4))
            losses = []
            if not still_strict(now, first):
                print("  not saved: it catches fewer swapped letters than the untouched model")
            elif goal(now) < best:
                best = goal(now)
                save_model(model, args.model, args.run / "best")
                print("  saved as the best so far")
    save_model(model, args.model, args.run / "last")   # for experiments, even when the rules refuse it
    if device == "cuda":
        print(f"Most GPU memory used: {torch.cuda.max_memory_allocated() / 1e9:.1f} GB")
    print(f"{step} steps in {(time.time() - began) / 60:.1f} minutes. Goal {started_at:.4f} -> {best:.4f}")
    if best == started_at:
        print("No version beat the untouched model, so there is no best version, only the last one.")


if __name__ == "__main__":
    main()
