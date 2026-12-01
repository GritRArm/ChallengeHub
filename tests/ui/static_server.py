"""Tiny static server for UI tests: serves static/ at /static/, maps every other path (SPA routes) to index.html.

In production the hub does the same (hub/app.py). Used by preview_shots.py and test_ui_smoke.py.
"""
import contextlib
import functools
import http.server
import mimetypes
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "static"


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/static/"):
            f = (STATIC / path[len("/static/"):]).resolve()
            if STATIC.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
        else:
            f = STATIC / "index.html"
        ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
        if f.suffix == ".woff2":
            ctype = "font/woff2"
        self._send(200, f.read_bytes(), ctype, immutable="/assets/" in path)

    def _send(self, code, body, ctype, immutable=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text/", "application/json", "application/javascript")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if immutable else "no-cache")
        self.end_headers()
        self.wfile.write(body)


@contextlib.contextmanager
def serve():
    """Yield the base URL of a server running in a background thread."""
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
