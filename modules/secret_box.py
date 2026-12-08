"""v1.0.224: keeping a password safe (the owner, 4 December: his Microsoft
password had to change after suspicious activity - "Zorg dat er in
instellingen een veilige plek komt waar ik usernaam en wachtwoord kan
invullen").

* :func:`protect` / :func:`unprotect` - on Windows the data protection of
  Windows itself (DPAPI, ``CryptProtectData``): only this user on this
  computer can read it back. Elsewhere (the tests) the text is only
  encoded, marked so (``plain:``).
* :func:`seal` / :func:`unseal` - a text for one helper, readable only
  with that helper's own key of the web site: SHA-256 in counter mode as
  the key stream and an HMAC-SHA-256 over all of it (nothing outside the
  standard library). What goes through the queue or the web site is never
  the password itself.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import sys

_PLAIN = "plain:"
_DPAPI = "dpapi:"


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    given = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    call = crypt32.CryptProtectData if protect else \
        crypt32.CryptUnprotectData
    if not call(ctypes.byref(given), None, None, None, None, 0x1,
                ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def protect(text: str) -> str:
    data = str(text).encode("utf-8")
    if sys.platform.startswith("win"):
        return _DPAPI + base64.b64encode(_dpapi(data, True)).decode("ascii")
    return _PLAIN + base64.b64encode(data).decode("ascii")


def unprotect(stored: str) -> str | None:
    stored = str(stored or "")
    try:
        if stored.startswith(_DPAPI) and sys.platform.startswith("win"):
            return _dpapi(base64.b64decode(stored[len(_DPAPI):]),
                          False).decode("utf-8")
        if stored.startswith(_PLAIN):
            return base64.b64decode(stored[len(_PLAIN):]).decode("utf-8")
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return None


def _stream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(key + nonce + counter.to_bytes(8, "big"))\
            .digest()
        counter += 1
    return bytes(out[:length])


def _keys(secret: str) -> tuple[bytes, bytes]:
    base = hashlib.sha256(("kt-seal|" + str(secret)).encode("utf-8"))\
        .digest()
    return hashlib.sha256(base + b"enc").digest(), \
        hashlib.sha256(base + b"mac").digest()


def seal(secret: str, text: str) -> str:
    """``text`` for whoever has ``secret`` only."""
    enc, mac = _keys(secret)
    nonce = os.urandom(16)
    data = str(text).encode("utf-8")
    body = bytes(a ^ b for a, b in zip(data, _stream(enc, nonce, len(data))))
    tag = hmac.new(mac, nonce + body, hashlib.sha256).digest()
    return base64.b64encode(nonce + tag + body).decode("ascii")


def unseal(secret: str, sealed: str) -> str | None:
    """The text, or ``None`` (another key, or changed on its way)."""
    try:
        raw = base64.b64decode(str(sealed))
    except ValueError:
        return None
    if len(raw) < 48:
        return None
    nonce, tag, body = raw[:16], raw[16:48], raw[48:]
    enc, mac = _keys(secret)
    if not hmac.compare_digest(tag, hmac.new(mac, nonce + body,
                                             hashlib.sha256).digest()):
        return None
    try:
        return bytes(a ^ b for a, b in zip(
            body, _stream(enc, nonce, len(body)))).decode("utf-8")
    except UnicodeDecodeError:
        return None
