"""Step 1: unpack the volunteers' recordings, measure the sound, and note where the model hears something else.

    python dataset/sort_clips.py                 after collect/fetch.py
    python dataset/sort_clips.py --no-model      only unpack and measure. Then a person has to hear every clip.

Nothing is thrown away here. A clip that is silent, clipped, cut off or noisy only gets a note, and a person decides.
Needs numpy and quran-transcript, and what run_fastconformer.py needs.
"""
import argparse
import json
import zipfile
from pathlib import Path

import numpy as np

from clips import CLIP, CODE, HOME, ROOT, ayat, load, needs_a_person, save, voices
from run_fastconformer import MODEL
from run_hisnlabs import RATE, read_wav, transcript


def unpack(home):
    """Every zip into its own folder. The name in consent.json is not copied."""
    for path in sorted(home.glob("*.zip")):
        if not CODE.fullmatch(path.stem):
            continue
        with zipfile.ZipFile(path) as z:
            consent = json.loads(z.read("consent.json"))
            if consent.get("agreed") is not True or consent.get("group") not in ("train", "test"):
                print(f"{path.name}: left out, no consent or no group")
                continue
            folder = home / path.stem
            folder.mkdir(exist_ok=True)
            save(folder / "about.json", {k: consent[k] for k in ("group", "age", "tajweed", "date") if k in consent})
            for name in z.namelist():
                if CLIP.fullmatch(name.removesuffix(".wav")) and name.endswith(".wav"):     # so nothing lands anywhere else
                    data = z.read(name)
                    if not (folder / name).exists() or (folder / name).read_bytes() != data:
                        (folder / name).write_bytes(data)
                        for known in ("heard.json", "labels.json"):       # they belonged to another sound
                            old = load(folder / known)
                            if old.pop(name.removesuffix(".wav"), None):
                                save(folder / known, old)


def sound(audio):
    """What is wrong with the sound. The limits are a first guess: they only add a note, so check them on real clips."""
    if np.abs(audio).max(initial=0) < 0.02:
        return ["silent"]
    size = RATE // 50                                              # pieces of 20 ms
    pieces = audio[:len(audio) // size * size].reshape(-1, size)
    level = 10 * np.log10((pieces ** 2).mean(axis=1) + 1e-10)
    quiet, loud = np.percentile(level, [10, 95])
    notes = []
    if (np.abs(audio) > 0.99).mean() > 0.0005:
        notes.append("distorted")
    if loud - quiet < 20:
        notes.append("noisy")
    if level[:3].max() > loud - 15:
        notes.append("starts suddenly")
    if level[-3:].max() > loud - 15:
        notes.append("ends suddenly")
    return notes


def judge(ayah, said, exceptions):
    """The words the model heard differently, by the app's own rule, and whether it wrote exactly the expected sounds."""
    from follow import written
    from similar import forms_of
    from verse import judge as check
    from vowels import pair_vowels
    want, word = written(ayah["text"], ayah["sounds"])
    either = {want.index(e["sound"]): e["also_correct"] for e in exceptions if (e["sura"], e["aya"]) == (ayah["sura"], ayah["aya"])}
    pairs = pair_vowels(ayah["sounds"].replace(" ", ""))
    marks = check(pairs, word, pair_vowels(said), forms_of(ayah["text"].split(), want, word), also=either)
    missing = set(word) - set(marks.words) if not said else set()
    words = sorted(set(marks.words) | missing)
    return {"words": words, "agrees": not words and not marks.added and bool(said), "exact": said == ayah["sounds"].replace(" ", "")}


def recogniser(folder):
    from run_fastconformer import drop_eos, load as net, raw_scores, symbols_in_order
    symbols = symbols_in_order(json.loads((folder / "vocab.json").read_text(encoding="utf-8")))
    processor, model = net(folder / "fastconformer_streaming_processor_f32.tflite", 1), net(folder / "fastconformer_streaming_int8.tflite", 4)
    return lambda audio: transcript(drop_eos(raw_scores(audio, processor, model)), symbols)


def main(home=HOME, hear=None):
    unpack(home)
    known, exceptions, total, people = ayat(), load(ROOT / "exceptions.json"), 0, 0
    for folder in voices(home):
        group, heard = load(folder / "about.json")["group"], load(folder / "heard.json")
        for path in sorted(folder.glob("*.wav")):
            clip = path.stem
            ayah = known.get(CLIP.fullmatch(clip)[1])
            if ayah is None:
                print(f"{folder.name}/{clip}: left out, we don't know this ayah")
                continue
            if clip not in heard:
                audio = read_wav(path)
                heard[clip] = {"seconds": round(len(audio) / RATE, 2), "sound": sound(audio)}
            if hear and "said" not in heard[clip]:
                said = hear(read_wav(path))
                heard[clip] |= {"said": said, **judge(ayah, said, exceptions)}
            total += 1
            people += needs_a_person(group, folder.name, clip, heard[clip])
        save(folder / "heard.json", heard)
    print(f"{len(voices(home))} voices, {total} clips. A person should hear {people}: python dataset/listen_page.py")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--home", type=Path, default=HOME)
    ap.add_argument("--model", type=Path, default=MODEL)
    ap.add_argument("--no-model", action="store_true")
    a = ap.parse_args()
    main(a.home, None if a.no_model else recogniser(a.model))
