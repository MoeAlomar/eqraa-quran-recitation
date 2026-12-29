"""Open Eqraa on this computer only.

    python app/serve.py        then open http://localhost:8765

It can only hand out files. It has no way to receive one. It needs the model and browser_check's `npm install`.
"""
import sys
import webbrowser
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "browser_check"))
from serve import PORT, Handler, check_model  # noqa: E402

ELSEWHERE = {"/engine.js": ROOT / "browser_check/engine.js", "/recorder.js": ROOT / "swap_test/recorder.js"}
FOLDERS = {"/fonts/": ROOT / "fast_test/fonts"}


class App(Handler):
    def translate_path(self, path):
        path = path.split("?")[0]
        if path in ELSEWHERE:
            return str(ELSEWHERE[path])
        for start, folder in FOLDERS.items():
            if path.startswith(start):
                return str(folder / Path(path).name)
        if path.startswith("/node_modules/"):
            self.directory = str(ROOT / "browser_check")
        return super().translate_path(path)


if __name__ == "__main__":
    check_model()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), partial(App, directory=str(HERE)))
    print(f"http://localhost:{PORT}  (Ctrl+C to stop)", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(f"http://localhost:{PORT}")
    server.serve_forever()
