"""Where does the 120 MB model's output differ from the expected sounds?

    python quranmb/against_expected.py recordings/quranmb/references.csv recordings/quranmb/muaalem/transcripts_clips.csv

This needs only the open files. It can't tell a mistake of the reciter from a mistake of the model: that needs the
experts' labels and listen_or_guess.py. It shows how many differences come from the two sides writing correct
recitation in different ways. The steps below describe the output. They are not used in any score.
"""
import sys
from collections import Counter
from pathlib import Path

from listen_or_guess import align, errors, rate, read
from symbols import VOWELS, from_muaalem, light

MERGES = set("ywmrln")    # noon sakinah joins these, across words


def merged(sounds):
    """The expected sounds with tajweed's joining: noon sakinah, and two equal consonants in a row.

    The files don't mark words, so a noon before y or w inside one word is joined too, which is wrong but rare.
    """
    out = []
    for s in sounds:
        last = out[-1] if out else ""
        if last in ("n", "l") and s in MERGES and s not in VOWELS and (last == "n" or s in "lr"):
            out[-1] = s * 2
        elif last == "n" and s == "b":
            out[-1:] = ["m", "b"]
        elif last == s and s not in VOWELS and len(s) == 1:
            out[-1] = s * 2
        else:
            out.append(s)
        if len(out) > 1 and (out[-2], out[-1]) in {("i", "yy"), ("u", "ww")}:
            out[-2:] = [out[-2] * 2, out[-1][0]]       # written as in symbols.py
    return out


def paused(sounds):
    """The expected sounds when the reciter stops at the end: the last short vowel and tanween go."""
    if sounds[-2:] == ["a", "n"]:
        return sounds[:-2] + ["aa"]
    if sounds[-2:] in (["u", "n"], ["i", "n"]):
        return sounds[:-2]
    return sounds[:-1] if sounds[-1] in ("a", "i", "u") else sounds


def nearest(options, pred):
    return min(options, key=lambda o: errors(o, pred))


def main(references, transcripts):
    should = {k: v.split() for k, v in read(Path(references), "ID", "Reference_phn").items()}
    wrote = {k: from_muaalem(v) for k, v in read(Path(transcripts), "clip", "text").items()}
    missing = sorted(set(should) - set(wrote))
    clips = [(k, should[k], wrote[k]) for k in should if k in wrote]
    print(f"{len(clips)} clips, {len(missing)} without a transcript, {sum(not w for *_, w in clips)} with an empty one")
    print(f"Whole output equals the expected sounds: {rate(sum(s == w for _, s, w in clips), len(clips))}")

    def step(title, rows):
        n, total = sum(errors(s, w) for s, w in rows), sum(len(s) for s, _ in rows)
        same = sum(s == w for s, w in rows)
        print(f"  {title}: {n} differences, {n / total:.1%} of the expected sounds; {same} clips equal")

    rows = [(s, w) for _, s, w in clips]
    print("\nDifferences, leaving out one unfair case after another")
    step("as they are", rows)
    rows = [([light(x) for x in s], [light(x) for x in w]) for s, w in rows]
    step("ignoring capital vowels", rows)
    rows = [(nearest([s, paused(s)], w), w) for s, w in rows]
    step("and the reciter may stop at the end", rows)
    rows = [(nearest([s, merged(s)], w), w) for s, w in rows]
    step("and tajweed's joining between words", rows)

    pairs = Counter(p for s, w in rows for p in align(s, w) if p[0] != p[1])
    seen = Counter(x for s, _ in rows for x in s)
    print("\nWhat is left, most common first (expected -> written)")
    for (a, b), n in pairs.most_common(30):
        print(f"  {a or 'nothing'} -> {b or 'nothing'}: {n}" + (f" of {seen[a]}" if a else ""))
    print("\nBy expected sound: how often something else was written (at least 100 times expected)")
    lost = Counter()
    for (a, _), n in pairs.items():
        lost[a] += n
    for a in sorted((a for a in seen if seen[a] >= 100), key=lambda a: -lost[a] / seen[a]):
        print(f"  {a}: {rate(lost[a], seen[a])}")
    print("\nBy the first part of the clip's name (18 groups, as many as the speakers)")
    for g in sorted({k.split("_")[0] for k, *_ in clips}):
        mine = [r for (k, *_), r in zip(clips, rows, strict=True) if k.startswith(g + "_")]
        print(f"  {g}: {sum(errors(*r) for r in mine) / sum(len(s) for s, _ in mine):.1%} in {len(mine)} clips")


if __name__ == "__main__":
    main(*sys.argv[1:])
