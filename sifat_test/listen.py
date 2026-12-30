"""Do the takrar and istitala outputs listen, or only repeat the letter?

    python sifat_test/listen.py mine scores_sifat/fast scores_sifat/swap
    python sifat_test/listen.py quranmb recordings/quranmb scores_sifat/quranmb
    python sifat_test/listen.py pairs scores_sifat/swap
    python sifat_test/listen.py heavy scores_sifat/heavy

The rules are in README.md and were fixed before any score was seen. Needs numpy.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("fast_test", "swap_test", "quranmb")]
from compare import CONSONANTS, Vocab, expected_sounds, likelihoods, load_clips  # noqa: E402
from score import align  # noqa: E402

# output -> (its letter, the answer for that letter, the answer for all others)
SIFAT = {"tikraar": ("ر", "[مكرر]", "[لا تكرار]"), "istitala": ("ض", "[مستطيل]", "[لا إستطالة]")}


def groups(sounds):
    """The letters that get one sifa each: a run of one letter with its vowel, as in رَ or للَ."""
    from quran_transcript import chunck_phonemes
    return [g[0] for g in chunck_phonemes("".join(sounds.split()))]


def objections(lp, letters, level, answers):
    """For each letter: how much better does the other answer fit? Above 0, the output objects."""
    letter, yes, no = SIFAT[level]
    yes, no = answers[yes], answers[no]
    ids = [yes if g == letter else no for g in letters]
    base, swapped, _ = likelihoods(lp, ids, [False] * len(ids), [yes, no], blank=0)
    return [swapped[i, 1 if g == letter else 0] - base for i, g in enumerate(letters)]


def judge(scores, sounds, levels):
    """[(expected letter, letter the model wrote, {output: objection})] for the clip's consonants."""
    symbols = [s if i else "" for s, i in sorted(levels["phonemes"].items(), key=lambda x: x[1])]
    vocab = Vocab(symbols, 0)
    exp = expected_sounds(sounds, vocab)
    want = [exp.names[i] for i in exp.judged]
    letters = groups(sounds)
    at = [i for i, g in enumerate(letters) if g in CONSONANTS]
    if [letters[i] for i in at] != want:
        return None                                    # the two ways of splitting disagree
    best = scores["phonemes"].argmax(axis=1)
    said = [symbols[k] for t, k in enumerate(best) if k and (t == 0 or best[t-1] != k)]
    said = [s for t, s in enumerate(said) if s in CONSONANTS and (t == 0 or said[t-1] != s)]
    gain = {k: objections(scores[k], letters, k, levels[k]) for k in SIFAT}
    return [(w, h, {k: gain[k][i] for k in SIFAT}) for w, h, i in zip(want, align(want, said), at, strict=True)]


def mine(folders):
    """Moe's clips. Everything is said right except the swapped letter. No teacher checked them."""
    clips = load_clips()
    for folder in map(Path, folders):
        levels = json.loads((folder / "levels.json").read_text(encoding="utf-8"))
        for path in sorted(folder.glob("*.npz")):
            clip = clips.get(path.stem)
            got = judge(np.load(path), clip["sounds"], levels) if clip else None
            if got is None:
                yield None
                continue
            truth = [w for w, _, _ in got]
            if clip["kind"] == "swap":
                truth[truth.index(clip["from"])] = clip["to"]
            yield [(w, t, h, g) for (w, h, g), t in zip(got, truth, strict=True)]


def quranmb(home, folder):
    """QuranMB, with what the experts marked. Places where only the doubling differs count as right."""
    from listen_or_guess import read
    from symbols import CONSONANT
    from way2 import positions
    home, folder = Path(home), Path(folder)
    refs, labels = read(home / "references.csv", "ID", "Reference_phn"), read(home / "labels_test.csv", "ID", "Annotation_phn")
    texts = json.loads((home / "texts.json").read_text(encoding="utf-8"))
    levels = json.loads((folder / "levels.json").read_text(encoding="utf-8"))
    for name, text in texts.items():
        got = judge(np.load(folder / f"{name}.npz"), text["sounds"], levels)
        if got is None:
            yield None
            continue
        rows = []
        for n, x, y, _, _ in positions(refs[name].split(), labels[name].split(), [CONSONANT[w] for w, _, _ in got]):
            w, h, g = got[n]
            rows.append((w, w if y and y[0] == x[0] else y, h, g))
        yield rows


def lean(scores, sounds, levels, target):
    """How strongly the first `target` in the text sounds like ض rather than ظ: (letter output, istitala output).

    Above 0 means ض. Both readings of the clip are tried, so it doesn't matter which one the text has.
    """
    symbols = [s if i else "" for s, i in sorted(levels["phonemes"].items(), key=lambda x: x[1])]
    vocab = Vocab(symbols, 0)
    exp = expected_sounds(sounds, vocab)
    _, fit, _ = likelihoods(scores["phonemes"], exp.ids, exp.long, [vocab.id["ض"], vocab.id["ظ"]], 0)
    at = exp.names.index(target)
    letters = groups(sounds)
    _, yes, no = SIFAT["istitala"]
    ids = [levels["istitala"][yes if g == "ض" else no] for g in letters]
    _, sifa, _ = likelihoods(scores["istitala"], ids, [False] * len(ids), [levels["istitala"][yes], levels["istitala"][no]], 0)
    i = letters.index(target)
    return float(fit[at, 0] - fit[at, 1]), float(sifa[i, 0] - sifa[i, 1])


def pairs(folder):
    """The same phrase said with ض and with ظ. Does each output tell the two recordings apart?"""
    folder, clips, rows = Path(folder), load_clips(), {}
    levels = json.loads((folder / "levels.json").read_text(encoding="utf-8"))
    for path in sorted(folder.glob("*.npz")):
        c = clips.get(path.stem)
        if c and c["kind"] in ("ok", "swap") and c["from"] in "ضظ":
            said = c["from"] if c["kind"] == "ok" else c["to"]
            rows.setdefault(path.stem.rsplit("_", 1)[0], {})[said] = lean(np.load(path), c["sounds"], levels, c["from"])
    rows = {k: v for k, v in rows.items() if len(v) == 2}
    print(f"{len(rows)} phrases, each said with ض and with ظ. Above 0 leans to ض.")
    for k, v in rows.items():
        print(f"  {k}: letters {v['ض'][0]:+.1f} / {v['ظ'][0]:+.1f}, istitala {v['ض'][1]:+.1f} / {v['ظ'][1]:+.1f}   (said ض / said ظ)")
    for n, name in enumerate(("letter output", "istitala output")):
        print(f"  {name}: ض heard as ض {sum(v['ض'][n] > 0 for v in rows.values())}, ظ heard as ظ {sum(v['ظ'][n] < 0 for v in rows.values())}, "
              f"both right {sum(v['ض'][n] > 0 > v['ظ'][n] for v in rows.values())}, "
              f"ض clip leans more to ض than its ظ clip {sum(v['ض'][n] > v['ظ'][n] for v in rows.values())}, of {len(rows)}")
    both = [(c, said) for v in rows.values() for said, c in v.items()]
    bad = [(c, said) for c, said in both if (c[0] > 0) != (said == "ض")]
    print(f"  clips where the letter output is wrong: {len(bad)}; istitala is right in {sum((c[1] > 0) == (said == 'ض') for c, said in bad)} of them")


WEIGHT = {"mofakham": "[مفخم]", "moraqaq": "[مرقق]", "low_mofakham": "[أدنى المفخم]"}


def weight(lp, text, answers):
    """Does the one ر sound heavy or light? Above 0 means heavy. The other letters keep their own answer."""
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    sifat = quran_phonetizer(text, MOSHAF, remove_spaces=True).sifat
    [at] = [i for i, s in enumerate(sifat) if s.phonemes[0] == "ر"]
    ids = [answers[WEIGHT[s.tafkheem_or_taqeeq]] for s in sifat]
    _, fit, _ = likelihoods(lp, ids, [False] * len(ids), [answers["[مفخم]"], answers["[مرقق]"]], 0)
    return float(fit[at, 0] - fit[at, 1])


def heavy(folder):
    """The same ayah with its ر said right and said the other way. Does the heavy/light output notice?"""
    from quran_transcript import Aya
    folder = Path(folder)
    levels = json.loads((folder / "levels.json").read_text(encoding="utf-8"))
    ra, rows = levels["phonemes"]["ر"], []
    for p in json.loads((ROOT / "sifat_test/heavy.json").read_text(encoding="utf-8")):
        paths = [folder / f"{p['id']}_{k}.npz" for k in ("right", "flipped")]
        if not all(x.exists() for x in paths):
            print(f"  {p['id']}: left out, a recording is missing")
            continue
        text, sign = Aya(p["sura"], p["aya"]).get().uthmani, 1 if p["right"] == "heavy" else -1
        got = [np.load(x) for x in paths]
        a, b = (sign * weight(g["tafkheem_or_taqeeq"], text, levels["tafkheem_or_taqeeq"]) for g in got)
        wrote = [bool((g["phonemes"].argmax(axis=1) == ra).any()) for g in got]
        rows.append((a, b, *wrote))
        print(f"  {p['id']} {p['sura']}:{p['aya']} should be {p['right']}: said right {a:+.1f}, flipped {b:+.1f} (above 0 = heard as it should be)")
    n = len(rows)
    print(f"flipped ر noticed: {sum(b < 0 for _, b, _, _ in rows)} of {n}")
    print(f"right ر objected to: {sum(a < 0 for a, _, _, _ in rows)} of {n}")
    print(f"right clip fits better than its flipped clip: {sum(a > b for a, b, _, _ in rows)} of {n}")
    print(f"letter output wrote ر: right {sum(r for _, _, r, _ in rows)}, flipped {sum(f for _, _, _, f in rows)}, of {n}")


def report(clips):
    clips = list(clips)
    rows = [r for c in clips if c for r in c]
    print(f"{sum(c is not None for c in clips)} clips scored, {sum(c is None for c in clips)} left out, {len(rows)} consonants")
    for level, (letter, _, _) in SIFAT.items():
        print(f"\n{level}, the output for {letter}")
        for title, right in (("said right", True), ("said wrong or left out", False)):
            got = [r for r in rows if r[0] == letter and (r[1] == letter) == right]
            c = Counter((r[2] == letter, r[3][level] > 0) for r in got)
            print(f"  {letter} {title}: {len(got)}")
            print(f"    letter output wrote {letter}: {c[True, True]} objections, {c[True, False]} none")
            print(f"    letter output wrote something else: {c[False, True]} objections, {c[False, False]} none")
        other = [r for r in rows if r[0] != letter and r[1] == r[0]]
        print(f"  other letters said right: it hears {letter}'s sifa in {sum(r[3][level] > 0 for r in other)} of {len(other)}")


if __name__ == "__main__":
    if sys.argv[1] == "pairs":
        pairs(sys.argv[2])
    elif sys.argv[1] == "heavy":
        heavy(sys.argv[2])
    else:
        report({"mine": lambda *f: mine(f), "quranmb": quranmb}[sys.argv[1]](*sys.argv[2:]))
