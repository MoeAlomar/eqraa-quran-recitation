"""Step 3: write the dataset. Run it again after every fetch, so a deleted recording also leaves the tables.

    python dataset/make_tables.py

recordings/dataset/clips.csv    one row for each clip we may use, with the sounds that were really said
recordings/dataset/ra.csv       one row for each ر that was judged: heavy or light, as it should be and as it was heard

A test clip is in the table only after a person heard it. A training clip may also be there because the model agreed.
Both files stay out of git. Voices are known by their code, never by name.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

from clips import CLIP, HOME, ayat, corrected, load, needs_a_person, parts, voices

CLIPS = ["file", "voice", "use", "ayah", "speed", "seconds", "age", "tajweed", "sounds", "wrong_words", "checked_by", "exact"]
RA = ["file", "voice", "use", "ayah", "word", "letter", "should", "heard", "checked_by"]


def weights(ayah):
    """{place of the consonant: heavy or light} for every ر, from quran-transcript's rules."""
    from build import MOSHAF
    from quran_transcript import quran_phonetizer
    sifat = [s for s in quran_phonetizer(ayah["text"], MOSHAF, remove_spaces=True).sifat if s.phonemes[0] == "ر"]
    places = [k for k, (run, _) in enumerate(parts(ayah["sounds"])[1:]) if run[0] == "ر"]
    return {k: "light" if s.tafkheem_or_taqeeq == "moraqaq" else "heavy" for k, s in zip(places, sifat, strict=True)}


def rows(home):
    from follow import written
    known, clips, ra, left = ayat(), [], [], Counter()
    for folder in voices(home):
        about, heard, labels = (load(folder / f"{n}.json") for n in ("about", "heard", "labels"))
        for clip, h in heard.items():
            name, speed = CLIP.fullmatch(clip).groups()
            ayah, label, use = known[name], labels.get(clip, {}), about["group"]
            verdict = label.get("verdict")
            _, word = written(ayah["text"], ayah["sounds"])
            start = {"file": f"{folder.name}/{clip}.wav", "voice": folder.name, "use": use, "ayah": f"{ayah['sura']}:{ayah['aya']}"}
            if verdict != "unclear" and label.get("ra"):
                should = weights(ayah)
                ra += [{**start, "word": word[int(k)], "letter": k, "should": should[int(k)], "heard": v, "checked_by": label["ra_by"]}
                       for k, v in label["ra"].items() if v != "unsure" and int(k) in should]
            if verdict == "unclear":
                left["not clear"] += 1
            elif verdict is None and needs_a_person(use, folder.name, clip, h):
                left["still to hear"] += 1
            elif use == "train" and label.get("other"):
                left["something else was said, so its sounds are unknown"] += 1
            else:
                changes, other = label.get("changes", {}), label.get("other", [])
                wrong = sorted({word[int(k)] for k in changes} | set(other))
                clips.append({**start, "speed": speed, "seconds": h["seconds"], "age": about.get("age", ""), "tajweed": about.get("tajweed", ""),
                              "sounds": "" if other else corrected(ayah["sounds"], changes), "wrong_words": " ".join(map(str, wrong)),
                              "checked_by": label.get("by", "model"), "exact": "yes" if h.get("exact") and not wrong else "no"})
    return clips, ra, left


def write(path, columns, found):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:          # so Excel shows Arabic
        w = csv.DictWriter(f, columns)
        w.writeheader()
        w.writerows(found)


def main(home=HOME, out=None):
    clips, ra, left = rows(home)
    out = out or home.parent / "dataset"
    write(out / "clips.csv", CLIPS, clips)
    write(out / "ra.csv", RA, ra)
    for use in ("train", "test"):
        some = [c for c in clips if c["use"] == use]
        print(f"{use}: {len(some)} clips, {len({c['voice'] for c in some})} voices, {sum(bool(c['wrong_words']) for c in some)} with a mistake, "
              f"{sum(c['checked_by'] != 'model' for c in some)} heard by a person")
    print(f"ر: {len(ra)} judged, {sum(r['should'] != r['heard'] for r in ra)} not as they should be")
    for why, n in left.items():
        print(f"left out, {why}: {n}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--home", type=Path, default=HOME)
    main(ap.parse_args().home)
