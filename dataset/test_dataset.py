"""python -m unittest discover dataset    (made-up voices, no model). Needs numpy and quran-transcript."""
import contextlib
import csv
import io
import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import listen_page  # noqa: E402
import make_tables  # noqa: E402
import sort_clips  # noqa: E402
from clips import ayat, corrected, load, needs_a_person, parts, spot_check  # noqa: E402

AYAT = ayat()
FATHA, DAMMA, KASRA = "\u064e\u064f\u0650"


def plain(clip):
    return AYAT[clip.split("_")[0]]["sounds"].replace(" ", "")


def wav(seconds=3, level=0.3, noise=0.0005):
    n = np.random.default_rng(0)
    x = n.normal(0, noise, int(seconds * 16000))
    x[8000:-8000] += level * np.sin(np.arange(len(x) - 16000) / 8) * (np.sin(np.arange(len(x) - 16000) / 900) > -0.5)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


def person(home, code, group, clips, **more):
    with zipfile.ZipFile(home / f"{code}.zip", "w") as z:
        z.writestr("consent.json", json.dumps({"code": code, "device": "DDDDDDDD", "name": "Secret Name", "group": group, "agreed": True, "age": "18-39", **more}))
        for n, data in clips.items():
            z.writestr(f"{n}.wav", data)


def quietly(f, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        f(*args)
    return out.getvalue()


class Sounds(unittest.TestCase):
    def test_every_ayah_can_be_cut_and_put_back(self):
        from vowels import pair_vowels
        for a in AYAT.values():
            self.assertEqual("".join(x + y for x, y in parts(a["sounds"])), a["sounds"])
            mine = [(r[0], next((x for x in rest if x in (FATHA, DAMMA, KASRA)), "")) for r, rest in parts(a["sounds"])[1:]]
            self.assertEqual(mine, pair_vowels(a["sounds"].replace(" ", "")), a["id"])
            self.assertEqual(corrected(a["sounds"], {}), a["sounds"])

    def test_corrections(self):
        s = "رَببِ لقَاادِ"
        self.assertEqual(corrected(s, {"0": {"letter": "ل"}}), "لَببِ لقَاادِ")
        self.assertEqual(corrected(s, {"1": {"single": True}}), "رَبِ لقَاادِ")
        self.assertEqual(corrected(s, {"3": {"vowel": KASRA}}), "رَببِ لقِ\u06e6\u06e6دِ")
        self.assertEqual(corrected(s, {"3": {"vowel": ""}}), "رَببِ لقدِ")
        self.assertEqual(corrected(s, {"4": {"letter": ""}}), "رَببِ لقَااِ")
        self.assertEqual(corrected("قَد\u0687", {"1": {"letter": "ت"}}), "قَت")

    def test_sound(self):
        read = lambda data: np.frombuffer(data[44:], "<i2") / 32768
        self.assertEqual(sort_clips.sound(read(wav())), [])
        self.assertEqual(sort_clips.sound(read(wav(level=0, noise=0.0001))), ["silent"])
        self.assertIn("distorted", sort_clips.sound(read(wav(level=2))))
        self.assertIn("noisy", sort_clips.sound(read(wav(noise=0.2))))
        self.assertIn("starts suddenly", sort_clips.sound(read(wav())[9000:]))


class Whole(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()) / "volunteers"
        self.home.mkdir()
        self.addCleanup(shutil.rmtree, self.home.parent)
        self.train = [c for c in ("001004_normal", "114005_normal", "001006_normal", "002006_normal", "110001_normal", "095004_normal")
                      if c.split("_")[0] in AYAT and not spot_check("AAAAAAAA", c)][:3]
        person(self.home, "AAAAAAAA", "train", {c: wav() for c in self.train})
        person(self.home, "BBBBBBBB", "test", {"f01_normal": wav()})
        said = [plain(self.train[0]), "", plain(self.train[2]).replace("ر", "ل"), plain("f01")]      # in the order of the files
        names = [*sorted(self.train), "f01_normal"]
        self.said = dict(zip(names, [plain(names[0]), "", plain(names[2]), plain("f01")]))
        order = iter(names)
        self.out = quietly(sort_clips.main, self.home, lambda audio: self.said[next(order)])
        self.names = names

    def post(self, path, data, **headers):
        r = urllib.request.Request(self.url + path, json.dumps(data).encode(), {"Content-Type": "application/json", **headers})
        try:
            return urllib.request.urlopen(r).status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code

    def get(self, path):
        with urllib.request.urlopen(self.url + path) as r:
            return json.load(r)

    def serve(self):
        s = listen_page.server(self.home, 0)
        self.url = f"http://localhost:{s.server_port}"
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

    def test_sorting(self):
        self.assertIn("2 voices, 4 clips. A person should hear 2", self.out)      # the silent transcript, and the test clip
        heard = load(self.home / "AAAAAAAA/heard.json")
        self.assertEqual([heard[n]["agrees"] for n in self.names[:3]], [True, False, True])
        self.assertTrue(heard[self.names[0]]["exact"])
        for f in self.home.rglob("*.json"):
            self.assertNotIn("Secret", f.read_text(encoding="utf-8"))
        self.assertTrue(needs_a_person("test", "BBBBBBBB", "f01_normal", {"agrees": True, "sound": []}))

    def test_page_and_tables(self):
        self.serve()
        first = self.get("/clip/words?")
        self.assertEqual((first["clip"], first["look"], first["of"]), ("f01_normal", [], 2))        # test first, no hint
        self.assertFalse({"heard", "said", "group", "agrees"} & set(first))
        self.assertIn("still to hear: 2", quietly(make_tables.main, self.home))
        wrong = {"verdict": "wrong", "changes": {"0": {"vowel": DAMMA}}, "by": "Tester"}
        self.assertEqual(self.post("/label/BBBBBBBB/f01_normal", wrong), 200)
        second = self.get("/clip/words?")
        self.assertEqual((second["clip"], second["done"]), (self.names[1], 1))
        self.assertTrue(second["look"])
        self.assertEqual(self.post(f"/label/AAAAAAAA/{self.names[1]}", {"verdict": "wrong", "other": [0], "by": "Tester"}), 200)
        self.assertNotIn("clip", self.get("/clip/words?"))
        out = quietly(make_tables.main, self.home)
        self.assertIn("something else was said, so its sounds are unknown: 1", out)
        with (self.home.parent / "dataset/clips.csv").open(encoding="utf-8-sig") as f:
            table = {r["file"]: r for r in csv.DictReader(f)}
        self.assertEqual(len(table), 3)
        row = table["BBBBBBBB/f01_normal.wav"]
        self.assertEqual((row["use"], row["wrong_words"], row["checked_by"], row["exact"]), ("test", "0", "Tester", "no"))
        self.assertEqual(row["sounds"], corrected(AYAT["f01"]["sounds"], wrong["changes"]))
        self.assertEqual(table[f"AAAAAAAA/{self.names[0]}.wav"]["checked_by"], "model")

    def test_heavy_and_light(self):
        self.serve()
        c = self.get("/clip/ra?")
        ra = [str(k) for k, x in enumerate(c["letters"]) if x["letter"] == "ر"]
        self.assertTrue(ra)
        self.assertEqual(self.post(f"/label/{c['voice']}/{c['clip']}", {"ra": dict.fromkeys(ra, "light"), "by": "T"}), 200)
        quietly(make_tables.main, self.home)
        with (self.home.parent / "dataset/ra.csv").open(encoding="utf-8-sig") as f:
            table = list(csv.DictReader(f))
        should = make_tables.weights(AYAT[c["clip"].split("_")[0]])
        self.assertEqual({r["letter"]: r["should"] for r in table}, {str(k): v for k, v in should.items()})
        self.assertEqual({r["heard"] for r in table}, {"light"})

    def test_every_ra_has_a_weight(self):
        for a in [a for a in AYAT.values() if "ر" in a["sounds"]][::25]:
            self.assertTrue(set(make_tables.weights(a).values()) <= {"heavy", "light"}, a["id"])

    def test_refuses(self):
        self.serve()
        good, path = {"verdict": "right", "by": "T"}, "/label/BBBBBBBB/f01_normal"
        for bad in ({"verdict": "right"}, {**good, "verdict": "wrong"}, {**good, "changes": {"0": {"letter": "ب"}}}, {**good, "verdict": "wrong", "changes": {"999": {"letter": "ب"}}},
                    {**good, "verdict": "wrong", "changes": {"0": {"letter": "<b>"}}}, {**good, "verdict": "wrong", "other": [99]}, {"by": "T", "ra": {"0": "maybe"}}, []):
            self.assertEqual(self.post(path, bad), 422, bad)
        self.assertEqual(self.post(path, good, Origin="http://evil.example"), 422)
        self.assertEqual(self.post(path, good, Host="evil.example"), 422)
        self.assertEqual(self.post("/label/BBBBBBBB/f02_normal", good), 422)
        for p in ("/wav/BBBBBBBB/..%2Fabout", "/wav/../f01_normal", "/fonts/../page.html", "/BBBBBBBB.zip"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get(p)
            e.exception.close()
        self.assertFalse((self.home / "BBBBBBBB/labels.json").exists())

    def test_a_deleted_person_leaves_everything(self):
        import tarfile
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collect"))
        from fetch import unpack
        tar = io.BytesIO()
        with tarfile.open(fileobj=tar, mode="w") as t:
            i = tarfile.TarInfo("deleted.txt")
            i.size = 9
            t.addfile(i, io.BytesIO(b"AAAAAAAA\n"))
        unpack(tar.getvalue(), self.home)
        quietly(make_tables.main, self.home)
        self.assertFalse(list(self.home.glob("AAAAAAAA*")))
        self.assertNotIn("AAAAAAAA", (self.home.parent / "dataset/clips.csv").read_text(encoding="utf-8-sig"))

    def test_a_replaced_recording_loses_its_label(self):
        file = self.home / "BBBBBBBB/labels.json"
        file.write_text('{"f01_normal": {"verdict": "right", "by": "T"}}')
        quietly(sort_clips.main, self.home)
        self.assertTrue(load(file))
        person(self.home, "BBBBBBBB", "test", {"f01_normal": wav(seconds=4)})
        quietly(sort_clips.main, self.home)
        self.assertFalse(load(file))


if __name__ == "__main__":
    unittest.main()
