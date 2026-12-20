"""Store a local OpenAQ key using the current Windows account's DPAPI."""
import ctypes
import getpass
import os
from pathlib import Path


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def transform(data, protect):
    from ctypes import byref, windll
    source = ctypes.create_string_buffer(data)
    inp = Blob(len(data), ctypes.addressof(source))
    out = Blob()
    crypt = windll.crypt32.CryptProtectData if protect else windll.crypt32.CryptUnprotectData
    if not crypt(byref(inp), None, None, None, None, 1, byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


def key_path():
    return Path(os.environ["LOCALAPPDATA"]) / "ClearAirWindow" / "openaq.dpapi"


def saved_key():
    if os.name != "nt" or not key_path().is_file():
        return ""
    return transform(key_path().read_bytes(), False).decode("ascii")


if __name__ == "__main__":
    if os.name != "nt":
        raise SystemExit("Set OPENAQ_API_KEY in the environment on this platform.")
    key = getpass.getpass("OpenAQ key (hidden): ").strip()
    if not key or not key.isascii() or not key.isprintable():
        raise SystemExit("Enter a valid key.")
    encrypted = transform(key.encode("ascii"), True)
    assert transform(encrypted, False).decode("ascii") == key
    path = key_path()
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(encrypted)
    print("Encrypted key saved for this Windows account.")
