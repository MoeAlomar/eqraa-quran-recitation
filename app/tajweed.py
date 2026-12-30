"""Which tajweed rules does an ayah have, and where? build.py writes the answer into ayat.json for tajweed.js.

Everything comes from the text and from quran-transcript's sounds: a madd is written as long as it lasts ("aaaa" for 4 counts),
a merged letter is written 3 or 4 times, and a hidden noon, a hidden meem and the bounce of a qalqalah have their own signs.

    python app/tajweed.py       counts every rule
"""
CONSONANTS = "ءبتثجحخدذرزسشصضطظعغفقكلمنهوي"
LONG, NOON, MEEM, BOUNCE, SAKT = "\u0627\u06e5\u06e6", "\u06ba", "\u06fe", "\u0687", "\u06dc"
TANWEEN = set("\u064b\u064c\u064d\u08f0\u08f1\u08f2")
VOWELS = set("\u064e\u064f\u0650")
THROAT = "ءهعحغخ"


def units(sounds):
    """One entry for each judged consonant, with the signs around it."""
    out, last, noon, meem = [], "", 0, 0
    for c in sounds.replace(" ", ""):
        if c in CONSONANTS and c == last:
            out[-1]["run"] += 1
        elif c in CONSONANTS:
            out.append({"c": c, "run": 1, "vowel": "", "long": 0, "bounce": False, "sakt": False, "noon": noon, "meem": meem})
            noon = meem = 0
        elif c in VOWELS and out:
            out[-1]["vowel"] = c
        elif c in LONG and out:
            out[-1]["long"] += 1
        elif c == BOUNCE:
            out[-1]["bounce"] = True
        elif c == SAKT:
            out[-1]["sakt"] = True
        noon += c == NOON
        meem += c == MEEM
        last = c
    return out


def before(text, place):
    """The sound that stands right before a letter: ("noon" or "meem" without a vowel, or None; the number of its word)."""
    marks = set()
    for i in range(place - 1, -1, -1):
        c = text[i]
        if c == " ":
            continue
        if not c.isalpha() or c in TANWEEN:
            marks.add(c)
            continue
        if c in "اى" and not marks:                # the silent alif after a tanween
            continue
        w = text[:i].count(" ")
        if marks & TANWEEN or c == "ن" and not marks & (VOWELS | {"\u0651"}):
            return "noon", w
        return ("meem" if c == "م" and not marks & (VOWELS | {"\u0651"}) else None), w
    return None, 0


def rules(text, sounds, word, at):
    """[name, place of the consonant to look at, word that gets the note]. `at`: the letter of the text for each consonant."""
    all_units, words, out = units(sounds), text.split(" "), []
    if len(all_units) != len(word):
        raise ValueError("The consonants don't line up")
    for k, u in enumerate(all_units):
        c, (source, w) = u["c"], before(text, at[k])
        after = all_units[k + 1]["c"] if k + 1 < len(word) else ""
        noon = source == "noon"
        if u["bounce"]:
            out.append(["qalqalah", k, word[k]])
        if u["sakt"]:
            out.append(["sakt", k, word[k]])
        if u["noon"]:
            out.append(["ikhfa", k, w])
        if u["meem"]:
            out.append(["iqlab" if noon else "ikhfa_meem", k, w])
        if u["run"] >= 3 and c in "يونم" and noon:
            out.append(["idgham", k, w])
        elif u["run"] >= 4 and c in "نم":
            out.append(["ghunnah", k, w if source == "meem" else word[k]])
        if c in "لر" and noon and not all_units[k - 1]["sakt"]:
            out.append(["idgham_plain", k, w])
        if k and all_units[k - 1]["c"] == "ن" and not all_units[k - 1]["vowel"] and c in THROAT and noon:
            out.append(["izhar", k, w])
        if u["long"] == 6:
            out.append(["madd_lazim", k, word[k]])
        elif u["long"] == 4 and after == "ء" and word[k + 1] == word[k] and not (
                words[word[k]].startswith(("يَـٰٓ", "هَـٰٓ")) and word.index(word[k]) == k):
            out.append(["madd_muttasil", k, word[k]])           # a munfasil or a stop may also be short, so they are left out
        elif u["long"] == 2:
            out.append(["madd", k, word[k]])
    return out


if __name__ == "__main__":
    import json
    from collections import Counter
    from pathlib import Path
    suras = json.loads((Path(__file__).parent / "ayat.json").read_text(encoding="utf-8"))
    found = {}
    for s in suras:
        for n, a in enumerate(s["ayat"], 1):
            for name, _, w in a["rules"]:
                found.setdefault(name, []).append(f"{s['number']}:{n} {a['text'].split(' ')[w]}")
    for name, places in sorted(found.items(), key=lambda x: -len(x[1])):
        print(f"{name:14}{len(places):5}   {'   '.join(places[::max(1, len(places) // 6)][:6])}")
