#!/usr/bin/env python3
"""PhotoElka server: static index.html + balls sync API (stdlib only).

GET    /api/balls          -> [{"id","name","color","photo","ts"}, ...]
POST   /api/balls          -> add a ball (JSON), deduped by id, cap 50
DELETE /api/balls/<id>     -> remove a ball
GET    /api/health         -> {"ok": true, "count": N}
Anything else serves static files from this directory.
"""
import json
import os
import re
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "balls.json")
MAX_BALLS = 60
MAX_PHOTO = 1_500_000  # chars of dataURL (~1.1 MB binary)
PORT = int(os.environ.get("PORT", "8080"))
HOST = os.environ.get("HOST", "0.0.0.0")

lock = threading.Lock()
balls = []
version = 0


def load():
    global balls
    try:
        with open(DATA, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            balls = [b for b in data if isinstance(b, dict) and b.get("id")]
    except FileNotFoundError:
        balls = []
    except Exception:
        balls = []


def save():
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(balls, f, ensure_ascii=False)
    os.replace(tmp, DATA)


def clean(item):
    if not isinstance(item, dict):
        return None
    bid = str(item.get("id") or "")[:64]
    name = str(item.get("name") or "").strip()[:24]
    color = str(item.get("color") or "#E63946")[:16]
    photo = str(item.get("photo") or "")
    try:
        ts = int(item.get("ts") or time.time() * 1000)
    except Exception:
        ts = int(time.time() * 1000)
    if not bid or not name or not photo.startswith("data:image/"):
        return None
    if len(photo) > MAX_PHOTO:
        return None
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        color = "#E63946"
    return {"id": bid, "name": name, "color": color, "photo": photo, "ts": ts}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/balls":
            with lock:
                self._json(list(balls))
            return
        if path == "/api/health":
            with lock:
                self._json({"ok": True, "count": len(balls), "version": version})
            return
        if path in ("/self", "/add"):
            body = (b"<!doctype html><meta charset=utf-8><title>PhotoElka</title>"
                    b"<script>location.replace('/#self')</script>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        if path != "/api/balls":
            self._json({"error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        if length <= 0 or length > MAX_PHOTO + 4096:
            self._json({"error": "bad size"}, 413)
            return
        try:
            item = clean(json.loads(self.rfile.read(length).decode("utf-8")))
        except Exception:
            item = None
        if not item:
            self._json({"error": "bad ball"}, 400)
            return
        with lock:
            if not any(b["id"] == item["id"] for b in balls):
                balls.append(item)
                balls.sort(key=lambda b: b["ts"])
                del balls[:-MAX_BALLS]
                save()
                globals().__setitem__("version", version + 1)
            self._json({"ok": True, "id": item["id"]})
        return

    def do_DELETE(self):
        path = self.path.split("?")[0]
        m = re.fullmatch(r"/api/balls/([\w-]+)", path)
        if not m:
            self._json({"error": "not found"}, 404)
            return
        bid = m.group(1)
        with lock:
            before = len(balls)
            balls[:] = [b for b in balls if b["id"] != bid]
            if len(balls) != before:
                save()
                globals().__setitem__("version", version + 1)
            self._json({"ok": True, "removed": before - len(balls)})
        return


if __name__ == "__main__":
    load()
    print(f"PhotoElka on http://{HOST}:{PORT} balls={len(balls)}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
