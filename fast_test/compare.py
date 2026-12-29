"""Compare two ways of checking a recitation, using one model's scores.

    python fast_test/compare.py scores_hisnlabs

Way 1  transcribe freely, then compare with the ayah
Way 2  start from the ayah, and ask of each sound: does it fit better than the
       mistakes people make there?

`scores_hisnlabs` is a folder holding vocab.json, {"symbols": [...], "blank": 0},
and one <clip>.npy per clip: natural-log probabilities, frames x symbols.
Needs numpy.
"""
import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "swap_test"))
from score import align, wilson  # noqa: E402

CONSONANTS = "ءبتثجحخدذرزسشصضطظعغفقكلمنهوي"
# Mistakes we look for. ض/ظ and ص/س are the ones we test. The rest are common mix-ups
# that a tajweed reviewer still has to confirm.
LIKELY = {}
for a, b in ["ضظ", "صس", "قك", "طت", "ضد", "ظز", "ذز", "ثس", "عء"]:
    LIKELY.setdefault(a, set()).add(b)
    LIKELY.setdefault(b, set()).add(a)
# Way 2 decides only if one reading is at least e^3, about 20 times, more
# likely than the other. Set before any results. Don't tune it on test clips.
MARGIN = 3.0
# Places where two sounds are both correct: (sura, aya) -> (written, also correct).
# The reasons and sources are in the file.
EXCEPTIONS = {(e["sura"], e["aya"]): (e["sound"], e["also_correct"])
              for e in json.loads((ROOT / "exceptions.json").read_text(encoding="utf-8"))}


class Vocab:
    def __init__(self, symbols, blank):
        self.symbols, self.blank = list(symbols), blank
        self.id = {s: i for i, s in enumerate(symbols)}
        missing = [c for c in CONSONANTS if c not in self.id]
        if missing:
            raise ValueError(f"The model has no separate symbol for: {' '.join(missing)}")

    def tokens(self, sounds):
        """Split text into the model's symbols, longest match first."""
        text, out = "".join(sounds.split()), []
        longest = max(len(s) for s in self.symbols)
        while text:
            for n in range(min(longest, len(text)), 0, -1):
                i = self.id.get(text[:n])
                if i is not None and i != self.blank:
                    out.append(i)
                    text = text[n:]
                    break
            else:
                raise ValueError(f"The model has no symbol for {text[0]!r}")
        return out


@dataclass
class Expected:
    ids: list      # symbols, with side-by-side repeats merged
    long: list     # True where a repeat was merged: any length is accepted
    names: list
    judged: list   # positions of the consonants
    also: dict     # position -> a second sound that is correct there too


def expected_sounds(sounds, vocab, exception=None):
    ids, long = [], []
    for i in vocab.tokens(sounds):
        if ids and ids[-1] == i:
            long[-1] = True
        else:
            ids.append(i)
            long.append(False)
    names = [vocab.symbols[i] for i in ids]
    judged = [k for k, n in enumerate(names) if n in CONSONANTS]
    also = {}
    if exception:
        written, other = exception
        places = [k for k in judged if names[k] == written]
        if len(places) != 1:
            raise ValueError(f"Expected exactly one {written} in: {sounds}")
        also[places[0]] = other
    return Expected(ids, long, names, judged, also)


def way1(lp, exp, vocab):
    """Take the best symbol in every frame, then line the result up with the ayah."""
    best = lp.argmax(axis=1)
    said = [vocab.symbols[k] for t, k in enumerate(best)
            if k != vocab.blank and (t == 0 or best[t-1] != k)]
    said = [s for t, s in enumerate(said) if s in CONSONANTS and (t == 0 or said[t-1] != s)]
    want = [exp.names[i] for i in exp.judged]
    return ["correct" if got in (exp.names[i], exp.also.get(i, exp.names[i])) else "flag"
            for i, got in zip(exp.judged, align(want, said))]


def likelihoods(lp, ids, long, options, blank):
    """How well does the audio fit the expected sounds, and each one-sound change?

    This is the CTC forward-backward algorithm: it adds up every possible timing
    of the sounds, so we never have to decide where one sound ends.

    Returns the log-likelihood of `ids`, an array [position, option] with that
    position replaced by each option, and an array with that position left out.
    """
    lse, no = np.logaddexp, -np.inf
    T, L = len(lp), len(ids)
    ids, long, options = np.asarray(ids), np.asarray(long), np.asarray(options)
    if T == 0:
        raise ValueError("No frames")
    e, bl = lp[:, ids], lp[:, blank]             # scores of the expected sounds; of silence
    same_next = np.append(ids[:-1] == ids[1:], False)

    def shift(x):                                # value belonging to the previous position
        return np.concatenate([[no], x[:-1]])

    # Forward. Y: we are in sound i. B: in the gap after sound i. start: gap before all.
    Y, B = np.full((T, L), no), np.full((T, L), no)
    start = np.cumsum(bl)
    Y[0, 0] = e[0, 0]
    for t in range(1, T):
        enter = shift(lse(B[t-1], np.where(same_next, no, Y[t-1])))
        enter[0] = start[t-1]
        stay = lse(Y[t-1], np.where(long, B[t-1], no))
        Y[t] = e[t] + lse(enter, stay)
        B[t] = bl[t] + lse(B[t-1], Y[t-1])
    base = lse(Y[-1, -1], B[-1, -1])

    # Backward: fit of everything after frame t, given that frame t is in sound i.
    bY, bB = np.full((T, L), no), np.full((T, L), no)
    bY[-1, -1] = bB[-1, -1] = 0.0
    for t in range(T - 2, -1, -1):
        go = np.append((e[t+1] + bY[t+1])[1:], no)
        gap = bl[t+1] + bB[t+1]
        again = e[t+1] + bY[t+1]
        bY[t] = lse(lse(again, gap), np.where(same_next, no, go))
        bB[t] = lse(lse(gap, go), np.where(long, again, no))

    # Change one position. Everything before and after it is already known.
    prev_id = np.concatenate([[-1], ids[:-1]])
    next_id = np.append(ids[1:], -1)
    differs_prev = options[None, :] != prev_id[:, None]
    differs_next = options[None, :] != next_id[:, None]
    P = np.full((L, len(options)), no)           # in the changed sound
    Q = P.copy()                                 # in the gap after it
    P[0] = lp[0, options]
    swapped, deleted = P.copy(), np.full(L, no)
    swapped[:] = no
    skip_ok = prev_id != next_id
    if L > 1:
        deleted[0] = e[0, 1] + bY[0, 1]
    for t in range(1, T):
        gap_in, sound_in = shift(B[t-1]), shift(Y[t-1])
        gap_in[0] = start[t-1]
        leave = np.append((e[t] + bY[t])[1:], no)
        swapped = lse(swapped, lse(np.where(differs_next, P, no), Q) + leave[:, None])
        deleted = lse(deleted, lse(gap_in, np.where(skip_ok, sound_in, no)) + leave)
        enter = lse(gap_in[:, None], np.where(differs_prev, sound_in[:, None], no))
        P, Q = (lp[t, options][None, :] + lse(enter, lse(P, np.where(long[:, None], Q, no))),
                bl[t] + lse(Q, P))
    swapped[-1] = lse(P[-1], Q[-1])
    deleted[-1] = lse(Y[-1, -2], B[-1, -2]) if L > 1 else start[-1]
    return base, swapped, deleted


def way2(lp, exp, vocab):
    """[(verdict, sound heard instead)] for each consonant of the ayah.

    flag     a likely mistake clearly fits better than the expected sound
    correct  the expected sound clearly fits better than everything else
    unsure   anything in between: "check this with a teacher"
    """
    options = [vocab.id[c] for c in CONSONANTS]
    ids = list(exp.ids)
    base, swapped, deleted = likelihoods(lp, ids, exp.long, options, vocab.blank)
    for i, other in exp.also.items():
        # Both sounds are correct here, so expect whichever one fits the audio better.
        if swapped[i, CONSONANTS.index(other)] > base:
            ids[i] = vocab.id[other]
            base, swapped, deleted = likelihoods(lp, ids, exp.long, options, vocab.blank)
    out = []
    for i in exp.judged:
        right = (exp.names[i], exp.also.get(i))
        gain = {c: swapped[i, k] - base for k, c in enumerate(CONSONANTS) if c not in right}
        gain[None] = deleted[i] - base           # None: the sound was left out
        best = max(gain, key=gain.get)
        if gain[best] <= -MARGIN:
            out.append(("correct", None))
        elif gain[best] >= MARGIN and best in LIKELY.get(exp.names[i], ()):
            out.append(("flag", best))
        else:
            out.append(("unsure", best))
    return out


def load_clips():
    """Every clip of both tests and the volunteers' page, with the sounds of the correct text."""
    clips = {}
    for i in json.loads((ROOT / "swap_test/items.json").read_text(encoding="utf-8")):
        for v in ("ok", "swap"):
            clips[f"{i['id']}_{v}"] = {**i, "kind": v}
    for name in ("items.json", "volunteer_items.json"):
        for i in json.loads((ROOT / "fast_test" / name).read_text(encoding="utf-8")):
            for v in ("normal", "fast"):
                clips[f"{i['id']}_{v}"] = {**i, "kind": v}
    return clips


def check(clip, lp, vocab):
    exp = expected_sounds(clip["sounds"], vocab, EXCEPTIONS.get((clip.get("sura"), clip.get("aya"))))
    one, two = way1(lp, exp, vocab), way2(lp, exp, vocab)
    res = {1: one, 2: [v for v, _ in two]}
    if clip["kind"] == "swap":
        at = next(n for n, i in enumerate(exp.judged) if exp.names[i] == clip["from"])
        # Way 1 gets credit for any flag on the swapped letter, which favours it slightly.
        name = {"flag": "caught", "correct": "missed", "unsure": "unsure"}
        res = {1: name[one[at]],
               2: name[two[at][0]] if two[at] != ("flag", clip["to"]) else "caught"}
    return res


def percent(k, n):
    lo, hi = wilson(k, n)
    return f"{k} of {n} ({lo:.0%} to {hi:.0%})" if n else "no clips"


def report(results, clips):
    names = {1: "Way 1, transcribe and compare", 2: "Way 2, check each expected sound"}
    print("Correct recitation: clips with at least one FALSE ALARM (likely true rate)")
    for kind, label in [("normal", "ayat, normal speed"), ("fast", "ayat, fast"), ("ok", "swap test, correct clips")]:
        got = [r for c, r in results.items() if clips[c]["kind"] == kind]
        print(f"  {label}")
        for w in (1, 2):
            k = sum("flag" in r[w] for r in got)
            sounds = [v for r in got for v in r[w]]
            c = Counter(sounds)
            print(f"    {names[w]:<34} {percent(k, len(got))}; "
                  f"sounds: {c['flag']} flagged, {c['unsure']} unsure, of {len(sounds)}")
    print("Swapped letters: did the checker notice?")
    got = [r for c, r in results.items() if clips[c]["kind"] == "swap"]
    for w in (1, 2):
        c = Counter(r[w] for r in got)
        print(f"    {names[w]:<34} caught {percent(c['caught'], len(got))}; "
              f"missed {c['missed']}, unsure {c['unsure']}")
    missing = [c for c in clips if c not in results]
    if missing:
        print(f"NOT CHECKED, no scores: {len(missing)} clips: {', '.join(missing)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("scores", type=Path)
    args = ap.parse_args()
    vocab = Vocab(**json.loads((args.scores / "vocab.json").read_text(encoding="utf-8")))
    clips = load_clips()
    files = {p.stem: p for p in sorted(args.scores.glob("*.npy"))}
    unknown = sorted(set(files) - set(clips))
    if unknown:
        raise ValueError(f"Unknown clip names: {', '.join(unknown)}")
    results = {c: check(clips[c], np.load(p), vocab) for c, p in files.items()}
    report(results, clips)


if __name__ == "__main__":
    main()
