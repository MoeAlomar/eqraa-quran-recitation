"""Step 2: hear the clips and write down what was said. Opens a page on this computer only.

    python dataset/listen_page.py        then open http://localhost:8770

Test voices come first, and every one of their clips is heard. The page never says what the model heard, nor whether a clip
is a test clip. For a training voice it underlines the words to listen to closely.
"""
import json
import sys
import webbrowser
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from clips import CLIP, CODE, CONSONANTS, HOME, LONG, ROOT, ayat, load, needs_a_person, parts, save, voices

PORT, LOCK = 8770, Lock()
FONTS = ROOT / "fast_test/fonts"
HEAVY = {"heavy", "light", "unsure"}


def letters(ayah):
    """[{word, letter, vowel, double}] for each consonant that is listened for."""
    from follow import written
    _, word = written(ayah["text"], ayah["sounds"])
    found = parts(ayah["sounds"])[1:]
    if len(found) != len(word):
        raise ValueError(f"{ayah['id']}: the letters don't line up")
    return [{"word": w, "letter": run[0], "vowel": next((x for x in rest if x in LONG), ""), "double": len(run.replace(" ", "")) > 1}
            for w, (run, rest) in zip(word, found)]


def queue(home, mode):
    """[(folder, clip, has a label already)], test voices first."""
    out = []
    for folder in voices(home):
        group, heard, labels = load(folder / "about.json")["group"], load(folder / "heard.json"), load(folder / "labels.json")
        for clip, h in heard.items():
            label = labels.get(clip, {})
            if mode == "words" and needs_a_person(group, folder.name, clip, h):
                out.append((group != "test", folder, clip, "verdict" in label))
            elif mode == "ra" and label.get("verdict") != "unclear" and h["sound"] != ["silent"] and "ر" in KNOWN[CLIP.fullmatch(clip)[1]]["sounds"]:
                out.append((group != "test", folder, clip, "ra" in label))
    return [x[1:] for x in sorted(out, key=lambda x: (x[0], x[1].name, x[2]))]


KNOWN = ayat()


def show(home, mode, at):
    """What the page needs for one clip. Nothing in it tells whether this is a test voice."""
    todo = queue(home, mode)
    if at is None:
        at = next((n for n, x in enumerate(todo) if not x[2]), len(todo))
    if not 0 <= at < len(todo):
        return {"at": len(todo), "of": len(todo), "done": sum(x[2] for x in todo)}
    folder, clip, _ = todo[at]
    ayah, heard = KNOWN[CLIP.fullmatch(clip)[1]], load(folder / "heard.json")[clip]
    test = load(folder / "about.json")["group"] == "test"
    return {"at": at, "of": len(todo), "done": sum(x[2] for x in todo), "voice": folder.name, "clip": clip, "text": ayah["text"],
            "ayah": f"{ayah['sura']}:{ayah['aya']}", "letters": letters(ayah), "look": [] if test else heard.get("words", []),
            "label": load(folder / "labels.json").get(clip, {})}


def check(got, count, words):
    """Accept only a label that this page can make."""
    by = got.get("by")
    if not isinstance(by, str) or not 1 <= len(by.strip()) <= 40:
        raise ValueError("Who is listening?")
    places = {str(k) for k in range(count)}
    if "ra" in got:
        if not isinstance(got["ra"], dict) or not set(got["ra"]) <= places or not set(got["ra"].values()) <= HEAVY:
            raise ValueError("Not a label for ر")
        return {"ra": got["ra"], "ra_by": by.strip()}
    changes, other = got.get("changes", {}), got.get("other", [])
    if got.get("verdict") not in ("right", "wrong", "unclear") or not isinstance(changes, dict) or not set(changes) <= places:
        raise ValueError("Not a label")
    for c in changes.values():
        if not c or not set(c) <= {"letter", "vowel", "single"} or c.get("letter", "") not in {"", *CONSONANTS} or c.get("vowel", "") not in {"", *LONG}:
            raise ValueError("Not a correction")
    if not isinstance(other, list) or not all(isinstance(w, int) and 0 <= w < words for w in other):
        raise ValueError("Not a word of this ayah")
    if (got["verdict"] == "wrong") != bool(changes or other):
        raise ValueError("Mark what was wrong, or choose another answer")
    return {"verdict": got["verdict"], "changes": changes, "other": other, "by": by.strip()}


class Page(BaseHTTPRequestHandler):
    def __init__(self, home, *args):
        self.home = home
        super().__init__(*args)

    def log_message(self, *args):
        pass

    def send(self, data, kind="application/json", status=200):
        data = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                     ("Content-Security-Policy", "default-src 'self' 'unsafe-inline'")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def ours(self):
        """Another web page open in the same browser must not be able to read or write here."""
        host = f"localhost:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

    def do_GET(self):
        path, _, query = self.path.partition("?")
        steps = path.strip("/").split("/")
        if not self.ours():
            return self.send({"error": "Open http://localhost instead"}, status=403)
        if path == "/":
            return self.send((Path(__file__).parent / "page.html").read_bytes(), "text/html; charset=utf-8")
        if steps[0] == "fonts" and steps[-1] in {f.name for f in FONTS.glob("*.woff2")}:
            return self.send((FONTS / steps[-1]).read_bytes(), "font/woff2")
        if steps[0] == "clip" and len(steps) == 2 and steps[1] in ("words", "ra"):
            return self.send(show(self.home, steps[1], int(query) if query.isdigit() else None))
        if steps[0] == "wav" and len(steps) == 3 and CODE.fullmatch(steps[1]) and CLIP.fullmatch(steps[2]):
            file = self.home / steps[1] / f"{steps[2]}.wav"
            if file.exists():
                return self.send(file.read_bytes(), "audio/wav")
        self.send({"error": "Not here"}, status=404)

    def do_POST(self):
        steps = self.path.strip("/").split("/")
        try:
            if not self.ours() or self.headers.get("Content-Type") != "application/json" or len(steps) != 3 or steps[0] != "label":
                raise ValueError("Not from the page")
            if not CODE.fullmatch(steps[1]) or not CLIP.fullmatch(steps[2]) or not (self.home / steps[1] / f"{steps[2]}.wav").exists():
                raise ValueError("We don't have this clip")
            got = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 20_000)))
            ayah = KNOWN[CLIP.fullmatch(steps[2])[1]]
            label = check(got, len(parts(ayah["sounds"])) - 1, len(ayah["text"].split()))
            with LOCK:
                file = self.home / steps[1] / "labels.json"
                labels = load(file)
                labels[steps[2]] = labels.get(steps[2], {}) | label
                save(file, labels)
            self.send({"saved": True})
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            self.send({"error": str(e)}, status=422)


def server(home=HOME, port=PORT):
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Page, home))


if __name__ == "__main__":
    s = server(Path(sys.argv[sys.argv.index("--home") + 1]) if "--home" in sys.argv else HOME)
    print(f"http://localhost:{PORT}  (Ctrl+C to stop)", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(f"http://localhost:{PORT}")
    s.serve_forever()
