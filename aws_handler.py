"""API Gateway HTTP API v2 adapter for the Clear Air Window demo."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import time

from server import dashboard, handle_post, presets, ServiceError

WEB = Path(__file__).parent / "dist"
TYPES = {".html": "text/html; charset=utf-8", ".svg": "image/svg+xml",
         ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2"}
ASSETS = {"/" + f.relative_to(WEB).as_posix(): f for f in WEB.rglob("*")
          if f.is_file() and f.suffix in TYPES}
HEADERS = {"cache-control": "private, no-store", "x-content-type-options": "nosniff",
           "referrer-policy": "strict-origin-when-cross-origin",
           "permissions-policy": "geolocation=(self), camera=(), microphone=()",
           "content-security-policy": "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"}
_cached = None


def settings():
    global _cached
    if _cached is None or _cached[0] <= time.monotonic():
        import boto3
        response = boto3.client("s3").get_object(
            Bucket=os.environ["SETTINGS_BUCKET"], Key="private/settings.json")
        with response["Body"] as body:
            data = json.load(body)
        if not data.get("openaq") or not data.get("passwordHash"):
            raise ValueError("Missing configuration")
        _cached = (time.monotonic() + 60, data)
    return _cached[1]


def authorized(header, digest):
    try:
        scheme, token = header.split(" ", 1)
        decoded = base64.b64decode(token, validate=True)
        return (scheme.lower() == "basic"
                and hmac.compare_digest(hashlib.sha256(decoded).hexdigest(), digest))
    except (ValueError, TypeError):
        return False


def response(status, data, **headers):
    return {"statusCode": status, "body": json.dumps(data, allow_nan=False),
            "headers": {**HEADERS, "content-type": "application/json", **headers}}


def serve(event, config):
    headers = event.get("headers", {})
    if not authorized(headers.get("authorization", ""), config["passwordHash"]):
        return response(401, {"error": "Sign in to Clear Air Window."},
                        **{"www-authenticate": 'Basic realm="Clear Air Window"'})
    method = event["requestContext"]["http"]["method"]
    path = event["rawPath"]
    if method == "GET":
        if path == "/api/grounds":
            return response(200, presets())
        if path == "/api/dashboard":
            return response(200, dashboard(key=config["openaq"]))
        asset = ASSETS.get("/index.html" if path == "/" else path)
        if asset:
            return {"statusCode": 200, "isBase64Encoded": True,
                    "headers": {**HEADERS, "content-type": TYPES[asset.suffix]},
                    "body": base64.b64encode(asset.read_bytes()).decode("ascii")}
    if method == "POST" and path in ("/api/search", "/api/place", "/api/nearby"):
        host = event["requestContext"]["domainName"]
        if headers.get("origin", "https://" + host) != "https://" + host:
            return response(403, {"error": "Invalid origin."})
        if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return response(415, {"error": "Use a JSON request."})
        try:
            raw = event.get("body") or ""
            body = base64.b64decode(raw, validate=True) if event.get("isBase64Encoded") else raw.encode()
            if len(body) > 2048:
                return response(413, {"error": "Request too large."})
            return response(200, handle_post(path, json.loads(body), config["openaq"]))
        except (KeyError, TypeError, ValueError, RecursionError):
            return response(400, {"error": "Check the search or coordinates."})
    return response(404, {"error": "Not found."})


def handler(event, context):
    try:
        return serve(event, settings())
    except ServiceError as exc:
        return response(502, {"error": str(exc)})
    except Exception as exc:
        # The request contains coordinates and HTTP credentials. Never log it.
        print("Request failed", type(exc).__name__)
        return response(503, {"error": "Service temporarily unavailable. Please retry."})
