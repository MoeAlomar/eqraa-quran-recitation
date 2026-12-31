import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import fetch


def part(*names):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in ("consent.json", *names):
            z.writestr(name, name.encode())
    return out.getvalue()


class Fetch(unittest.TestCase):
    def test_parts_are_joined_and_deletions_applied(self):
        bucket = {
            "recordings/ABCDEFGH/1-of-2.zip": part("a.wav"), "recordings/ABCDEFGH/2-of-2.zip": part("b.wav"),
            "recordings/BBBBBBBB/1-of-2.zip": part("a.wav"), "index/BBBBBBBB.DDDDDDDD.1-of-2.002005": b"\n",
            "recordings/CCCCCCCC/1-of-1.zip": part("a.wav"), "index/CCCCCCCC.deleted": b"\n",
            "recordings/EEEEEEEE/1-of-3.zip": part("a.wav"), "recordings/EEEEEEEE/1-of-1.zip": part("a.wav", "b.wav"), "recordings/../evil.zip": b"",
        }
        calls = []

        def download(files):
            calls.extend(name for name, _ in files)
            for name, place in files:
                place.write_bytes(bucket[name])

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "CCCCCCCC.zip").write_bytes(b"old")
            (folder / "CCCCCCCC").mkdir()
            self.assertEqual(fetch.copy(bucket, download, folder), (["ABCDEFGH", "EEEEEEEE"], ["BBBBBBBB"], {"CCCCCCCC"}))
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["ABCDEFGH.zip", "EEEEEEEE.zip"])
            for code in ("ABCDEFGH", "EEEEEEEE"):
                with zipfile.ZipFile(folder / f"{code}.zip") as z:
                    self.assertEqual(z.namelist(), ["consent.json", "a.wav", "b.wav"])
                    self.assertEqual(z.read("b.wav"), b"b.wav")
            half = {"recordings/FFFFFFFF/1-of-1.zip": part("a.wav")[:-5]}
            with self.assertRaises(zipfile.BadZipFile):          # a cut transfer changes nothing
                fetch.copy(half, lambda files: [place.write_bytes(half[name]) for name, place in files], folder)
            self.assertEqual(len(list(folder.iterdir())), 2)
            calls.clear()
            self.assertEqual(fetch.copy(bucket, download, folder)[0], [])      # nothing is copied twice
            self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
