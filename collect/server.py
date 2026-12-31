"""Receives recordings from the volunteers' page. It shows the page, takes one zip per person, and deletes on request.

There is no way to list or download recordings over the web. The owner gets them with fetch.py, over SSH.
Run it with docker compose, see README.md.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import time
import zipfile
from asyncio import get_running_loop, timeout
from collections import Counter, defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

FAST = Path(os.environ.get("PAGE_FOLDER", Path(__file__).resolve().parent.parent / "fast_test"))
DATA = Path(os.environ.get("DATA_FOLDER", "data"))
MAX_FILE = 30_000_000            # bytes in one upload, under the 32 MiB that InstaBox allows. 8 clips of 20 seconds are about 5 million.
MAX_ALL = int(os.environ.get("MAX_ALL", 20_000_000_000))        # bytes in the whole folder. After that, uploads stop.
KEEP_FREE = 2_000_000_000        # the server itself needs some room
AT_ONCE = 40                     # uploads at the same time. All of them at their biggest still fit in KEEP_FREE.
STALLED = 120                    # seconds without a single byte before we give up on an upload. A slow phone keeps sending, so it may take as long as it needs.
PER_HOUR = {"upload": int(os.environ.get("UPLOADS_PER_HOUR", 30)), "delete": 20}   # for one internet address. Phones often share one, so not too low.
SECONDS = (0.3, 60)              # shortest and longest clip
CODE = re.compile(r"[A-HJ-NP-Z2-9]{8}")
FIELDS = {"code", "device", "name", "group", "date", "consent_text_version", "language", "agreed", "microphone", "microphone_other",
          "microphone_settings", "sex", "age", "tajweed", "riwayah"}

TEXT = json.loads((FAST / "volunteer_text.json").read_text(encoding="utf-8"))
PLAN = json.loads((FAST / "volunteer_ayat.json").read_text(encoding="utf-8"))
TRAIN = {f"{sura:03}{aya:03}" for sura, aya in PLAN["train"]}
MOST = 30                                                        # ayat from one person, the same as on the page
AYAT = {"train": TRAIN, "test": TRAIN | set(PLAN["test"])}       # what each kind of voice may read
PAGE = (FAST / "record_others.html").read_bytes()
SMALL = gzip.compress(PAGE)                                      # made once, when the server starts. An update restarts it.
TAG = f'"{hashlib.sha256(PAGE).hexdigest()[:20]}"'               # changes only when the page does
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
seen = defaultdict(deque)        # times of recent requests. Only in memory: internet addresses are never saved.
uploading = 0                    # how many uploads are arriving now


def limit(request, what):
    now, key = time.monotonic(), (what, request.client.host)
    for k in [k for k, times in seen.items() if not times or times[-1] < now - 3600]:
        del seen[k]
    times = seen[key]
    while times and times[0] < now - 3600:
        times.popleft()
    if len(times) >= PER_HOUR[what]:
        raise HTTPException(429, "Too many requests. Try again in an hour.")
    times.append(now)


def check_clip(data, name):
    """Only the exact kind of WAV file the page makes: 16,000 samples a second, 1 channel, 16 bits."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:16] != b"WAVEfmt " or data[36:40] != b"data":
        raise ValueError(f"{name} is not a WAV file from the page")
    if struct.unpack("<HHIIHH", data[20:36]) != (1, 1, 16000, 32000, 2, 16) or struct.unpack("<I", data[40:44])[0] != len(data) - 44:
        raise ValueError(f"{name} has the wrong format")
    if not SECONDS[0] <= (len(data) - 44) / 32000 <= SECONDS[1]:
        raise ValueError(f"{name} has the wrong length")


def check_consent(c):
    if not isinstance(c, dict) or not set(c) <= FIELDS or not CODE.fullmatch(str(c.get("code"))):
        raise ValueError("consent.json is not from the page")
    if c.get("consent_text_version") != TEXT["version"] or c.get("group") not in list(AYAT):
        raise ValueError("The page is out of date. Open the link again.")
    if not isinstance(c.get("microphone_other", ""), str) or len(c.get("microphone_other", "")) > 60:
        raise ValueError("The microphone's name is too long")
    if not CODE.fullmatch(str(c.get("device"))) or not isinstance(c.get("name"), str) or not 1 <= len(c["name"].strip()) <= 40:
        raise ValueError("The name or nickname is missing or too long")
    for question in ("age", "tajweed"):       # optional, but only the page's own answers
        if question in c and c[question] not in list(TEXT[question]["choices"]):
            raise ValueError(f"This answer is not on the page: {question}")
    if c.get("riwayah") != "hafs":            # the page shows Hafs text only
        raise ValueError("Only Hafs is recorded for now")
    if c.get("agreed") is not True:
        raise ValueError("Nobody agreed to the policy")
    return c["code"], c["device"]


def check(path):
    """Look inside the zip without unpacking it to disk. Returns the recording's code, the device's code and the ayat to count."""
    try:
        with zipfile.ZipFile(path) as z:
            files = z.infolist()
            names = [f.filename for f in files]
            # The page never compresses. Refusing compression also refuses "zip bombs", small files that grow huge.
            if any(f.compress_type != zipfile.ZIP_STORED or f.file_size != f.compress_size for f in files):
                raise ValueError("Compressed files are not accepted")
            if len(names) < 2 or len(names) != len(set(names)) or names[0] != "consent.json" or files[0].file_size > 10_000:
                raise ValueError("The zip is not from the page")
            consent = json.loads(z.read("consent.json"))
            code, device = check_consent(consent)
            clips = [re.fullmatch(r"(\w{3,6})_(normal|fast)\.wav", name) for name in names[1:]]
            if len(clips) > MOST or not all(m and m[1] in AYAT[consent["group"]] for m in clips):
                raise ValueError("The zip holds a file we didn't ask for")
            for name in names[1:]:
                check_clip(z.read(name), name)
            return code, device, {m[1] for m in clips} if consent["group"] == "train" else set()
    except (zipfile.BadZipFile, UnicodeDecodeError, RecursionError, NotImplementedError, RuntimeError, EOFError) as e:
        raise ValueError("The zip can't be read") from e


def folder():
    (DATA / "recordings").mkdir(parents=True, exist_ok=True, mode=0o700)
    return DATA / "recordings"


def codes(name):
    path = DATA / name
    return set(path.read_text().split()) if path.exists() else set()


def add_code(name, code):
    if code not in codes(name):
        with (DATA / name).open("a") as f:
            f.write(code + "\n")


def counts():
    path = DATA / "counts.json"
    return json.loads(path.read_text()) if path.exists() else {}


def count(ayat):
    """How many training voices recorded each ayah. Only numbers, so the page can choose the ayat that have the fewest."""
    now = Counter(counts())
    now.update(ayat)
    temp = DATA / ".counts"
    temp.write_text(json.dumps(now))
    os.replace(temp, DATA / "counts.json")


@app.get("/counts")
def show_counts():
    return Response(json.dumps(counts()), media_type="application/json", headers={"Cache-Control": "no-store"})


def takes_gzip(accepted):
    """Reads Accept-Encoding: "gzip;q=0" means no gzip, and "*" stands for every kind that isn't named."""
    kinds = dict(kind.partition(";")[::2] for kind in re.sub(r"\s", "", accepted.lower()).split(","))
    return not re.fullmatch(r"q=0(\.0*)?", kinds.get("gzip", kinds.get("*", "q=0")))


@app.get("/")
def page(request: Request):
    """The browser asks each time if the page changed (no-cache), and gets it again only if it did."""
    sent = {name: ",".join(request.headers.getlist(name)) for name in ("if-none-match", "accept-encoding")}
    # W/ means the same page, not the same bytes: one tag for both forms.
    headers = {"Cache-Control": "no-cache", "ETag": f"W/{TAG}", "Vary": "Accept-Encoding"}
    if TAG in sent["if-none-match"] or sent["if-none-match"].strip() == "*":
        return Response(status_code=304, headers=headers)
    if takes_gzip(sent["accept-encoding"]):
        return Response(SMALL, media_type="text/html", headers={**headers, "Content-Encoding": "gzip"})
    return Response(PAGE, media_type="text/html", headers=headers)


@app.post("/upload", status_code=201)
async def upload(request: Request):
    global uploading
    if uploading >= AT_ONCE:         # before limit(), so this try isn't counted. The page says to press Send again later.
        raise HTTPException(429, "Too many people are sending now. Try again later.")
    limit(request, "upload")
    if sum(f.stat().st_size for f in folder().iterdir()) > MAX_ALL or shutil.disk_usage(DATA).free < KEEP_FREE:
        raise HTTPException(507, "There is no room left.")
    fd, temp = tempfile.mkstemp(prefix=".part-", dir=folder())   # only its owner can read it
    uploading += 1
    try:
        size = 0
        with os.fdopen(fd, "wb") as f:
            try:
                async with timeout(STALLED) as wait:
                    async for part in request.stream():
                        wait.reschedule(get_running_loop().time() + STALLED)
                        size += len(part)
                        if size > MAX_FILE:
                            raise HTTPException(413, "The file is too big.")
                        f.write(part)
            except TimeoutError as e:        # 503, because the page then says to check the connection and press Send again
                raise HTTPException(503, "The upload stopped arriving.") from e
            f.flush()
            os.fsync(f.fileno())
        try:
            code, device, ayat = check(temp)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        if code in codes("deleted.txt"):
            raise HTTPException(410, "This recording was deleted.")
        # One set from each device. The same recording may come again, when a phone didn't get our answer the first time.
        if code not in codes("received.txt") and device in {line.split(":")[0] for line in codes("devices.txt")}:
            raise HTTPException(409, "We already have recordings from this device.")
        os.replace(temp, folder() / f"{code}.zip")
        if code not in codes("received.txt"):          # not when a phone sends the same file twice
            count(ayat)
        add_code("received.txt", code)
        add_code("devices.txt", f"{device}:{code}")
        return {"received": True}
    finally:
        uploading -= 1
        Path(temp).unlink(missing_ok=True)


@app.delete("/recordings/{code}", status_code=204)
def delete(code: str, request: Request):
    limit(request, "delete")
    if not CODE.fullmatch(code) or code not in codes("received.txt"):
        raise HTTPException(404, "We have no recording with this code.")
    (folder() / f"{code}.zip").unlink(missing_ok=True)
    left = [line for line in codes("devices.txt") if not line.endswith(f":{code}")]     # we forget the device too, so it may send again
    temp = DATA / ".devices"
    temp.write_text("".join(f"{line}\n" for line in left))
    os.replace(temp, DATA / "devices.txt")
    add_code("deleted.txt", code)          # fetch.py then deletes the owner's copy too


@app.get("/health")
def health():
    return {"ok": True}
