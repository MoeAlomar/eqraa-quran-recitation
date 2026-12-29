"""What would the reciter see if GOP and transcribe-and-compare worked together?

    python quranmb/marks.py recordings/quranmb recordings/quranmb/muaalem
    python quranmb/marks.py --correct scores_fastconformer_int8

red      GOP says wrong
yellow   GOP says unsure, and transcribe-and-compare says wrong for the same consonant
nothing  everything else

The first form scores QuranMB. The second counts marks on recordings of correct ayat, from compare.py's clips.
The rule is in README.md and was fixed before its result was seen. In the code GOP is way2 and
transcribe-and-compare is way1. Needs numpy.
"""
import json
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "fast_test"), str(HERE.parent / "swap_test")]
from compare import CONSONANTS, EXCEPTIONS, Vocab, expected_sounds, load_clips, way1, way2  # noqa: E402
from listen_or_guess import rate, read  # noqa: E402
from symbols import CONSONANT  # noqa: E402
from way2 import KINDS, positions, truth  # noqa: E402

MARKS = ["red", "yellow", "nothing"]


def mark(transcribed, gop):
    return "red" if gop == "flag" else "yellow" if gop == "unsure" and transcribed == "flag" else "nothing"


def word_of_each(sounds, vocab):
    """The word number of each judged consonant. Words that tajweed joins are written as one, so they count as one."""
    out, last = [], None
    for n, word in enumerate(sounds.split()):
        for i in vocab.tokens(word):
            if i != last and vocab.symbols[i] in CONSONANTS:       # compare.py merges repeats in the same way
                out.append(n)
            last = i
    return out


def check(clip, text, folder):
    """[(consonant, mark, word)] for the judged consonants of one recording."""
    vocab = Vocab(**json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    exception = EXCEPTIONS.get((text.get("sura"), text.get("aya")))
    if exception and expected_sounds(text["sounds"], vocab).names.count(exception[0]) != 1:
        exception = None
    exp = expected_sounds(text["sounds"], vocab, exception)
    lp = np.load(folder / f"{clip}.npy")
    marks = [mark(a, b) for a, (b, _) in zip(way1(lp, exp, vocab), way2(lp, exp, vocab), strict=True)]
    return list(zip([CONSONANT[exp.names[i]] for i in exp.judged], marks, word_of_each(text["sounds"], vocab), strict=True))


def score(job):
    clip, reference, annotation, text, folder = job
    got = check(clip, text, folder)
    return [(clip, truth(x, y), got[n][1], got[n][2])
            for n, x, y, _, _ in positions(reference, annotation, [c for c, _, _ in got])]


def quranmb(home, folder):
    refs, labels = read(home / "references.csv", "ID", "Reference_phn"), read(home / "labels_test.csv", "ID", "Annotation_phn")
    texts = json.loads((home / "texts.json").read_text(encoding="utf-8"))
    with Pool(5) as pool:
        done = pool.map(score, [(k, refs[k].split(), labels[k].split(), t, folder) for k, t in texts.items()], 8)
    every = [r for rows in done for r in rows]
    rows = [r for r in every if r[1] != "doubling"]
    print("Consonants of one clip, and clips of one speaker, are not independent: the true ranges are wider.")
    for title, kinds in [("correct consonants", KINDS[:1]), ("real mistakes", KINDS[1:]), *((k, [k]) for k in KINDS[1:])]:
        got = [r[2] for r in rows if r[1] in kinds]
        print(f"{title}: " + "; ".join(f"{m} {rate(got.count(m), len(got))}" for m in MARKS))
    for title, marks in (("red", ["red"]), ("yellow", ["yellow"]), ("red or yellow", ["red", "yellow"])):
        got = [r for r in rows if r[2] in marks]
        print(f"{title}, really a mistake: {rate(sum(r[1] != 'right' for r in got), len(got))}")

    false = Counter((r[0], r[2]) for r in rows if r[1] == "right")
    print(f"yellow marks on correct consonants: {sum(false[k, 'yellow'] for k in texts) / len(texts):.2f} per clip")
    for title, marks in (("no false red", ["red"]), ("no false mark at all", ["red", "yellow"])):
        print(f"clips with {title}: {rate(sum(not any(false[k, m] for m in marks) for k in texts), len(texts))}")
    words = defaultdict(list)
    for clip, kind, m, word in every:
        words[clip, word].append((kind, m))
    good = [[m for _, m in w] for w in words.values() if all(kind == "right" for kind, _ in w)]
    print(f"words with every judged consonant correct: red {rate(sum('red' in w for w in good), len(good))}; "
          f"yellow and no red {rate(sum('yellow' in w and 'red' not in w for w in good), len(good))}")


def correct_ayat(folder):
    clips = load_clips()
    for kind in ("normal", "fast"):
        names = [p.stem for p in sorted(folder.glob("*.npy")) if clips.get(p.stem, {}).get("kind") == kind]
        if names:
            each = [Counter(m for _, m, _ in check(n, clips[n], folder)) for n in names]
            total = sum(each, Counter())
            print(f"{kind}: {len(names)} ayat, {total.total()} consonants; red {total['red']}, yellow {total['yellow']} "
                  f"({(total['red'] + total['yellow']) / len(names):.2f} marks per ayah); "
                  f"no mark in {sum(not c['red'] + c['yellow'] for c in each)}; most in one ayah "
                  f"{max(c['red'] + c['yellow'] for c in each)}")


if __name__ == "__main__":
    if sys.argv[1] == "--correct":
        correct_ayat(Path(sys.argv[2]))
    else:
        quranmb(Path(sys.argv[1]), Path(sys.argv[2]))
