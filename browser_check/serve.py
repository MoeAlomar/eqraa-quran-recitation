"""Show the browser check on this computer only.

    python browser_check/serve.py        then open http://localhost:8765

It can only hand out files. It has no way to receive one.
"""
import hashlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent / "models/muaalem-fastconformer-base-v1"
WEIGHTS = "882353de75defb2fd9c28f671497da848ebd8bc0f124aa1639a09f489bca9677"
PORT = 8765


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.startswith("/model/"):       # the model lives outside this folder
            return str(MODEL / Path(path.split("?")[0]).name)
        return super().translate_path(path)

    def end_headers(self):
        # Browsers allow several threads only on pages that send these two headers.
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        # The runtime never changes, so the browser may keep it. The page may change.
        keep = "max-age=31536000, immutable" if self.path.startswith("/node_modules/") else "no-cache"
        self.send_header("Cache-Control", keep)
        super().end_headers()


Handler.extensions_map = {**Handler.extensions_map, ".js": "text/javascript", ".wasm": "application/wasm",
                          "": "text/plain; charset=utf-8"}

def check_model():
    if hashlib.sha256((MODEL / "fastconformer_streaming_int8.tflite").read_bytes()).hexdigest() != WEIGHTS:
        raise SystemExit("The model file is not the version we pinned.")


if __name__ == "__main__":
    check_model()
    print(f"http://localhost:{PORT}  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), partial(Handler, directory=str(HERE))).serve_forever()
