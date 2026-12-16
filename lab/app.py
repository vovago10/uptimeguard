#!/usr/bin/env python3
import json, os, random, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PRODUCTS = [{"id": i, "name": n, "price": p} for i, (n, p) in enumerate(
    [("Ноутбук", 32999), ("Монітор 27\"", 8999), ("Клавіатура", 1499), ("Миша", 699), ("SSD 1 ТБ", 2899),
     ("Роутер", 2199), ("Навушники", 1999), ("Веб-камера", 1299)], 1)]
STARTED = time.time()
DEGRADED = "/run/uglab/degraded"
RAMP = "/run/uglab/ramp"


def ramp_delay() -> float:
    try:
        start, rate = open(RAMP).read().split()
        return max(time.time() - float(start), 0) / 60 * float(rate) / 1000
    except (OSError, ValueError):
        return 0.0


class H(BaseHTTPRequestHandler):
    server_version = "uglab/1.0"

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path.startswith("/api/") and os.path.exists(DEGRADED):
            time.sleep(random.uniform(0.7, 1.2))
        if u.path.startswith("/api/"):
            d = ramp_delay()
            if d: time.sleep(min(d, 9) * random.uniform(0.95, 1.05))
        if u.path == "/api/status":
            return self._send(200, {"status": "ok", "uptime_s": round(time.time() - STARTED)})
        if u.path == "/api/products":
            time.sleep(random.uniform(0.02, 0.12)); return self._send(200, PRODUCTS)
        if u.path == "/api/search":
            time.sleep(random.uniform(0.06, 0.3)); s = (q.get("q") or [""])[0].lower()
            return self._send(200, [p for p in PRODUCTS if s in p["name"].lower()])
        if u.path == "/slow":
            ms = min(int((q.get("ms") or ["1500"])[0]), 10000); time.sleep(ms / 1000)
            return self._send(200, {"slept_ms": ms})
        if u.path == "/error":
            return self._send(500, {"error": "Внутрішня помилка сервера (навмисна, для тесту)"})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); self.rfile.read(n)
        if urlparse(self.path).path == "/api/order":
            time.sleep(random.uniform(0.1, 0.4)); return self._send(201, {"ok": True, "order": random.randint(1000, 9999)})
        return self._send(404, {"error": "not found"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 9000), H).serve_forever()
