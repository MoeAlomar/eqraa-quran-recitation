"""Similar words: mark the whole word when the transcript holds another word of the Quran in its place. No training.

    python word_test/similar.py --build                                  # write forms.json, the sounds of every word
    python word_test/similar.py --slips scores_slip slips.json           # the clips that shaped the older rules
    python word_test/similar.py scores_fastconformer_int8 scores_fastconformer_int8_qahtani \
        --quranmb recordings/quranmb recordings/quranmb/muaalem          # before and after, on real recordings
    python word_test/similar.py ... --perfect                            # as if every consonant were heard

"Before" is what the app does today (app/follow.js): the word rule of follow.py, and otherwise every consonant that
doesn't match. The new rule is in README.md and was fixed before any real transcript was scored with it.
"""
import argparse
import json
import random
import re
from collections import Counter, defaultdict, namedtuple
from functools import lru_cache
from itertools import product
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from follow import ROOT, clean, follow, passage, written
from words import ADDED, distance, heard, letters
from compare import Vocab, load_clips
from listen_or_guess import rate, read

FORMS = Path(__file__).with_name("forms.json")
SHORTEST = 3                    # a shorter sound string is a word too often by chance
Marks = namedtuple("Marks", "wrong swapped added letters")      # letters: {word: how many consonants are marked}
TANWEEN = set("\u064b\u064c\u064d\u08f0\u08f1\u08f2")


def variants(form, text):
    """The same written word in its other correct sounds: stopping or going on, with tajweed or without."""
    ends = {form}
    if "ة" in text:
        ends |= {f[:-1] + x for f in ends for x in "هت" if f[-1:] in ("ه", "ت")}
    if TANWEEN & set(text):
        ends |= {f + x for f in ends for x in "نم"} | {f[:-1] for f in ends if f[-1:] in ("ن", "م") and len(f) > 1}
    if text.rstrip("\u0652\u06e1\u064e\u064f\u0650\u06e2\u06e8").endswith("ن"):
        ends |= {f[:-1] + "م" for f in ends if f.endswith("ن")}
    if text.startswith("ٱ"):
        ends |= {"ء" + f for f in ends if f[:1] != "ء"} | {f[1:] for f in ends if f[:1] == "ء"}
    return ends - {""}


@lru_cache(None)
def alone(text):
    """The consonants of one word said by itself."""
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    try:
        return letters(quran_phonetizer(text, MOSHAF).phonemes.replace(" ", ""))
    except Exception:                       # a few words can't be converted by themselves
        return ""


@lru_cache(None)
def plainly(text):
    """The consonants of one word when a noon hidden inside it is said plainly, or as a meem before ب."""
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    try:
        parts = re.split("(\u06ba+|\u06fe+)", quran_phonetizer(text, MOSHAF).phonemes.replace(" ", ""))
    except Exception:
        return ()
    options = [("", "ن", "م") if p[:1] == "\u06fe" else ("", "ن") if p[:1] == "\u06ba" else (p,) for p in parts]
    return tuple({letters("".join(x)) for x in product(*options)}) if len(parts) > 1 else ()


def forms_of(texts, want, word):
    """For every written word of a passage, all the sounds that are correct for it."""
    own = defaultdict(str)
    for c, w in zip(want, word, strict=True):
        own[w] += c
    return [set().union(*(variants(f, t) for f in (own[w], alone(t), *plainly(t)))) for w, t in enumerate(texts)]


def readings(want, word, said, ends=()):
    """({word: [{core, lead, trail, ok, gone, bad}]}, added words, path). One reading for each time a word was said.

    core: what was heard from its first to its last consonant. lead and trail: what was heard between it and its
    neighbours, which belongs to neither. Runs of ADDED or more are an added word, as in follow.py.
    """
    path = follow(want, word, said, ends)
    out, now, last, run, place, added = defaultdict(list), {}, None, "", path.start, []
    for step in [*path.pairs, "end"]:
        jump = step in ("back", "end")
        if not jump and step[0] is None:
            run += step[1]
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
        else:
            now[w]["core"] += run
        r, run, last = now[w], "", w
        r["core"] += c or ""
        r["ok"] += c == want[k]
        r["gone"] += c is None
        if c != want[k]:
            r["bad"].append(k)
    return out, added, path


def judge(want, word, said, correct, forms, ends=(), also=None):
    """Marks. `correct`: forms_of(...). `forms`: the sounds of every word of the Quran, or an empty set for today's rules."""
    out, added, path = readings(want, word, said, ends)
    skipped = {word[k] for k in [*range(path.start), *range(path.end, len(word))]}
    size, wrong, swapped, marked = Counter(word), set(), set(), {}
    used = set()                                 # words after which the extra sounds are already explained

    def fits(f, w):
        return f in correct[w]

    for w, n in size.items():
        if w in skipped:
            continue
        rs = out.get(w) or [{"core": "", "lead": "", "trail": "", "ok": 0, "gone": n, "bad": []}]
        r = max(rs, key=lambda r: r["ok"])
        if 2 * (n - r["ok"]) > n if n > 1 else min(r["gone"] for r in rs):
            wrong.add(w)
            continue
        bad = [k for k in r["bad"] if not (also and also.get(k) in r["core"])]
        if bad:
            marked[w] = len(bad)
        if not forms or any(fits(x["core"], w) and not x["lead"] and not x["trail"] for x in rs) or r["bad"] and not bad:
            continue
        lead, trail = r["lead"], r["trail"]
        # An extra sound that is correct for this word or its neighbour, such as a noon said plainly, isn't a mistake.
        if trail and (fits(r["core"] + trail, w) or w + 1 < len(correct) and any(
                fits(trail + x["core"], w + 1) for x in out.get(w + 1, []))):
            trail = ""
        if lead and (w - 1 in used or fits(lead + r["core"], w) or w and any(
                fits(x["core"] + lead, w - 1) for x in out.get(w - 1, []))):
            lead = ""
        for a, b in ((lead, trail), ("", trail), (lead, ""), ("", "")):
            f = a + r["core"] + b
            if len(f) >= SHORTEST and f in forms and not fits(f, w):
                swapped.add(w)
                marked.pop(w, None)
                if b:
                    used.add(w)
                break
    return Marks(wrong, swapped, added, marked)


def words_of(texts):
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    out = set()
    for text in texts:
        want, word = written(text, quran_phonetizer(text, MOSHAF).phonemes)
        out |= set().union(*forms_of(text.split(), want, word))
    return out


def build():
    from quran_transcript import Aya
    texts = [Aya(s, a).get().uthmani for s in range(1, 115) for a in range(1, Aya(s, 1).get().num_ayat_in_sura + 1)]
    with Pool() as pool:
        every = set().union(*pool.imap_unordered(words_of, [texts[k:k+40] for k in range(0, len(texts), 40)]))
    every = sorted(f for f in every if len(f) >= SHORTEST)
    FORMS.write_text(json.dumps(" ".join(every), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(texts)} ayat, {len(every)} different sounds of words, {FORMS.stat().st_size // 1024} KB")


def load():
    return set(json.loads(FORMS.read_text(encoding="utf-8")).split())


# --- Before and after on real recordings ---

def replace(want, word, w, form):
    """What the checker would expect if the ayah had another word there."""
    pairs = [(c, x) for c, x in zip(want, word, strict=True) if x < w] + [(c, w) for c in form] + \
            [(c, x) for c, x in zip(want, word, strict=True) if x > w]
    return "".join(c for c, _ in pairs), [x for _, x in pairs]


def seen(m, w):
    """(the whole word is marked, anything of it is marked)."""
    whole = w in m.wrong | m.swapped
    return whole, whole or w in m.letters or w in m.added or w + 1 in m.added


def start(forms):
    global ALL, LIST
    ALL, LIST = forms, sorted(forms)


def score(job):
    group, clip, text, folder, seed, spoken, perfect = job
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    ayah = text.get("text") or passage(text)
    want, word = written(ayah, text["sounds"])
    said = want if perfect else heard(np.load(folder / f"{clip}.npy"), vocab)
    correct = forms_of(ayah.split(), want, word)
    marks = [judge(want, word, said, correct, f) for f in (set(), ALL)]
    good = set(clean(spoken, want, word)) if spoken else set(word)
    plain = [[seen(m, w) for m in marks] for w in sorted(good)]
    tests = []
    for w in sorted(good):                # only words that were said correctly, so what was said is known
        own = "".join(c for c, x in zip(want, word, strict=True) if x == w)
        if len(own) < SHORTEST:
            continue
        k, end = word.index(w), word.index(w) + len(own)
        pool = [f for f in LIST if abs(len(f) - len(own)) <= 2 and f not in correct[w] and f[0] != want[k-1:k]
                and f[-1] != want[end:end+1] and 1 <= distance(f, own) <= 2]
        if pool:
            f = random.Random(f"{seed} {w}").choice(pool)
            a, b = replace(want, word, w, f)
            right = [*correct[:w], {f}, *correct[w+1:]]
            kind = "a letter added" if len(own) > len(f) else "a letter left out" if len(own) < len(f) else "a letter changed"
            tests.append((kind, [seen(judge(a, b, said, right, x), w) for x in (set(), ALL)]))
    return group, plain, tests


def table(name, rows):
    print(f"  {name} ({len(rows)})")
    for title, k in (("whole word marked", 0), ("any mark on it", 1)):
        print(f"    {title}: before {rate(sum(r[0][k] for r in rows), len(rows))}; "
              f"after {rate(sum(r[1][k] for r in rows), len(rows))}")


def slips(folder, name):
    vocab, forms = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8"))), load()
    texts = {i["id"]: i for i in json.loads((ROOT / "fast_test/items.json").read_text(encoding="utf-8"))}
    for s in json.loads((ROOT / "slip_test" / name).read_text(encoding="utf-8")):
        t = texts[s["ayah"]]
        want, word = written(t["text"], t["sounds"])
        said = heard(np.load(folder / f"{s['id']}_{s['kind'].replace(' ', '_')}.npy"), vocab)
        correct = forms_of(t["text"].split(), want, word)
        print(f"{s['id']} {s['kind']:10} word {s['word']}: " + "; ".join(
            f"{x}: words {sorted(m.wrong | m.swapped)}, added before {m.added}, letters in {m.letters}"
            for x, m in (("before", judge(want, word, said, correct, set())), ("after", judge(want, word, said, correct, forms)))))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folders", type=Path, nargs="*")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--slips", nargs=2, metavar=("SCORES", "LIST"))
    ap.add_argument("--quranmb", type=Path, nargs=2, metavar=("HOME", "SCORES"))
    ap.add_argument("--perfect", action="store_true")
    args = ap.parse_args()
    if args.build:
        return build()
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
    if not jobs:
        return
    with Pool(None, start, (load(),)) as pool:
        rows = pool.map(score, jobs, 4)
    print("The similar words are SIMULATED: real audio, and the checker expects another word of the Quran.")
    for group in dict.fromkeys(r[0] for r in rows):
        some = [r for r in rows if r[0] == group]
        print(f"\n{group}: {len(some)} recordings")
        table("words said correctly", [x for r in some for x in r[1]])
        tests = [x for r in some for x in r[2]]
        table("similar words", [x for _, x in tests])
        for kind in sorted({k for k, _ in tests}):
            table(f"  {kind}", [x for k, x in tests if k == kind])


if __name__ == "__main__":
    main()
