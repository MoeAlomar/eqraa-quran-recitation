"""Score sound transcripts on QuranMB: did the model listen, or guess the usual sound?

    python quranmb/listen_or_guess.py references.csv labels_test.csv muaalem.csv tinyasr.csv

references.csv   ID, Reference_phn    what should have been said
labels_test.csv  ID, Annotation_phn   what was really said, marked by the experts
the other two    clip, text           as written by run_fastconformer.py and run_tinyasr.js

Needs only Python. The rules are in README.md and were fixed before any score was seen.
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "swap_test"))
from score import wilson  # noqa: E402
from symbols import CANT_TELL, INVENTORY, VOWELS, from_muaalem, from_spelling, light, visible  # noqa: E402

RESULTS = ["said", "expected", "other"]


def align(a, b):
    """Line up two lists. +1 for a match, -1 for anything else. None marks a gap.

    When two ways tie: pair the last items, else leave a gap in b, else in a. The
    challenge's scorer uses the same points and the same order, so ties fall the same way.
    """
    n, m = len(a), len(b)
    s = [[-i - j if i == 0 or j == 0 else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s[i][j] = max(s[i-1][j-1] + (1 if a[i-1] == b[j-1] else -1), s[i-1][j] - 1, s[i][j-1] - 1)
    out, i, j = [], n, m
    while i or j:
        if i and j and s[i][j] == s[i-1][j-1] + (1 if a[i-1] == b[j-1] else -1):
            i, j = i - 1, j - 1
            out.append((a[i], b[j]))
        elif i and (not j or s[i][j] == s[i-1][j] - 1):
            i -= 1
            out.append((a[i], None))
        else:
            j -= 1
            out.append((None, b[j]))
    return out[::-1]


# --- Did it listen or guess? ---

def fits(p, pair):
    return p in pair or (p == CANT_TELL and "t" in pair)


def place(pairs, pred):
    """What the model wrote at each (should be, really said) position. None is nothing.

    Matching either one costs the same, so lining up never favours listening or guessing.
    """
    n, m = len(pairs), len(pred)
    gap = [0 if None in pair else 1 for pair in pairs]
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i or j:
                d[i][j] = min(([d[i-1][j-1] + (not fits(pred[j-1], pairs[i-1]))] if i and j else [])
                              + ([d[i-1][j] + gap[i-1]] if i else []) + ([d[i][j-1] + 1] if j else []))
    out, i, j = [None] * n, n, m
    while i:
        if j and d[i][j] == d[i-1][j-1] + (not fits(pred[j-1], pairs[i-1])):
            i, j = i - 1, j - 1
            out[i] = pred[j]
        elif d[i][j] == d[i-1][j] + gap[i-1]:
            i -= 1
        else:
            j -= 1
    return out


def result(pair, p):
    should, said = pair
    if p == CANT_TELL:
        return "can't tell"
    if should == said:
        return "right" if p == said else "false alarm"
    return "said" if p == said else "expected" if p == should else "other"


def kind(pair):
    should, said = pair
    change = "insertion" if should is None else "deletion" if said is None else "substitution"
    vowels = [s in VOWELS for s in pair if s]
    return change, "vowel" if all(vowels) else "mixed" if any(vowels) else "consonant"


def all_sounds(should, said, pred):
    """[(pair, result)] for every position, for a model that writes sounds."""
    should, said, pred = ([light(s) for s in x] for x in (should, said, pred))
    pairs = align(should, said)
    return [(pair, result(pair, p)) for pair, p in zip(pairs, place(pairs, pred), strict=True)]


def spelled(should, said, preds):
    """The same for several models, only where ordinary spelling can show the difference.

    `preds` holds visible consonants. Returns the rows of each model, over the same positions,
    and how many mistakes were left out.
    """
    pairs = align([light(s) for s in should], [light(s) for s in said])
    shown = [(visible(a), visible(b)) for a, b in pairs]
    # Judge a position only if spelling shows both sides. A gap is fine, a hidden sound isn't.
    judge = [all(v is not None or s is None for s, v in zip(pair, view, strict=True)) and
             (pair[0] == pair[1] or view[0] != view[1]) for pair, view in zip(pairs, shown, strict=True)]
    keep = [k for k, view in enumerate(shown) if view != (None, None)]
    rows = []
    for pred in preds:
        got = dict(zip(keep, place([shown[k] for k in keep], pred), strict=True))
        rows.append({k: (shown[k], result(shown[k], got[k])) for k in keep if judge[k]})
    same = [k for k in keep if judge[k] and all(r[k][1] != "can't tell" for r in rows)]
    left_out = sum(a != b for a, b in pairs) - sum(pairs[k][0] != pairs[k][1] for k in same)
    return [[r[k] for k in same] for r in rows], left_out


# --- The challenge's F1 ---

def challenge_counts(should, said, pred):
    """Mistakes caught (TR) and missed (FA), correct sounds accepted (TA) and flagged (FR).

    Written from the challenge's scorer, mdd_eval/ins_del_cor_sub_analysis.py. As there, a sound
    that the model adds between two others is not counted against it.
    """
    c = Counter()
    want = align(should, said)
    heard = [p for s, p in align(said, pred) if s is not None]          # one for each sound said
    guess = [p for s, p in align(should, pred) if s is not None]        # one for each sound expected
    i = j = 0
    for a, b in want:
        if b is None:
            c["FA" if guess[i] == a else "TR"] += 1
        elif a == b:
            c["TA" if heard[j] == b else "FR"] += 1
        elif a is None:
            c["FA" if heard[j] is None else "TR"] += 1
        else:
            c["FA" if heard[j] == a else "TR"] += 1
        i, j = i + (a is not None), j + (b is not None)
    return c


def f1(c):
    precision = c["TR"] / (c["TR"] + c["FR"]) if c["TR"] + c["FR"] else 0.0
    recall = c["TR"] / (c["TR"] + c["FA"]) if c["TR"] + c["FA"] else 0.0
    return precision, recall, 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def errors(truth, pred):
    """Sounds changed, dropped or added. Divided by the number said, this is PER."""
    return sum(a != b for a, b in align(truth, pred))


# --- Report ---

def rate(k, n):
    low, high = wilson(k, n)
    return f"{k} of {n} ({k / n:.1%}, 95% range {low:.1%} to {high:.1%})" if n else "0 of 0"


def show(title, rows):
    print(f"\n{title}")
    wrong = [(kind(pair), r) for pair, r in rows if pair[0] != pair[1]]
    groups = [("all mistakes", wrong)]
    for name in ("substitution", "deletion", "insertion"):
        groups.append((name, [x for x in wrong if x[0][0] == name]))
    for name in ("consonant", "vowel", "mixed"):
        groups.append((name, [x for x in wrong if x[0][1] == name]))
    for name, group in groups:
        if group:
            c = Counter(r for _, r in group)
            print(f"  {name}: " + "; ".join(f"{r} {rate(c[r], len(group))}" for r in RESULTS))
    right = [r for pair, r in rows if pair[0] == pair[1] and pair[0] not in VOWELS]
    print(f"  correct consonants it got wrong: {rate(right.count('false alarm'), len(right))}")


def show_f1(title, clips):
    c, wrong, total = Counter(), 0, 0
    for should, said, pred in clips:
        c += challenge_counts(should, said, pred)
        wrong, total = wrong + errors(said, pred), total + len(said)
    p, r, f = f1(c)
    print(f"  {title}: precision {p:.4f}, recall {r:.4f}, F1 {f:.4f}, PER {wrong / total:.2%}")


def read(path, key, column):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {r[key].strip(): r[column] or "" for r in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("references", "labels", "muaalem", "tinyasr"):
        ap.add_argument(name, type=Path)
    a = ap.parse_args()
    should = {k: v.split() for k, v in read(a.references, "ID", "Reference_phn").items()}
    said = {k: v.split() for k, v in read(a.labels, "ID", "Annotation_phn").items()}
    big = {k: from_muaalem(v) for k, v in read(a.muaalem, "clip", "text").items()}
    tiny = {k: from_spelling(v) for k, v in read(a.tinyasr, "clip", "text").items()}
    if not should.keys() == said.keys() == big.keys() == tiny.keys():
        raise SystemExit("The four files don't cover the same clips")
    strange = {s for x in (should, said) for v in x.values() for s in v} - INVENTORY
    if strange:
        raise SystemExit(f"Symbols that aren't in the challenge's list: {' '.join(sorted(strange))}")

    sounds, letters, left_out = [], ([], []), 0
    for k in should:
        sounds += all_sounds(should[k], said[k], big[k])
        rows, n = spelled(should[k], said[k], [[v for s in big[k] if (v := visible(s))], tiny[k]])
        left_out += n
        for mine, new in zip(letters, rows, strict=True):
            mine.extend(new)
    print("Sounds next to each other, and clips of one speaker, are not independent: the true ranges are wider.")
    show("120 MB model, every sound", sounds)
    show("120 MB model, only what spelling can show", letters[0])
    show("TinyASR, the same places", letters[1])
    print(f"  mistakes left out because spelling can't tell: {left_out}")

    bad = [k for k in should if should[k] != said[k]]
    print("\nWhole output equals the expected text, though the clip has a mistake")
    print(f"  120 MB model: {rate(sum(big[k] == should[k] for k in bad), len(bad))}")
    seen = {k: ([v for s in should[k] if (v := visible(s))], [v for s in said[k] if (v := visible(s))]) for k in bad}
    bad = [k for k in bad if seen[k][0] != seen[k][1]]
    print(f"  TinyASR, visible consonants only: {rate(sum(tiny[k] == seen[k][0] for k in bad), len(bad))}")

    print("\nThe challenge's scores")
    show_f1("check: the expected text itself (the paper has F1 0.0033, PER 6.82%)", [(should[k], said[k], should[k]) for k in should])
    show_f1("120 MB model", [(should[k], said[k], big[k]) for k in should])


if __name__ == "__main__":
    main()
