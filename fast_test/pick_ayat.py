"""Choose the 48 new ayat for sets 1 to 6 of the volunteers' page.

    pip install quran-transcript==0.13.0
    python fast_test/pick_ayat.py

Writes volunteer_ayat.json. There is no luck in it: the same input always gives the same ayat.
How it chooses: every set of 8 must hold each of the sounds we care most about (MUST). After that, each
step takes the ayah that adds the most sounds, in the most different surroundings, that we have few of.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

FAST = Path(__file__).resolve().parent
sys.path.insert(0, str(FAST.parent / "swap_test"))
import build  # noqa: E402
from quran_transcript import Aya  # noqa: E402

SETS, SIZE = 6, 8
MUST = "ضظصسع"
WORDS, LETTERS = (4, 8), (16, 42)   # long enough to flow, short enough for one breath and a phone screen
LEFT_OUT = ["f05", "f12", "f15", "f18"]   # of the old 20. Everyone read these until people asked for fewer ayat
CONSONANTS = "ءبتثجحخدذرزسشصضطظعغفقكلمنهوي"

# Left out because a correct reading differs from the usual rules, or reading them asks for something more.
SAJDA = {(7, 206), (13, 15), (16, 50), (17, 109), (19, 58), (22, 18), (22, 77), (25, 60), (27, 26), (32, 15),
         (38, 24), (41, 37), (41, 38), (53, 62), (84, 21), (96, 19)}
SPECIAL = {(11, 41), (12, 11), (18, 1), (27, 36), (30, 54), (36, 52), (41, 44), (75, 27), (76, 4), (83, 14)}
TAKEN = {(5, 109)}                  # used while training, see the training code
ALONE = {(4, 118)}                  # reads oddly without the ayah around it


def surroundings(sounds):
    """Each consonant with the sound after it, such as ض followed by a long alif."""
    s = re.sub(r"(.)\1+", r"\1\1", sounds.replace(" ", ""))
    out = set()
    for m in re.finditer(f"([{CONSONANTS}])\\1?", s):
        out.add((m[1], len(m[0]), s[m.end():m.end() + 2]))
    return out


def candidates(used):
    """Every ayah of a good length that no test uses, with the text exactly as Tanzil has it."""
    seen = set()
    for sura in range(1, 115):
        for aya in range(1, Aya(sura, 1).get().num_ayat_in_sura + 1):
            text = Aya(sura, aya).get().uthmani
            n = sum(c.isalpha() for c in text)
            if not (WORDS[0] <= len(text.split()) <= WORDS[1] and LETTERS[0] <= n <= LETTERS[1]):
                continue
            if (sura, aya) in used | SAJDA | SPECIAL | TAKEN | ALONE | build.SAAD_OR_SEEN or text in seen:
                continue
            if "ٓ" in text.split()[0] and aya == 1:   # opening letters such as those of surah 19
                continue
            seen.add(text)
            sounds = build.ayah({"sura": sura, "aya": aya})["sounds"]
            yield (sura, aya), sounds


def pick(pool):
    sets, count, suras = [[] for _ in range(SETS)], Counter(), Counter()
    for place in range(SIZE):
        for s in sets:
            have = "".join(pool[k][0] for k in s)
            missing = [c for c in MUST if c not in have]

            def value(k):
                sounds, around = pool[k]
                return (sum(c in sounds for c in missing) if len(missing) >= (SIZE - place) / 2 else 0,
                        -suras[k[0]],
                        sum((3 if a[0] in MUST else 1) / (1 + count[a]) ** 2 for a in around) / len(around) ** .5,
                        (-k[0], -k[1]))
            best = max((k for k in pool if k not in {x for t in sets for x in t}), key=value)
            s.append(best)
            suras[best[0]] += 1
            count.update(pool[best][1])
    return sets


def main():
    old = [(i["id"], i["sura"], i["aya"]) for i in build.read(FAST / "ayat.json")]
    used = {(s, a) for _, s, a in old} | {(i["sura"], i["aya"]) for i in build.read(build.SWAP / "phrases.json")["ayat"]}
    pool = {k: (sounds, surroundings(sounds)) for k, sounds in candidates(used)}
    ayat, sets = [], {}
    for n, s in enumerate(pick(pool), 1):
        sets[str(n)] = []
        for sura, aya in s:
            ayat.append({"id": f"v{len(ayat) + 1:02}", "sura": sura, "aya": aya})
            sets[str(n)].append(ayat[-1]["id"])
    rest = [i for i, _, _ in old if i not in LEFT_OUT]
    sets["7"], sets["8"] = rest[::2], rest[1::2]
    lines = ",\n".join("  " + json.dumps(a) for a in ayat)
    named = ",\n".join(f'  "{k}": {json.dumps(v)}' for k, v in sets.items())
    (FAST / "volunteer_ayat.json").write_text(
        f'{{\n "shared": [],\n "test_sets": ["7", "8"],\n "sets": {{\n{named}\n }},\n "ayat": [\n{lines}\n ]\n}}\n',
        encoding="utf-8")
    every = set().union(*(a for _, a in pool.values()))
    got = set().union(*(pool[(a["sura"], a["aya"])][1] for a in ayat))
    before = set().union(*(surroundings(i["sounds"]) for i in build.read(FAST / "items.json")))
    print(f"{len(pool)} ayat to choose from. New ayat: {len(ayat)}, from {len({a['sura'] for a in ayat})} surahs.")
    print(f"Different surroundings of a consonant: old 20 ayat {len(before)}, new 48 ayat {len(got)}, whole pool {len(every)}")
    print("Ayat holding each sound, old 20 and new 48:", {c: (sum(c in i["sounds"] for i in build.read(FAST / "items.json")),
          sum(c in pool[(a["sura"], a["aya"])][0] for a in ayat)) for c in MUST})


if __name__ == "__main__":
    main()
