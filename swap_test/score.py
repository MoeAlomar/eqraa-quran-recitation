"""Count how many letter swaps a model reported.

    python swap_test/score.py transcripts_hisnlabs.csv

The CSV has two columns, clip and text, e.g.  w11_swap,أقول ظل الآن
Needs only Python, no packages.
"""
import argparse
import csv
import json
import unicodedata
from collections import Counter
from math import sqrt
from pathlib import Path

HERE = Path(__file__).parent
PAIRS = {"ض": "ظ", "ظ": "ض", "ص": "س", "س": "ص"}
# Vowels, hamza forms and ta marbuta are spelled differently by word models and
# phoneme models, so we compare consonants only. ڇ marks qalqala, not a letter.
IGNORE = set("اأإآٱىويئؤءةۥۦـڇ")
SAME_SOUND = {"ں": "ن"}  # the phonetic script's hidden noon


def consonants(text):
    """[(consonant, its position in text)].

    A symbol repeated side by side is one long sound, so it is merged. Two equal
    letters with anything between them stay separate, as they are two sounds.
    """
    out, previous = [], None
    for pos, ch in enumerate(text):
        ch = SAME_SOUND.get(ch, ch)
        repeated, previous = ch == previous, ch
        if unicodedata.category(ch) != "Lo" or ch in IGNORE:
            continue
        if not repeated:
            out.append((ch, pos))
    return out


def cost(a, b):
    if a == b:
        return 0
    return 0.5 if PAIRS.get(a) == b else 1.5


def align(ref, hyp):
    """For each expected letter, the letter that landed opposite it, or None.

    This is edit distance: line the two strings up as cheaply as possible.
    """
    n, m = len(ref), len(hyp)
    d = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 or j == 0:
                d[i][j] = float(i + j)
            else:
                d[i][j] = min(d[i-1][j-1] + cost(ref[i-1], hyp[j-1]),
                              d[i-1][j] + 1, d[i][j-1] + 1)
    out, i, j = [None] * n, n, m
    while i > 0:
        if j > 0 and d[i][j] == d[i-1][j-1] + cost(ref[i-1], hyp[j-1]):
            i, j = i - 1, j - 1
            out[i] = hyp[j]
        elif d[i][j] == d[i-1][j] + 1:
            i -= 1
        else:
            j -= 1
    return out


def heard(item, transcript):
    """Which letter of the pair is in the target slot? None if neither is."""
    ref = consonants(item["text"])
    hyp = [c for c, _ in consonants(transcript)]
    target_pos = item["text"].index(item["from"])
    target = next(i for i, (_, pos) in enumerate(ref) if pos == target_pos)
    got = align([c for c, _ in ref], hyp)[target]
    return got if got in (item["from"], item["to"]) else None


def outcome(item, version, letter):
    if letter is None:
        return "unclear"
    if version == "ok":
        return "right" if letter == item["from"] else "false_alarm"
    return "caught" if letter == item["to"] else "missed"


def summarise(items, transcripts):
    """Rows of (item, version, outcome), and the clips with no transcript."""
    expected = {f"{i['id']}_{v}": (i, v) for i in items for v in ("ok", "swap")}
    unknown = sorted(set(transcripts) - set(expected))
    if unknown:
        raise ValueError(f"Unknown clip names: {', '.join(unknown)}")
    rows = [(i, v, outcome(i, v, heard(i, transcripts[c])))
            for c, (i, v) in expected.items() if c in transcripts]
    return rows, [c for c in expected if c not in transcripts]


def wilson(k, n):
    """95% range for k out of n. Small tests give wide ranges."""
    if n == 0:
        return 0.0, 1.0
    z, p = 1.96, k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - half), min(1.0, mid + half)


def report(rows, missing):
    groups = [("All", lambda i: True),
              ("Ordinary words", lambda i: i["group"] == "words"),
              ("Ayat", lambda i: i["group"] == "ayat"),
              ("daad/zaa", lambda i: i["from"] in "ضظ"),
              ("saad/seen", lambda i: i["from"] in "صس")]
    print(f"{'':<15}| swaps: caught missed unclear | correct: right false-alarm unclear")
    for name, keep in groups:
        c = Counter((v, o) for i, v, o in rows if keep(i))
        print(f"{name:<15}| {c['swap','caught']:>13} {c['swap','missed']:>6} {c['swap','unclear']:>7} "
              f"| {c['ok','right']:>14} {c['ok','false_alarm']:>11} {c['ok','unclear']:>7}")
    for label, version, good in [("Swaps caught", "swap", "caught"),
                                 ("False alarms", "ok", "false_alarm")]:
        n = sum(v == version for _, v, _ in rows)
        k = sum(o == good for _, _, o in rows)
        lo, hi = wilson(k, n)
        print(f"{label}: {k} of {n}. Likely true rate: {lo:.0%} to {hi:.0%}")
    if missing:
        print(f"NOT SCORED, no transcript: {len(missing)} clips: {', '.join(missing)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("transcripts", type=Path)
    path = ap.parse_args().transcripts
    with path.open(encoding="utf-8-sig", newline="") as f:
        transcripts = {r["clip"].strip(): r["text"] or "" for r in csv.DictReader(f)}
    items = json.loads((HERE / "items.json").read_text(encoding="utf-8"))
    report(*summarise(items, transcripts))


if __name__ == "__main__":
    main()
