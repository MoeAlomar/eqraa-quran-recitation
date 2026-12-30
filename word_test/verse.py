"""One rule for every mistake: what was heard is compared with the ayah being recited, and any difference marks the word.

    python word_test/verse.py --slips scores_slip slips.json
    python word_test/verse.py scores_fastconformer_int8 scores_fastconformer_int8_qahtani \
        --quranmb recordings/quranmb recordings/quranmb/muaalem

No other ayah and no word list is used. The rules are in README.md and were fixed before any score. "Before" is the
app's rule: the whole word is marked only if over half of its consonants don't match.
"""
import argparse
import json
import time
from collections import Counter, defaultdict, namedtuple
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from follow import ROOT, follow, passage, written
from similar import forms_of
from vowels import VOWELS, pair_vowels
from words import ADDED
from compare import Vocab, load_clips
from listen_or_guess import align, rate, read
from symbols import CONSONANT, light
from symbols import VOWELS as THEIR_VOWELS

BEFORE_WORD = set("وفبلس")       # one letter that may be joined to the front of a word. Other extras go to the word before.
Mistake = namedtuple("Mistake", "kind want heard")      # kind: word, letter, extra, vowel. For the app's explanation
Marks = namedtuple("Marks", "words added old")            # words: {word: [Mistake]}. old: the words that the app marks today


def sounds_heard(lp, vocab):
    """The model's transcript as [(consonant, its vowel or "")]."""
    best = lp.argmax(axis=1)
    return pair_vowels("".join(vocab.symbols[k] for t, k in enumerate(best) if k != vocab.blank and (t == 0 or best[t-1] != k)))


def judge(want, word, said, correct, ends=(), also=None):
    """want and said: [(consonant, vowel)]. word: the word of each expected consonant. correct: forms_of(...)."""
    letters_, spoken = "".join(c for c, _ in want), "".join(c for c, _ in said)
    path = follow(letters_, word, spoken, ends)
    size, skipped = Counter(word), {word[k] for k in [*range(path.start), *range(path.end, len(word))]}
    out, added, now, last, run, place, j = defaultdict(list), [], {}, None, "", path.start, 0
    for step in [*path.pairs, "end"]:
        jump = step in ("back", "end")
        if not jump and step[0] is None:
            run, j = run + step[1], j + 1
            continue
        w = None if jump else word[step[0]]
        if len(run) >= ADDED:
            added.append(word[place] if place < len(word) else word[-1] + 1)
            run = ""
        if last is not None and last != w:
            now[last]["trail"] = run
        if jump:
            now, last, run = {}, None, ""
            continue
        k, c = step
        place = k + 1
        if w not in now:
            now[w] = {"core": "", "lead": run, "trail": "", "ok": 0, "gone": 0, "bad": []}
            out[w].append(now[w])
        elif run:
            now[w]["core"] += run
            now[w]["bad"].append(Mistake("extra", "", run))
        r, run, last = now[w], "", w
        r["core"] += c or ""
        r["gone"] += c is None
        if c == letters_[k]:
            r["ok"] += 1
            if want[k][1] and said[j][1] and want[k][1] != said[j][1]:
                r["bad"].append(Mistake("vowel", *("".join(x) for x in (want[k], said[j]))))
        elif not (also and also.get(k) == c):
            r["bad"].append(Mistake("letter", letters_[k], c or ""))
        j += c is not None

    def fits(f, w):
        return 0 <= w < len(correct) and f in correct[w]

    def extras(w, r):
        """Extra sounds at the edges of the word that no correct way of saying it or its neighbour explains."""
        lead, trail = r["lead"], r["trail"]
        if trail and not fits(r["core"] + trail, w) and trail[0] not in BEFORE_WORD and not any(
                fits(trail + x["core"], w + 1) for x in out.get(w + 1, [])):
            yield trail
        if lead and not fits(lead + r["core"], w) and (lead[0] in BEFORE_WORD or w - 1 not in out) and not any(
                fits(x["core"] + lead, w - 1) for x in out.get(w - 1, [])):
            yield lead

    words, old = {}, set()
    for w, n in size.items():
        if w in skipped:
            continue
        readings = out.get(w, [])
        ok = max((r["ok"] for r in readings), default=0)
        if 2 * (n - ok) > n if n > 1 else min((r["gone"] for r in readings), default=1):
            old.add(w)
            words[w] = [Mistake("word", "", max(readings, key=lambda r: r["ok"])["core"] if readings else "")]
            continue
        # A word said more than once is right if one of the readings is.
        found = []
        for r in readings:
            bad = [m for m in r["bad"] if m.kind == "vowel"] if fits(r["core"], w) else list(r["bad"])
            found.append(bad + [Mistake("extra", "", x) for x in extras(w, r)])
        if found and all(found):
            words[w] = min(found, key=len)
    return Marks(words, added, old)


# --- Scores ---

def really_wrong(reference, annotation, want, word):
    """Words that the experts marked as said wrong, by their labels, and words with a label problem that we leave out.

    A difference belongs to the word of its consonant. A vowel, or an added sound, belongs to the consonant before it.
    """
    should, said = ([light(s) for s in x] for x in (reference, annotation))
    at = [k for k, s in enumerate(should) if s not in THEIR_VOWELS]
    owner, i, n = {}, 0, 0
    for a, b in align([should[k][0] for k in at], [CONSONANT[c] for c in want]):
        if a is not None and a == b:
            owner[at[i]] = word[n]
        i, n = i + (a is not None), n + (b is not None)
    wrong, unsure, k, here = {}, set(), -1, word[0]
    for a, b in align(should, said):
        k += a is not None
        if a is not None:
            here = owner.get(k, here)
        if a == b:
            continue
        vowel = all(s is None or s in THEIR_VOWELS for s in (a, b))
        long_only = vowel and a and b and a[0] == b[0]
        double_only = not vowel and a and b and a[0] == b[0]
        if long_only or double_only:             # madd length and doubling aren't judged
            unsure.add(here)
        else:
            wrong.setdefault(here, set()).add("vowel" if vowel else "letter")
    return wrong, unsure - set(wrong)


def score(job):
    group, clip, text, folder, spoken = job
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    ayah = text.get("text") or passage(text)
    letters_, word = written(ayah, text["sounds"])
    want = pair_vowels(text["sounds"].replace(" ", ""))
    correct = forms_of(ayah.split(), letters_, word)
    said = sounds_heard(np.load(folder / f"{clip}.npy"), vocab)
    start = time.perf_counter()
    m = judge(want, word, said, correct)
    took = time.perf_counter() - start
    wrong, unsure = really_wrong(*spoken, letters_, word) if spoken else ({}, set())
    near = set(m.added) | {w - 1 for w in m.added}
    rows = [("+".join(sorted(wrong.get(w, ()))) or "right", w in m.old, w in m.words, w in m.words or w in near)
            for w in sorted(set(word)) if w not in unsure]
    why = Counter(x.kind for w, found in m.words.items() if w not in wrong and w not in unsure for x in found)
    return group, rows, took, why


def show(group, results):
    rows = [x for r in results for x in r[1]]
    print(f"\n{group}: {len(results)} recordings")
    for title, some in (("CAUGHT: words really said wrong", [r for r in rows if r[0] != "right"]),
                        *((f"  mistake is {k}", [r for r in rows if r[0] == k]) for k in ("letter", "vowel", "letter+vowel")),
                        ("FALSE ALARM: words said right", [r for r in rows if r[0] == "right"])):
        if some:
            print(f"  {title}: before {rate(sum(r[1] for r in some), len(some))}; after {rate(sum(r[2] for r in some), len(some))}"
                  f"; also counting an added word beside it {sum(r[3] for r in some)}")
    print("  reasons for the false alarms:", dict(sum((r[3] for r in results), Counter())))
    print(f"  recordings where no right word is marked: "
          f"{rate(sum(not any(x[2] for x in r[1] if x[0] == 'right') for r in results), len(results))}")
    print(f"  time of the comparison: {1000 * float(np.median([r[2] for r in results])):.0f} ms, "
          f"longest {1000 * max(r[2] for r in results):.0f} ms (Python)")


def slips(folder, name):
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    texts = {i["id"]: i for i in json.loads((ROOT / "fast_test/items.json").read_text(encoding="utf-8"))}
    for s in json.loads((ROOT / "slip_test" / name).read_text(encoding="utf-8")):
        t = texts[s["ayah"]]
        letters_, word = written(t["text"], t["sounds"])
        said = sounds_heard(np.load(folder / f"{s['id']}_{s['kind'].replace(' ', '_')}.npy"), vocab)
        m = judge(pair_vowels(t["sounds"].replace(" ", "")), word, said, forms_of(t["text"].split(), letters_, word))
        print(f"{s['id']} {s['kind']:10} word {s['word']}: before {sorted(m.old)}, after "
              f"{ {w: '+'.join(x.kind for x in found) for w, found in sorted(m.words.items())} }, added before {m.added}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folders", type=Path, nargs="*")
    ap.add_argument("--slips", nargs=2, metavar=("SCORES", "LIST"))
    ap.add_argument("--quranmb", type=Path, nargs=2, metavar=("HOME", "SCORES"))
    args = ap.parse_args()
    if args.slips:
        slips(Path(args.slips[0]), args.slips[1])
    clips, jobs = load_clips(), []
    for folder in args.folders:
        for p in sorted(folder.glob("*.npy")):
            c = clips.get(p.stem)
            if c and c["kind"] in ("normal", "fast"):
                jobs.append((f"{folder.name}, {c['kind']}", p.stem, c, folder, None))
    if args.quranmb:
        home, folder = args.quranmb
        refs, labels = read(home / "references.csv", "ID", "Reference_phn"), read(home / "labels_test.csv", "ID", "Annotation_phn")
        for k, t in json.loads((home / "texts.json").read_text(encoding="utf-8")).items():
            jobs.append(("QuranMB", k, t, folder, (refs[k].split(), labels[k].split())))
    if jobs:
        with Pool(4) as pool:
            rows = pool.map(score, jobs, 4)
        for group in dict.fromkeys(r[0] for r in rows):
            show(group, [r for r in rows if r[0] == group])


if __name__ == "__main__":
    main()
