"""Can the checker catch a forgotten, added or swapped word?

    python word_test/words.py scores_fastconformer_int8 scores_fastconformer_int8_qahtani \
        --quranmb recordings/quranmb recordings/quranmb/muaalem
    python word_test/words.py ... --perfect      # the rules alone, as if the model heard every sound

The recordings stay as they are. We change what the checker expects, only in memory, as sounds.
The rules are in README.md and were fixed before any result. Needs numpy and quran-transcript 0.13.0.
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
sys.path[:0] = [str(ROOT / d) for d in ("quranmb", "fast_test", "swap_test")]
from compare import CONSONANTS, Vocab, load_clips  # noqa: E402
from listen_or_guess import align, rate, read  # noqa: E402
from marks import check, word_of_each  # noqa: E402
from symbols import CONSONANT  # noqa: E402
from way2 import positions, truth  # noqa: E402

ADDED = 3                      # this many extra consonants in a row are an added word
CHANGES = ["forgotten", "added", "swapped", "similar"]
LENGTHS = ["1", "2", "3-4", "5+"]
Word = namedtuple("Word", "sounds letters last")       # last: it ends an ayah, so it has the stopping form
Change = namedtuple("Change", "kind words at letters")  # letters: the consonants of the word in question


def letters(sounds):
    """The consonants. Repeats side by side are one sound, but not with a vowel between them."""
    return "".join(c for k, c in enumerate(sounds) if c in CONSONANTS and (k == 0 or sounds[k-1] != c))


def heard(lp, vocab):
    """The model's own transcript, consonants only, as in transcribe-and-compare."""
    best = lp.argmax(axis=1)
    said = [vocab.symbols[k] for t, k in enumerate(best) if k != vocab.blank and (t == 0 or best[t-1] != k)]
    return letters(said)


def expected(words, vocab):
    """The expected consonants, and the word that each belongs to."""
    want, word = letters("".join(words)), word_of_each(" ".join(words), vocab)
    if len(want) != len(word):
        raise ValueError("The consonants and their words don't line up")
    return want, word


def judge(want, word, said):
    """(words marked wrong, places of added words). A place is the expected consonant that the extra ones come before."""
    n, ok = Counter(word), Counter()
    added, run, k = [], 0, 0
    for a, b in [*align(list(want), list(said)), (0, 0)]:
        if a is None:
            run += 1
            continue
        if run >= ADDED:
            added.append(k)
        run = 0
        if a:
            ok[word[k]] += a == b
            k += 1
    # Over half of the consonants don't match. A word with one consonant isn't judged.
    return {w for w in n if n[w] > 1 and 2 * (n[w] - ok[w]) > n[w]}, added


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j-1] + 1, last + (x != y))
    return row[-1]


def similar(a, b):
    return min(len(a), len(b)) >= 3 and abs(len(a) - len(b)) <= 2 and 1 <= distance(a, b) <= 2


def changes(words, surah, quran, seed):
    """One change of each kind, or None where there is no choice. The words come from other ayat, as sounds."""
    own, end, out = [letters(w) for w in words], len(words) - 1, []

    def swap(k, w):
        return [*words[:k], w.sounds, *words[k+1:]]

    # Forgotten: the checker expects a word that isn't in the recording. Never after the last word.
    r = random.Random(f"{seed} forgotten")
    k = r.randrange(len(words))
    pool = [w for w in surah if not w.last and w.letters not in (own[k], own[k-1] if k else None)]
    w = r.choice(pool) if pool else None
    out.append(w and Change("forgotten", [*words[:k], w.sounds, *words[k:]], k, w.letters))

    # Added: the recording has a word that the checker doesn't expect.
    r = random.Random(f"{seed} added")
    k = r.randrange(len(words))
    out.append(Change("added", words[:k] + words[k+1:], k, own[k]) if end else None)

    r = random.Random(f"{seed} swapped")
    k = r.randrange(len(words))
    pool = [w for w in surah if w.last == (k == end) and w.letters != own[k] and not similar(w.letters, own[k])]
    w = r.choice(pool) if pool else None
    out.append(w and Change("swapped", swap(k, w), k, w.letters))

    r = random.Random(f"{seed} similar")
    for k in r.sample(range(len(words)), len(words)):
        pool = [w for w in quran if w.last == (k == end) and similar(w.letters, own[k])]
        if pool:
            w = r.choice(pool)
            out.append(Change("similar", swap(k, w), k, w.letters))
            break
    else:
        out.append(None)
    return out


def result(change, vocab, said, before):
    """right place, wrong place or missed. `before` holds the marks that the unchanged clip already had."""
    want, word = expected(change.words, vocab)
    wrong, added = judge(want, word, said)
    k = change.at
    if change.kind == "added":
        beside = [n for n, w in enumerate(word) if w in (k - 1, k)]     # the words around the gap
        hit = any(not beside or beside[0] <= p <= beside[-1] + 1 for p in added)
        old = {w if w < k else w - 1 for w in before[0] if w != k}
    else:
        hit = k in wrong
        old = {w + (change.kind == "forgotten" and w >= k) for w in before[0]}
    new = bool(wrong - old - {k}) or len(added) > len(before[1])
    return "right place" if hit else "wrong place" if new else "missed"


def words_of(text):
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    s = quran_phonetizer(text, MOSHAF).phonemes.split()
    return [Word(w, letters(w), k == len(s) - 1) for k, w in enumerate(s)]


def load_quran():
    """{sura: its words}. Words that tajweed joins are written as one, so they count as one."""
    from quran_transcript import Aya
    a, where, texts = Aya(1, 1), [], []
    while not where or where[-1] != (114, 6):
        x = a.get()
        where.append((x.sura_idx, x.aya_idx))
        texts.append(x.uthmani)
        a = a.step(1)
    out = {}
    with Pool(8) as pool:
        for (sura, _), w in zip(where, pool.map(words_of, texts, 50), strict=True):
            out.setdefault(sura, []).extend(w)
    return {s: sorted({w for w in ws if w.letters}) for s, ws in out.items()}


def start(quran):
    global QURAN, ALL
    QURAN, ALL = quran, sorted({w for ws in quran.values() for w in ws})


def score(job):
    """One recording: its group, (word, marked) for each judged word, added words, and the result of each change."""
    group, clip, text, folder, seed, spoken, perfect = job
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    words = text["sounds"].split()
    want, word = expected(words, vocab)
    said = want if perfect else heard(np.load(folder / f"{clip}.npy"), vocab)
    before = judge(want, word, said)
    judged = {w for w, n in Counter(word).items() if n > 1}
    clean = None
    if spoken:                 # the words whose judged consonants were all said correctly, by the experts' labels
        pairs = positions(*spoken, [CONSONANT[c] for c in want])
        bad = {word[n] for n, x, y, *_ in pairs if truth(x, y) != "right"}
        clean = {word[n] for n, *_ in pairs} - bad
    done = []
    for c in changes(words, QURAN[text["sura"]], ALL, seed):
        if c:
            marked = None
            if c.kind == "similar" and not perfect:       # would the letter rule of marks.py notice it?
                got = check(clip, {**text, "sounds": " ".join(c.words)}, folder)
                marked = any(m != "nothing" for _, m, w in got if w == c.at)
            done.append((c.kind, len(c.letters), result(c, vocab, said, before), marked))
    return group, len(words), [(w in before[0], clean is None or w in clean) for w in judged], len(before[1]), done


def size(n):
    return LENGTHS[0 if n < 2 else 1 if n == 2 else 2 if n < 5 else 3]


def show(group, rows):
    words = [w for r in rows for w in r[2]]
    print(f"\n{group}: {len(rows)} recordings, {sum(r[1] for r in rows)} words, {len(words)} of them judged")
    print(f"  UNCHANGED: words marked wrong {rate(sum(m for m, _ in words), len(words))}; "
          f"added words reported {sum(r[3] for r in rows)}; "
          f"{(sum(m for m, _ in words) + sum(r[3] for r in rows)) / len(rows):.2f} marks per recording; "
          f"recordings with no mark {rate(sum(not r[3] and not any(m for m, _ in r[2]) for r in rows), len(rows))}")
    if group == "QuranMB":
        good = [m for m, c in words if c]
        print(f"    words whose consonants the experts marked as correct: marked wrong {rate(sum(good), len(good))}")
    for kind in CHANGES:
        got = [d for r in rows for d in r[4] if d[0] == kind]
        c = Counter(d[2] for d in got)
        if not got:
            continue
        print(f"  {kind.upper()}: right place {rate(c['right place'], len(got))}; "
              f"wrong place {c['wrong place']}; missed {c['missed']}; no change possible in {len(rows) - len(got)}")
        for s in LENGTHS:
            some = [d for d in got if size(d[1]) == s]
            if some:
                print(f"    {s} consonants: {rate(sum(d[2] == 'right place' for d in some), len(some))}")
        if kind == "similar" and got[0][3] is not None:
            print(f"    a letter of it marked by the letter rule: {rate(sum(d[3] for d in got), len(got))}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("moe", type=Path)
    ap.add_argument("qahtani", type=Path)
    ap.add_argument("--quranmb", type=Path, nargs=2, metavar=("HOME", "SCORES"))
    ap.add_argument("--perfect", action="store_true")
    args = ap.parse_args()
    clips, jobs = load_clips(), []
    for name, folder in (("Moe", args.moe), ("al-Qahtani", args.qahtani)):
        for p in sorted(folder.glob("*.npy")):
            c = clips.get(p.stem)
            if c and c["kind"] in ("normal", "fast"):       # the same changes for every reading of an ayah
                jobs.append((f"{name}, {c['kind']}", p.stem, c, folder, f"{c['sura']}:{c['aya']}", None, args.perfect))
    if args.quranmb:
        home, folder = args.quranmb
        refs, labels = read(home / "references.csv", "ID", "Reference_phn"), read(home / "labels_test.csv", "ID", "Annotation_phn")
        for k, t in json.loads((home / "texts.json").read_text(encoding="utf-8")).items():
            jobs.append(("QuranMB", k, t, folder, k, (refs[k].split(), labels[k].split()), args.perfect))
    with Pool(8, start, (load_quran(),)) as pool:
        rows = pool.map(score, jobs, 4)
    print("SIMULATED mistakes. Words of one speaker are not independent: the true ranges are wider.")
    for group in dict.fromkeys(r[0] for r in rows):
        show(group, [r for r in rows if r[0] == group])


if __name__ == "__main__":
    main()
