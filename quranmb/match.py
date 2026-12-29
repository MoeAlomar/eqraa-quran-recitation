"""Find each QuranMB text in our Tanzil copy, so that the checker gets the same expected sounds as in the app.

    python quranmb/match.py recordings/quranmb

Reads references.csv and writes texts.json. Needs quran-transcript 0.13.0. The rules are in README.md.
It never sees the experts' labels or a model's output.
"""
import json
import sys
from collections import Counter
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "swap_test")]
from listen_or_guess import errors, read  # noqa: E402
from symbols import VOWELS, from_muaalem, light  # noqa: E402

SPOKEN = VOWELS | {"?a", "?aa"}


def consonants(symbols):
    """The consonants as one string, after tajweed's joining. Doubling is ignored."""
    out = []
    for k, s in enumerate(symbols):
        if s in SPOKEN:
            continue
        after = symbols[k + 1] if k + 1 < len(symbols) else ""
        if after and after not in SPOKEN:
            if s[0] == after[0] or len(after) == 2 or (s == "n" and after[0] in "ywmrl"):
                continue                                   # joined to the next consonant
            if s == "n" and after[0] == "b":
                s = "m"
        out.append(s[0])
    return "".join(out)


def same(want, got):
    """Equal, allowing for the start and the stop."""
    ends = {want}
    if want[-1:] == "t":
        ends.add(want[:-1] + "h")                          # ة is h when stopping
    if want[-1:] == "n":
        ends.add(want[:-1])                                # tanween goes when stopping
    return got in ends or (got[:1] == "<" and got[1:] in ends)   # the hamza of a first "al" may be left out


@lru_cache(None)
def sounds(text):
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    try:
        return quran_phonetizer(text, MOSHAF).phonemes
    except Exception:                                      # some cut-off passages can't be converted
        return None


@lru_cache(None)
def heard(text):
    s = sounds(text)
    return None if s is None else consonants(from_muaalem(s))


def ayat():
    from quran_transcript import Aya
    a, out = Aya(1, 1), []
    while True:
        x = a.get()
        out.append((x.sura_idx, x.aya_idx, x.uthmani, heard(x.uthmani)))
        if (x.sura_idx, x.aya_idx) == (114, 6):
            return out
        a = a.step(1)


def start(all_ayat):
    global AYAT
    AYAT = all_ayat


def find(reference):
    """The text's passage: whole words of one ayah. None if there is no match, or no single best one."""
    want, hits = consonants(reference.split()), {}
    for sura, aya, text, whole in AYAT:
        if whole is None or want[2:-3] not in whole:
            continue
        words = text.split()
        for i, word in enumerate(words):
            first = heard(word)
            if first is None or not {first[:1], first[1:2] if first[:1] == "<" else ""} & {want[0]}:
                continue
            for j in range(i + 1, len(words) + 1):
                passage = " ".join(words[i:j])
                got = heard(passage)
                if got is not None and len(got) > len(want) + 2:
                    break
                if got is not None and same(want, got):
                    hits.setdefault(sounds(passage), (sura, aya, i, j))
    # Several passages: take the one with the fewest differences, vowels included, if it is the only one.
    full = [light(s) for s in reference.split()]
    ranked = sorted((errors(full, [light(s) for s in from_muaalem(p)]), p) for p in hits)
    if not ranked or (len(ranked) > 1 and ranked[0][0] == ranked[1][0]):
        return reference, None, len(ranked)
    best = ranked[0][1]
    return reference, dict(zip(("sura", "aya", "from_word", "to_word"), hits[best]), sounds=best), len(ranked)


def main(home):
    by_clip = read(home / "references.csv", "ID", "Reference_phn")
    with Pool(8, start, (ayat(),)) as pool:
        found = pool.map(find, sorted(set(by_clip.values())), 1)
    texts = {r: t for r, t, _ in found if t}
    (home / "texts.json").write_text(json.dumps({k: texts[r] for k, r in by_clip.items() if r in texts},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(texts)} of {len(found)} texts matched, for {sum(r in texts for r in by_clip.values())} of {len(by_clip)} clips")
    print("passages found for each text:", dict(Counter(n for *_, n in found)))
    print("not matched:", *(r for r, t, _ in found if not t), sep="\n  ")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
