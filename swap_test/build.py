"""Build the recording pages and the answer keys for the tests.

You only need this after editing phrases.json, ayat.json, slips.json, slips_2.json, sifat_test/heavy.json,
volunteer_ayat.json, volunteer_text.json, recorder.js or one of the two templates:
    pip install quran-transcript==0.13.0
    python swap_test/build.py

Ayat are stored as numbers (sura, aya), never as typed text. The text comes
from the Tanzil copy inside quran-transcript, unchanged. The same package turns
the text into sounds by fixed tajweed rules.
"""
import base64
import json
import re
from pathlib import Path

from quran_transcript import Aya, MoshafAttributes, quran_phonetizer

SWAP = Path(__file__).parent
FAST = SWAP.parent / "fast_test"
SLIP = SWAP.parent / "slip_test"
SIFAT = SWAP.parent / "sifat_test"
CARRIER = ("أَقُولُ", "الآن")  # same frame for every word; has none of ض ظ ص س
CARRIER_SOUNDS = ("ءَقُۥۥلُ", "لءَاان")
NAMES = {"ض": "ض (daad)", "ظ": "ظ (zaa)", "ص": "ص (saad)", "س": "س (seen)"}
# The tool needs madd lengths, but neither test judges length.
MOSHAF = MoshafAttributes(rewaya="hafs", madd_monfasel_len=4, madd_mottasel_len=4,
                          madd_mottasel_waqf=4, madd_aared_len=4)

# Written with ص but read with س (first two), or with either (last two, see
# exceptions.json). A swap there may not be a mistake, so they can't be swap clips.
SAAD_OR_SEEN = {(2, 245), (7, 69), (52, 37), (88, 22)}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def target_word(text, letter):
    """Index of the one word that holds the letter. The target must be unambiguous."""
    if text.count(letter) != 1:
        raise ValueError(f"{letter} must appear exactly once in: {text}")
    return next(i for i, w in enumerate(text.split()) if letter in w)


def ayah(p):
    aya = Aya(p["sura"], p["aya"]).get()
    return {**p, "text": aya.uthmani, "sounds": quran_phonetizer(aya.uthmani, MOSHAF).phonemes}


def swap_items():
    phrases = read(SWAP / "phrases.json")
    items = []
    for p in phrases["words"]:
        if p["text"].replace(p["from"], p["to"], 1) != p["swapped"]:
            raise ValueError(f"{p['id']}: swapped word does not match the swap")
        items.append({**p, "group": "words",
                      "text": f"{CARRIER[0]} {p['text']} {CARRIER[1]}",
                      "swapped": f"{CARRIER[0]} {p['swapped']} {CARRIER[1]}",
                      "sounds": f"{CARRIER_SOUNDS[0]} {p['sounds']} {CARRIER_SOUNDS[1]}"})
    for p in phrases["ayat"]:
        if (p["sura"], p["aya"]) in SAAD_OR_SEEN:
            raise ValueError(f"{p['id']}: {p['sura']}:{p['aya']} can't be a swap clip, see SAAD_OR_SEEN")
        items.append({**ayah(p), "group": "ayat"})
    for i in items:
        i["target_word"] = target_word(i["text"], i["from"])
        # A doubled symbol is one long sound, so merge repeats before counting.
        target_word(re.sub(r"(.)\1+", r"\1", i["sounds"]), i["from"])
    return items


def swap_clips(items):
    for i in items:
        yield {"name": f"{i['id']}_ok", "how": "Say this correctly:",
               "text": i["text"], "green": i["target_word"]}
        # An ayah is always shown unchanged. The swap is described, never written.
        how = "Now say this:" if i["group"] == "words" else (
            f"Same ayah, but in the green word say {NAMES[i['to']]} instead of {NAMES[i['from']]}:")
        yield {"name": f"{i['id']}_swap", "how": how,
               "text": i.get("swapped", i["text"]), "green": i["target_word"]}


def fast_clips(items):
    for i in items:
        yield {"name": f"{i['id']}_normal", "how": "Recite this correctly, at your normal speed:", "text": i["text"]}
        yield {"name": f"{i['id']}_fast", "how": "Same ayah, still correct, but fast:", "text": i["text"]}


def slip_clips(items, file):
    """Slips of someone revising. The ayah is always shown unchanged, and the slip is only described."""
    texts = {i["id"]: i["text"] for i in items}
    for s in read(SLIP / file):
        text = texts[s["ayah"]]
        if s["word"] >= len(text.split()):
            raise ValueError(f"{s['id']}: the ayah has no word {s['word']}")
        yield {"name": f"{s['id']}_{s['kind'].replace(' ', '_')}", "how": "At the speed you revise at. " + s["how"],
               "text": text, "green": s["word"]}


HEAVY = {"heavy": "heavy (مفخّمة)", "light": "light (مرقّقة)"}


def ra(text):
    """The one ر of an ayah: the number of its word, and whether the package makes it heavy or light."""
    if text.count("ر") != 1:
        raise ValueError(f"The ayah needs exactly one ر: {text}")
    [sifa] = [s for s in quran_phonetizer(text, MOSHAF, remove_spaces=True).sifat if s.phonemes[0] == "ر"]
    return target_word(text, "ر"), {"mofakham": "heavy", "moraqaq": "light"}[sifa.tafkheem_or_taqeeq]


def heavy_clips(items):
    """The ر as it should be, and a heavy one also said light. The ayah is shown unchanged; the change is only described."""
    for i in items:
        word, right = ra(i["text"])
        if right != i["right"]:
            raise ValueError(f"{i['id']}: the package says {right}")
        for name, way in (("right", right), ("flipped", "light"))[:2 if right == "heavy" else 1]:
            how = "Recite this correctly. The ر in the green word is" if name == "right" else (
                "Same ayah, but on purpose make the ر in the green word")
            yield {"name": f"{i['id']}_{name}", "how": f"{how} {HEAVY[way]}:", "text": i["text"], "green": word}


def fill(template, **page):
    """Put the shared recorder and the page's data into a template. None of it may close the script early."""
    data = json.dumps(page, ensure_ascii=False, indent=1).replace("</", "<\\/")
    recorder = (SWAP / "recorder.js").read_text(encoding="utf-8").rstrip()
    return template.read_text(encoding="utf-8").replace("/*RECORDER*/", recorder).replace("/*PAGE*/{}", data)


def font(name):
    """The font goes inside the page, so it needs no network and every computer draws every mark of the text."""
    return "data:font/woff2;base64," + base64.b64encode((FAST / "fonts" / f"{name}.woff2").read_bytes()).decode()


def write_page(folder, name="record.html", **page):
    html = fill(SWAP / "template.html", **page).replace("/*FONT quran*/", font("quran"))
    (folder / name).write_text(html, encoding="utf-8")
    print(f"{folder.name}/{name}: {len(page['clips'])} clips to record")


def write_volunteer_page(items):
    """One page for everyone. It holds all the sets and shows each person one of them."""
    plan = read(FAST / "volunteer_ayat.json")
    html = fill(FAST / "volunteers.html", text=read(FAST / "volunteer_text.json"), sets=plan["sets"],
                shared=plan["shared"], test_sets=plan["test_sets"], ayat={i["id"]: i["text"] for i in items})
    for file in sorted((FAST / "fonts").glob("*.woff2")):
        name = f"/*FONT {file.stem}*/"
        if name not in html:
            raise ValueError(f"{file.name} is not used")
        html = html.replace(name, font(file.stem))
    (FAST / "record_others.html").write_text(html, encoding="utf-8")
    print(f"volunteers: {len(items)} ayat in {len(plan['sets'])} sets")


if __name__ == "__main__":
    swap = swap_items()
    write(SWAP / "items.json", swap)
    write_page(SWAP, zip="swap_test_recordings.zip", clips=list(swap_clips(swap)))
    fast = [ayah(p) for p in read(FAST / "ayat.json")]
    write(FAST / "items.json", fast)
    write_page(FAST, zip="fast_test_recordings.zip", clips=list(fast_clips(fast)))
    write_page(SLIP, zip="slip_test_recordings.zip", clips=list(slip_clips(fast, "slips.json")))
    write_page(SLIP, "record_2.html", zip="slip_test_2_recordings.zip", clips=list(slip_clips(fast, "slips_2.json")))
    heavy = [ayah(p) for p in read(SIFAT / "heavy.json")]
    write_page(SIFAT, zip="heavy_light_recordings.zip", clips=list(heavy_clips(heavy)))
    new = [ayah(p) for p in read(FAST / "volunteer_ayat.json")["ayat"]]
    write(FAST / "volunteer_items.json", new)
    write_volunteer_page(fast + new)
