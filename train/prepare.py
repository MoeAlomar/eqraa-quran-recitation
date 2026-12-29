"""Download a small part of Muaalem's dataset for training, and a development set.

    python train/prepare.py data/small --per-reciter 150

Reads the dataset piece by piece, so it doesn't download all 97 GB. Writes 16 kHz .wav
files and manifest.csv. Muaalem's dataset is MIT, qdat_bench is Apache-2.0.

Each clip gets a job:
    train   used for learning
    dev     reciters never used for learning, to compare before and after
    qdat    qdat_bench: 159 learners reading one ayah, 5:109. Also only for comparing.
"""
import argparse
import csv
import io
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA, QDAT = "obadx/muaalem-annotated-v3", "obadx/qdat_bench"
RATE = 16000


def held_out():
    """Ayat we never train on from any voice: both of our tests, and qdat_bench's ayah."""
    fast = json.loads((ROOT / "fast_test/ayat.json").read_text(encoding="utf-8"))
    swap = json.loads((ROOT / "swap_test/items.json").read_text(encoding="utf-8"))
    return {(5, 109)} | {(i["sura"], i["aya"]) for i in [*fast, *swap] if i.get("sura")}


def place(span):
    """(sura, aya) from a span, whatever its exact key names are."""
    def pick(word):
        found = [v for k, v in span.items() if word in k.lower()]
        if len(found) != 1:
            raise ValueError(f"Can't read the {word} from {span}")
        return int(found[0])
    return pick("sura"), pick("aya")


def usable(row, blocked, longest):
    if not row["has_quran"] or not row["phonemes"] or not 1.5 <= row["duration_seconds"] <= longest:
        return False
    if not row["start_span"] or not row["end_span"]:
        return False                             # we can't tell which ayah it is
    first, last = place(row["start_span"]), place(row["end_span"])
    return not any(first <= a <= last for a in blocked)


def read_audio(audio):
    """The dataset's sound file as 16 kHz mono numbers."""
    import soundfile
    x, rate = soundfile.read(io.BytesIO(audio["bytes"]), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if rate != RATE:
        import librosa
        x = librosa.resample(x, orig_sr=rate, target_sr=RATE)
    return np.clip(x, -1, 1)


def pick_dev(reciters, k):
    """Every n-th reciter in order of number, so the choice doesn't depend on any result."""
    reciters = sorted(reciters, key=lambda r: int(r))
    step = len(reciters) // k
    return set(reciters[step // 2::step][:k])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--per-reciter", type=int, default=150)
    ap.add_argument("--dev-reciters", type=int, default=3)
    ap.add_argument("--dev-clips", type=int, default=40, help="per development reciter")
    ap.add_argument("--longest", type=float, default=15, help="seconds")
    args = ap.parse_args()

    import soundfile
    from datasets import Audio, get_dataset_config_names, load_dataset
    from huggingface_hub import dataset_info
    versions = {d: dataset_info(d).sha for d in (DATA, QDAT)}
    names = [c for c in get_dataset_config_names(DATA, revision=versions[DATA])
             if c.startswith("moshaf_") and c != "moshaf_metadata"]
    meta = {str(r["id"] if "id" in r else r["moshaf_id"]): r for r in
            load_dataset(DATA, "moshaf_metadata", split="train", revision=versions[DATA])}
    (args.out / "wav").mkdir(parents=True, exist_ok=True)
    by_reciter = defaultdict(list)
    for c in names:
        m = meta[c.removeprefix("moshaf_")]
        if str(m.get("rewaya", "hafs")).lower() == "hafs":
            by_reciter[str(m["reciter_id"])].append((c, str(m.get("recitation_speed", ""))))
    dev, blocked = pick_dev(by_reciter, args.dev_reciters), held_out()
    print(f"{len(by_reciter)} reciters, development: {sorted(dev)}; {len(blocked)} ayat held out")

    rows = []

    def add(job, name, reciter, speed, x, sounds):
        path = args.out / "wav" / f"{name}.wav"
        soundfile.write(path, x, RATE, subtype="PCM_16")
        rows.append((job, f"wav/{name}.wav", reciter, speed, f"{len(x) / RATE:.2f}", "".join(sounds.split())))

    def part(config, want, i):
        """Clips from the i-th of up to 5 files, so they aren't all from the same suras."""
        ds = load_dataset(DATA, config, split="train", streaming=True, revision=versions[DATA])
        ds = ds.cast_column("audio", Audio(decode=False))
        files = min(ds.num_shards, 5)
        need = want // files + (i < want % files) if i < files else 0
        got = []
        if need:
            for row in ds.shard(ds.num_shards, i * ds.num_shards // files).shuffle(seed=1, buffer_size=100):
                if usable(row, blocked, args.longest):
                    got.append((read_audio(row["audio"]), row["phonemes"]))
                    if len(got) == need:
                        break
        return got

    # Files are read 8 at a time (about 5x faster), but used in a fixed order.
    pool, jobs = ThreadPoolExecutor(8), []
    for reciter, moshafs in sorted(by_reciter.items()):
        job = "dev" if reciter in dev else "train"
        total = args.dev_clips if job == "dev" else args.per_reciter
        for m, (config, speed) in enumerate(moshafs):
            want = total // len(moshafs) + (m < total % len(moshafs))
            jobs += [(job, reciter, config, speed, pool.submit(part, config, want, i)) for i in range(5)]
    for n, (job, reciter, config, speed, found) in enumerate(jobs, 1):
        for x, sounds in found.result():
            add(job, f"{config}_{len(rows):05d}", reciter, speed, x, sounds)
        if n == len(jobs) or jobs[n][1] != reciter:
            print(f"reciter {reciter}: {job}, {len(rows)} clips so far", flush=True)

    qdat = load_dataset(QDAT, split="train", revision=versions[QDAT]).cast_column("audio", Audio(decode=False))
    for i, row in enumerate(qdat):
        add("qdat", f"qdat_{i:03d}", f"qdat_{i}", "", read_audio(row["audio"]), row["phonetic_transcript"])

    with (args.out / "manifest.csv").open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([("job", "file", "reciter", "speed", "seconds", "sounds"), *rows])
    (args.out / "versions.json").write_text(json.dumps(versions, indent=1), encoding="utf-8")
    for job in ("train", "dev", "qdat"):
        got = [r for r in rows if r[0] == job]
        print(f"{job}: {len(got)} clips, {sum(float(r[4]) for r in got) / 3600:.1f} hours")


if __name__ == "__main__":
    main()
