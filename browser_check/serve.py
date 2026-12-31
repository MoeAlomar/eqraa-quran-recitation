"""Show the browser check on this computer only.

    python browser_check/serve.py        then open http://localhost:8765

It can only hand out files. It has no way to receive one.
"""
import hashlib
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent / "models/muaalem-fastconformer-base-v1"
WEIGHTS = "882353de75defb2fd9c28f671497da848ebd8bc0f124aa1639a09f489bca9677"
PORT = 8765
RUNTIME = "2.6.0"                            # the version of LiteRT.js. It is in its address, so a new version is never mixed with an old one


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.startswith("/model/"):       # the model lives outside this folder
            return str(MODEL / Path(path.split("?")[0]).name)
        if path.startswith(f"/litertjs-{RUNTIME}/"):
            self.directory = str(HERE)
            path = path.replace(f"/litertjs-{RUNTIME}/", "/node_modules/@litertjs/", 1)
        return super().translate_path(path)

    def end_headers(self):
        # Browsers allow several threads only on pages that send these two headers.
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        # A version of the runtime never changes, so the browser may keep it. The page may change.
        kept = self.path.startswith(f"/litertjs-{RUNTIME}/") and Path(self.translate_path(self.path)).is_file()
        keep = "max-age=31536000, immutable" if kept else "no-cache"
        self.send_header("Cache-Control", keep)
        super().end_headers()


Handler.extensions_map = {**Handler.extensions_map, ".js": "text/javascript", ".wasm": "application/wasm",
                          "": "text/plain; charset=utf-8"}

def check_model():
    if hashlib.sha256((MODEL / "fastconformer_streaming_int8.tflite").read_bytes()).hexdigest() != WEIGHTS:
        raise SystemExit("The model file is not the version we pinned.")
    installed = HERE / "node_modules/@litertjs/core/package.json"
    if not installed.exists() or json.loads(installed.read_text())["version"] != RUNTIME:
        raise SystemExit("Run `npm install` in browser_check first.")


if __name__ == "__main__":
    check_model()
    print(f"http://localhost:{PORT}  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), partial(Handler, directory=str(HERE))).serve_forever()
