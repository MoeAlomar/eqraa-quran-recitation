"""Check the ayat for ض and ظ, and see whether any of them is also in QuranMB.

    python daad_zaa/check_ayat.py                       our own test ayat
    python daad_zaa/check_ayat.py recordings/quranmb    and QuranMB's texts too

Needs quran-transcript 0.13.0. It reads references.csv only: no labels, clips or scores.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("fast_test", "swap_test", "quranmb")]
import build  # noqa: E402
from pick_ayat import SAJDA, SPECIAL, TAKEN  # noqa: E402
from quran_transcript import Aya  # noqa: E402


def in_quranmb(home, ayat):
    """The ayat that share a passage with a QuranMB text. Consonants only, without the first 2 and last 3."""
    from listen_or_guess import read
    from match import consonants, heard
    texts = {consonants(t.split()) for t in read(home / "references.csv", "ID", "Reference_phn").values()}
    out = []
    for k, text in ayat.items():
        whole = heard(text)
        for want in texts:
            # A text this short has too little left after the cut, so it must be the same as a whole.
            if want == whole or len(want) > 7 and want[2:-3] in whole or len(whole) > 7 and whole[2:-3] in want:
                out.append(k)
                break
    return out, len(texts)


def main(home=None):
    plan = json.loads((Path(__file__).parent / "ayat.json").read_text(encoding="utf-8"))
    keys = [tuple(k) for s in [*plan["sets"].values(), plan["dal_ta"]] for k in s]
    ayat = {k: Aya(*k).get().uthmani for k in keys}
    test = {(i["sura"], i["aya"]) for f in (build.FAST / "ayat.json",) for i in build.read(f)}
    test |= {(i["sura"], i["aya"]) for i in build.read(build.SWAP / "phrases.json")["ayat"]} | TAKEN
    same_text = {Aya(*k).get().uthmani for k in test}
    volunteers = {(i["sura"], i["aya"]) for i in build.read(build.FAST / "volunteer_ayat.json")["ayat"]}
    assert len(ayat) == len(keys) == 40, "an ayah is there twice"
    assert not set(ayat) & (test | SAJDA | SPECIAL | build.SAAD_OR_SEEN | volunteers), "an ayah we must not use"
    assert not same_text & set(ayat.values()), "the same words as a test ayah"
    assert all(set("ضظ") & set(t) for k, t in ayat.items() if list(k) not in plan["dal_ta"]), "an ayah without either letter"
    assert all({tuple(a), tuple(b)} <= set(ayat) for a, b in plan["pairs"])
    for n, s in plan["sets"].items():
        text = "".join(ayat[tuple(k)] for k in s)
        print(f"set {n}: ض {text.count('ض')}, ظ {text.count('ظ')}, longest {max(len(ayat[tuple(k)].split()) for k in s)} words")
    print("none is a test ayah of ours")
    if home:
        found, n = in_quranmb(Path(home), ayat)
        print(f"also in QuranMB ({n} texts): {', '.join(f'{s}:{a}' for s, a in found) or 'none'}")


if __name__ == "__main__":
    main(*sys.argv[1:])
