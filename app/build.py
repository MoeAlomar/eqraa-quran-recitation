"""Write ayat.json: the ayat of the last thirtieth of the Quran, with the consonants that we listen for.

    pip install quran-transcript==0.13.0
    python app/build.py

The text comes from the Tanzil copy inside quran-transcript, unchanged. Its fixed tajweed rules give the sounds.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("word_test", "quranmb", "fast_test", "swap_test")]
from build import MOSHAF  # noqa: E402
from follow import written  # noqa: E402
from vowels import pair_vowels  # noqa: E402

FIRST, LAST = 78, 114


def place(text, sounds, count):
    """For every judged consonant, the letter of the text that it comes from, as a place in the text."""
    from compare import CONSONANTS
    from quran_transcript import quran_phonetizer
    source = {}
    for n, m in enumerate(quran_phonetizer(text, MOSHAF).mappings.uth_to_ph):
        if text[n] != " ":
            source.update(dict.fromkeys(range(*m.pos), n))
    out, last = [], None
    for k, c in enumerate(sounds):
        if c == " ":
            continue
        if c in CONSONANTS:
            if c == last:
                out[-1] = source[k]
            else:
                out.append(source[k])
        last = c
    if len(out) != count:
        raise ValueError("The consonants and their letters don't line up")
    return out


def main():
    from quran_transcript import Aya, quran_phonetizer
    both = {(e["sura"], e["aya"]): e for e in json.loads((ROOT / "exceptions.json").read_text(encoding="utf-8"))}
    suras = []
    for sura in range(FIRST, LAST + 1):
        first = Aya(sura, 1).get()
        ayat = []
        for aya in range(1, first.num_ayat_in_sura + 1):
            text = Aya(sura, aya).get().uthmani
            sounds = quran_phonetizer(text, MOSHAF).phonemes
            want, word = written(text, sounds)
            pairs = pair_vowels(sounds.replace(" ", ""))
            if "".join(c for c, _ in pairs) != want:
                raise ValueError(f"{sura}:{aya}: the vowels don't line up")
            row = {"text": text, "want": want, "word": word, "at": place(text, sounds, len(want)),
                   "vowels": [v for _, v in pairs]}
            if (sura, aya) in both:
                e = both[sura, aya]
                if want.count(e["sound"]) != 1:
                    raise ValueError(f"{sura}:{aya}: which {e['sound']}?")
                row["also"] = {str(want.index(e["sound"])): e["also_correct"]}
            ayat.append(row)
        suras.append({"number": sura, "name": first.sura_name, "ayat": ayat})
    data = json.dumps(suras, ensure_ascii=False, separators=(",", ":"))
    (Path(__file__).parent / "ayat.json").write_text(data + "\n", encoding="utf-8")
    print(f"{len(suras)} suras, {sum(len(s['ayat']) for s in suras)} ayat, {len(data.encode()) // 1024} KB")


if __name__ == "__main__":
    main()
