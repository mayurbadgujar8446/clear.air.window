"""Vercel Python serverless function adapter for Clear Air Window."""
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import server
from backend.openaq_client import ServiceError

HEADERS = {
    "Content-Type": "application/json",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
POST_ROUTES = ("/api/place", "/api/search", "/api/nearby")


def resolve_route(raw_path):
    parsed = urlsplit(raw_path)
    if parsed.path.startswith("/api/") and parsed.path != "/api/index":
        return parsed.path.rstrip("/") or parsed.path
    route = parse_qs(parsed.query).get("route", [None])[0]
    if route:
        return "/api/" + route.strip("/")
    return parsed.path


def origin_allowed(headers):
    origin = headers.get("Origin")
    if not origin:
        return True
    host = (headers.get("X-Forwarded-Host") or headers.get("Host") or "").split(",")[0].strip()
    if not host:
        return False
    proto = (
        headers.get("X-Forwarded-Proto")
        or ("http" if host.startswith(("127.0.0.1", "localhost")) else "https")
    ).split(",")[0].strip()
    return origin == f"{proto}://{host}"


class handler(BaseHTTPRequestHandler):
    def respond(self, status, payload):
        body = json.dumps(payload, allow_nan=False).encode("utf-8")
        self.send_response(status)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = resolve_route(self.path)
        if route == "/api/grounds":
            try:
                return self.respond(200, server.presets())
            except (OSError, ValueError, KeyError, TypeError):
                return self.respond(500, {"error": "Could not load starting grounds."})
        if route == "/api/dashboard":
            try:
                with server.lock:
                    payload = server.dashboard()
                return self.respond(200, payload)
            except ServiceError as exc:
                return self.respond(502, {"error": str(exc)})
            except (OSError, KeyError, ValueError, TypeError, AttributeError):
                return self.respond(500, {"error": "Could not load dashboard data."})
        return self.respond(404, {"error": "Not found."})

    def do_POST(self):
        route = resolve_route(self.path)
        if route not in POST_ROUTES:
            return self.respond(404, {"error": "Not found."})
        if not origin_allowed(self.headers):
            return self.respond(403, {"error": "Invalid origin."})
        if self.headers.get_content_type() != "application/json":
            return self.respond(415, {"error": "Use a JSON request."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.respond(400, {"error": "Invalid request size."})
        if size > 2048:
            return self.respond(413, {"error": "Request too large."})
        if size <= 0:
            return self.respond(400, {"error": "Check your place name or coordinates."})
        try:
            data = json.loads(self.rfile.read(size))
            return self.respond(200, server.handle_post(route, data, server.api_key()))
        except (KeyError, ValueError, TypeError, RecursionError):
            return self.respond(400, {"error": "Check your place name or coordinates."})
        except ServiceError as exc:
            return self.respond(502, {"error": str(exc)})
