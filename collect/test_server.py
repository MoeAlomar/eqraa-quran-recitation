import contextlib
import importlib
import io
import json
import os
import struct
import tarfile
import tempfile
import unittest
import zipfile
from asyncio import Event, create_task, gather, run, sleep, wait_for
from pathlib import Path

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
        got, _ = fetch.unpack(tar(), here)
        self.assertEqual(set(got), {"ABCDEFGH", "BBBBBBBB"})
        self.assertEqual(sorted(p.name for p in here.iterdir()), ["ABCDEFGH.zip", "BBBBBBBB.zip"])
        self.web.delete("/recordings/ABCDEFGH")
        fetch.unpack(tar(), here)
        self.assertEqual([p.name for p in here.iterdir()], ["BBBBBBBB.zip"])


if __name__ == "__main__":
    unittest.main()
