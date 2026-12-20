import base64
import hashlib
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import aws_handler
from deploy_demo import ARCHIVE, package

AUTH = "Basic " + base64.b64encode(b"team:testpass").decode()
CONFIG = {"passwordHash": hashlib.sha256(b"team:testpass").hexdigest(), "openaq": "test-credential"}


def event(path, method="GET", body="", auth=AUTH):
    return dict(rawPath=path, requestContext={"domainName":"demo.example", "http":{"method":method}},
                headers={"authorization":auth, "content-type":"application/json"}, body=body)


class AwsAdapterTests(unittest.TestCase):
    def test_auth_required(self):
        for url in ("/", "/api/dashboard", "/api/nearby", "/api/grounds", "/wind.svg"):
            for auth in ("", "Bearer x", "Basic ???", "Basic dGVhbTph"):
                r = aws_handler.serve(event(url, auth=auth), CONFIG)
                self.assertEqual(r["statusCode"], 401)
                self.assertIn("www-authenticate",r["headers"])
                self.assertNotIn(CONFIG["openaq"],r["body"])

    def test_denies_private_paths(self):
        for path in ("/server.py", "/.env", "/../server.py", "/private/settings.json"):
            self.assertEqual(aws_handler.serve(event(path), CONFIG)["statusCode"], 404)

    def test_post_validation(self):
        ev = event("/api/nearby", "POST", '{"name":"Town","latitude":18,"longitude":73,"radius":6}')
        self.assertEqual(aws_handler.serve(ev, CONFIG)["statusCode"],400)
        ev["headers"]["origin"]="https://wrong.example"
        self.assertEqual(aws_handler.serve(ev, CONFIG)["statusCode"],403)
        self.assertEqual(aws_handler.serve(event("/api/search","POST","x"*2100), CONFIG)["statusCode"],413)

    @patch("server.find_nearby", return_value={"grounds":[]})
    def test_nearby_integration(self, find):
        location = dict(name="Town",latitude=18,longitude=73)
        ev = event("/api/nearby","POST",base64.b64encode(json.dumps(location).encode()).decode())
        ev["isBase64Encoded"] = True
        self.assertEqual(aws_handler.serve(ev, CONFIG)["statusCode"],200)
        find.assert_called_once_with(location, 15, CONFIG["openaq"])

    @patch("aws_handler.settings",side_effect=OSError("private information"))
    def test_unavailable_settings_fail_closed(self, settings):
        result=aws_handler.handler(event("/"),None)
        self.assertEqual(result["statusCode"],503)
        self.assertNotIn("private information", result["body"])

    @unittest.skipUnless((aws_handler.WEB / "index.html").exists(),"Build the frontend first")
    def test_bundle(self):
        sha=package()
        self.assertEqual(sha,package())
        with ZipFile(ARCHIVE) as zipped:
            self.assertIsNone(zipped.testzip())
            self.assertIn("aws_handler.py",zipped.namelist())
            self.assertFalse(any(".env" in n or ".dpapi" in n for n in zipped.namelist()))
            for route in ["/",*aws_handler.ASSETS]:
                r=aws_handler.serve(event(route), CONFIG)
                self.assertEqual(r["statusCode"],200)
                self.assertEqual(base64.b64decode(r["body"]),zipped.read("dist/"+(route[1:] or "index.html")))
