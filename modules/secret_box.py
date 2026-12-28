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


# ---------------------------------------------------------------------------
# v1.0.296: sealed for a helper by a key pair of its own
# ---------------------------------------------------------------------------
# The owner, 17 December: EDE-1 got the Hugging Face key and could not
# read it, the Ninkears got nothing (no key of their own at the web site
# the program knows - a helper installed from the web site has the key
# the site gave it). Now every helper makes a key pair once and says the
# open half in its status; the program seals with it (Diffie-Hellman in
# the 2048-bit group of RFC 3526, the standard library's big numbers) and
# only that helper can open it. The private half stays on the helper,
# kept by Windows (:func:`protect`).

#: RFC 3526, group 14 (2048 bits), generator 2.
_P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74"
    "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
    "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
    "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB"
    "9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF695581718"
    "3995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16)
_G = 2
_DH = "dh:"
PAIR_FILE = "seal_key.json"


def _private() -> int:
    import secrets

    return secrets.randbelow(_P - 4) + 2


def _public(private: int) -> str:
    return format(pow(_G, private, _P), "x")


def _shared(public_hex: str, private: int) -> str | None:
    try:
        public = int(str(public_hex), 16)
    except ValueError:
        return None
    if not 2 <= public <= _P - 2:
        return None
    return hashlib.sha256(pow(public, private, _P).to_bytes(256, "big"))\
        .hexdigest()


#: The folder a helper is installed in.
HELPER_FOLDER = "KaraokeToolHelper"


def helper_home(code=None) -> str:
    """v1.0.320 (24 December: every helper had two key pairs - its window
    did not know it belongs to a helper): the helper's own folder, as its
    lanes say it, else from where this code lies; ``""``: no helper."""
    from pathlib import Path

    said = os.environ.get("KT_HELPER_HOME")
    if said:
        return said
    for parent in Path(code or __file__).resolve().parents:
        if parent.name.lower() == HELPER_FOLDER.lower():
            return str(parent)
    return ""


def one_key_place(home) -> str:
    """v1.0.320: on a helper, once: the second key pair (beside the
    helper's folder) goes into it - as its key when it has none, else put
    by as ``seal_key_old.json`` - and the empty folder goes; the lasting
    setting a script made on 24 December goes too. What it did."""
    import shutil
    from pathlib import Path

    home, did = Path(home), []
    base = os.environ.get("LOCALAPPDATA")
    if base:
        beside = Path(base) / "KaraokeTool"
        old, own = beside / PAIR_FILE, home / PAIR_FILE
        try:
            if old.is_file() and home.is_dir():
                target = own if not own.exists() else \
                    home / "seal_key_old.json"
                if not target.exists():
                    shutil.move(str(old), str(target))
                    did.append(target.name)
            if beside.is_dir() and not any(beside.iterdir()):
                beside.rmdir()
                did.append("folder")
        except OSError:
            pass
    if sys.platform.startswith("win"):
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                                winreg.KEY_READ | winreg.KEY_SET_VALUE
                                ) as key:
                if winreg.QueryValueEx(key, "KT_HELPER_HOME")[0]:
                    winreg.DeleteValue(key, "KT_HELPER_HOME")
                    did.append("setting")
        except OSError:
            pass
    return ", ".join(did)


def key_home():
    """Where this computer keeps its pair: the helper's folder, else the
    program's own place."""
    from pathlib import Path

    home = helper_home()
    if home:
        return Path(home)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "KaraokeTool"


def _pair(home=None) -> tuple[int, str] | None:
    """``(private, public)`` of this computer, made once."""
    import json

    path = (home or key_home()) / PAIR_FILE
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        private = int(unprotect(found["private"]) or "", 16)
        return private, _public(private)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    private = _private()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(path.name + ".tmp")
        spare.write_text(json.dumps({"private": protect(format(private, "x"))}),
                         encoding="utf-8")
        spare.replace(path)
    except OSError:
        return None
    return private, _public(private)


def own_public(home=None) -> str:
    """The open half of this computer's pair (``""`` when it cannot be
    kept)."""
    pair = _pair(home)
    return pair[1] if pair else ""


def seal_for(public_hex: str, text: str) -> str | None:
    """``text`` for the computer whose open half this is."""
    private = _private()
    shared = _shared(public_hex, private)
    if shared is None:
        return None
    return f"{_DH}{_public(private)}:{seal(shared, text)}"


def is_for_pair(sealed: str) -> bool:
    return str(sealed).startswith(_DH)


def unseal_own(sealed: str, home=None) -> str | None:
    """What :func:`seal_for` sealed for this computer."""
    if not is_for_pair(sealed):
        return None
    try:
        theirs, rest = str(sealed)[len(_DH):].split(":", 1)
    except ValueError:
        return None
    pair = _pair(home)
    if pair is None:
        return None
    shared = _shared(theirs, pair[0])
    return unseal(shared, rest) if shared else None
