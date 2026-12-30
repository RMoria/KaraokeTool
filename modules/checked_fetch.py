"""v1.0.351: what is fetched is compared with the checksum of its source.

29 December: the file of the 9B language model on Pav had the right size
and other contents. The model answered in bits of words and Chinese for
weeks; its answers became languages in the register. The owner: "Kijk of je
kunt downloaden met hash-check. Dat is sowieso een goed idee".

* :func:`hub_sha` - the SHA-256 Hugging Face gives for a file;
* :func:`sha_of` - that of a file as it stands on the disk;
* :func:`look` - the models of the listeners, fetched by their own library
  (which looks at the size only): one file not looked at before with every
  round that listens. A file that is not whole goes; the library fetches it
  again.

What the source gives no checksum for, or cannot be asked now, is used as
before and looked at the next time.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import urllib.request
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

HUB = "https://huggingface.co"
BLOCK = 4 * 1024 * 1024
#: Small files are texts of settings: a program that cannot read one says so.
LEAST_BYTES = 5 * 1024 * 1024
#: Beside the models of the listeners: what was looked at.
CHECKED = "kt_checked.json"
#: So many files are asked after in one round when the source says nothing.
ASK_MOST = 2
_SHA = re.compile(r"[0-9a-f]{64}")


def sha_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def _listed(repo: str, revision: str, folder: str = "") -> list:
    url = f"{HUB}/api/models/{repo}/tree/{revision}" + \
        (f"/{folder}" if folder else "")
    request = urllib.request.Request(url, headers={
        "User-Agent": "KaraokeTool"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        found = json.loads(answer.read().decode("utf-8"))
    return found if isinstance(found, list) else []


def _file_sha(repo: str, revision: str, name: str, listed=None) -> str:
    """``""``: not known (no network, no checksum)."""
    try:
        rows = (listed or _listed)(repo, revision, name.rpartition("/")[0])
    except (OSError, ValueError):
        return ""
    for row in rows:
        if isinstance(row, dict) and row.get("path") == name:
            sha = str((row.get("lfs") or {}).get("oid") or "")
            return sha if _SHA.fullmatch(sha) else ""
    return ""


def hub_sha(url: str, listed=None) -> str:
    """The SHA-256 of a file on Hugging Face (``.../<owner>/<model>/
    resolve/<revision>/<file>``); ``""`` for another address."""
    found = re.fullmatch(re.escape(HUB) + r"/([^/]+/[^/]+)/resolve/([^/]+)/"
                         r"(.+)", url)
    return _file_sha(*found.groups(), listed=listed) if found else ""


def _files(hub: Path):
    """``(file, model, revision, name)`` of the big files of the models."""
    for folder in sorted(Path(hub).glob("models--*--*")):
        repo = folder.name[len("models--"):].replace("--", "/", 1)
        for snapshot in sorted((folder / "snapshots").glob("*")):
            for path in sorted(snapshot.rglob("*")):
                if path.is_file() and path.stat().st_size >= LEAST_BYTES:
                    yield path, repo, snapshot.name, \
                        path.relative_to(snapshot).as_posix()


def look(hub: Path, listed=None) -> str:
    """One file not looked at before: ``"whole"``, ``"damaged"`` (it is
    away then), ``"unknown"``, or ``""`` when all were looked at."""
    note = Path(hub) / CHECKED
    try:
        known = json.loads(note.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    if not isinstance(known, dict):
        known = {}
    unknown, asked = "", 0
    try:
        for path, repo, revision, name in _files(hub):
            state = path.stat()
            sign = [state.st_size, round(state.st_mtime)]
            key = f"{repo}/{revision}/{name}"
            if known.get(key) == sign:
                continue
            want = _file_sha(repo, revision, name, listed)
            if not want:
                unknown = "unknown"
                asked += 1
                if asked >= ASK_MOST:
                    break
                continue
            if sha_of(path) == want:
                known[key] = sign
                spare = note.with_suffix(".tmp")
                spare.write_text(json.dumps(known), encoding="utf-8")
                spare.replace(note)
                return "whole"
            logger.warning(t("log_model_damaged"), key)
            real = path.resolve()
            path.unlink()
            if real != path:
                real.unlink(missing_ok=True)
            return "damaged"
    except OSError:                     # in use, or going: the next time
        return "unknown"
    return unknown
