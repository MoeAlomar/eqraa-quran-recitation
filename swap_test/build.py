"""Build items.json and record.html from phrases.json.

You only need this after editing phrases.json:
    pip install quran-transcript==0.13.0
    python swap_test/build.py

Ayat are stored in phrases.json as numbers (sura, aya), never as typed text.
The text comes from the Tanzil copy inside quran-transcript, unchanged.
"""
import json
from pathlib import Path

from quran_transcript import Aya

HERE = Path(__file__).parent
CARRIER = ("أَقُولُ", "الآن")  # same frame for every word; has none of ح ه ص س


def target_word(text, letter):
    """Index of the one word that holds the letter. The target must be unambiguous."""
    if text.count(letter) != 1:
        raise ValueError(f"{letter} must appear exactly once in: {text}")
    return next(i for i, w in enumerate(text.split()) if letter in w)


def build():
    phrases = json.loads((HERE / "phrases.json").read_text(encoding="utf-8"))
    items = []
    for p in phrases["words"]:
        if p["text"].replace(p["from"], p["to"], 1) != p["swapped"]:
            raise ValueError(f"{p['id']}: swapped word does not match the swap")
        text = f"{CARRIER[0]} {p['text']} {CARRIER[1]}"
        items.append({**p, "group": "words", "text": text,
                      "swapped": f"{CARRIER[0]} {p['swapped']} {CARRIER[1]}",
                      "target_word": target_word(text, p["from"])})
    for p in phrases["ayat"]:
        text = Aya(p["sura"], p["aya"]).get().uthmani
        items.append({**p, "group": "ayat", "text": text,
                      "target_word": target_word(text, p["from"])})
    return items


if __name__ == "__main__":
    items = build()
    data = json.dumps(items, ensure_ascii=False, indent=1)
    (HERE / "items.json").write_text(data + "\n", encoding="utf-8")
    page = (HERE / "template.html").read_text(encoding="utf-8")
    (HERE / "record.html").write_text(page.replace("/*ITEMS*/[]", data), encoding="utf-8")
    print(f"Built {len(items)} phrases ({len(items) * 2} clips to record)")
