"""Score the app's checker (way 2) on QuranMB, next to way 1 on the same consonants.

    python quranmb/way2.py recordings/quranmb recordings/quranmb/muaalem

The home folder holds references.csv, labels_test.csv and texts.json (from match.py). The second folder holds a
model's vocab.json and <clip>.npy. The rules are in README.md and were fixed before any way 2 score was seen.
Needs numpy.
"""
import json
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "fast_test"), str(HERE.parent / "swap_test")]
from compare import EXCEPTIONS, LIKELY, Vocab, expected_sounds, way1, way2  # noqa: E402
from listen_or_guess import align, rate, read  # noqa: E402
from symbols import CONSONANT, VOWELS, light  # noqa: E402

CAN_WARN = {(CONSONANT[a], CONSONANT[b]) for a in LIKELY for b in LIKELY[a]}
KINDS = ["right", "swap it can warn about", "other swap", "left out"]


def truth(x, y):
    """What the experts marked where the text has consonant x."""
    if y == x:
        return "right"
    if y is None or y in VOWELS:
        return "left out"
    if y[0] == x[0]:
        return "doubling"
    return "swap it can warn about" if (x[0], y[0]) in CAN_WARN else "other swap"


def positions(reference, annotation, judged):
    """[(index in judged, expected, really said, joined, last)] for the consonants that both sides have.

    joined: tajweed joins this consonant to the one before it, or the one before is a noon without a vowel.
    """
    should, said = ([light(s) for s in x] for x in (reference, annotation))
    really = [b for a, b in align(should, said) if a is not None]
    at = [k for k, s in enumerate(should) if s not in VOWELS]
    out, i, n = [], 0, 0
    for a, b in align([should[k][0] for k in at], judged):
        if a is not None and a == b:
            k = at[i]
            before = should[k - 1] if k else ""
            joined = bool(before) and before not in VOWELS and (before == "n" or before[0] == a or len(should[k]) == 2)
            out.append((n, should[k], really[k], joined, n == len(judged) - 1))
        i, n = i + (a is not None), n + (b is not None)
    return out


def score(job):
    clip, reference, annotation, text, folder = job
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    exception = EXCEPTIONS.get((text["sura"], text["aya"]))
    if exception and expected_sounds(text["sounds"], vocab).names.count(exception[0]) != 1:
        exception = None                      # the passage doesn't hold that sound
    exp = expected_sounds(text["sounds"], vocab, exception)
    lp = np.load(folder / f"{clip}.npy")
    one, two = way1(lp, exp, vocab), way2(lp, exp, vocab)
    judged = [CONSONANT[exp.names[i]] for i in exp.judged]
    rows = [(clip, x, y, truth(x, y), one[n], two[n][0], CONSONANT.get(two[n][1]), joined, last)
            for n, x, y, joined, last in positions(reference, annotation, judged)]
    return rows, sum(s not in VOWELS for s in reference)


def show(title, rows):
    print(f"\n{title}")
    for kind in KINDS:
        got = [r for r in rows if r[3] == kind]
        if got:
            c = Counter(r[5] for r in got)
            print(f"  {kind}: way 2 wrong {rate(c['flag'], len(got))}; unsure {rate(c['unsure'], len(got))}; "
                  f"correct {rate(c['correct'], len(got))}. Way 1 wrong {rate(sum(r[4] == 'flag' for r in got), len(got))}")
    for name, col in (("way 1", 4), ("way 2", 5)):
        warned = [r for r in rows if r[col] == "flag"]
        print(f"  warnings that are real, {name}: {rate(sum(r[3] != 'right' for r in warned), len(warned))}")
    named = [r for r in rows if r[5] == "flag" and r[3] != "right"]
    print(f"  way 2 names the letter that was really said: {rate(sum(r[2] is not None and r[6] == r[2][0] for r in named), len(named))}")


def main(home, folder):
    home, folder = Path(home), Path(folder)
    refs, labels = read(home / "references.csv", "ID", "Reference_phn"), read(home / "labels_test.csv", "ID", "Annotation_phn")
    texts = json.loads((home / "texts.json").read_text(encoding="utf-8"))
    jobs = [(k, refs[k].split(), labels[k].split(), t, folder) for k, t in texts.items()]
    with Pool(5) as pool:
        done = pool.map(score, jobs, 8)
    every = [r for rows, _ in done for r in rows]
    rows = [r for r in every if r[3] != "doubling"]
    print("Consonants of one clip, and clips of one speaker, are not independent: the true ranges are wider.")
    print(f"{len(jobs)} of {len(refs)} clips. {len(every)} of {sum(n for _, n in done)} consonants can be judged; "
          f"{len(every) - len(rows)} more left out because only the doubling differs.")
    show("All consonants", rows)
    show("Without joined consonants", [r for r in rows if not r[7]])
    show("Without the last consonant", [r for r in rows if not r[8]])
    show("Without both", [r for r in rows if not r[7] and not r[8]])

    print("\nReal swaps by letter (expected -> said): way 2 wrong / unsure / correct; way 1 wrong")
    pairs = Counter((r[1][0], r[2][0]) for r in rows if "swap" in r[3])
    for (a, b), n in pairs.most_common(20):
        got = [r for r in rows if "swap" in r[3] and (r[1][0], r[2][0]) == (a, b)]
        c = Counter(r[5] for r in got)
        print(f"  {a} -> {b}{'' if (a, b) in CAN_WARN else ' (way 2 cannot warn)'}: {c['flag']} / {c['unsure']} / {c['correct']}; "
              f"{sum(r[4] == 'flag' for r in got)}, of {n}")
    print("\nCorrectly said, by letter: way 2 wrong / unsure; way 1 wrong")
    for a in sorted({r[1][0] for r in rows}):
        got = [r for r in rows if r[1][0] == a and r[3] == "right"]
        c = Counter(r[5] for r in got)
        print(f"  {a}: {c['flag']} / {c['unsure']}; {sum(r[4] == 'flag' for r in got)}, of {len(got)}")
    print("\nFirst part of the clip's name: clips; correctly said consonants; way 2 wrong, unsure; way 1 wrong")
    for g in sorted({r[0][:5] for r in rows}):
        got = [r for r in rows if r[0].startswith(g) and r[3] == "right"]
        c = Counter(r[5] for r in got)
        print(f"  {g}: {len({r[0] for r in rows if r[0].startswith(g)})}; {len(got)}; {c['flag'] / len(got):.2%}, "
              f"{c['unsure'] / len(got):.1%}; {sum(r[4] == 'flag' for r in got) / len(got):.1%}")


if __name__ == "__main__":
    main(*sys.argv[1:])
