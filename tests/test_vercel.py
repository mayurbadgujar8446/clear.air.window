from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json
import unittest
from unittest.mock import patch

import api.index as vercel_api


class VercelAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), vercel_api.handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)

    def request(self, path, method="GET", body=None, headers=None):
        req_headers = dict(headers or {})
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        req = Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=req_headers, method=method)
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, dict(resp.headers), json.loads(resp.read())
        except HTTPError as exc:
            raw = exc.read()
            exc.close()
            return exc.code, dict(exc.headers), json.loads(raw)

    def test_resolve_route(self):
        self.assertEqual(vercel_api.resolve_route("/api/grounds"), "/api/grounds")
        self.assertEqual(vercel_api.resolve_route("/api/dashboard?foo=1"), "/api/dashboard")
        self.assertEqual(vercel_api.resolve_route("/api/index?route=nearby"), "/api/nearby")
        self.assertEqual(vercel_api.resolve_route("/api/index?route=grounds&x=1"), "/api/grounds")
        self.assertEqual(vercel_api.resolve_route("/api/index"), "/api/index")

    def test_get_grounds_and_rewrite(self):
        status, headers, data = self.request("/api/grounds")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertIn("grounds", data)
        status2, _, data2 = self.request("/api/index?route=grounds")
        self.assertEqual(status2, 200)
        self.assertEqual(data2, data)

    @patch("api.index.server.dashboard", return_value={"campus": "Pune", "grounds": [], "demo": True})
    def test_get_dashboard(self, mock_dashboard):
        status, _, data = self.request("/api/index?route=dashboard")
        self.assertEqual(status, 200)
        self.assertTrue(data["demo"])
        mock_dashboard.assert_called_once_with()

    def test_unknown_routes_return_404_json(self):
        self.assertEqual(self.request("/api/missing")[0], 404)
        self.assertEqual(self.request("/api/missing", method="POST", body={})[0], 404)

    @patch("api.index.server.handle_post", return_value={"grounds": []})
    @patch("api.index.server.api_key", return_value="test-key")
    def test_post_nearby_via_rewrite_and_forwarded_headers(self, mock_key, mock_post):
        payload = {"name": "Pune", "latitude": 18.52, "longitude": 73.85, "radius": 5}
        headers = {
            "X-Forwarded-Host": "clearairwindow.vercel.app",
            "X-Forwarded-Proto": "https",
            "Origin": "https://clearairwindow.vercel.app",
        }
        status, _, data = self.request("/api/index?route=nearby", method="POST", body=payload, headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(data, {"grounds": []})
        mock_post.assert_called_once_with("/api/nearby", payload, "test-key")

    def test_post_validation(self):
        status, _, _ = self.request(
            "/api/nearby",
            method="POST",
            body={"query": "Pune"},
            headers={"Origin": "https://evil.example", "X-Forwarded-Host": "clearairwindow.vercel.app", "X-Forwarded-Proto": "https"},
        )
        self.assertEqual(status, 403)
        status, _, _ = self.request(
            "/api/search",
            method="POST",
            body=b'{"query":"Pune"}',
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(status, 415)
        status, _, _ = self.request(
            "/api/search",
            method="POST",
            body=b"x" * 2049,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 413)
        status, _, _ = self.request(
            "/api/search",
            method="POST",
            body=b"{not-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)

    def test_vercel_config_valid(self):
        config = json.loads((Path(__file__).resolve().parent.parent / "vercel.json").read_text(encoding="utf-8"))
        self.assertEqual(config["outputDirectory"], "dist")
        self.assertIn("api/index.py", config["functions"])
        self.assertEqual(config["rewrites"][0]["source"], "/api/:route")
        self.assertEqual(config["rewrites"][0]["destination"], "/api/index?route=:route")
