import contextlib
import importlib
import io
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import tracemalloc
import unittest
import unittest.mock
import zipfile
from asyncio import Event, create_task, gather, run, sleep, wait_for
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

import fetch


def wav(seconds=1.0, rate=16000):
    n = int(seconds * 32000) // 2 * 2
    return (b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", n) + b"\1\0" * (n // 2))


class Receiver(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        os.environ["DATA_FOLDER"] = self.dir.name
        import server
        self.s = importlib.reload(server)
        self.web = TestClient(self.s.app)
        self.consent = {"code": "ABCDEFGH", "device": "DDDDDDDD", "name": "x", "group": "train", "agreed": True, "riwayah": "hafs", "consent_text_version": self.s.TEXT["version"]}
        self.clip = f"{min(self.s.TRAIN)}_normal.wav"

    def tearDown(self):
        self.dir.cleanup()

    def zip(self, clips=None, how=zipfile.ZIP_STORED, **consent):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", how) as z:
            z.writestr("consent.json", json.dumps({**self.consent, **consent}))
            for name, data in (clips or {self.clip: wav()}).items():
                z.writestr(name, data)
        return out.getvalue()

    def send(self, data):
        return self.web.post("/upload", content=data).status_code

    def stored(self):
        return sorted(p.name for p in (Path(self.dir.name) / "recordings").iterdir())

    def test_a_good_recording_is_kept_exactly(self):
        data = self.zip(age="18-39", tajweed="a little")
        self.assertEqual(self.send(data), 201)
        self.assertEqual((Path(self.dir.name) / "recordings/ABCDEFGH.zip").read_bytes(), data)
        self.assertEqual(self.stored(), ["ABCDEFGH.zip"])

    def test_bad_uploads_are_refused_and_leave_nothing(self):
        bad = {
            "not a zip": b"hello", "empty": b"",
            "compressed": self.zip(how=zipfile.ZIP_DEFLATED),
            "path": self.zip({"../../evil.wav": wav()}),
            "a training voice with a test ayah": self.zip({"f01_normal.wav": wav()}),
            "not a WAV": self.zip({self.clip: b"<script>" * 9}),
            "wrong speed": self.zip({self.clip: wav(rate=44100)}),
            "too long": self.zip({self.clip: wav(61)}),
            "bad code": self.zip(code="../../../x"),
            "old consent text": self.zip(consent_text_version="1"),
            "nobody agreed": self.zip(agreed=False), "agreed is a word": self.zip(agreed="yes"),
            "group is a list": self.zip(group=["train"]), "31 ayat": self.zip({f"{i}_normal.wav": wav(0.4) for i in sorted(self.s.TRAIN)[:31]}), "no group": self.zip(group=None), "an ayah we never ask for": self.zip({"002282_normal.wav": wav()}), "no speed": self.zip({"001002.wav": wav()}), "no code": self.zip(code=None),
            "long microphone name": self.zip(microphone_other="x" * 61),
            "extra field": self.zip(phone="1"), "unknown age": self.zip(age="12"), "age is a list": self.zip(age=["18-39"]), "no name": self.zip(name=" "), "long name": self.zip(name="x" * 41),
            "bad person": self.zip(device="x"),
            "unknown tajweed answer": self.zip(tajweed="expert"), "Warsh": self.zip(riwayah="warsh"), "no riwayah": self.zip(riwayah=None),
        }
        for why, data in bad.items():
            self.assertEqual(self.send(data), 422, why)
        self.assertEqual(self.stored(), [])

    def test_counts_and_test_voices(self):
        self.assertEqual(self.web.get("/counts").json(), {})
        ayah = self.clip[:6]
        self.send(self.zip()); self.send(self.zip())                                       # the same file twice
        self.assertEqual(self.web.get("/counts").json(), {ayah: 1})
        self.assertEqual(self.send(self.zip({"f01_fast.wav": wav(), self.clip: wav()}, code="BBBBBBBB", device="BBBBBBBB", group="test")), 201)
        self.assertEqual(self.web.get("/counts").json(), {ayah: 1})          # only training voices count

    def test_one_set_from_each_device(self):
        self.assertEqual([self.send(self.zip()), self.send(self.zip())], [201, 201])       # our answer got lost, so the phone sends it again
        self.assertEqual(self.send(self.zip(code="BBBBBBBB")), 409)
        self.assertEqual(self.send(self.zip(code="BBBBBBBB", device="QQQQQQQQ")), 201)    # another phone

    def test_limits(self):
        self.s.MAX_FILE = 1000
        self.assertEqual(self.send(self.zip()), 413)
        self.assertEqual(self.stored(), [])
        self.s.MAX_FILE, self.s.MAX_ALL = 10**8, -1
        self.assertEqual(self.send(self.zip()), 507)
        self.s.MAX_ALL = 10**9
        self.assertEqual([self.send(b"x") for _ in range(29)][-1], 429)

    async def stop_midway(self, gone):
        """An upload that stops after its first bytes, until the phone is gone. Returns the answer, or None when there was none."""
        messages, sent = [{"type": "http.request", "body": b"PK", "more_body": True}], []

        async def receive():
            if messages:
                return messages.pop()
            await gone.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)
        with contextlib.suppress(ClientDisconnect):
            await self.s.app({"type": "http", "method": "POST", "path": "/upload", "query_string": b"", "headers": [], "client": ("phone", 1)}, receive, send)
        return sent[0]["status"] if sent else None

    def test_many_uploads_at_once(self):
        self.s.PER_HOUR["upload"] = 3
        self.s.AT_ONCE = 2

        async def crowd():
            gone = Event()
            two = [create_task(self.stop_midway(gone)) for _ in range(2)]
            await sleep(.1)
            parts = len(self.stored())
            more = [await self.stop_midway(gone) for _ in range(5)]
            gone.set()
            await gather(*two)
            return parts, more
        self.assertEqual(run(wait_for(crowd(), 9)), (2, [429] * 5))         # the page then says: too many people are sending now, press Send again later
        self.assertEqual((self.stored(), self.s.uploading), ([], 0))          # phones that left leave nothing, and make room
        self.assertEqual([len(times) for times in self.s.seen.values()], [2])      # the refused ones don't count for the hour
        self.assertEqual(self.send(self.zip()), 201)

    def test_an_upload_that_stops_arriving_makes_room(self):
        self.s.STALLED = .1

        async def alone():
            return await self.stop_midway(Event())
        self.assertEqual(run(wait_for(alone(), 9)), 503)           # the page then says: check your connection, then press Send again
        self.assertEqual((self.stored(), self.s.uploading), ([], 0))

    def test_uploads_at_once_fit_on_the_disk_and_leave_room_for_visitors(self):
        self.assertLess(self.s.AT_ONCE * self.s.MAX_FILE, self.s.KEEP_FREE)
        connections = (Path(__file__).parent / "Dockerfile").read_text().split('"--limit-concurrency", "')[1].split('"')[0]
        self.assertGreater(int(connections), 2 * self.s.AT_ONCE)

    def test_delete(self):
        self.send(self.zip())
        self.assertEqual(self.web.delete("/recordings/ABCDEFGJ").status_code, 404)
        self.assertEqual(self.web.delete("/recordings/ABCDEFGH").status_code, 204)
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.send(self.zip()), 410)          # it can't come back by accident
        self.assertNotIn("DDDDDDDD", (Path(self.dir.name) / "devices.txt").read_text())
        self.assertEqual(self.send(self.zip(code="BBBBBBBB")), 201)       # the device may send a new recording

    def test_the_page_is_sent_small_and_only_when_it_changed(self):
        page = (self.s.FAST / "record_others.html").read_bytes()

        def get(accept="", **headers):
            return self.web.get("/", headers={"Accept-Encoding": accept, **headers})
        for accept, small in {"gzip, deflate, br, zstd": True, "GZIP ; q=0.5": True, "*": True, "br, *;q=0.1": True, "": False, "br": False, "identity": False,
                              "gzip;q=0": False, "br, gzip; q=0.000": False, "gzip;q=0, *": False, "*;q=0": False, "gzip;q=0.001": True}.items():
            got = get(accept)
            self.assertEqual((got.status_code, got.content == page, got.headers.get("content-encoding")), (200, True, "gzip" if small else None), accept)
            self.assertEqual(int(got.headers["content-length"]) < len(page) / 2, small, accept)
            self.assertEqual((got.headers["cache-control"], got.headers["vary"], got.headers["content-type"]), ("no-cache", "Accept-Encoding", "text/html; charset=utf-8"))
        tag = get().headers["etag"]
        for known, status in {tag: 304, tag[2:]: 304, f'"old", {tag}': 304, f'{tag},W/"old"': 304, " * ": 304, '"old"': 200, tag[2:-1]: 200, tag[3:-1]: 200, "": 200}.items():
            for accept in "gzip", "":
                got = get(accept, **{"If-None-Match": known})
                self.assertEqual((got.status_code, len(got.content)), (status, 0 if status == 304 else len(page)), known)
                self.assertEqual((got.headers["etag"], got.headers["cache-control"], got.headers["vary"]), (tag, "no-cache", "Accept-Encoding"))

    def test_an_updated_page_is_sent_at_once(self):
        with tempfile.TemporaryDirectory() as new, unittest.mock.patch.dict(os.environ, PAGE_FOLDER=new):
            for name in "volunteer_text.json", "volunteer_ayat.json":
                shutil.copy(self.s.FAST / name, new)
            old = self.web.get("/").headers["etag"]
            (Path(new) / "record_others.html").write_text("a new page")
            got = TestClient(importlib.reload(self.s).app).get("/", headers={"If-None-Match": old})
            self.assertEqual((got.status_code, got.text), (200, "a new page"))

    def test_nothing_can_be_listed_or_downloaded(self):
        self.send(self.zip())
        for path in ("/recordings", "/recordings/ABCDEFGH", "/recordings/ABCDEFGH.zip", "/received.txt", "/docs", "/openapi.json"):
            self.assertIn(self.web.get(path).status_code, (404, 405), path)

    def test_fetch_copies_and_applies_deletions(self):
        self.send(self.zip()); self.send(self.zip(code="BBBBBBBB", device="BBBBBBBB"))
        here = Path(self.dir.name) / "here"

        def tar():
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w") as t:
                for p in ("recordings", "received.txt", "deleted.txt"):
                    if (Path(self.dir.name) / p).exists():
                        t.add(Path(self.dir.name) / p, f"./{p}")
                info = tarfile.TarInfo("../evil.zip"); info.size = 1
                t.addfile(info, io.BytesIO(b"x"))
            return out.getvalue()
        got, _ = fetch.unpack(io.BytesIO(tar()), here)
        self.assertEqual(set(got), {"ABCDEFGH", "BBBBBBBB"})
        self.assertEqual(sorted(p.name for p in here.iterdir()), ["ABCDEFGH.zip", "BBBBBBBB.zip"])
        self.web.delete("/recordings/ABCDEFGH")
        fetch.unpack(io.BytesIO(tar()), here)
        self.assertEqual([p.name for p in here.iterdir()], ["BBBBBBBB.zip"])


class Fetch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.top = Path(self.dir.name)
        self.here = self.top / "here"
        (self.here / "BBBBBBBB").mkdir(parents=True)
        (self.here / "AAAAAAAA.zip").write_bytes(b"old")
        (self.here / "BBBBBBBB.zip").write_bytes(b"to delete")
        (self.here / "BBBBBBBB/clip.wav").write_bytes(b"to delete")
        self.before = self.files()
        self.new = {"AAAAAAAA": b"new" * 9999, "BBBBBBBB": b"sent before the deletion", "CCCCCCCC": os.urandom(3 << 20)}
        self.after = {"AAAAAAAA.zip": self.new["AAAAAAAA"], "CCCCCCCC.zip": self.new["CCCCCCCC"]}

    def tearDown(self):
        self.dir.cleanup()

    def files(self):
        return {p.relative_to(self.here).as_posix(): p.read_bytes() for p in self.here.rglob("*") if p.is_file()}

    def tar(self, *more, deleted_first=True):
        """Returns the tar, and where each file in it ends."""
        files = [(f"./recordings/{c}.zip", data) for c, data in self.new.items()] + list(more)
        files.insert(0 if deleted_first else len(files), ("./deleted.txt", b"BBBBBBBB\n../../x\n"))
        out, ends = io.BytesIO(), []
        with tarfile.open(fileobj=out, mode="w") as t:
            for name, data in files:
                info = tarfile.TarInfo(name); info.size = len(data)
                t.addfile(info, io.BytesIO(data))
                ends.append(out.tell())
        return out.getvalue(), ends

    def run_main(self, *args):
        with mock.patch.object(sys, "argv", ["fetch.py", *map(str, args), "--to", str(self.here)]), mock.patch("builtins.print"):
            fetch.main()

    def from_file(self, data):
        (self.top / "recordings.tar").write_bytes(data)
        self.run_main("--tar", self.top / "recordings.tar")

    def from_ssh(self, data, *args, code=0):
        """A stand-in ssh: sends the tar and ends with this code. It keeps what --clear sends to the server."""
        (self.top / "sent.tar").write_bytes(data)
        (self.top / "ssh.py").write_text(
            "import shutil, sys\nfrom pathlib import Path\ntop = Path(sys.argv[1])\n"
            "if 'sha256sum' in sys.argv[-1]: (top / 'cleared').write_bytes(sys.stdin.buffer.read())\n"
            f"else:\n    shutil.copyfileobj(open(top / 'sent.tar', 'rb'), sys.stdout.buffer); sys.stdout.flush(); sys.exit({code})\n")
        real = fetch.ssh_command
        with mock.patch.object(fetch, "ssh_command", lambda *a: [sys.executable, str(self.top / "ssh.py"), str(self.top), *real(*a)[1:]]):
            self.run_main("someone@server", *args)

    def test_both_ways_give_the_same_files(self):
        for way in (self.from_file, self.from_ssh):
            for first in (True, False):
                self.tearDown(); self.setUp()
                way(self.tar(deleted_first=first)[0])
                self.assertEqual(self.files(), self.after)
                self.assertEqual(sorted(p.name for p in self.here.iterdir()), sorted(self.after))      # no .part, no empty folder

    def test_other_names_are_not_written(self):
        names = ("../evil.zip", "recordings/../../evil.zip", "/evil.zip", "recordings/CCCCCCCC.zip/x", "recordings/cccccccc.zip", "recordings/.part-x", "x/recordings/DDDDDDDD.zip",
                 "recordings\\DDDDDDDD.zip", "C:/evil.zip")
        self.from_file(self.tar(*((n, b"x") for n in names))[0])
        self.assertEqual(self.files(), self.after)
        self.assertEqual(sorted(p.name for p in self.top.iterdir()), ["here", "recordings.tar"])

    def test_a_cut_transfer_changes_nothing(self):
        data, ends = self.tar()
        cuts = {"nothing": 0, "in the first name": 100, "in a recording": ends[-1] - (1 << 20), "in the next name": ends[1] + 100, "before the end mark": ends[-1],
                **{f"after file {i}": end for i, end in enumerate(ends)}}
        for why, cut in cuts.items():
            for way in (self.from_file, lambda d: self.from_ssh(d, "--clear"), lambda d: self.from_ssh(d, "--clear", code=255)):
                with self.subTest(why), self.assertRaises((tarfile.ReadError, subprocess.CalledProcessError)):
                    way(data[:cut])
                self.assertEqual(self.files(), self.before, why)
                self.assertFalse((self.here / ".part").exists())
                self.assertFalse((self.top / "cleared").exists())

    def test_ssh_that_ends_with_an_error_changes_nothing(self):
        for data in (self.tar()[0], b""):
            with self.assertRaises(subprocess.CalledProcessError):
                self.from_ssh(data, "--clear", code=255)
            self.assertEqual(self.files(), self.before)
            self.assertFalse((self.top / "cleared").exists())

    def test_clear_names_only_what_was_copied(self):
        self.from_ssh(self.tar()[0], "--clear")
        self.assertEqual((self.top / "cleared").read_text(), "".join(f"{hashlib.sha256(self.new[c]).hexdigest()}  {c}.zip\n" for c in ("AAAAAAAA", "CCCCCCCC")))

    def test_what_a_killed_run_left_is_removed(self):
        (self.here / ".part").mkdir()
        (self.here / ".part/DDDDDDDD.zip").write_bytes(b"half")
        self.from_file(self.tar()[0])
        self.assertEqual(self.files(), self.after)

    def test_recordings_are_not_all_held_in_memory(self):
        self.new["CCCCCCCC"] = bytes(40 << 20)
        data = self.tar()[0]
        for way in (self.from_file, self.from_ssh):
            tracemalloc.start()
            way(data)
            self.assertLess(tracemalloc.get_traced_memory()[1], 20 << 20)
            tracemalloc.stop()


if __name__ == "__main__":
    unittest.main()
