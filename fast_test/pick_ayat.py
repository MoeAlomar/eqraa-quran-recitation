"""List the ayat that the volunteers' page can draw from.

    pip install quran-transcript==0.13.0
    python fast_test/pick_ayat.py [--leave-out FILE]     FILE: more ayat to leave out, as 2:255, one or more per line

Writes volunteer_ayat.json. "test": ayat for the test voices, always the same ones. "train": every other ayah of a good
length, as [surah, ayah]. The page decides how often each one comes up.
Writes volunteer_items.json too: the text and the sounds of those ayat. It takes about 3 minutes.
"""
import argparse
import json
import re
import sys
from pathlib import Path

FAST = Path(__file__).resolve().parent
sys.path.insert(0, str(FAST.parent / "swap_test"))
import build  # noqa: E402
from quran_transcript import Aya  # noqa: E402

WORDS, LETTERS = (3, 12), (10, 60)   # long enough to flow, short enough for one breath and a phone screen
LEFT_OUT = ["f05", "f12", "f15", "f18"]   # of the old 20. Everyone read these until people asked for fewer ayat

# Left out because a correct reading differs from the usual rules, or reading them asks for something more.
SAJDA = {(7, 206), (13, 15), (16, 50), (17, 109), (19, 58), (22, 18), (22, 77), (25, 60), (27, 26), (32, 15),
         (38, 24), (41, 37), (41, 38), (53, 62), (84, 21), (96, 19)}
SPECIAL = {(11, 41), (12, 11), (18, 1), (27, 36), (30, 54), (36, 52), (41, 44), (75, 27), (76, 4), (83, 14)}
TAKEN = {(5, 109)}                  # used while training, see the training code
ALONE = {(4, 118)}                  # reads oddly without the ayah around it


def candidates(used):
    """Every ayah of a good length that no test uses."""
    seen = {Aya(*k).get().uthmani for k in used}      # nor an ayah with the same words as a test ayah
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
            yield (sura, aya)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--leave-out", type=Path)
    args = ap.parse_args()
    out = {tuple(map(int, k)) for k in re.findall(r"(\d+):(\d+)", args.leave_out.read_text())} if args.leave_out else set()
    old = build.read(FAST / "ayat.json")
    used = {(i["sura"], i["aya"]) for i in old + build.read(build.SWAP / "phrases.json")["ayat"]}
    # The id 002255 is surah 2, ayah 255.
    items = [build.ayah({"id": f"{s:03}{a:03}", "sura": s, "aya": a}) for s, a in candidates(used | out)]
    build.write(FAST / "volunteer_items.json", items)
    test = [i["id"] for i in old if i["id"] not in LEFT_OUT]
    rows = [json.dumps([i["sura"], i["aya"]]) for i in items]
    lines = ",\n".join("  " + ", ".join(rows[i:i + 12]) for i in range(0, len(rows), 12))
    (FAST / "volunteer_ayat.json").write_text(f'{{\n "test": {json.dumps(test)},\n "train": [\n{lines}\n ]\n}}\n', encoding="utf-8")
    print(f"{len(items)} ayat to draw from, in {len({i['sura'] for i in items})} surahs. {len(test)} test ayat.")
    print("Ayat with", {c: sum(c in i["sounds"] for i in items) for c in "ضظصسع"})


if __name__ == "__main__":
    main()
