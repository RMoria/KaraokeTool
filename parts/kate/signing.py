"""v1.0.342: the files of the site signed by this computer, so that the
server can put a new version in by itself.

The owner, 28 December: "Zorg ervoor dat ik niet voor iedere Kate update
opnieuw iets moet doen op de server". What a server puts in its web folder
by itself has to be ours: the program signs it with a key that is only here
(kept by Windows), the server has the other half (in the script the owner
runs once) and asks ``openssl`` whether it fits. Neither who can write on
the storage nor who gets into the web site can put code there.

RSA of 2048 bits with SHA-256 (PKCS #1 v1.5) with the big numbers of the
standard library: nothing to install.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
from pathlib import Path

from modules import secret_box

BITS = 2048
FILE = "kate_signing.json"
_E = 65537
#: What stands before a SHA-256 sum in such a signature (RFC 8017, 9.2).
_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")
#: "This is an RSA key" (RFC 8017, A.1).
_RSA = bytes.fromhex("300d06092a864886f70d0101010500")


def _prime(bits: int) -> int:
    small = [n for n in range(3, 2000, 2)
             if all(n % m for m in range(3, int(n ** 0.5) + 1, 2))]
    while True:
        n = secrets.randbits(bits) | (3 << (bits - 2)) | 1
        if any(n % p == 0 for p in small) or (n - 1) % _E == 0:
            continue
        odd, twos = n - 1, 0
        while odd % 2 == 0:
            odd, twos = odd // 2, twos + 1
        for _ in range(40):                 # Miller and Rabin
            x = pow(secrets.randbelow(n - 3) + 2, odd, n)
            if x in (1, n - 1):
                continue
            for _ in range(twos - 1):
                x = x * x % n
                if x == n - 1:
                    break
            else:
                break
        else:
            return n


def _new() -> tuple[int, int]:
    while True:
        p, q = _prime(BITS // 2), _prime(BITS // 2)
        n = p * q
        if p != q and n.bit_length() == BITS:
            return n, pow(_E, -1, (p - 1) * (q - 1))


def _der(kind: int, data: bytes) -> bytes:
    size = len(data)
    length = bytes([size]) if size < 128 else (
        lambda raw: bytes([128 | len(raw)]) + raw)(
        size.to_bytes((size.bit_length() + 7) // 8, "big"))
    return bytes([kind]) + length + data


def _number(value: int) -> bytes:
    return _der(2, value.to_bytes(value.bit_length() // 8 + 1, "big"))


def _public(n: int) -> str:
    key = _der(0x30, _number(n) + _number(_E))
    text = base64.b64encode(_der(0x30, _RSA + _der(3, b"\0" + key))).decode()
    lines = [text[at:at + 64] for at in range(0, len(text), 64)]
    return "\n".join(["-----BEGIN PUBLIC KEY-----", *lines,
                      "-----END PUBLIC KEY-----"]) + "\n"


def pair(config_dir: Path) -> tuple[int, int]:
    """``(n, d)`` of this computer, made once."""
    path = Path(config_dir) / FILE
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        return int(found["n"], 16), int(
            secret_box.unprotect(found["d"]) or "", 16)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    n, d = _new()
    spare = path.with_name(path.name + ".tmp")
    spare.write_text(json.dumps({
        "n": format(n, "x"), "d": secret_box.protect(format(d, "x"))}),
        encoding="utf-8")
    spare.replace(path)
    return n, d


def public_pem(config_dir: Path) -> str:
    """The half the server gets."""
    return _public(pair(config_dir)[0])


def sign(config_dir: Path, data: bytes) -> bytes:
    n, d = pair(config_dir)
    size = BITS // 8
    tail = b"\0" + _SHA256 + hashlib.sha256(data).digest()
    block = b"\0\1" + b"\xff" * (size - len(tail) - 2) + tail
    return pow(int.from_bytes(block, "big"), d, n).to_bytes(size, "big")
