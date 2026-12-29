"""Word rules, second version: follow the reciter through the ayah.

    python word_test/follow.py --slips scores_slip slips.json            # the clips these rules were made from
    python word_test/follow.py --slips scores_slip_2 slips_2.json        # the real test, with new clips
    python word_test/follow.py scores_fastconformer_int8 scores_fastconformer_int8_qahtani \
        --quranmb recordings/quranmb recordings/quranmb/muaalem          # marks on real recordings, old and new rules
    python word_test/follow.py ... --perfect                             # the rules alone, on a perfect transcript

New: written words are judged one by one, a repeat isn't a mistake, and the reciter may start later in the ayah.
The rules are in README.md. Needs numpy and quran-transcript 0.13.0.
"""
import argparse
import json
import random
import sys
from collections import Counter, namedtuple
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("word_test", "quranmb", "fast_test", "swap_test")]
from compare import CONSONANTS, Vocab, load_clips  # noqa: E402
from listen_or_guess import rate, read  # noqa: E402
from marks import check  # noqa: E402
from symbols import CONSONANT  # noqa: E402
from way2 import positions, truth  # noqa: E402
from words import ADDED, expected, heard, judge, letters  # noqa: E402

JUMP = ADDED + 1.5     # the price of going back or starting late. Lower, and an added word that is almost like the
                       # one before it would pass as a repeat. The half means that a jump never ties with no jump.
Path_ = namedtuple("Path_", "pairs start end")     # pairs: (place in the ayah or None, what was heard or None)
Marks = namedtuple("Marks", "wrong added")     # written words, and the word that each added word comes before


def written(text, sounds):
    """The judged consonants of an ayah, and the number of the written word that each belongs to."""
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    out = quran_phonetizer(text, MOSHAF)
    if out.phonemes != sounds:
        raise ValueError("The text and the sounds don't belong together")
    owner, w = {}, 0
    for c, m in zip(text, out.mappings.uth_to_ph, strict=True):
        if c == " ":
            w += 1
        else:
            owner.update(dict.fromkeys(range(*m.pos), w))
    want, word, last = "", [], None
    for k, c in enumerate(sounds):
        if c == " ":
            continue
        if c in CONSONANTS:
            if c == last:
                word[-1] = owner[k]          # one long sound over two words belongs to the second
            else:
                want, word = want + c, [*word, owner[k]]
        last = c
    return want, word


def follow(want, word, said, ends=()):
    """The best way through the ayah: +1 for a match, -1 for a wrong, missing or extra consonant, -JUMP for a jump.

    A jump goes back to the start of a word, or starts the recitation at the third word or later. After
    silence there is no late start: every word is missing. `ends` holds the places where another ayah starts. The
    recitation may also stop there, for one more JUMP.
    """
    n, m = len(want), len(said)
    first = [i for i in range(n) if i == 0 or word[i] != word[i-1]]
    late = {i for i in first if word[i] >= 2 and said}
    s, how = np.zeros((m + 1, n + 1)), {}
    for j in range(m + 1):
        for i in range(n + 1):
            ways = []
            if i and j:
                ways.append((s[j-1, i-1] + (1 if want[i-1] == said[j-1] else -1), "pair", i - 1))
            if i:
                ways.append((s[j, i-1] - 1, "missing", i - 1))
            if j:
                ways.append((s[j-1, i] - 1, "extra", i))
            elif i in late:
                ways.append((-JUMP, "start", i))
            if ways:
                best = max(w[0] for w in ways)
                s[j, i], how[j, i] = best, next(w for w in ways if w[0] == best)[1:]
        if j:                                     # go back: the best place later in the ayah, then on from this word
            row = s[j].copy()
            for i in reversed(first):
                k = max(range(i + 1, n + 1), key=lambda k: row[k], default=None)
                if k is not None and row[k] - JUMP > s[j, i]:
                    s[j, i], how[j, i] = row[k] - JUMP, ("back", k)
            for i in range(1, n + 1):             # after a jump the next consonants may be missing
                if s[j, i-1] - 1 > s[j, i]:
                    s[j, i], how[j, i] = s[j, i-1] - 1, ("missing", i - 1)
    end = max([n, *ends], key=lambda i: s[m, i] - (JUMP if i < n else 0)) if said else n
    pairs, j, i = [], m, end
    while (j, i) in how:
        step, before = how[j, i]
        if step == "start":
            return Path_(pairs[::-1], i, end) if i < end else follow(want, word, said)     # nothing was recited
        if step == "back":
            pairs.append("back")
        elif step == "missing":
            pairs.append((i - 1, None))
        elif step == "extra":
            pairs.append((None, said[j-1]))
        else:
            pairs.append((i - 1, said[j-1]))
        j, i = j - (step in ("pair", "extra")), before
    return Path_(pairs[::-1], 0, end)


def judge_written(want, word, said, ends=()):
    """Marks for the written words. A word said more than once is judged by its best reading."""
    path = follow(want, word, said, ends)
    size, best, silent = Counter(word), {}, {}
    ok, gone, added, run, place = Counter(), Counter(), [], 0, path.start

    def close():
        for w in {*ok, *gone}:
            best[w] = max(best.get(w, 0), ok[w])
            silent[w] = min(silent.get(w, size[w]), gone[w])
        ok.clear()
        gone.clear()

    for step in [*path.pairs, "end"]:
        if step not in ("back", "end") and step[0] is None:
            run += 1
            continue
        if run >= ADDED:
            added.append(word[place] if place < len(word) else word[-1] + 1)
        run = 0
        if step in ("back", "end"):
            close()
            continue
        k, c = step
        place = k + 1
        ok[word[k]] += c == want[k]
        gone[word[k]] += c is None
    skipped = {word[k] for k in [*range(path.start), *range(path.end, len(word))]}
    wrong = set()
    for w, n in size.items():
        if w in skipped:
            continue
        # Over half doesn't match. A word with one consonant is wrong only if nothing was heard in its place.
        if 2 * (n - best.get(w, 0)) > n if n > 1 else silent.get(w, 1):
            wrong.add(w)
    return Marks(wrong, added)


# --- Simulated events, made by cutting and copying a transcript that the rules read as fully correct ---

def events(want, word, said, seed):
    """{name: (transcript, words where a mark is right)}. None of the copies or cuts splits a word."""
    path, count = follow(want, word, said), max(word) + 1
    at, j = {}, 0
    for step in path.pairs:
        if step == "back":
            return {}
        if step[0] is not None:
            at.setdefault(word[step[0]], j)
        j += step[1] is not None
    if path.start or len(at) < count or count < 4:
        return {}
    cut = [at[w] for w in range(count)] + [len(said)]
    r = random.Random(seed)
    k, back = r.randrange(1, count - 1), r.randrange(2, 4)
    a = max(0, k - back + 1)
    late = r.randrange(2, count - 1)
    f = r.randrange(count - 1)
    return {"no mistake: word said twice": (said[:cut[k+1]] + said[cut[k]:], set()),
            "no mistake: back 2 or 3 words": (said[:cut[k+1]] + said[cut[a]:], set()),
            "no mistake: from the start again": (said[:cut[k+1]] + said, set()),
            "no mistake: starts late": (said[cut[late]:], set()),
            "forgotten word": (said[:cut[f]] + said[cut[f+1]:], {f}),
            "forgotten word, then repeats the next": (said[:cut[f]] + said[cut[f+1]:cut[f+2]] + said[cut[f+1]:], {f})}


def alike(want, word, f, wrong):
    """Forgetting a word can look the same as forgetting its neighbour, when both have the same consonants."""
    def without(w):
        return "".join(c for c, x in zip(want, word, strict=True) if x != w)
    return any(without(f) == without(w) for w in wrong)


def passage(t):
    """QuranMB clips are often part of an ayah. The words come from the package's own copy, unchanged."""
    from quran_transcript import Aya
    return " ".join(Aya(t["sura"], t["aya"]).get().uthmani.split()[t["from_word"]:t["to_word"]])


def clean(spoken, want, word):
    """Words whose judged consonants were all said correctly, by the experts' labels, and how many consonants they have."""
    pairs = positions(*spoken, [CONSONANT[c] for c in want])
    bad = {word[n] for n, x, y, *_ in pairs if truth(x, y) != "right"}
    return {w: word.count(w) for w in {word[n] for n, *_ in pairs} - bad}


def score(job):
    group, clip, text, folder, seed, spoken, perfect = job
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    want, word = written(text.get("text") or passage(text), text["sounds"])
    said = want if perfect else heard(np.load(folder / f"{clip}.npy"), vocab)
    old_want, old_word = expected(text["sounds"].split(), vocab)
    if old_want != want:
        raise ValueError(f"{clip}: the two rules see different consonants")
    old, new = judge(old_want, old_word, said), judge_written(want, word, said)
    good = spoken and ([w in old[0] for w in clean(spoken, want, old_word)],
                       [(w in new.wrong, n) for w, n in clean(spoken, want, word).items()])
    done = {}
    if not new.wrong and not new.added:
        for name, (changed, right) in events(want, word, said, seed).items():
            m, o = judge_written(want, word, changed), judge(old_want, old_word, changed)
            hit = bool(m.wrong & right) or any(alike(want, word, f, m.wrong) for f in right)
            done[name] = (not m.wrong and not m.added, hit, not o[0] and not o[1])
    return group, max(old_word) + 1, len(old[0]) + len(old[1]), max(word) + 1, len(new.wrong) + len(new.added), done, good


def show(group, rows):
    print(f"\n{group}: {len(rows)} recordings")
    for name, n, k in (("old rules", 1, 2), ("new rules", 3, 4)):
        print(f"  {name}: {sum(r[k] for r in rows)} marks on {sum(r[n] for r in rows)} words; "
              f"recordings with no mark {rate(sum(not r[k] for r in rows), len(rows))}")
    if rows[0][6]:
        olds, news = ([x for r in rows for x in r[6][k]] for k in (0, 1))
        print("  words that the experts marked as correct, but we marked wrong:")
        print(f"    old rules {rate(sum(olds), len(olds))}; new rules {rate(sum(m for m, _ in news), len(news))}")
        for name, some in (("1 consonant", [m for m, n in news if n == 1]), ("2 or more", [m for m, n in news if n > 1])):
            print(f"      new rules, {name}: {rate(sum(some), len(some))}")
    names = dict.fromkeys(name for r in rows for name in r[5])
    for name in names:
        got = [r[5][name] for r in rows if name in r[5]]
        if name.startswith("no mistake"):
            print(f"  {name}: no mark, new rules {rate(sum(g[0] for g in got), len(got))}; "
                  f"old rules {rate(sum(g[2] for g in got), len(got))}")
        else:
            print(f"  {name}: caught on that word {rate(sum(g[1] for g in got), len(got))}")


def verdict(slip, marks):
    """(caught, false marks). An added word is caught by an added mark right before or after the green word."""
    k = slip["word"]
    if slip["kind"] == "added":
        near = [w for w in marks.added if w in (k, k + 1)]
        return bool(near), len(marks.wrong) + len(marks.added) - len(near)
    right = marks.wrong & {k} if slip["kind"] != "no mistake" else set()
    return bool(right), len(marks.wrong - right) + len(marks.added)


def slips(folder, name):
    """Real clips with slips. The first list helped to make these rules, so it can't show how good they are."""
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    texts = {i["id"]: i for i in json.loads((ROOT / "fast_test/items.json").read_text(encoding="utf-8"))}
    total = {}
    for s in json.loads((ROOT / "slip_test" / name).read_text(encoding="utf-8")):
        text, clip = texts[s["ayah"]], f"{s['id']}_{s['kind'].replace(' ', '_')}"
        want, word = written(text["text"], text["sounds"])
        m = judge_written(want, word, heard(np.load(folder / f"{clip}.npy"), vocab))
        caught, false = verdict(s, m)
        got = [w for w, (_, mark, _) in zip(word, check(clip, text, folder), strict=True) if mark != "nothing"]
        print(f"{s['id']} {s['kind']:10} word {s['word']}: marked {sorted(m.wrong)}, added before {m.added}; "
              f"{'' if s['kind'] == 'no mistake' else 'CAUGHT, ' if caught else 'MISSED, '}{false} false; "
              f"letter rule marks words {got}")
        t = total.setdefault(s["kind"], [0, 0, 0, 0])
        for n, x in enumerate((1, caught, false, s["word"] in got)):
            t[n] += x
    for kind, (n, caught, false, letter) in total.items():
        print(f"{kind}: {n} clips, " + ("" if kind == "no mistake" else f"caught {caught}, ") + f"false word marks {false}"
              + (f", letter rule marks the word in {letter}" if kind == "similar" else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folders", type=Path, nargs="*")
    ap.add_argument("--slips", nargs=2, metavar=("SCORES", "LIST"))
    ap.add_argument("--quranmb", type=Path, nargs=2, metavar=("HOME", "SCORES"))
    ap.add_argument("--perfect", action="store_true")
    args = ap.parse_args()
    if args.slips:
        slips(Path(args.slips[0]), args.slips[1])
    clips, jobs = load_clips(), []
    for folder in args.folders:
        for p in sorted(folder.glob("*.npy")):
            c = clips.get(p.stem)
            if c and c["kind"] in ("normal", "fast"):
                jobs.append((f"{folder.name}, {c['kind']}", p.stem, c, folder, f"{c['sura']}:{c['aya']}", None, args.perfect))
    if args.quranmb:
        home, folder = args.quranmb
        refs, labels = read(home / "references.csv", "ID", "Reference_phn"), read(home / "labels_test.csv", "ID", "Annotation_phn")
        for k, t in json.loads((home / "texts.json").read_text(encoding="utf-8")).items():
            jobs.append(("QuranMB", k, t, folder, k, (refs[k].split(), labels[k].split()), args.perfect))
    if jobs:
        with Pool(8) as pool:
            rows = pool.map(score, jobs, 4)
        for group in dict.fromkeys(r[0] for r in rows):
            show(group, [r for r in rows if r[0] == group])


if __name__ == "__main__":
    main()
