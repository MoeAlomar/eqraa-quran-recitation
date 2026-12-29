"""Do two runs of the same model agree? For example the browser's scores and Python's.

    python browser_check/compare_scores.py scores_browser scores_fastconformer_int8

Uses the judging code of fast_test/compare.py, unchanged. Needs numpy.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fast_test"))
import compare  # noqa: E402


def differences(a, b, vocab, clips):
    """(biggest score gap, biggest probability gap, way 1 changes, way 2 changes, sounds) for one clip."""
    name, x, y = a.stem, np.load(a), np.load(b)
    if x.shape != y.shape:
        raise ValueError(f"{name}: {x.shape} and {y.shape} are not the same size")
    c = clips[name]
    exp = compare.expected_sounds(c["sounds"], vocab, compare.EXCEPTIONS.get((c.get("sura"), c.get("aya"))))
    one = [compare.way1(s, exp, vocab) for s in (x, y)]
    two = [compare.way2(s, exp, vocab) for s in (x, y)]
    return (float(np.abs(x - y).max()), float(np.abs(np.exp(x) - np.exp(y)).max()),
            sum(p != q for p, q in zip(*one)), sum(p[0] != q[0] for p, q in zip(*two)), len(exp.judged))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("one", type=Path)
    ap.add_argument("two", type=Path)
    args = ap.parse_args()
    vocab = compare.Vocab(**json.loads((args.two / "vocab.json").read_text(encoding="utf-8")))
    clips = compare.load_clips()
    files = sorted(args.one.glob("*.npy"))
    if not files:
        raise SystemExit(f"No .npy files in {args.one}")
    rows = [differences(f, args.two / f.name, vocab, clips) for f in files]
    log, prob, one, two, n = zip(*rows)
    print(f"{len(rows)} clips, {sum(n)} sounds")
    print(f"biggest difference: {max(log):.4g} in log-probability, {max(prob):.4g} in probability")
    print(f"verdicts that changed: way 1: {sum(one)}, way 2: {sum(two)}")


if __name__ == "__main__":
    main()
