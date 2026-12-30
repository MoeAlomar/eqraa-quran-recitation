"""What the other scripts here share: where each person's files are, and how a correction changes the sounds of an ayah.

Everything about one person is in recordings/volunteers/<code>/, so collect/fetch.py also deletes it when they ask.
    about.json    training or test voice, age, tajweed. Never the name.
    heard.json    what the model heard in each clip
    labels.json   what a person heard in each clip
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("word_test", "quranmb", "fast_test", "swap_test")]
HOME = ROOT / "recordings/volunteers"
CODE, CLIP = re.compile(r"[A-HJ-NP-Z2-9]{8}"), re.compile(r"(\w{3,6})_(normal|fast)")
CONSONANTS = "ءبتثجحخدذرزسشصضطظعغفقكلمنهوي"
LONG = {"\u064e": "ا", "\u064f": "\u06e5", "\u0650": "\u06e6"}      # each vowel and the sign that makes it longer
BOUNCE, BOUNCING = "\u0687", "قطبجد"


def load(path, empty=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {} if empty is None else empty


def save(path, data):
    """Write to another file first, so a crash can't leave half a file."""
    temp = path.with_suffix(".part")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temp.replace(path)


def ayat():
    """{the name in a clip's file: its ayah, with the text and its sounds}"""
    files = [ROOT / "fast_test" / n for n in ("items.json", "volunteer_items.json")]
    return {i["id"]: i for f in files for i in load(f)}


def voices(home):
    return [f for f in sorted(home.iterdir()) if f.is_dir() and CODE.fullmatch(f.name) and (f / "about.json").exists()] if home.exists() else []


def spot_check(voice, clip):
    """One clip in ten that the model agrees with is still checked by a person. Always the same ones."""
    return int(hashlib.sha256(f"{voice}/{clip}".encode()).hexdigest(), 16) % 10 == 0


def needs_a_person(group, voice, clip, heard):
    """Test voices: every clip, or we would never see the mistakes the model misses. Training voices: where it disagrees."""
    return group == "test" or not heard.get("agrees") or bool(heard.get("sound")) or spot_check(voice, clip)


def parts(sounds):
    """Cut the sounds into [consonant and its repeats, everything up to the next consonant]. What comes before is part 0."""
    out, last = [["", ""]], ""
    for s in sounds:
        if s == " ":
            out[-1][1 if out[-1][1] or not out[-1][0] else 0] += s
            continue
        if s in CONSONANTS and s == last:
            out[-1][0] += s
        elif s in CONSONANTS:
            out.append([s, ""])
        else:
            out[-1][1] += s
        last = s
    return out


def corrected(sounds, changes):
    """The sounds that were really said. changes: {place of the consonant: {"letter", "vowel", "single"}}; letter "" is left out."""
    out = parts(sounds)
    for k, c in changes.items():
        run, rest = out[int(k) + 1]
        old = run[0]
        if "letter" in c:
            run = run.replace(old, c["letter"])
            if c["letter"] not in BOUNCING:
                rest = rest.replace(BOUNCE, "")
        if c.get("single") and run.strip():
            run = run.strip()[0] + " " * run.count(" ")
        if "vowel" in c:
            long = sum(rest.count(x) for x in LONG.values())
            rest = "".join(x for x in rest if x not in LONG and x not in LONG.values())
            rest = c["vowel"] + LONG.get(c["vowel"], "") * long + rest
        out[int(k) + 1] = [run, rest]
    return "".join(a + b for a, b in out)
