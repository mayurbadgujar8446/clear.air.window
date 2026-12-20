"""Prepare a release without AWS credentials. Only use signed URLs from the target stack."""
import argparse
import base64
import getpass
import hashlib
import json
from pathlib import Path
import secrets
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

from backend.credentials import key_path, transform
from server import api_key

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "release" / "clear-air-window.zip"
BACKEND = ["credentials.py", "demo.py", "grounds.json", "nearby.py", "openaq_client.py",
           "places.py", "recommendation.py"]


def package():
    ARCHIVE.parent.mkdir(exist_ok=True)
    paths = ["server.py", "aws_handler.py"] + ["backend/" + f for f in BACKEND]
    paths += ["dist/index.html", "dist/wind.svg", "dist/oval.svg"]
    paths += sorted("dist/assets/" + f.name for f in (ROOT / "dist/assets").iterdir()
                    if f.suffix in (".css", ".js", ".woff2"))
    with ZipFile(ARCHIVE, "w") as bundle:
        for name in paths:
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED)
    return hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()


def password(create=False):
    path = key_path().with_name("demo-passcode.dpapi")
    if create and not path.exists():
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as file:
            file.write(transform(secrets.token_urlsafe(18).encode(), True))
    return transform(path.read_bytes(), False).decode()


def runtime_config():
    key = api_key()
    if not key:
        raise SystemExit("Configure the OpenAQ key before deploying.")
    digest = hashlib.sha256(("team:" + password(create=True)).encode()).hexdigest()
    return json.dumps({"openaq": key, "passwordHash": digest}).encode()


def upload(bucket, region):
    # Never put the URLs, OpenAQ key or HTTP password on the command line.
    sha = package()
    for obj, payload in [("releases/" + sha + ".zip", ARCHIVE.read_bytes()),
                         ("private/settings.json", runtime_config())]:
        url = getpass.getpass("Signed PUT URL for " + obj + ": ").strip()
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.hostname not in
                {f"{bucket}.s3.{region}.amazonaws.com", f"{bucket}.s3.amazonaws.com"}
                or parsed.path != "/" + obj or "X-Amz-Signature=" not in parsed.query):
            raise SystemExit("URL does not match the expected S3 object.")
        try:
            with urlopen(Request(url, data=payload, method="PUT"), timeout=30) as response:
                print(obj, response.status)
        except OSError:
            raise SystemExit("S3 upload failed. Check the bucket region and URL expiry.") from None


def verify(url, region):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname.endswith(f".execute-api.{region}.amazonaws.com"):
        raise SystemExit("Expected the API Gateway HTTPS URL.")
    try:
        with urlopen(url, timeout=10):
            raise SystemExit("Anonymous access was not blocked.")
    except HTTPError as exc:
        exc.close()
        if exc.code != 401:
            raise
    auth = "Basic " + base64.b64encode(("team:" + password()).encode()).decode()
    for path, payload in [("/", None), ("/api/grounds", None),
                          ("/api/nearby", dict(name="Pune", latitude=18.52137,
                                                longitude=73.85451, radius=5))]:
        req = Request(url.rstrip("/") + path, json.dumps(payload).encode() if payload else None,
                      headers={"Authorization": auth, "Content-Type": "application/json"})
        with urlopen(req, timeout=35) as response:
            data = response.read()
            if path == "/":
                if b"Clear Air Window" not in data:
                    raise SystemExit("Unexpected dashboard document.")
            else:
                result = json.loads(data)
                if not result["grounds"] or result.get("warnings"):
                    raise SystemExit("Inspect the ground and provider responses.")
            print(path, response.status)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["package", "upload", "verify", "passcode"])
    cli.add_argument("--region", default="ap-southeast-2")
    cli.add_argument("--bucket")
    cli.add_argument("--url")
    args = cli.parse_args()
    if args.action == "package":
        print(package())
    elif args.action == "upload" and args.bucket:
        upload(args.bucket, args.region)
    elif args.action == "verify" and args.url:
        verify(args.url, args.region)
    elif args.action == "passcode":
        print(password())
    else:
        cli.error("Specify the target --bucket or --url.")
