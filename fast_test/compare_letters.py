"""Compare a model that writes spelling with models that write sounds, on the same letters.

    python fast_test/compare_letters.py scores_tinyasr/transcripts_fast.csv scores_hisnlabs/transcripts_fast.csv

A word model writes "الشمس" with a lam that nobody says, and a sound model doesn't. So we judge only the
consonants that are both written and said, and give every model exactly the same ones. Left out: ا و ي, hamza,
ة, silent letters, letters that melt into the next one, and the hidden noon.

Add --words to also print word and character error rates for the first file, against the ayah in plain
spelling. That needs: pip install quran-transcript==0.13.0
"""
import argparse
import csv
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "swap_test"))
from score import align, consonants  # noqa: E402

ITEMS = {i["id"]: i for i in json.loads((ROOT / "fast_test/items.json").read_text(encoding="utf-8"))}


def letters(text):
    """[(consonant, position)]. Neighbours that are equal count once: spelling without vowels can't
    show whether they were one long sound or two."""
    out = []
    for c, pos in consonants(text):
        if not out or out[-1][0] != c:
            out.append((c, pos))
    return out


def matches(a, b):
    """Pairs of positions in the longest run of letters that a and b share, in order."""
    n, m = len(a), len(b)
    size = [[0] * (m + 1) for _ in range(n + 1)]
    for i in reversed(range(n)):
        for j in reversed(range(m)):
            size[i][j] = 1 + size[i+1][j+1] if a[i] == b[j] else max(size[i+1][j], size[i][j+1])
    out, i, j = [], 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            out.append((i, j))
            i, j = i + 1, j + 1
        elif size[i+1][j] >= size[i][j+1]:
            i += 1
        else:
            j += 1
    return out


def answer_key(item):
    """The written letters, the said letters, and where the judged ones are in each."""
    written, said = letters(item["text"]), letters(item["sounds"])
    pairs = [(i, j) for i, j in matches([c for c, _ in written], [c for c, _ in said])
             if item["sounds"][said[j][1]] != "ں"]
    return [c for c, _ in written], [c for c, _ in said], pairs


def writes_sounds(transcripts):
    """Only the phonetic script writes a long vowel as repeated signs."""
    return any("اا" in t or "ۦۦ" in t or "ۥۥ" in t for t in transcripts.values())


def wrong_letters(item, transcript, sounds):
    """[(expected, got)] for the judged letters that came out wrong. None means left out."""
    written, said, pairs = answer_key(item)
    ref = said if sounds else written
    got = align(ref, [c for c, _ in letters(transcript)])
    return [(ref[k], got[k]) for k in (p[sounds] for p in pairs) if got[k] != ref[k]]


def plain(text):
    """Bare letters: no vowel signs or punctuation, one form of alif, ى as ي, ة as ه, no hamza seats."""
    text = "".join(c for c in unicodedata.normalize("NFC", text)
                   if unicodedata.category(c) in ("Lo", "Zs", "Nd"))
    return text.translate(str.maketrans("أإآٱىةؤئ", "اااايهوي", "ـ")).split()


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j-1] + 1, last + (x != y))
    return row[-1]


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {r["clip"].strip(): r["text"] or "" for r in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("transcripts", type=Path, nargs="+")
    ap.add_argument("--without", nargs="*", default=[], help="ayat to leave out, e.g. f04 f07")
    ap.add_argument("--words", action="store_true")
    args = ap.parse_args()
    files = {p.parent.name: read(p) for p in args.transcripts}
    shared = [c for c in next(iter(files.values())) if c.split("_")[0] not in args.without]
    for speed in ("normal", "fast"):
        clips = [c for c in shared if c.endswith(speed)]
        if not clips:
            continue
        judged = sum(len(answer_key(ITEMS[c.split("_")[0]])[2]) for c in clips)
        print(f"{speed}: {len(clips)} ayat, {judged} letters judged")
        for name, t in files.items():
            sounds = writes_sounds(t)
            wrong = {c: wrong_letters(ITEMS[c.split("_")[0]], t[c], sounds) for c in clips}
            print(f"  {name:<34} {sum(map(len, wrong.values())):>3} wrong letters, "
                  f"{sum(map(bool, wrong.values())):>2} ayat with at least one"
                  f"   ({'writes sounds' if sounds else 'writes spelling'})")
        if args.words:
            from quran_transcript import Aya
            name, t = next(iter(files.items()))
            w = [(plain(Aya(i["sura"], i["aya"]).get().imlaey), plain(t[c]))
                 for c in clips for i in [ITEMS[c.split("_")[0]]]]
            words, chars = sum(len(a) for a, _ in w), sum(len("".join(a)) for a, _ in w)
            print(f"  {name}, spelling: word errors {sum(distance(a, b) for a, b in w)} of {words}, "
                  f"character errors {sum(distance(''.join(a), ''.join(b)) for a, b in w)} of {chars}")


if __name__ == "__main__":
    main()
