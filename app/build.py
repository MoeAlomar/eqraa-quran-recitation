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
from similar import forms_of  # noqa: E402
from tajweed import rules  # noqa: E402
from vowels import pair_vowels  # noqa: E402

HERE = Path(__file__).resolve().parent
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
    basmala = "".join(c for c, _ in pair_vowels(quran_phonetizer(Aya(1, 1).get().uthmani, MOSHAF).phonemes.replace(" ", "")))
    if f'BASMALA = "{basmala}"' not in (HERE / "follow.js").read_text(encoding="utf-8"):
        raise ValueError("follow.js has other sounds for the basmala")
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
                   "vowels": [v for _, v in pairs],
                   "forms": [sorted(f) for f in forms_of(text.split(), want, word)]}
            if (sura, aya) in both:
                e = both[sura, aya]
                if want.count(e["sound"]) != 1:
                    raise ValueError(f"{sura}:{aya}: which {e['sound']}?")
                row["also"] = {str(want.index(e["sound"])): e["also_correct"]}
            row["rules"] = rules(text, sounds, word, row["at"])
            ayat.append(row)
        suras.append({"number": sura, "name": first.sura_name, "ayat": ayat})
    data = json.dumps(suras, ensure_ascii=False, separators=(",", ":"))
    (Path(__file__).parent / "ayat.json").write_text(data + "\n", encoding="utf-8")
    print(f"{len(suras)} suras, {sum(len(s['ayat']) for s in suras)} ayat, {len(data.encode()) // 1024} KB")


def cases():
    """verse_cases.json: random changes to the sounds of the ayat, with the marks of word_test/verse.py. Sounds only, no text."""
    import random
    from verse import judge
    r, out = random.Random(1), []
    ayat = [a for s in json.loads((HERE / "ayat.json").read_text(encoding="utf-8")) for a in s["ayat"] if len(a["want"]) < 60]
    for a in r.sample(ayat, 150):
        want = list(zip(a["want"], a["vowels"], strict=True))
        said = [[c, v] for c, v in want]
        for _ in range(r.randrange(1, 4)):
            k = r.randrange(len(said))
            how = r.choice(["swap", "drop", "add", "vowel", "back", "cut"])
            if how == "swap":
                said[k][0] = r.choice("سذطهعلمنوف")
            elif how == "drop":
                del said[k]
            elif how == "add":
                said[k:k] = [[c, ""] for c in r.sample("هموفنكت", r.randrange(1, 4))]
            elif how == "vowel":
                said[k][1] = r.choice("\u064e\u064f\u0650")
            elif how == "back":
                said[k:k] = [list(x) for x in said[max(0, k - 6):k]]
            else:
                del said[:k // 2]
            said = said or [["ب", ""]]
        m = judge(want, a["word"], [tuple(x) for x in said], [set(f) for f in a["forms"]])
        out.append({"want": a["want"], "word": a["word"], "vowels": a["vowels"], "forms": a["forms"],
                    "said": "".join(c for c, _ in said), "heard": [v for _, v in said], "added": m.added,
                    "marks": {w: [[x.kind, x.want[-1:], x.heard[-1:] if x.kind == "vowel" else x.heard] for x in f]
                              for w, f in sorted(m.words.items())}})
    (HERE / "verse_cases.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(len(out), "cases,", sum(len(c["marks"]) for c in out), "marked words")


def tajweed_cases():
    """tajweed_cases.json: the sounds of every ayah with all rules, and up to 12 places per rule where one was left out."""
    from quran_transcript import Aya, quran_phonetizer
    from tajweed import CONSONANTS, LONG
    full, plain, count = {}, [], {}
    for s in json.loads((HERE / "ayat.json").read_text(encoding="utf-8")):
        for n, a in enumerate(s["ayat"], 1):
            key = f"{s['number']}:{n}"
            full[key] = sounds = quran_phonetizer(Aya(s["number"], n).get().uthmani, MOSHAF).phonemes.replace(" ", "")
            starts = [i for i, c in enumerate(sounds) if c in CONSONANTS and (not i or sounds[i - 1] != c)] + [len(sounds)]
            for name, k, w in a["rules"]:
                if count.get(name, 0) == 12:
                    continue
                count[name] = count.get(name, 0) + 1
                i, j = starts[k], starts[k + 1]
                head, own, rest = sounds[:i], sounds[i:j], sounds[j:]
                if name in ("qalqalah", "sakt"):
                    own = own[:-1] if name == "qalqalah" else own.replace("\u06dc", "")
                elif name in ("ikhfa", "iqlab", "ikhfa_meem"):
                    head = head.rstrip("\u06ba\u06fe") + ("م" if name == "ikhfa_meem" else "ن")
                elif name.startswith("idgham"):
                    if own[0] == "ن":
                        own = own.lstrip("ن").join(["نن", ""])
                    else:
                        head += "ن"
                elif name == "ghunnah":
                    own = own[0] * 2 + own.lstrip(own[0])
                elif name == "izhar":
                    head = head.rstrip("ن") + "\u06ba\u06ba\u06ba"
                elif name == "madd":
                    own = "".join(c for c in own if c not in LONG)
                else:
                    longs = [c for c in own if c in LONG]
                    own = own.replace("".join(longs), longs[0] * 2)
                plain.append([key, name, w, head + own + rest])
    data = json.dumps({"full": full, "plain": plain}, ensure_ascii=False, separators=(",", ":"))
    (HERE / "tajweed_cases.json").write_text(data + "\n", encoding="utf-8")
    print(count)


if __name__ == "__main__":
    if "--cases" in sys.argv:
        cases()
    if "--tajweed-cases" in sys.argv:
        tajweed_cases()
    if len(sys.argv) == 1:
        main()
