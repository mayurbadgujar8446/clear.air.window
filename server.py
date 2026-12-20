"""Local dashboard server. Only the compiled frontend is exposed over HTTP."""
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
import json
import os

from backend import demo
from backend.credentials import saved_key
from backend.places import point, search
from backend.nearby import find_nearby
from backend.openaq_client import OpenAQ, ServiceError
from backend.recommendation import compare, profile

ROOT = Path(__file__).resolve().parent
lock = Lock()
cache = {}


def api_key():
    if os.getenv("OPENAQ_API_KEY"):
        return os.environ["OPENAQ_API_KEY"].strip()
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENAQ_API_KEY":
                return value.strip().strip('"').strip("'")
    return saved_key()


def presets():
    return json.loads((ROOT / "backend/grounds.json").read_text(encoding="utf-8-sig"))


def dashboard(config=None, *, key=None):
    config = config or presets()
    grounds = config["grounds"]
    if key is None:
        key = api_key()
    now = datetime.now(timezone.utc)
    source = OpenAQ(key) if key else demo
    # Cache source observations, then recompute age for each page load.
    identity = (key, tuple((g["latitude"], g["longitude"]) for g in grounds))
    entry = cache.get(identity)
    if not entry or monotonic() >= entry["until"]:
        stations = list(source.stations(grounds, now))
        if len(cache) >= 24:
            cache.pop(next(iter(cache)))
        entry = cache[identity] = dict(until=monotonic()+300, stations=stations,
                                      checked=now.isoformat(), profiles={})
    results = compare(grounds, entry["stations"], now)
    for ground in results:
        sensor = ground.get("sensor")
        if sensor is None:
            continue
        if sensor not in entry["profiles"]:
            try:
                entry["profiles"][sensor] = profile(source.history(sensor, now), now)
            except ServiceError:
                ground["historyError"] = True
                continue
        ground["profile"] = entry["profiles"][sensor]
    return dict(campus=config["campus"], grounds=results, demo=not key,
                checked=entry["checked"], now=now.isoformat())


def handle_post(path, data, key):
    if path == "/api/search":
        query = data["query"]
        if not isinstance(query, str) or not 2 <= len(query.strip()) <= 160:
            raise ValueError()
        return {"places": search(query.strip())}
    place = point(data)
    if path == "/api/nearby":
        radius = data.get("radius", 15)
        if type(radius) is not int or radius not in (5, 15, 25):
            raise ValueError()
        return find_nearby(place, radius, key)
    if path == "/api/place":
        with lock:
            return dashboard({"campus": "Selected place", "grounds": [place]}, key=key)
    raise ValueError()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "dist"), **kwargs)

    def do_GET(self):
        if self.path == "/api/grounds":
            return self.respond(200, presets())
        if urlsplit(self.path).path != "/api/dashboard":
            return super().do_GET()
        self.load_dashboard()

    def do_POST(self):
        if self.path not in ("/api/place", "/api/search", "/api/nearby"):
            return self.send_error(404)
        host = self.headers.get("Host")
        if (host not in ("127.0.0.1:8765", "localhost:8765")
                or self.headers.get("Origin", "http://" + host) != "http://" + host
                or self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            return self.respond(200, handle_post(self.path, data, api_key()))
        except (KeyError, ValueError, TypeError):
            return self.respond(400, {"error": "Check your place name or coordinates."})
        except ServiceError as exc:
            return self.respond(502, {"error": str(exc)})

    def load_dashboard(self, config=None):
        status = 200
        try:
            with lock:
                payload = dashboard(config)
        except ServiceError as exc:
            status, payload = 502, {"error": str(exc)}
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            status, payload = 500, {"error": "Check backend/grounds.json and the station data."}
        self.respond(status, payload)

    def respond(self, status, payload):
        body = json.dumps(payload, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("Clear Air Window at http://127.0.0.1:8765", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
