"""The work queue over the internet (v1.0.63, B798; a public part since v1.0.255).

The queue of the helpers lives on the laptop (``helper\\kt_work``). When
the laptop is away from the helpers' network - taken along, asleep - the
helpers had nothing to do, and a helper elsewhere could never join. Now a
relay on the owner's web site (``parts/relay/web_relay``, PHP) holds the same
queue once more:

* the program on the laptop puts every waiting round there as well, with
  the files and the code it needs, takes the answers back and keeps both
  queues in step (:class:`Publisher`, once a minute) - from home and from
  anywhere with internet;
* a helper works on the laptop's share as before; when that is gone for
  :data:`SWITCH_S` it goes on through the relay (:class:`RelayQueue`),
  and back to the share after its round when the share is there again;
* a helper installed from the web site works through the relay always,
  and fetches new versions there.

The settings: ``config/relay.json`` in the program (``url``, ``key`` of
the main computer, ``home``: a folder that is only there at home), and
``relay.json`` in the helper's folder (``url``, ``key``, ``always``).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from modules import filesystem, round_order, site_pace, work_queue
from modules.translations import t

logger = logging.getLogger(__name__)

CONFIG = "relay.json"
#: The share gone this long: the helper goes on through the relay.
#: v1.0.156: 15 minutes (was 5): a share on wifi answers late now and
#: then; a lane does not go to the web site for that
SWITCH_S = 900.0
#: How often the program keeps the two queues in step.
SYNC_S = 60.0
CHUNK = 1024 * 1024
#: v1.0.65: what comes from the relay, in pieces of this size (resumed
#: after a break on a slow connection).
PIECE = 4 * 1024 * 1024
#: A piece or a file that did not come (whole) is fetched or sent again
#: this many times, after these waits.
TRIES = 3
WAITS_S = (10.0, 30.0, 60.0)
#: v1.0.64: a helper of the web site that cannot reach it waits this
#: long and tries again (v1.0.174: for ever, never switched off).
RETRY_WAIT_S = 600.0
#: How often a helper on the relay puts its logs there.
LOGS_S = 1800.0
RELEASE = "releases/KaraokeTool.zip"
#: v1.0.177: where a file on the storage goes on the relay.
MEDIA_RELAY = "kt_data/kt_media/"
VERSION = "releases/version.txt"
#: What a helper does not need of the program (as the installer leaves
#: out when it copies from the share; ``bin`` too: the installer fetches
#: ffmpeg itself).
LEAVE_OUT = {"venv", "venv_separator", "models", "input", "output", "cache",
             "logs", "config", "_to_delete", "__pycache__", ".git",
             "kt_work", "kt_data", "kt_code", "bin", ".pytest_cache"}
#: v1.0.228 (4 December: the zip for the helpers had grown to 3.2 GB - the
#: register of 1.0.218 in ``data``, the update zips - and no web helper got
#: it): folders of the program folder itself a helper never needs.
TOP_LEAVE_OUT = {"data", "updates", "archief", "beheer", "nakijken",
                 "tests", "output", "input"}
#: v1.0.228: a file larger than this is never the program.
RELEASE_FILE_MAX = 100 * 1024 * 1024
#: Small files of the queue that go along (speeds, memory, language, stop).
SMALL_FILES = ("speeds.json", "memory.json", "laptop.json",
               work_queue.STOP_HELPERS, work_queue.HELPERS_COMMAND,
               # v1.0.299: the pause of everything
               work_queue.PAUSE_FILE)
#: v1.0.67: how often a helper through the web site looks for the
#: owner's command while it works on a round.
COMMAND_LOOK_S = 60.0


def _refused(exc: Exception) -> bool:
    """The relay said no (missing, not allowed, a wrong path): trying
    again does not help. A file that did not come whole (409) does."""
    text = str(exc)
    return "HTTP 4" in text and "HTTP 409" not in text


class RelayError(OSError):
    """The relay could not be reached or said no (an ``OSError``: to the
    workers it is the same as a share that is away)."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def read_raw(path: Path) -> dict:
    """A ``relay.json`` as it is (``{}`` when there is none)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_config(path: Path) -> dict | None:
    """``url`` and ``key`` (and more) from a ``relay.json``; ``None``
    when there is none, it is incomplete, or (v1.0.75) the web site is
    switched off in it (``"enabled": false``)."""
    data = read_raw(path)
    if not data.get("url") or not data.get("key") or \
            data.get("enabled", True) is False:
        return None
    data["url"] = str(data["url"]).rstrip("/") + "/"
    return data


def helper_config(home: Path) -> dict | None:
    return read_config(Path(home) / CONFIG)


def program_config(program_root: Path) -> dict | None:
    return read_config(Path(program_root) / "config" / CONFIG)


HELPER_FILE = "relay_helper.json"
#: v1.0.162: the keys the program made for its helpers of the share, one
#: file per computer.
LOCAL_KEYS = "relay_helpers"


def offer_helper_config(queue_root: Path, config: dict) -> None:
    """The program: the relay's address and the key for the helpers of
    the share (``helper_key`` in its settings) in the queue, so they can
    go on through the relay when the laptop is away."""
    key = str(config.get("helper_key") or "")
    target = Path(queue_root) / HELPER_FILE
    if not key:
        return
    data = {"url": config["url"], "key": key, "always": False,
            "enabled": config.get("enabled", True) is not False}
    if work_queue._read_json(target) != data:
        work_queue._write_json(target, data)


def adopt_helper_config(queue_root: Path, home: Path) -> bool:
    """The helper (on the share): take over what the program offers,
    unless this helper was installed from the web site."""
    # v1.0.162 (the owner: every helper its own key on the site): the
    # key the program made for this computer, else the shared one
    own = read_raw(Path(queue_root) / LOCAL_KEYS /
                   f"{work_queue._safe(work_queue.host_name())}.json")
    offered = own if own.get("key") else \
        read_raw(Path(queue_root) / HELPER_FILE)
    mine = read_raw(Path(home) / CONFIG)
    if not offered.get("url") or not offered.get("key") or \
            mine.get("always"):
        return False
    offered["url"] = str(offered["url"]).rstrip("/") + "/"
    offered["always"] = False
    # v1.0.75: switched off by the owner - the helpers of the share do not
    # go through the web site either
    offered["enabled"] = offered.get("enabled", True) is not False
    if mine == offered:
        return False
    work_queue._write_json(Path(home) / CONFIG, offered)
    return True


# ---------------------------------------------------------------------------
# The client
# ---------------------------------------------------------------------------

class Client:
    """The relay's actions over HTTPS (header ``X-KT-Key``)."""

    def __init__(self, url: str, key: str, timeout: float = 60.0,
                 opener=None) -> None:
        self.url = str(url).rstrip("/") + "/"
        self.key = str(key)
        self.timeout = timeout
        self.opener = opener or urllib.request.build_opener()
        #: v1.0.65: how often something had to be fetched or sent again
        self.retries = 0
        self.sleep = time.sleep

    def _wait(self, attempt: int) -> None:
        self.retries += 1
        self.sleep(WAITS_S[min(attempt, len(WAITS_S) - 1)])

    def _call(self, action: str, params: dict | None = None,
              body: bytes | None = None, raw: bool = False,
              headers: dict | None = None):
        query = dict(params or {}, a=action)
        request = urllib.request.Request(
            self.url + "index.php?" + urllib.parse.urlencode(query),
            data=body, method="POST" if body is not None else "GET",
            headers={"X-KT-Key": self.key,
                     "Content-Type": "application/octet-stream"})
        try:
            with self.opener.open(request, timeout=self.timeout) as reply:
                data = reply.read()
                if headers is not None:
                    headers.update({key.lower(): value
                                    for key, value in reply.headers.items()})
        except urllib.error.HTTPError as exc:
            raise RelayError(f"relay {action}: HTTP {exc.code}") from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise RelayError(f"relay {action}: {exc}") from exc
        if raw:
            return data
        try:
            return json.loads(data.decode("utf-8"))
        except ValueError as exc:
            raise RelayError(f"relay {action}: not an answer") from exc

    def _post(self, action: str, data: dict, params: dict | None = None):
        return self._call(action, params,
                          json.dumps(data).encode("utf-8"))

    def nas_login(self, user: str, password: str) -> dict:
        """v1.0.224: the storage's login to the server (main key only):
        the server's watch mounts the storage again with it
        (:mod:`modules.storage_login`)."""
        return self._post("nas_login", {"user": user, "password": password})

    # -- the queue --
    def ping(self) -> dict:
        return self._call("ping")

    def leave(self, host: str = "") -> dict:
        """v1.0.134: this helper's key revoked (it is taken off); v1.0.145:
        its registration goes and the program hears it was removed."""
        return self._post("leave", {"host": host})

    def take(self, job_id: str, worker: str, token: str) -> dict:
        return self._post("take", {"id": job_id, "worker": worker,
                                   "token": token})

    def beat(self, job_id: str, worker: str, count: int, token: str) -> dict:
        return self._post("beat", {"id": job_id, "worker": worker,
                                   "count": count, "token": token})

    def release(self, job_id: str, token: str, count_try: bool) -> dict:
        return self._post("release", {"id": job_id, "token": token,
                                      "count_try": bool(count_try)})

    def finish(self, job_id: str, token: str, record: dict) -> dict:
        return self._post("finish", {"id": job_id, "token": token,
                                     "record": record})

    def claims(self) -> dict:
        found = self._call("claims")
        return found if isinstance(found, dict) else {}

    def keys(self) -> dict:
        """v1.0.75: the helpers' keys the relay knows (hashes, names)."""
        return self._call("keys")

    def restore_keys(self, keys: dict) -> dict:
        """Put back the helpers' keys of a backup (only what is missing)."""
        return self._post("keys", keys)

    def workers(self) -> list:
        found = self._call("workers")
        return found if isinstance(found, list) else []

    def mark(self, job_id: str) -> None:
        self._call("mark", {"id": job_id})

    # -- files --
    def list(self, path: str) -> list:
        found = self._call("list", {"path": path})
        return found if isinstance(found, list) else []

    def tree(self, path: str) -> list:
        found = self._call("tree", {"path": path})
        return found if isinstance(found, list) else []

    def get(self, path: str) -> bytes:
        """A file, in pieces of :data:`PIECE`, each fetched again after a
        break (:data:`TRIES`), and the whole checked against the SHA-256
        the relay gives; a file that does not come whole is fetched again.
        Raises :class:`RelayError` when it cannot be had."""
        import hashlib

        for attempt in range(TRIES + 1):
            data = b""
            size = None
            wanted = ""
            while size is None or len(data) < size:
                said: dict = {}
                for piece_try in range(TRIES + 1):
                    try:
                        piece = self._call("get", {"path": path,
                                                   "offset": len(data),
                                                   "length": PIECE},
                                           raw=True, headers=said)
                        break
                    except RelayError as exc:
                        if _refused(exc) or piece_try == TRIES:
                            raise
                        self._wait(piece_try)
                size = int(said.get("x-kt-size", len(piece)))
                wanted = said.get("x-kt-sha256", "")
                data += piece
                if not piece and len(data) < size:
                    break               # the file changed under us
            if not wanted or hashlib.sha256(data).hexdigest() == wanted:
                return data
            if attempt == TRIES:
                raise RelayError(f"relay get: {path} did not come whole")
            self._wait(attempt)
        raise RelayError(f"relay get: {path}")

    def delete(self, path: str) -> None:
        self._call("delete", {"path": path})

    def put_bytes(self, path: str, data: bytes,
                  mtime: float | None = None) -> None:
        """A file in pieces of :data:`CHUNK`, with its SHA-256: the relay
        keeps it only when what came is what was sent; else (or after a
        break) it is sent again (:data:`TRIES`)."""
        import hashlib

        digest = hashlib.sha256(data).hexdigest()
        for attempt in range(TRIES + 1):
            try:
                self._put_once(path, data, digest, mtime)
                return
            except RelayError as exc:
                if _refused(exc) or attempt == TRIES:
                    raise
                self._wait(attempt)

    def _put_once(self, path: str, data: bytes, digest: str,
                  mtime: float | None) -> None:
        offset = 0
        while True:
            piece = data[offset:offset + CHUNK]
            final = offset + len(piece) >= len(data)
            params = {"path": path, "offset": offset}
            if final:
                params["final"] = 1
                params["sha256"] = digest
                if mtime is not None:
                    params["mtime"] = int(mtime)
            self._call("put", params, piece)
            offset += len(piece)
            if final:
                return

    def put_file(self, path: str, source: Path) -> None:
        source = Path(source)
        self.put_bytes(path, source.read_bytes(), source.stat().st_mtime)


# ---------------------------------------------------------------------------
# Files between the relay and a folder
# ---------------------------------------------------------------------------

def local_path(base: Path, queue_root: Path, relative: str) -> Path:
    """Where a relay path (``kt_work/...``, ``kt_data/...``) lies here."""
    if relative == "kt_work" or relative.startswith("kt_work/"):
        return Path(queue_root) / relative[len("kt_work/"):] \
            if relative != "kt_work" else Path(queue_root)
    return Path(base) / relative


def download_tree(client: Client, relative: str, place,
                  skip_busy: bool = False) -> int:
    """The files under ``relative`` on the relay, here (``place(rel) ->
    Path``), each only when it is not here already as it is there.
    Returns how many came. v1.0.106: with ``skip_busy`` a file that is
    held here (Windows: a log open in an editor or a virus scanner) is
    left for the next time instead of ending the whole look (three times
    on 2 and 3 November, said as "web site not reachable")."""
    count = 0
    for entry in client.tree(relative):
        target = place(str(entry["path"]))
        size, mtime = int(entry.get("size", 0)), float(entry.get("mtime", 0))
        try:
            info = target.stat()
            if info.st_size == size and abs(info.st_mtime - mtime) < 2.0:
                continue
        except OSError:
            pass
        data = client.get(str(entry["path"]))
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_name(target.name + f".{os.getpid()}.tmp")
        try:
            spare.write_bytes(data)
            os.replace(spare, target)
        except OSError as exc:
            if not skip_busy:
                raise
            try:
                spare.unlink()
            except OSError:
                pass
            logger.debug(t("log_relay_file_busy"), str(target), exc)
            continue
        try:
            os.utime(target, (mtime, mtime))
        except OSError:
            pass
        count += 1
    return count


def upload_tree(client: Client, source: Path, relative: str,
                known: dict) -> int:
    """The files under ``source`` to ``relative`` on the relay, each only
    when it changed since it was sent (``known``: path -> [size, mtime])."""
    source = Path(source)
    files = [source] if source.is_file() else \
        filesystem.walk_files(source)
    count = 0
    for path in files:
        if path.name.endswith(".tmp") or "__pycache__" in path.parts:
            continue
        rel = relative if path == source else \
            f"{relative}/{path.relative_to(source).as_posix()}"
        info = path.stat()
        stamp = [info.st_size, int(info.st_mtime)]
        if known.get(rel) == stamp:
            continue
        client.put_file(rel, path)
        known[rel] = stamp
        count += 1
    return count


# ---------------------------------------------------------------------------
# v1.0.105: at home the relay's folder on the network storage, directly
# ---------------------------------------------------------------------------

#: How long a look at the storage may take before it counts as away.
STORAGE_LOOK_S = 15.0
#: What the relay does not show (``index.php``: ``hidden``).
HIDDEN_ENDS = (".tmp", ".part", ".sha256")


def _answers(look, wait_s: float) -> bool:
    """``look()`` in a thread of its own, at most ``wait_s``: a share
    that does not answer must not hold the caller (``False`` then)."""
    found: list = []

    def run() -> None:
        try:
            found.append(bool(look()))
        except OSError:
            found.append(False)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(wait_s)
    return bool(found and found[0])


def storage_folder(raw: dict | None) -> Path | None:
    """The relay's data folder as this computer reaches it on the network
    storage: the server's data folder (``server.data``, e.g.
    ``/mnt/kt_nas/kt_relay``) under its mount point (``server.mount``) on
    the share the server mounts (``server.nas``, e.g. ``//192.168.1.10/share``)
    gives ``\\\\192.168.1.10\\share\\kt_relay``. ``None`` when the data folder
    is not on that share."""
    server = server_settings(raw or {})
    data = str(server.get("data") or "").strip().rstrip("/")
    mount = str(server.get("mount") or "").strip().rstrip("/")
    nas = str(server.get("nas") or "").strip().rstrip("/")
    if not (data and mount and nas) or not data.startswith(mount + "/"):
        return None
    text = nas + data[len(mount):]
    if os.name == "nt":
        text = text.replace("/", "\\")
    return Path(text)


class Storage:
    """The relay's folder written directly, with the relay's paths: a
    file is written under a ``.tmp`` name first (the relay does not show
    those) and then put in place, with the time of its source - what the
    relay lists is then the same as when it came through the web site."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)

    def reachable(self, wait_s: float = STORAGE_LOOK_S) -> bool:
        return _answers(self.folder.is_dir, wait_s)

    def _target(self, relative: str) -> Path:
        parts = [part for part in str(relative).split("/") if part]
        if not parts or any(part in (".", "..") for part in parts):
            raise RelayError(f"storage: bad path {relative!r}")
        return self.folder.joinpath(*parts)

    def tree(self, relative: str) -> list:
        base = self._target(relative)
        if base.is_file():
            files = [base]
        elif base.is_dir():
            files = filesystem.walk_files(base)
        else:
            return []
        out = []
        for path in files:
            if path.name.endswith(HIDDEN_ENDS):
                continue
            info = path.stat()
            rel = relative if path == base else \
                f"{relative}/{path.relative_to(base).as_posix()}"
            out.append({"path": rel, "size": info.st_size,
                        "mtime": int(info.st_mtime)})
        return out

    def _place(self, relative: str, write, mtime: float | None) -> None:
        target = self._target(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_name(target.name + f".{os.getpid()}.tmp")
        try:
            write(spare)
            os.replace(spare, target)
        except OSError:
            try:
                spare.unlink()
            except OSError:
                pass
            raise
        if mtime is not None:
            try:
                os.utime(target, (mtime, mtime))
            except OSError:
                pass

    def put_bytes(self, path: str, data: bytes,
                  mtime: float | None = None) -> None:
        self._place(path, lambda spare: spare.write_bytes(data), mtime)

    def put_file(self, path: str, source: Path) -> None:
        source = Path(source)
        self._place(path, lambda spare: shutil.copyfile(source, spare),
                    source.stat().st_mtime)


# ---------------------------------------------------------------------------
# v1.0.66: the store at home, for a helper through the web site
# ---------------------------------------------------------------------------

#: On the relay the store lies under this (``index.php``: KT_STORE).
STORE = "store"
#: Never sent or fetched: when a folder was used last is per place.
STORE_SKIP = ("used.txt",)


class StoreRemote:
    """The store of separations and transcriptions at home, through the
    relay (:mod:`modules.result_store`, ``REMOTE_ENV``). A folder counts
    when its ``meta.json`` is there: fetched last and sent last, so a
    folder that is half there is never taken for whole."""

    def __init__(self, client: Client) -> None:
        self.client = client

    def _files(self, relative: str) -> dict[str, dict]:
        prefix = f"{STORE}/{relative}/"
        return {str(entry["path"])[len(prefix):]: entry
                for entry in self.client.tree(f"{STORE}/{relative}")
                if str(entry.get("path", "")).startswith(prefix)}

    def fetch(self, relative: str, base: Path) -> bool:
        files = self._files(relative)
        if "meta.json" not in files:
            return False
        target = Path(base) / relative
        spare = target.with_name(target.name + f".{os.getpid()}.fetch")
        shutil.rmtree(spare, ignore_errors=True)
        names = sorted((name for name in files if name not in STORE_SKIP),
                       key=lambda name: name == "meta.json")
        for name in names:
            path = spare / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.client.get(f"{STORE}/{relative}/{name}"))
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(spare, target)
        return True

    def send(self, relative: str, base: Path) -> bool:
        source = Path(base) / relative
        if not (source / "meta.json").is_file():
            return False
        there = self._files(relative)
        if "meta.json" in there:
            return False                  # made elsewhere meanwhile
        names = sorted((path.relative_to(source).as_posix()
                        for path in source.rglob("*") if path.is_file()
                        and path.name not in STORE_SKIP
                        and not path.name.endswith(".tmp")),
                       key=lambda name: name == "meta.json")
        for name in names:
            info = there.get(name)
            path = source / name
            if info is not None and int(info.get("size", -1)) == \
                    path.stat().st_size:
                continue                  # sent before, cut off after it
            self.client.put_file(f"{STORE}/{relative}/{name}", path)
        return True


def store_remote() -> StoreRemote | None:
    """The store at home for this process, from ``KT_STORE_REMOTE``
    (``{"url", "key"}``, set by the helper for its rounds)."""
    from modules import result_store

    try:
        config = json.loads(os.environ.get(result_store.REMOTE_ENV, ""))
        return StoreRemote(Client(config["url"], config["key"]))
    except (ValueError, KeyError, TypeError):
        return None


# ---------------------------------------------------------------------------
# The helper's side: the queue through the relay
# ---------------------------------------------------------------------------

def _registered_long_ago(data: dict, queue) -> bool:
    """v1.0.144: a registration on the relay older than the time after
    which a web helper is lost is not taken over (it would be lost again
    at every look)."""
    try:
        moment = time.mktime(time.strptime(str(data.get("at", "")),
                                           "%Y-%m-%d %H:%M"))
    except (ValueError, OverflowError):
        return False
    return time.time() - moment > queue.LOST_WEB_S


#: v1.0.352: a round that reads videos waits this long for the computers
#: at home.
WEB_LAST_S = 3 * work_queue.NET_WAIT_S


class RelayQueue(work_queue.Queue):
    """:class:`modules.work_queue.Queue` on a folder of the helper's own
    that holds what the relay has: the waiting rounds are fetched before
    every claim, a claim is made on the relay (one wins), and the files
    and code of the round come along; beats, answers and the status go to
    the relay."""

    def __init__(self, root: Path, client: Client) -> None:
        super().__init__(Path(root))
        self.client = client
        self.down_since: float | None = None
        self.base = Path(root).parent
        self._taken: dict[str, str] = {}
        self._status_at = 0.0
        self._logs_at = time.monotonic()
        self._workers: tuple[float, list] = (0.0, [])

    def _place(self, relative: str) -> Path:
        return local_path(self.base, self.root, relative)

    def ensure(self) -> "RelayQueue":
        super().ensure()
        try:
            self.client.ping()
        except RelayError:
            if self.down_since is None:
                self.down_since = time.monotonic()
            raise
        self.down_since = None
        return self

    def down_for(self) -> float:
        """How long the relay has not answered (0 when it does)."""
        if self.down_since is None:
            return 0.0
        return time.monotonic() - self.down_since

    def pull(self) -> None:
        """The waiting rounds and the small files of the relay, here."""
        remote = {}
        for entry in self.client.list("kt_work/jobs"):
            name = str(entry.get("name", ""))
            if name.endswith(".json") and not entry.get("dir"):
                remote[name] = float(entry.get("mtime", 0))
        for path in self.jobs.glob("*.json"):
            if path.name not in remote:
                try:
                    path.unlink()
                except OSError:
                    pass
        for name, mtime in remote.items():
            target = self.jobs / name
            try:
                if target.exists() and target.stat().st_mtime >= mtime:
                    continue
            except OSError:
                pass
            try:
                data = self.client.get(f"kt_work/jobs/{name}")
            except RelayError:
                continue            # taken meanwhile
            work_queue._write_json(target, json.loads(data.decode("utf-8")))
            try:
                os.utime(target, (mtime, mtime))
            except OSError:
                pass
        for name in SMALL_FILES:
            try:
                download_tree(self.client, f"kt_work/{name}", self._place)
            except RelayError:
                pass

    def helpers_asked_to_stop(self, since: float) -> bool:
        """v1.0.67 (the owner): a helper through the web site does not
        close when the tests have nothing left - only the owner's own
        stop (:meth:`helpers_command`) ends it."""
        return False

    def helpers_command(self, since: float) -> dict | None:
        """The owner's command, fetched from the web site now and then -
        also while a round runs, when nothing else is fetched."""
        now = time.monotonic()
        if now - getattr(self, "_command_looked", -1e9) >= COMMAND_LOOK_S:
            self._command_looked = now
            try:
                download_tree(self.client,
                              f"kt_work/{work_queue.HELPERS_COMMAND}",
                              self._place)
            except (RelayError, OSError):
                pass
        return super().helpers_command(since)

    def paused_until(self) -> float:
        """v1.0.299: the pause, fetched from the web site now and then -
        also while the lane waits (then nothing else is fetched), so a
        "go on" arrives; its end holds when nothing arrives."""
        now = time.monotonic()
        if now - getattr(self, "_pause_looked", -1e9) >= COMMAND_LOOK_S:
            self._pause_looked = now
            try:
                download_tree(self.client,
                              f"kt_work/{work_queue.PAUSE_FILE}",
                              self._place)
            except (RelayError, OSError):
                pass
        return super().paused_until()

    def claim(self, worker: str, version: str, accept=lambda job: True,
              stretch: bool = False, top: bool = False):
        # v1.0.146 (16 November: every web helper fell over on the
        # ``stretch`` of v1.0.140): the same arguments as the queue's own
        self.pull()
        newer = False
        for _attempt in range(5):
            job, newer = super().claim(worker, version, accept, stretch,
                                       top)
            if job is None:
                return None, newer
            got = self.client.take(job["id"], worker, job.get("token", ""))
            if not got.get("taken"):
                self._clear_claim(job["id"])
                continue
            self._taken[job["id"]] = job.get("token", "")
            try:
                self.fetch(got.get("job") or job)
            except (RelayError, OSError):
                self.release(job)
                raise
            job["tries"] = int((got.get("job") or {}).get("tries",
                                                          job.get("tries", 1)))
            return job, newer
        return None, newer

    def claim_twin(self, worker, version, accept, faster):
        return None

    def withdrawn(self, job: str) -> bool:
        """v1.0.149: the relay says "lost" itself (see :meth:`heartbeat`);
        the folder here is only a copy."""
        return False

    def fetch(self, job: dict) -> None:
        """The code and the files of a round, here."""
        code = job.get("code")
        if code:
            download_tree(self.client, f"kt_work/code/{code}", self._place)
        for relative in job.get("relay_files") or ():
            download_tree(self.client, str(relative), self._place)

    def heartbeat(self, job: str, worker: str, count: int,
                  token: str = "") -> None:
        super().heartbeat(job, worker, count, token)
        if job not in self._taken:
            return
        try:
            said = self.client.beat(job, worker, count, token)
        except RelayError:
            return
        if said.get("lost") or said.get("answered"):
            try:
                (self.claimed / f"{job}.answered").write_text(
                    "relay", encoding="utf-8")
            except OSError:
                pass

    def finish(self, job: dict, answer: dict, worker: str,
               device: str) -> None:
        jid = job["id"]
        out = self.out_dir(jid)
        if out.is_dir():
            upload_tree(self.client, out, f"kt_work/out/{jid}", {})
        record = {"job": {key: value for key, value in job.items()
                          if key not in ("token", "twin")},
                  "result": answer, "worker": worker, "device": device}
        self.client.finish(jid, job.get("token", ""), record)
        self._clear_claim(jid)
        self._taken.pop(jid, None)
        shutil.rmtree(out, ignore_errors=True)

    def release(self, job: dict, count_try: bool = True) -> None:
        try:
            self.client.release(job["id"], job.get("token", ""), count_try)
        except RelayError:
            pass
        self._clear_claim(job["id"])
        self._taken.pop(job["id"], None)

    def status(self, worker: str, state: str, device: str, *args,
               **kwargs) -> None:
        super().status(worker, state, device, *args, **kwargs)
        now = time.monotonic()
        if now - self._status_at < 20.0 and state == "working":
            return
        self._status_at = now
        path = self.workers / f"{work_queue._safe(worker)}.json"
        try:
            # v1.0.65: how often this helper fetched or sent again
            status = work_queue._read_json(path)
            if isinstance(status, dict):
                status["relay_retries"] = self.client.retries
                work_queue._write_json(path, status)
            self.client.put_file(f"kt_work/workers/{path.name}", path)
        except (RelayError, OSError):
            pass
        if now - self._logs_at >= LOGS_S:
            self._logs_at = now
            logs = self.base.parent / "logs"
            if logs.is_dir():
                upload_logs(self.client, logs, work_queue.host_name(),
                            days=0.1)

    def active_workers(self, fresh_s: float = work_queue.WORKER_FRESH_S
                       ) -> list[dict]:
        moment, found = self._workers
        if time.monotonic() - moment > 30.0:
            try:
                found = self.client.workers()
            except RelayError:
                found = []
            self._workers = (time.monotonic(), found)
        return list(found)


def _seq(job: dict) -> int:
    """v1.0.160: the number of the run a round is of (the first begun
    first)."""
    try:
        return int(job.get("seq"))
    except (TypeError, ValueError):
        return 1 << 30


def newer_offered(client: Client, version: str) -> str:
    """The version the relay offers when it is newer than ``version``."""
    try:
        offered = str(client.ping().get("version") or "")
    except RelayError:
        return ""
    if offered and work_queue.version_key(offered) > \
            work_queue.version_key(version or "0"):
        return offered
    return ""


def fetch_release(client: Client, target: Path) -> Path:
    """The program the relay offers, unpacked in ``target``; returns the
    ``KaraokeTool`` folder in it (where the installer is)."""
    target = Path(target)
    data = client.get(RELEASE)
    spare = target.with_name(target.name + ".zip")
    spare.parent.mkdir(parents=True, exist_ok=True)
    spare.write_bytes(data)
    shutil.rmtree(target, ignore_errors=True)
    with zipfile.ZipFile(spare) as archive:
        archive.extractall(target)
    try:
        spare.unlink()
    except OSError:
        pass
    return target / "KaraokeTool"


def upload_logs(client: Client, logs: Path, host: str,
                days: float = 2.0) -> int:
    """The helper's logs of the last days to the relay."""
    count = 0
    since = time.time() - days * 86400
    for path in sorted(Path(logs).rglob("*.log")):
        try:
            if path.stat().st_mtime < since:
                continue
            client.put_file(f"logs/helpers/{host}/"
                            f"{path.relative_to(logs).as_posix()}", path)
            count += 1
        except (RelayError, OSError):
            continue
    return count


# ---------------------------------------------------------------------------
# The program's side: both queues in step
# ---------------------------------------------------------------------------

RELAY_TOKEN = "relay"


class Publisher:
    """Once a minute: answers from the relay into the queue here, rounds
    claimed there marked here (and back when they came free), rounds
    taken or finished here out of the relay, new waiting rounds (with
    their files and code) to the relay, the small files, and the program
    for helpers when it is a new version."""

    def __init__(self, queue: work_queue.Queue, client: Client,
                 program_root: Path, version: str,
                 storage: Storage | None = None,
                 at_home=lambda: True) -> None:
        self.queue = queue
        self.client = client
        #: v1.0.105 (the owner: "Thuis direct naar de opslag ... Dat
        #: scheelt drukte op de slappe webserver"): at home what goes to
        #: the relay is written on its storage directly; the storage away
        #: at home: kept and tried again a minute later, not through the
        #: web site (it has the same storage)
        self.storage = storage
        self.at_home = at_home
        self._held = False
        self.program_root = Path(program_root)
        self.version = version
        self.state_path = queue.root / "relay_state.json"
        state = work_queue._read_json(self.state_path)
        self.state = state if isinstance(state, dict) else {}
        self.state.setdefault("uploaded", {})

    def _place(self, relative: str) -> Path:
        if relative.startswith(MEDIA_RELAY):
            from modules import media_mirror

            return Path(media_mirror._join(
                self.media_target(), *relative[len(MEDIA_RELAY):].split(
                    "/")))
        return local_path(self.queue.root.parent, self.queue.root, relative)

    def media_target(self) -> str:
        """v1.0.177: the storage the media moved to ("" when none)."""
        if not hasattr(self, "_media_target"):
            from modules import media_mirror

            root = getattr(self, "program_root", None)
            self._media_target = str(media_mirror.target_of(
                Path(root) / "config") or "") if root else ""
        return self._media_target

    def media_relative(self, value: str) -> str:
        """``kt_data/kt_media/<rest>`` of a path on the storage, ``""``
        for any other value."""
        target = self.media_target()
        if not target or not isinstance(value, str) or \
                not value.lower().startswith(target.lower().rstrip("\\/")
                                             + "\\") and \
                not value.lower().startswith(target.lower().rstrip("\\/")
                                             + "/"):
            return ""
        rest = value[len(target.rstrip("\\/")) + 1:].replace("\\", "/")
        if not rest or ".." in rest.split("/"):
            return ""
        return MEDIA_RELAY + rest

    def _media_payload(self, value, depth: int = 0):
        """The payload with its paths on the storage as the helper finds
        them (``../kt_data/kt_media/...``)."""
        if isinstance(value, str):
            media = self.media_relative(value)
            return "../" + media if media else value
        if depth < 4 and isinstance(value, dict):
            return {key: inner if key == "mirror" else
                    self._media_payload(inner, depth + 1)
                    for key, inner in value.items()}
        if depth < 4 and isinstance(value, list):
            return [self._media_payload(inner, depth + 1)
                    for inner in value]
        return value

    def _save(self) -> None:
        try:
            work_queue._write_json(self.state_path, self.state)
        except OSError:
            pass

    #: v1.0.162: how often the keys of the helpers of the share are looked
    #: at (a key the site revoked after three weeks unused gets a new one).
    LOCAL_KEYS_S = 3600.0

    def give_local_keys(self, now: float | None = None) -> int:
        """v1.0.162 (the owner: "Maken lokale helpers ook sleutel op de
        site. Als nee, moet dat wel"): every helper of the share gets a
        key of its own on the site (made here with the main key, its name
        the computer's), offered to it in ``relay_helpers/<computer>.json``
        beside the queue; a key the site no longer knows is made again.
        Returns how many keys were made."""
        import hashlib
        import secrets

        now = time.time() if now is None else now
        if now - float(self.state.get("local_keys_at") or 0) < \
                self.LOCAL_KEYS_S:
            return 0
        self.state["local_keys_at"] = now
        try:
            there = self.client.keys()
        except RelayError:
            return 0
        given = self.state.setdefault("local_keys", {})
        shared = read_raw(self.queue.root / HELPER_FILE)
        folder = self.queue.root / LOCAL_KEYS
        made = 0
        for data in self.queue.registered_helpers():
            host = str(data.get("host") or "")
            if not host or str(data.get("via") or "") == "web":
                continue
            target = folder / f"{work_queue._safe(host)}.json"
            known = there.get(str(given.get(host) or "")) \
                if isinstance(there, dict) else None
            if target.exists() and isinstance(known, dict) and \
                    not known.get("revoked"):
                continue
            key = secrets.token_hex(24)
            digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
            try:
                self.client.restore_keys({digest: {
                    "name": host, "role": "helper", "local": True,
                    "made": time.strftime("%Y-%m-%d %H:%M"),
                    "revoked": False}})
                folder.mkdir(parents=True, exist_ok=True)
                work_queue._write_json(target, {
                    "url": self.client.url, "key": key, "always": False,
                    "enabled": shared.get("enabled", True) is not False})
            except (RelayError, OSError) as exc:
                logger.warning(t("log_relay_local_key_failed"), host, exc)
                continue
            given[host] = digest
            made += 1
            logger.info(t("log_relay_local_key"), host)
        return made

    def mirror_registrations(self) -> None:
        """v1.0.104: the helpers registered at their installation, on the
        relay, as registrations here (the lists know them before they say
        anything)."""
        try:
            for entry in self.client.list("kt_work/helpers"):
                name = str(entry.get("name", ""))
                if not name.endswith(".json"):
                    continue
                data = json.loads(self.client.get(
                    f"kt_work/helpers/{name}").decode("utf-8"))
                if isinstance(data, dict) and data.get("host") and \
                        not _registered_long_ago(data, self.queue):
                    self.queue.register_helper(str(data["host"]), data)
        except (RelayError, OSError, ValueError):
            return

    def mirror_workers(self) -> None:
        """The helpers on the relay as workers here (the window shows
        them, the forecast counts them). v1.0.69: the owner saw a web
        helper busy that the program did not show - sending rounds to the
        relay takes minutes on a slow line, and the copies here went
        stale meanwhile; now they are written at the start, between the
        rounds sent and at the end."""
        q = self.queue
        self.mirror_registrations()
        self.give_local_keys()
        try:
            found = self.client.workers()
        except RelayError:
            return
        for status in found:
            name = str(status.get("worker") or "")
            if not name:
                continue
            status["via_relay"] = True
            try:
                work_queue._write_json(
                    q.workers / f"{work_queue._safe(name)}.json", status)
            except OSError:
                pass
        self.forget_gone(found)

    def forget_gone(self, found: list) -> int:
        """v1.0.296 (Ninkear-Nel's extra lanes stood at "working" for ten
        hours): a lane of a web helper the relay no longer lists (it lists
        fresh statuses only) is stopped here too. Returns how many."""
        names = {work_queue._safe(str(status.get("worker") or ""))
                 for status in found}
        gone = 0
        for path in sorted(self.queue.workers.glob("*.json")):
            if path.stem in names:
                continue
            try:
                status = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(status, dict) or not status.get("via_relay") \
                    or status.get("state") == "stopped":
                continue
            status.update({"state": "stopped", "job": "", "why": "gone",
                           "stopped_at": time.time()})
            try:
                work_queue._write_json(path, status)
                gone += 1
            except OSError:
                pass
        return gone

    #: v1.0.114 (the owner: the web server is slow, and with the web site
    #: switched off everything went faster): while no web helper is there
    #: the relay rests - a short look every REST_S only.
    REST_S = 300.0

    @staticmethod
    def live(statuses) -> list:
        """The web helpers there (the relay lists fresh statuses only)."""
        return [status for status in statuses
                if str(status.get("worker") or "")
                and status.get("state") != "stopped"]

    def once(self) -> dict:
        q, c = self.queue, self.client
        q.ensure()
        counts = {"answers": 0, "claimed": 0, "withdrawn": 0, "sent": 0,
                  "direct": 0}
        if not self.live(c.workers()):
            if not self.state.get("resting"):
                self.state["resting"] = True
                self._rest_look = -1e9
                logger.info(t("log_relay_rest_on"))
            if time.monotonic() - getattr(self, "_rest_look", -1e9) < \
                    self.REST_S:
                return counts
            self._rest_look = time.monotonic()
            self.rest_once(counts)
            self._save()
            return counts
        if self.state.get("resting"):
            self.state["resting"] = False
            logger.info(t("log_relay_rest_off"))
        self.mirror_workers()
        out = self.outlet()
        # 0. the program for helpers first (v1.0.65: a helper installed
        # from the web site waited for it behind all the rounds)
        if out is not None:
            self.release_once(out)
        remote_jobs = {str(e["name"])[:-5] for e in c.list("kt_work/jobs")
                       if str(e.get("name", "")).endswith(".json")}
        claims = c.claims()
        remote_done = [str(e["name"])[:-5] for e in c.list("kt_work/done")
                       if str(e.get("name", "")).endswith(".json")]
        # 1. answers given through the relay
        self.take_answers(remote_done, counts)
        # 2. rounds a helper took on the relay: claimed here as well
        for jid, info in claims.items():
            if info.get("answered") or jid in remote_done:
                continue
            waiting = q.jobs / f"{jid}.json"
            claimed = q.claimed / f"{jid}.json"
            if waiting.exists() and not claimed.exists():
                try:
                    os.replace(waiting, claimed)
                    counts["claimed"] += 1
                except OSError:
                    continue
            if claimed.exists() and self._by_relay(jid, missing_ok=True):
                work_queue._write_json(q.claimed / f"{jid}.alive", {
                    "worker": info.get("worker", ""),
                    "beat": info.get("beat", 0), "token": RELAY_TOKEN})
        # v1.0.90 (the owner: with no web helper there the rounds on the
        # web site must not be forgotten): a round claimed there by a web
        # helper that is gone (stopped, or silent) comes back here at once
        # instead of after the relay's half hour
        counts["returned"] = self.return_orphans(claims)
        # ... and back when the relay gave them free again
        for path in list(q.claimed.glob("*.json")):
            jid = path.stem
            if jid not in claims and jid not in remote_done and \
                    self._by_relay(jid):
                try:
                    os.replace(path, q.jobs / path.name)
                    (q.claimed / f"{jid}.alive").unlink()
                except OSError:
                    pass
        # 3. what is no longer waiting here leaves the relay
        waiting_here = {p.stem for p in q.jobs.glob("*.json")}
        # v1.0.299 (the owner: a pause for x minutes): while everything
        # pauses no round waits on the web site - they stay here and go
        # out again when the pause ends
        paused = work_queue.all_paused(q)
        for jid in remote_jobs - (set() if paused else waiting_here):
            if paused and jid in claims:
                continue
            c.delete(f"kt_work/jobs/{jid}.json")
            counts["withdrawn"] += 1
        for jid, info in claims.items():
            if info.get("answered") or jid in waiting_here:
                continue
            if (q.claimed / f"{jid}.json").exists() and self._by_relay(jid):
                continue
            c.mark(jid)             # done or taken here: its helper stops
        # 4. new waiting rounds to the relay - v1.0.86 (the owner:
        # "Weblinks wel prioriteit geven op rekenwerk met weinig netwerk
        # verkeer"): the rounds with the least to send per second of work
        # first, and only as many as the web helpers can take soon; the
        # rest stays for the helpers at home
        # v1.0.353: the lyrics sites by one at a time: one such round there
        self._site_round = any(
            work_queue.job_class(work_queue._read_json(path)) in
            site_pace.SEAT_CLASSES for jid in remote_jobs | set(claims)
            for path in (q.jobs / f"{jid}.json", q.claimed / f"{jid}.json")
            if path.exists()) if out is not None and not paused else True
        room = self.room(len(remote_jobs - set(claims)),
                         len(waiting_here - remote_jobs - set(claims)),
                         self.idle_home()) if out is not None and \
            not paused else -1
        for job in self.choose(waiting_here - remote_jobs - set(claims),
                               room, self.web_can()):
            self.send(job, out)
            counts["sent"] += 1
            if out is self.storage:
                counts["direct"] += 1
            if counts["sent"] % 5 == 0:
                self.mirror_workers()
        # 5. a start asked on the web site: to the command folder here
        commands = self.take_start()
        for name in ("status.json", "start.done.json"):
            if (commands / name).exists() and out is not None:
                upload_tree(out, commands / name, f"kt_work/commands/{name}",
                            self.state["uploaded"])
        # 6b. the helpers on the relay, beside the others here (the window
        # shows them, the forecast counts them) - v1.0.69: also at the
        # start and between sending rounds, see :meth:`mirror_workers`
        self.mirror_workers()
        # 6. the small files
        for name in SMALL_FILES:
            path = q.root / name
            if path.exists() and out is not None:
                upload_tree(out, path, f"kt_work/{name}",
                            self.state["uploaded"])
        # 7. the logs the helpers left on the relay, beside the others here
        logs = self.program_root / "logs" / "helpers"
        download_tree(c, "logs/helpers",
                      lambda rel: logs / rel[len("logs/helpers/"):],
                      skip_busy=True)
        self._save()
        return counts

    def take_answers(self, remote_done: list[str], counts: dict) -> None:
        q, c = self.queue, self.client
        for jid in remote_done:
            record = json.loads(c.get(f"kt_work/done/{jid}.json")
                                .decode("utf-8"))
            download_tree(c, f"kt_work/out/{jid}", self._place)
            if not (q.done / f"{jid}.json").exists():
                work_queue._write_json(q.done / f"{jid}.json", record)
            self._settled_here(jid)
            c.delete(f"kt_work/done/{jid}.json")
            c.delete(f"kt_work/out/{jid}")
            counts["answers"] += 1

    def take_start(self) -> Path:
        """A start asked on the web site, to the command folder here."""
        q, c = self.queue, self.client
        try:
            asked = c.get("kt_work/commands/start.json")
        except RelayError:
            asked = b""
        commands = q.root / "commands"
        if asked and not (commands / "start.json").exists():
            commands.mkdir(parents=True, exist_ok=True)
            (commands / "start.json").write_bytes(asked)
            c.delete("kt_work/commands/start.json")
            logger.info(t("log_relay_start_asked"))
        return commands

    def rest_once(self, counts: dict) -> None:
        """v1.0.114: the look while no web helper is there - answers that
        came after all, the rounds left there back home (a web helper that
        went), the rounds still waiting there taken off, a start asked on
        the web site, and the program for helpers when it is new. Nothing
        is sent, weighed or mirrored."""
        c = self.client
        remote_done = [str(e["name"])[:-5] for e in c.list("kt_work/done")
                       if str(e.get("name", "")).endswith(".json")]
        self.take_answers(remote_done, counts)
        claims = c.claims()
        counts["returned"] = self.return_orphans(claims)
        for entry in c.list("kt_work/jobs"):
            name = str(entry.get("name", ""))
            if name.endswith(".json") and name[:-5] not in claims:
                c.delete(f"kt_work/jobs/{name}")
                counts["withdrawn"] += 1
        self.take_start()
        out = self.outlet()
        if out is not None:
            self.release_once(out)

    #: v1.0.86: rounds waiting on the relay at most: this many, and two
    #: more per web helper.
    #: v1.0.156 (the owner: web helpers finish faster than rounds come):
    #: more rounds out for them
    WEB_AHEAD = 20
    #: v1.0.160 (one pool): and this many more per web helper
    PER_HELPER = 10

    #: v1.0.187 (the owner, 30 November: why do the helpers get
    #: nothing - 24 of the rounds of C.11 went to the web helpers, three of
    #: them working, while nine computers at home waited): rounds waiting
    #: there at most per web helper lane that is there (not stopped)
    PER_LANE = 2

    def room(self, waiting_there: int, waiting_here: int | None = None,
             idle_home: int = 0) -> int:
        """How many more rounds may go to the relay now: about what the
        web helpers there take soon, and never one a helper at home that
        waits would take (``waiting_here``, ``idle_home``)."""
        try:
            lanes = len(self.live(self.client.workers()))
        except RelayError:
            lanes = 0
        room = min(self.WEB_AHEAD + self.PER_HELPER * lanes,
                   self.PER_LANE * lanes) - waiting_there
        if waiting_here is not None:
            room = min(room, waiting_here - idle_home)
        return max(0, room)

    def idle_home(self) -> int:
        """v1.0.187: the lanes at home that wait for a round now."""
        try:
            statuses = self.queue.active_workers()
        except OSError:
            return 0
        return sum(1 for status in statuses
                   if not status.get("via_relay")
                   and status.get("state") == "waiting"
                   and status.get("can")
                   and status.get("worker") != work_queue.own_worker())

    def weight(self, job: dict, speeds: dict | None = None) -> float:
        """Bytes to send per second of work: low is good for the web."""
        sizes = self.state.setdefault("sizes", {})
        jid = str(job.get("id"))
        if jid not in sizes:
            total = 0
            for relative in self.payload_files(job):
                path = self._place(relative)
                try:
                    if path.is_file():
                        total += path.stat().st_size
                    else:
                        total += sum(p.stat().st_size
                                     for p in path.rglob("*") if p.is_file())
                except OSError:
                    continue
            sizes[jid] = total
            if len(sizes) > 5000:
                for old in list(sizes)[:1000]:
                    sizes.pop(old, None)
        try:
            if speeds is None:
                speeds = self.queue.read_speeds()
            seconds = work_queue.estimate(speeds, work_queue.own_worker(),
                                          work_queue.job_class(job))
        except OSError:
            seconds = None
        return float(sizes[jid]) / max(1.0, float(seconds or 60.0))

    #: v1.0.127: rounds weighed anew in one look at most (their sizes are
    #: kept; the rest is weighed in the next looks).
    WEIGH_PER_LOOK = 40

    def web_can(self) -> set | None:
        """v1.0.127 (10 November: EDE-JS6X0J4 on the web site waited with
        nothing): what the web helpers there can do together; ``None``
        when they do not say."""
        try:
            statuses = self.live(self.client.workers())
        except RelayError:
            return None
        can: set = set()
        for status in statuses:
            if status.get("can") is None:
                return None
            can |= set(status.get("can") or ())
        return can

    def choose(self, candidates, room: int,
               can: set | None = None) -> list[dict]:
        """The rounds for the relay: lightest to send per second of work
        first, ``room`` at most; v1.0.127: only rounds a web helper there
        can do (``can``)."""
        if room < 0:
            return []
        found = []
        try:
            speeds = self.queue.read_speeds()
        except OSError:
            speeds = {}
        # v1.0.358: a task for one computer goes there when it is a web
        # helper at work, and then before every round - those for the
        # Ninkears waited 44 minutes behind the rounds of a test
        try:
            there = {work_queue.host_of(str(status.get("worker"))).lower()
                     for status in self.live(self.client.workers())}
        except RelayError:
            there = set()
        sizes = self.state.setdefault("sizes", {})
        weighed = 0
        for jid in sorted(candidates):
            job = work_queue._read_json(self.queue.jobs / f"{jid}.json")
            if not isinstance(job, dict):
                continue
            if can is not None and not set(job.get("needs") or ()) <= can:
                continue
            # v1.0.352 (the owner: much network traffic to the web helpers
            # last)
            if not job.get("for") and round_order.heavy(job) and \
                    time.time() - work_queue._mtime(
                        self.queue.jobs / f"{jid}.json") < WEB_LAST_S:
                continue
            if job.get("for"):
                if str(job["for"]).lower() in there:
                    found.append((0.0, jid, job))
                continue
            if str(job.get("id")) not in sizes:
                if weighed >= self.WEIGH_PER_LOOK:
                    continue
                weighed += 1
            found.append((self.weight(job, speeds), jid, job))
        # v1.0.160 (the owner: "1 pool"): the web helpers draw from the
        # same line as the helpers at home - the run that began first
        # first (as work_queue.weight_order), within it the lightest to
        # send
        found.sort(key=lambda item: (not item[2].get("for"), _seq(item[2]),
                                  item[0], item[1]))
        own = sum(1 for item in found if item[2].get("for"))
        out, had = [], getattr(self, "_site_round", False)
        for _w, _j, job in found:
            if work_queue.job_class(job) in site_pace.SEAT_CLASSES:
                if had:
                    continue
                had = True
            out.append(job)
        return out[:max(room, own)]

    #: v1.0.90: a web helper missing this long has left its round.
    ORPHAN_S = 180.0

    def return_orphans(self, claims: dict, now: float | None = None) -> int:
        """Rounds claimed on the relay by a web helper that is no longer
        there (no fresh status, or "stopped"): back in the queue here for
        the helpers at home, and marked on the relay so it is not taken
        there again (its helper stops when it comes back)."""
        now = time.time() if now is None else now
        try:
            live = {str(status.get("worker") or "")
                    for status in self.client.workers()
                    if status.get("state") != "stopped"}
        except RelayError:
            return 0
        missing = self.state.setdefault("missing", {})
        returned = 0
        for jid, info in claims.items():
            if info.get("answered") or str(info.get("worker") or "") in live:
                missing.pop(jid, None)
                continue
            first = float(missing.setdefault(jid, now))
            if now - first < self.ORPHAN_S:
                continue
            claimed = self.queue.claimed / f"{jid}.json"
            if claimed.exists() and self._by_relay(jid, missing_ok=True):
                try:
                    os.replace(claimed, self.queue.jobs / claimed.name)
                    (self.queue.claimed / f"{jid}.alive").unlink(
                        missing_ok=True)
                except OSError:
                    continue
            try:
                self.client.mark(jid)
            except RelayError:
                continue
            missing.pop(jid, None)
            returned += 1
            logger.info(t("log_relay_orphan_back"), jid,
                        info.get("worker") or "?")
        for jid in [j for j in missing if j not in claims]:
            missing.pop(jid, None)
        return returned

    def _by_relay(self, jid: str, missing_ok: bool = False) -> bool:
        alive = work_queue._read_json(self.queue.claimed / f"{jid}.alive")
        if not isinstance(alive, dict):
            return missing_ok
        return alive.get("token") == RELAY_TOKEN

    def _settled_here(self, jid: str) -> None:
        """An answer came through the relay: the round leaves the queue
        here (a helper here that still works on it stops)."""
        q = self.queue
        try:
            (q.jobs / f"{jid}.json").unlink()
        except OSError:
            pass
        if (q.claimed / f"{jid}.json").exists():
            if self._by_relay(jid):
                q._clear_claim(jid)
            else:
                try:
                    (q.claimed / f"{jid}.answered").write_text(
                        "relay", encoding="utf-8")
                except OSError:
                    pass

    def payload_files(self, job: dict) -> list[str]:
        """The files and folders a round names, as relay paths."""
        base = self.queue.root.parent.resolve()
        found = []
        # v1.0.86: also the paths inside lists and dicts of the payload -
        # C.3's last pass names its discs' readings in a list, and a web
        # helper got the rounds without them (every disc "not found")
        values = []

        def walk(value, depth: int = 0) -> None:
            if isinstance(value, str):
                values.append(value)
            elif depth < 4 and isinstance(value, dict):
                # v1.0.177: never the copies a helper of the network may
                # read on the storage (``mirror``): the round's own files
                for key, inner in value.items():
                    if key != "mirror":
                        walk(inner, depth + 1)
            elif depth < 4 and isinstance(value, (list, tuple)):
                for inner in value:
                    walk(inner, depth + 1)

        walk(job.get("payload") or {})
        for value in values:
            # v1.0.177: a file that moved to the storage goes as
            # kt_data/kt_media/... (the web site keeps only kt_data/...)
            media = self.media_relative(value)
            if media:
                found.append(media)
                continue
            # v1.0.127 (10 November: the relay hung 15 minutes over the
            # rounds of 1.5.14): only paths in the queue - never a name, a
            # path of another drive or of the network (each one looked up
            # on Windows, the network ones waiting for a share)
            if not value or len(value) > 400 or ("/" not in value and
                                                 "\\" not in value) or \
                    value.startswith(("\\\\", "//")) or ":" in value:
                continue
            try:
                candidate = (self.queue.root / value).resolve()
                if not candidate.exists():
                    continue
                relative = candidate.relative_to(base).as_posix()
            except (OSError, ValueError):
                continue
            if self.queue.root.name != "kt_work" and \
                    candidate.is_relative_to(self.queue.root.resolve()):
                relative = "kt_work/" + candidate.relative_to(
                    self.queue.root.resolve()).as_posix()
            if relative.startswith(("kt_work/", "kt_data/")):
                found.append(relative)
        return sorted(set(found))

    def outlet(self):
        """v1.0.105: where what goes to the relay is written now: the
        storage directly (at home, the storage there), the web site (not
        at home, or no storage known), or ``None`` (at home and the
        storage away: kept for the next look)."""
        if self.storage is None or not self.at_home():
            return self.client
        if not self.storage.reachable():
            if not self._held:
                logger.warning(t("log_relay_storage_held"),
                               str(self.storage.folder))
            self._held = True
            return None
        if self._held:
            logger.info(t("log_relay_storage_back"), str(self.storage.folder))
        self._held = False
        return self.storage

    def _there(self, relative: str, out=None) -> dict:
        """What the relay has under ``relative`` (path -> [size, mtime]):
        only what is not there as it is here is sent."""
        out = out or self.client
        return {str(e["path"]): [int(e.get("size", 0)), int(e.get("mtime", 0))]
                for e in out.tree(relative)}

    def send(self, job: dict, out=None) -> None:
        """One waiting round to the relay: its files, its code, itself
        (last, so that a helper never sees a round without its files)."""
        out = out or self.client
        files = self.payload_files(job)
        for relative in files:
            upload_tree(out, self._place(relative), relative,
                        self._there(relative, out))
        code = job.get("code")
        if code and (self.queue.root / "code" / str(code)).is_dir():
            relative = f"kt_work/code/{code}"
            upload_tree(out, self.queue.root / "code" / str(code),
                        relative, self._there(relative, out))
        record = dict(job, relay_files=files)
        if any(item.startswith(MEDIA_RELAY) for item in files):
            record["payload"] = self._media_payload(job.get("payload") or {})
        out.put_bytes(f"kt_work/jobs/{job['id']}.json",
                      json.dumps(record).encode("utf-8"))

    #: v1.0.180 (the owner: "Website ook gewoon af en toe proberen"): a
    #: site that did not take the version is tried again this often.
    SITE_AGAIN_S = 3600.0
    #: v1.0.227: the version whose refused release was said.
    _release_said = ""

    def release_once(self, out, now: float | None = None) -> bool:
        """v1.0.178 (the owner, 28 November: put on the web site every
        five minutes - "1 keer lijkt me toch genoeg"): a version is put
        there once. Written on the storage and the site still names the
        old one: through the site itself, once an hour until the site
        names it. True when something was sent."""
        now = time.time() if now is None else now
        sent = False
        if self.state.get("released") != self.version:
            if self._site_version() == self.version:
                self._mark(released=self.version, site_wait=None)
                return False
            # v1.0.227 (4 December: the zip on the storage was open and
            # could not be replaced - every pass broke off there, and the
            # web helpers got no rounds for an hour): said once, through
            # the site itself when the storage refuses, else next pass;
            # the rest of the pass goes on
            try:
                self.send_release(out)
            except OSError as exc:
                if self._release_said != self.version:
                    self._release_said = self.version
                    logger.warning(t("log_relay_release_storage"),
                                   self.version, str(exc)[:200])
                if out is self.client:
                    return False
                try:
                    self.send_release(self.client)
                except OSError:
                    return False
                out = self.client
            sent = True
            self._mark(released=self.version,
                       site_wait=None if out is self.client
                       else self.version, site_tried=0)
        if self.state.get("site_wait") != self.version or \
                now - float(self.state.get("site_tried") or 0) < \
                self.SITE_AGAIN_S:
            return sent
        self._mark(site_tried=now)
        if self._site_version() == self.version:
            self._mark(site_wait=None)
            return sent
        logger.info(t("log_relay_release_site"), self.version)
        try:
            self.send_release(self.client)
        except OSError as exc:
            logger.warning(t("log_relay_release_refused"), self.version,
                           exc)
            return True
        self._mark(site_wait=None)
        return True

    def _site_version(self) -> str:
        try:
            return str(self.client.ping().get("version") or "")
        except OSError:
            return ""

    def _mark(self, **values) -> None:
        for key, value in values.items():
            if value is None:
                self.state.pop(key, None)
            else:
                self.state[key] = value
        self._save()

    def send_release(self, out=None) -> None:
        """The program as a helper fetches it, packed, to the relay."""
        out = out or self.client
        data = release_zip(self.program_root)
        out.put_bytes(RELEASE, data)
        out.put_bytes(VERSION, self.version.encode("utf-8"))
        logger.info(t("log_relay_release"), self.version)


def release_zip(program_root: Path) -> bytes:
    """The program for a helper: a ``KaraokeTool`` folder in a zip,
    without what a helper does not need (:data:`LEAVE_OUT`)."""
    import io

    program_root = Path(program_root)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        # v1.0.72: left-out folders are not entered and links are never
        # followed (rglob went round in circles through kt_code)
        for path in filesystem.walk_files(program_root, LEAVE_OUT):
            relative = path.relative_to(program_root)
            if path.suffix in (".pyc", ".tmp") or \
                    relative.parts[0] in TOP_LEAVE_OUT:
                continue
            try:
                if path.stat().st_size > RELEASE_FILE_MAX:
                    logger.warning(t("log_relay_release_big"), relative)
                    continue
            except OSError:
                continue
            archive.write(path, ("KaraokeTool" / relative).as_posix())
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# The program: started with the window
# ---------------------------------------------------------------------------

_STATE: dict = {}


def away(config: dict | None) -> bool:
    """Is the main computer away from home? (Its ``home`` folder does not
    answer; without one: never.)"""
    home = str((config or {}).get("home") or "").strip()
    if not home:
        return False
    return not _answers(Path(home).exists, 15.0)


#: v1.0.294: a round of the publisher that takes longer is left for a
#: new one; and how often the log says it is still at work.
STUCK_S = 10 * 60.0
#: v1.0.342: so many times without an answer before it is said.
AWAY_AFTER = 3
ALIVE_S = 30 * 60.0
WATCH_S = 60.0


def start_publisher(queue: work_queue.Queue, config: dict,
                    program_root: Path, version: str,
                    every_s: float = SYNC_S) -> threading.Thread | None:
    if _STATE.get("thread") is not None:
        return None
    folder = storage_folder(config)
    publisher = Publisher(queue, Client(config["url"], config["key"]),
                          program_root, version,
                          storage=Storage(folder) if folder else None,
                          at_home=lambda: not away(config))

    # v1.0.294 (17 December: after the web server's reboot nothing went
    # to the web site from 13:22 and its helpers got no work; nothing was
    # said): every round of the publisher is timed; one that has not
    # ended after :data:`STUCK_S` is left and a new one begins (said in
    # the log), and every :data:`ALIVE_S` the log says it still works.
    beat = {"began": time.monotonic(), "ended": time.monotonic(),
            "generation": 0, "said": time.monotonic()}

    def keep(generation: int) -> None:
        said_away, missed = False, 0
        while beat["generation"] == generation:
            if _STATE.get("off"):
                # v1.0.75: switched off in the settings - no traffic
                time.sleep(every_s)
                continue
            beat["began"] = time.monotonic()
            try:
                counts = publisher.once()
                if beat["generation"] != generation:
                    return              # a newer one took over meanwhile
                if said_away:
                    logger.info(t("log_relay_back"))
                said_away, missed = False, 0
                if any(counts.values()):
                    logger.info(t("log_relay_synced"), counts["sent"],
                                counts["claimed"], counts["answers"],
                                counts["withdrawn"])
                if counts.get("direct"):
                    logger.info(t("log_relay_direct"), counts["direct"])
            except Exception as exc:  # noqa: BLE001 - never the program
                # v1.0.342 (the owner, 28 December: the site is on a slow
                # server that now and then has other work): one slow answer
                # is not away, some in a row are
                missed += 1
                if missed == AWAY_AFTER:
                    logger.warning(t("log_relay_away"), str(exc)[:200])
                    said_away = True
                elif not said_away:
                    logger.debug(t("log_relay_away"), str(exc)[:200])
            beat["ended"] = time.monotonic()
            if beat["ended"] - beat["said"] >= ALIVE_S:
                beat["said"] = beat["ended"]
                logger.info(t("log_relay_alive"),
                            round((beat["ended"] - beat["began"]), 1))
            time.sleep(every_s)

    def watch() -> None:
        while True:
            time.sleep(WATCH_S)
            if _STATE.get("off"):
                continue
            busy = beat["began"] > beat["ended"]
            if busy and time.monotonic() - beat["began"] > STUCK_S:
                beat["generation"] += 1
                beat["began"] = beat["ended"] = time.monotonic()
                logger.warning(t("log_relay_stuck"), round(STUCK_S / 60))
                fresh = threading.Thread(
                    target=keep, args=(beat["generation"],),
                    name=f"relay-{beat['generation']}", daemon=True)
                _STATE["thread"] = fresh
                fresh.start()

    thread = threading.Thread(target=keep, args=(0,), name="relay",
                              daemon=True)
    _STATE["thread"] = thread
    thread.start()
    threading.Thread(target=watch, name="relay-watch", daemon=True).start()
    return thread


def start(window) -> None:
    """A watcher of the window: the publisher, when the program has a
    relay set."""
    # v1.0.159: the site offers the helper version (a change of the
    # program alone is no update for the web helpers)
    from modules import HELPER_VERSION

    root = Path(work_queue.__file__).resolve().parents[1]
    _STATE["context"] = window._context
    raw = read_raw(root / "config" / CONFIG)
    queue = work_queue.queue_for(window._context).ensure()
    if raw.get("url") and raw.get("key"):
        offer_helper_config(queue.root, raw)
    config = program_config(root)
    if config is None:
        return
    _STATE["config"] = config
    start_publisher(queue, config, root, HELPER_VERSION)


def set_enabled(context, enabled: bool) -> None:
    """v1.0.75: the web site switched on or off from the settings, at
    once: the publisher stops or starts, and the helpers of the share are
    told (they stop or start going through it when the laptop is away)."""
    # v1.0.159: the site offers the helper version (a change of the
    # program alone is no update for the web helpers)
    from modules import HELPER_VERSION

    root = Path(work_queue.__file__).resolve().parents[1]
    raw = read_raw(root / "config" / CONFIG)
    raw["enabled"] = bool(enabled)
    write_settings(root, raw)
    _STATE["off"] = not enabled
    if context is None:
        return
    queue = work_queue.queue_for(context).ensure()
    if raw.get("url") and raw.get("key"):
        offer_helper_config(queue.root, raw)
    if enabled and _STATE.get("thread") is None:
        config = program_config(root)
        if config is not None:
            _STATE["config"] = config
            start_publisher(queue, config, root, HELPER_VERSION)
    logger.info(t("log_relay_switched"), t("relay_on") if enabled
                else t("relay_off"))


def write_settings(root: Path, data: dict) -> Path:
    path = Path(root) / "config" / CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_name(path.name + ".tmp")
    spare.write_text(json.dumps(data, indent=1), encoding="utf-8")
    spare.replace(path)
    return path


def before_tests(window) -> None:
    """B798: tests begun while this computer is away from home: the owner
    chooses whether it computes along (the start file says it with
    ``local``)."""
    asked = getattr(window, "_remote_local", None)
    window._remote_local = None
    config = _STATE.get("config")
    if asked is not None:
        work_queue.LOCAL_OFF = not bool(asked)
        return
    if config is None or not away(config):
        work_queue.LOCAL_OFF = False
        return
    from PySide6.QtWidgets import QMessageBox

    reply = QMessageBox.question(window, t("relay_away_title"),
                                 t("relay_away_ask"))
    work_queue.LOCAL_OFF = reply != QMessageBox.StandardButton.Yes
    logger.info(t("log_relay_local"),
                t("no") if work_queue.LOCAL_OFF else t("yes"))


# ---------------------------------------------------------------------------
# v1.0.75: the settings, and the files for the web server
# ---------------------------------------------------------------------------

#: What the server is set to when nothing is given (``"server"`` in
#: ``relay.json``).
SERVER_DEFAULTS = {"data": "/mnt/kt_nas/kt_relay", "store": "",
                   "stale_s": 1800, "worker_fresh_s": 600, "on": True,
                   # v1.0.84: what the server script sets up (SME Server)
                   "ibay": "Primary", "web": "karaoketool",
                   "mount": "/mnt/kt_nas", "nas": "", "nas_user": ""}
SCRIPT_NAME = "kt_server_setup.sh"
SCRIPT_TEMPLATE = Path(__file__).resolve().parent / "server_setup.sh.in"
#: v1.0.84: PHP's limits for the relay's pieces (read by php-fpm).
USER_INI = ("upload_max_filesize = 16M\npost_max_size = 16M\n"
            "max_execution_time = 300\nmemory_limit = 256M\n")
WEB_FOLDER = Path(__file__).resolve().parent / "web_relay"


def new_key() -> str:
    """A key as the README makes it (48 hex characters)."""
    import secrets

    return secrets.token_hex(24)


def server_settings(raw: dict) -> dict:
    settings = dict(SERVER_DEFAULTS)
    settings.update({k: v for k, v in (raw.get("server") or {}).items()
                     if k in SERVER_DEFAULTS})
    return settings


def _php(text: str) -> str:
    return "'" + str(text).replace("\\", "\\\\").replace("'", "\\'") + "'"


def config_php(raw: dict) -> str:
    """``config.php`` for the server from the settings: the data folder,
    the hash of the main key (the key itself never goes to the server),
    the store, the waits and whether the relay answers at all."""
    import hashlib

    key = str(raw.get("key") or "")
    if not key:
        raise RelayError(t("err_relay_no_key"))
    server = server_settings(raw)
    rows = ["<?php",
            "// KaraokeTool relay - made by the program (v1.0.75).",
            "// The folder where the relay keeps its queue.",
            f"const KT_DATA = {_php(server['data'])};",
            "// The SHA-256 of the main computer's key.",
            f"const KT_MAIN_KEY_SHA256 = "
            f"{_php(hashlib.sha256(key.encode()).hexdigest())};"]
    if server["store"]:
        rows += ["// The store of separations and transcriptions.",
                 f"const KT_STORE = {_php(server['store'])};"]
    rows += ["// A claim without a beat this long goes back (seconds).",
             f"const KT_STALE_S = {int(server['stale_s'])};",
             "// A worker status younger than this counts (seconds).",
             f"const KT_WORKER_FRESH_S = {int(server['worker_fresh_s'])};",
             "// false: the relay answers nothing (as without a key).",
             f"const KT_ENABLED = {'true' if server['on'] else 'false'};",
             ""]
    return "\n".join(rows)


def _shell(text: str) -> str:
    """A value for inside single quotes in the script."""
    return str(text).replace("'", "'\\''")


def server_script(raw: dict) -> str:
    """v1.0.84 (the owner: "een bash script die alles op de server checked
    en regelt aan de hand van de instellingen die worden opgegeven in het
    hoofdprogramma. Voor mij dus specifiek op een sme server (ondertussen
    11) ... en maak het reboot bestendig"): ``kt_server_setup.sh`` from
    the settings - the network storage mounted at every start (a systemd
    mount unit with a credentials file only root reads), the data and
    store folders writable for the web user, the ibay with PHP 8.1 or
    later and the storage in its ``PHPBaseDir``, ``AllowOverride`` through
    a custom template (kept by upgrades), the web files put back from a
    copy on the server when an upgrade emptied the web folder, and a
    service that does all this at every start. ``--check`` only says what
    is not right. Its messages are in the program's language."""
    import re as _re

    from modules import __version__

    server = server_settings(raw)
    data = str(server["data"]).rstrip("/")
    store = str(server["store"] or "").strip() or \
        (data.rsplit("/", 1)[0] + "/KT_overflow")
    values = {"VERSION": __version__,
              "MADE": time.strftime("%Y-%m-%d %H:%M"),
              "IBAY": server["ibay"], "WEBSUB": str(server["web"]).strip("/"),
              "MOUNT": str(server["mount"]).rstrip("/"), "NAS": server["nas"],
              "NAS_USER": server["nas_user"], "DATA": data, "STORE": store,
              # v1.0.342: the half of the key Kate's site is signed with
              "KATE_KEY": str(raw.get("kate_key") or "").strip()}
    text = SCRIPT_TEMPLATE.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"@{key}@", _shell(value))
    text = _re.sub(r"@(relay_sh_\d+)@",
                   lambda found: t(found.group(1)).replace('"', "'"), text)
    return text


def server_files(folder: Path, raw: dict) -> list[Path]:
    """``index.php``, ``.htaccess`` and ``config.php`` for the web folder
    of the server, in ``folder``; v1.0.84: also ``.user.ini`` (PHP's
    limits) and the script that sets the server up
    (:func:`server_script`). Returns what was written."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    text = config_php(raw)
    for name in ("index.php", ".htaccess"):
        shutil.copyfile(WEB_FOLDER / name, folder / name)
        written.append(folder / name)
    (folder / "config.php").write_text(text, encoding="utf-8")
    written.append(folder / "config.php")
    with open(folder / ".user.ini", "w", encoding="utf-8",
              newline="\n") as handle:
        handle.write(USER_INI)
    written.append(folder / ".user.ini")
    with open(folder / SCRIPT_NAME, "w", encoding="utf-8",
              newline="\n") as handle:
        handle.write(server_script(raw))
    written.append(folder / SCRIPT_NAME)
    return written


BACKUP_FOLDER = "relay_backups"


def backup_keys(root: Path, client=None) -> tuple[Path, bool]:
    """v1.0.75: the keys kept safe before the server changes: this
    computer's key, address and helper key, and the helpers' keys the
    relay knows (only their hashes and names - enough to put them back).
    ``config/relay_backups/relay_keys_<moment>.json``; the second value
    says whether the relay could be asked."""
    raw = read_raw(Path(root) / "config" / CONFIG)
    data = {"made": time.strftime("%Y-%m-%d %H:%M:%S"),
            "url": raw.get("url", ""), "key": raw.get("key", ""),
            "helper_key": raw.get("helper_key", ""), "helpers": None}
    asked = False
    if raw.get("url") and raw.get("key"):
        try:
            client = client or Client(raw["url"], raw["key"], timeout=30)
            data["helpers"] = client.keys()
            asked = True
        except RelayError as exc:
            data["helpers_error"] = str(exc)[:200]
    folder = Path(root) / "config" / BACKUP_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"relay_keys_{time.strftime('%Y%m%d_%H%M%S')}"
    target = folder / f"{stem}.json"
    number = 1
    while target.exists():                 # two in one second: both kept
        number += 1
        target = folder / f"{stem}_{number}.json"
    target.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return target, asked


def latest_backup(root: Path) -> dict | None:
    found = sorted((Path(root) / "config" / BACKUP_FOLDER).glob(
        "relay_keys_*.json"))
    for path in reversed(found):
        data = read_raw(path)
        if data.get("helpers"):
            return data
    return None


def restore_keys(root: Path, client=None) -> int:
    """The helpers' keys of the newest backup back on the relay (what it
    misses); returns how many were added."""
    backup = latest_backup(root)
    if backup is None:
        raise RelayError(t("err_relay_no_backup"))
    raw = read_raw(Path(root) / "config" / CONFIG)
    client = client or Client(raw["url"], raw["key"], timeout=30)
    return int(client.restore_keys(backup["helpers"]).get("added", 0))


#: v1.0.85: what belongs to one site (the rest is this computer's).
SITE_KEYS = ("url", "key", "home", "helper_key", "server")


def site_name(url: str) -> str:
    text = str(url or "").strip()
    for prefix in ("https://", "http://"):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
    return text.rstrip("/")


def known_sites(raw: dict) -> dict:
    """v1.0.85 (the owner: "Ook de mogelijkheid om van site te wisselen"):
    every site the program knows, ``{name: settings}``; the one in use
    under its name too."""
    out = {str(name): dict(site) for name, site in
           (raw.get("sites") or {}).items() if isinstance(site, dict)}
    if raw.get("url"):
        name = str(raw.get("site") or site_name(raw["url"]))
        out[name] = {key: raw[key] for key in SITE_KEYS if key in raw}
    return out


def use_site(raw: dict, name: str, site: dict | None = None) -> dict:
    """The settings with ``name`` in use: the site in use so far is kept
    among the others, the chosen one's address, keys and server side
    come to the front."""
    every = known_sites(raw)
    chosen = dict(site if site is not None else every.get(name) or {})
    out = {key: value for key, value in raw.items()
           if key not in SITE_KEYS}
    out.update({key: value for key, value in chosen.items()
                if key in SITE_KEYS})
    every[name] = {key: out[key] for key in SITE_KEYS if key in out}
    out["sites"] = every
    out["site"] = name
    return out


def switch_site(root: Path, context, name: str, site: dict | None = None
                ) -> dict:
    """Use another site from now on (written at once; the helpers of the
    share are told; the program's own publisher follows at its next
    start)."""
    raw = use_site(read_raw(Path(root) / "config" / CONFIG), name, site)
    write_settings(root, raw)
    if context is not None and raw.get("url") and raw.get("key"):
        try:
            offer_helper_config(work_queue.queue_for(context).ensure().root,
                                raw)
        except OSError:
            pass
    logger.info(t("log_relay_site"), name)
    return raw


def build_group(parent=None, context=None):
    """The group "Helpers through the web site" in the settings: on or
    off at once, the program's side (address, key, home folder, helper
    key) and the server's (folders, waits), and the server's files."""
    from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout,
                                   QGroupBox, QHBoxLayout, QLabel,
                                   QLineEdit, QMessageBox, QPushButton,
                                   QSpinBox, QVBoxLayout)

    root = Path(work_queue.__file__).resolve().parents[1]
    raw = read_raw(root / "config" / CONFIG)
    server = server_settings(raw)
    group = QGroupBox(t("relay_group"), parent)
    layout = QVBoxLayout(group)
    # v1.0.85: the sites, to switch between
    from PySide6.QtWidgets import QComboBox, QInputDialog

    site_row = QHBoxLayout()
    site_row.addWidget(QLabel(t("relay_site")))
    which = QComboBox()
    for name in known_sites(raw):
        which.addItem(name, name)
    current_site = {"name": str(raw.get("site") or site_name(
        raw.get("url") or ""))}
    which.setCurrentIndex(max(0, which.findData(current_site["name"])))
    site_row.addWidget(which, 1)
    new_site = QPushButton(t("relay_site_new"))
    site_row.addWidget(new_site)
    layout.addLayout(site_row)
    switch = QCheckBox(t("relay_enabled"))
    switch.setChecked(raw.get("enabled", True) is not False)
    layout.addWidget(switch)
    note = QLabel(t("relay_note"))
    note.setWordWrap(True)
    layout.addWidget(note)
    form = QFormLayout()
    url = QLineEdit(str(raw.get("url") or ""))
    url.setPlaceholderText("https://<site>/karaoketool/")
    form.addRow(t("relay_url"), url)

    def secret(value: str):
        row = QHBoxLayout()
        field = QLineEdit(value)
        field.setEchoMode(QLineEdit.Password)
        row.addWidget(field, 1)
        show = QCheckBox(t("relay_show"))
        show.toggled.connect(lambda on: field.setEchoMode(
            QLineEdit.Normal if on else QLineEdit.Password))
        row.addWidget(show)
        return row, field

    key_row, key = secret(str(raw.get("key") or ""))
    make = QPushButton(t("relay_new_key"))
    make.clicked.connect(lambda: key.setText(new_key()))
    key_row.addWidget(make)
    form.addRow(t("relay_key"), key_row)
    home = QLineEdit(str(raw.get("home") or ""))
    form.addRow(t("relay_home"), home)
    helper_row, helper_key = secret(str(raw.get("helper_key") or ""))
    form.addRow(t("relay_helper_key"), helper_row)
    data = QLineEdit(str(server["data"]))
    form.addRow(t("relay_server_data"), data)
    store = QLineEdit(str(server["store"]))
    store.setPlaceholderText(t("relay_server_store_default"))
    form.addRow(t("relay_server_store"), store)
    stale = QSpinBox()
    stale.setRange(60, 24 * 3600)
    stale.setValue(int(server["stale_s"]))
    stale.setSuffix(" s")
    form.addRow(t("relay_server_stale"), stale)
    fresh = QSpinBox()
    fresh.setRange(60, 24 * 3600)
    fresh.setValue(int(server["worker_fresh_s"]))
    fresh.setSuffix(" s")
    form.addRow(t("relay_server_fresh"), fresh)
    server_on = QCheckBox(t("relay_server_on"))
    server_on.setChecked(bool(server["on"]))
    form.addRow("", server_on)
    # v1.0.84: what the server script sets up
    setup_fields = {}
    for name in ("ibay", "web", "mount", "nas", "nas_user"):
        field = QLineEdit(str(server[name] or ""))
        field.setPlaceholderText(t(f"relay_server_{name}_hint"))
        form.addRow(t(f"relay_server_{name}"), field)
        setup_fields[name] = field
    layout.addLayout(form)

    def gathered() -> dict:
        found = read_raw(root / "config" / CONFIG)
        found.update({"url": url.text().strip(), "key": key.text().strip(),
                      "home": home.text().strip(),
                      "helper_key": helper_key.text().strip(),
                      "enabled": switch.isChecked(),
                      "server": {"data": data.text().strip(),
                                 "store": store.text().strip(),
                                 "stale_s": stale.value(),
                                 "worker_fresh_s": fresh.value(),
                                 "on": server_on.isChecked(),
                                 **{name: field.text().strip()
                                    for name, field in
                                    setup_fields.items()}}})
        for name in ("home", "helper_key"):
            if not found[name]:
                found.pop(name)
        return found

    def keep() -> None:
        found = gathered()
        name = current_site["name"] or site_name(found.get("url"))
        if name:
            found = use_site(found, name, {key: found[key] for key in
                                           SITE_KEYS if key in found})
            current_site["name"] = name
            if which.findData(name) < 0:
                which.addItem(name, name)
        write_settings(root, found)
        state.setText(t("relay_kept"))

    def show_site(site: dict) -> None:
        server_now = server_settings(site)
        url.setText(str(site.get("url") or ""))
        key.setText(str(site.get("key") or ""))
        home.setText(str(site.get("home") or ""))
        helper_key.setText(str(site.get("helper_key") or ""))
        data.setText(str(server_now["data"]))
        store.setText(str(server_now["store"]))
        stale.setValue(int(server_now["stale_s"]))
        fresh.setValue(int(server_now["worker_fresh_s"]))
        server_on.setChecked(bool(server_now["on"]))
        for name, field in setup_fields.items():
            field.setText(str(server_now[name] or ""))

    def pick_site(_index: int) -> None:
        name = which.currentData()
        if not name or name == current_site["name"]:
            return
        keep()                       # what was filled in stays with its site
        raw_now = switch_site(root, context, name)
        current_site["name"] = name
        show_site(raw_now)
        state.setText(t("relay_site_switched").format(name=name))

    def add_site() -> None:
        name, ok = QInputDialog.getText(group, t("relay_site_new"),
                                        t("relay_site_ask"))
        name = site_name(str(name or "").strip())
        if not ok or not name:
            return
        keep()
        current_site["name"] = name
        show_site({"url": "https://" + name + "/", "server": {}})
        which.blockSignals(True)
        if which.findData(name) < 0:
            which.addItem(name, name)
        which.setCurrentIndex(which.findData(name))
        which.blockSignals(False)
        state.setText(t("relay_site_fill"))

    which.currentIndexChanged.connect(pick_site)
    new_site.clicked.connect(add_site)

    def make_files() -> None:
        folder = QFileDialog.getExistingDirectory(
            group, t("relay_files_where"))
        if not folder:
            return
        try:
            written = server_files(Path(folder), gathered())
        except (OSError, RelayError) as exc:
            QMessageBox.warning(group, t("relay_group"), str(exc))
            return
        QMessageBox.information(group, t("relay_group"), t(
            "relay_files_made").format(
                files="\n".join(path.name for path in written),
                folder=folder))

    def copy_key() -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(key.text().strip())
        state.setText(t("relay_key_copied"))

    def open_site() -> None:
        import urllib.parse as parse

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        address = url.text().strip().rstrip("/") + "/index.php?" + \
            parse.urlencode({"k": key.text().strip()})
        QDesktopServices.openUrl(QUrl(address))

    def open_guide() -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(
            str(WEB_FOLDER / "README.md")))

    def backup() -> None:
        try:
            target, asked = backup_keys(root)
        except OSError as exc:
            QMessageBox.warning(group, t("relay_group"), str(exc))
            return
        QMessageBox.information(group, t("relay_group"), t(
            "relay_backup_made" if asked else "relay_backup_local").format(
                path=target))

    def restore() -> None:
        try:
            added = restore_keys(root)
        except (OSError, RelayError) as exc:
            QMessageBox.warning(group, t("relay_group"), str(exc))
            return
        state.setText(t("relay_restored").format(count=added))

    switch.toggled.connect(lambda on: set_enabled(context, on))
    tools = QHBoxLayout()
    for label, action in (("relay_copy_key", copy_key),
                          ("relay_open_site", open_site),
                          ("relay_backup", backup),
                          ("relay_restore", restore),
                          ("relay_guide", open_guide)):
        button = QPushButton(t(label))
        button.clicked.connect(action)
        tools.addWidget(button)
    layout.addLayout(tools)
    row = QHBoxLayout()
    state = QLabel()
    state.setStyleSheet("color: #666;")
    row.addWidget(state, 1)
    files = QPushButton(t("relay_files"))
    files.clicked.connect(make_files)
    row.addWidget(files)
    save = QPushButton(t("relay_keep"))
    save.clicked.connect(keep)
    row.addWidget(save)
    layout.addLayout(row)
    return group


def register(registry) -> None:
    registry.settings.append(build_group)
    registry.watchers.append(start)
    registry.before_tests.append(before_tests)
    import sys

    registry.relay = sys.modules[__name__]


TRANSLATIONS = {
    "nl": {
        "log_relay_release_site": "De website zag versie %s op de opslag niet; via de website zelf gezet",
        "log_relay_release_refused": "De website nam versie %s niet aan (%s); over een uur opnieuw",
        "log_relay_release_storage": "Versie %s kon niet klaargezet worden (%s); via de website, anders bij de volgende ronde opnieuw - de rondes gaan door",
        "log_relay_release_big": "Niet in het programma voor de helpers (te groot): %s",
        "relay_sh_41": "cifs-utils geïnstalleerd (nodig om de netwerkopslag te koppelen)",
        "relay_sh_42": "cifs-utils ontbreekt en kon niet geïnstalleerd worden: dnf install cifs-utils",
        "relay_sh_43": "$CREDENTIALS heeft geen gebruiker: voer dit script een keer met de hand uit",
        "relay_sh_44": "Gebruiker op $NAS: ",
        "relay_sh_45": "de ibay $IBAY is er niet (Primary hoort er altijd te zijn)",
        "relay_sh_46": "opslag wordt elke 2 minuten nagekeken en zo nodig opnieuw gekoppeld (cron)",
        "relay_sh_47": "geen waakhond voor de opslag (kt_nas_watch)",
        "relay_sh_48": "waakhond voor de opslag (elke 2 minuten)",
        "relay_sh_49": "kt-relay-check aangemeld in de SME-configuratie",
        "relay_sh_50": "kt-relay-check staat niet in de SME-configuratie",
        "relay_sh_52": "wachtmap voor een nieuwe aanmelding van de opslag gemaakt ($SPOOL)",
        "relay_sh_53": "geen wachtmap $SPOOL: een nieuw wachtwoord van de opslag kan niet via de website komen",
        "relay_sh_51": "de opslag is niet gekoppeld: geen mappen gemaakt onder het koppelpunt (de waakhond koppelt opnieuw)",
        "relay_site": "Site:",
        "relay_site_new": "Nieuwe site...",
        "relay_site_ask": "Adres van de nieuwe site, bijvoorbeeld tolot.net/karaoketool:",
        "relay_site_switched": "Gewisseld naar {name}. De helpers van de gedeelde map krijgen het meteen; het programma zelf na een herstart.",
        "relay_site_fill": "Vul de sleutels en de serverkant in en druk op Opslaan.",
        "log_relay_site": "Website voor helpers: %s",
        "relay_sh_01": "Voer dit uit als root.",
        "relay_sh_02": "Dit is geen SME Server (de opdracht 'db' ontbreekt).",
        "relay_sh_03": "bestanden bewaard in $KEEP",
        "relay_sh_04": "geen kopie van de bestanden in $KEEP: voer dit script een keer uit vanuit de map met index.php",
        "relay_sh_05": "Wachtwoord van $NAS_USER op $NAS: ",
        "relay_sh_06": "wachtwoord bewaard in $CREDENTIALS (alleen root kan het lezen)",
        "relay_sh_07": "$CREDENTIALS ontbreekt: voer dit script een keer met de hand uit",
        "relay_sh_08": "/etc/fstab koppelt $MOUNT ook: haal die regel weg, de service koppelt hem nu",
        "relay_sh_09": "$NAS wordt bij elke start gekoppeld op $MOUNT ($UNIT)",
        "relay_sh_10": "geen koppeling $UNIT",
        "relay_sh_11": "$MOUNT is gekoppeld",
        "relay_sh_12": "$MOUNT is niet gekoppeld (journalctl -u $UNIT zegt waarom)",
        "relay_sh_13": "$folder gemaakt",
        "relay_sh_14": "$folder ontbreekt",
        "relay_sh_15": "de webgebruiker kan schrijven in $folder",
        "relay_sh_16": "de webgebruiker kan niet schrijven in $folder",
        "relay_sh_17": "ibay $IBAY gemaakt",
        "relay_sh_18": "er is geen ibay $IBAY",
        "relay_sh_19": "ibay $IBAY",
        "relay_sh_20": "PHP mag bij $MOUNT (PHPBaseDir)",
        "relay_sh_21": "PHPBaseDir van $IBAY bevat $MOUNT niet",
        "relay_sh_22": "PHP $NOW voor de ibay",
        "relay_sh_23": "PHP $BEST voor de ibay",
        "relay_sh_24": "de ibay heeft PHP ${NOW:-standaard}, 8.1 of nieuwer is nodig",
        "relay_sh_25": "PHP $CLI",
        "relay_sh_26": "geen PHP 8.1 of nieuwer gevonden (installeer het, bijvoorbeeld: yum install php81-php-fpm)",
        "relay_sh_27": "AllowOverride All voor $WEB (eigen template, blijft bij upgrades)",
        "relay_sh_28": "geen templatestuk $FRAGMENT",
        "relay_sh_29": "Apache-templatestuk",
        "relay_sh_30": "$name in $WEB gezet",
        "relay_sh_31": "$name in $WEB wijkt af of ontbreekt",
        "relay_sh_32": "webbestanden in $WEB",
        "relay_sh_33": "wordt bij elke start nagekeken (kt-relay-check.service)",
        "relay_sh_34": "geen service kt-relay-check",
        "relay_sh_35": "service kt-relay-check",
        "relay_sh_36": "de site antwoordt (zonder sleutel: 'niet gevonden', zoals het hoort)",
        "relay_sh_37": "de site antwoordt",
        "relay_sh_38": "de site antwoordt $CODE (verwacht zonder sleutel: 404); zie /var/log/httpd/error_log",
        "relay_sh_39": "Alles in orde.",
        "relay_sh_40": "$PROBLEMS punt(en) om naar te kijken.",
        "relay_server_ibay": "Server: ibay",
        "relay_server_ibay_hint": "de ibay op de SME Server; Primary is de site zelf",
        "relay_server_web": "Server: map in de ibay",
        "relay_server_web_hint": "bijvoorbeeld karaoketool (het adres eindigt daarop)",
        "relay_server_mount": "Server: koppelpunt van de netwerkopslag",
        "relay_server_mount_hint": "bijvoorbeeld /mnt/kt_nas",
        "relay_server_nas": "Server: netwerkopslag (CIFS)",
        "relay_server_nas_hint": "bijvoorbeeld //192.168.1.10/share; leeg: niet koppelen",
        "relay_server_nas_user": "Server: gebruiker op de netwerkopslag",
        "relay_server_nas_user_hint": "het wachtwoord vraagt het script op de server zelf",
        "relay_copy_key": "Sleutel kopiëren",
        "relay_key_copied": "Sleutel gekopieerd.",
        "relay_open_site": "Site openen",
        "relay_backup": "Sleutels bewaren",
        "relay_restore": "Sleutels terugzetten",
        "relay_guide": "Handleiding",
        "relay_backup_made": "Bewaard in:\n{path}\n\nDe sleutel van deze pc, de helpersleutel en de sleutels van alle helpers op de website (hun hash en naam).",
        "relay_backup_local": "Bewaard in:\n{path}\n\nDe website antwoordde niet: alleen de sleutels van deze pc staan erin, niet die van de helpers op de website.",
        "relay_restored": "{count} helpersleutels teruggezet op de website.",
        "err_relay_no_backup": "Er is nog geen bewaarde lijst met helpersleutels.",
        "relay_group": "Helpers via de website",
        "relay_enabled": "Website voor helpers gebruiken",
        "relay_note": "Uit: het programma stuurt niets meer naar de website en de helpers op de gedeelde map gaan er ook niet meer via, ook niet als deze pc van huis is. Helpers die vanaf de website zijn geïnstalleerd, wachten tot hij weer aan staat.",
        "relay_url": "Adres",
        "relay_key": "Sleutel",
        "relay_show": "tonen",
        "relay_new_key": "Nieuwe sleutel",
        "relay_home": "Map die alleen thuis bereikbaar is",
        "relay_helper_key": "Sleutel voor de helpers van de gedeelde map",
        "relay_server_data": "Server: datamap",
        "relay_server_store": "Server: opslagmap",
        "relay_server_store_default": "leeg: KT_overflow naast de datamap",
        "relay_server_stale": "Server: ronde terug na zonder teken van leven",
        "relay_server_fresh": "Server: helper telt mee tot",
        "relay_server_on": "Server antwoordt (uit: alles 'niet gevonden')",
        "relay_keep": "Opslaan",
        "relay_kept": "Opgeslagen.",
        "relay_files": "Serverbestanden maken...",
        "relay_files_where": "Map voor de serverbestanden",
        "relay_files_made": "Gemaakt in {folder}:\n{files}\n\nZet ze op de server in een map en voer daar als root uit: bash kt_server_setup.sh. Het script richt de server in volgens deze instellingen (ook na een herstart). In config.php staat alleen de hash van de sleutel; de sleutel zelf blijft hier.",
        "relay_on": "aan",
        "relay_off": "uit",
        "log_relay_switched": "Website voor helpers: %s",
        "err_relay_no_key": "Er is nog geen sleutel; maak er een met 'Nieuwe sleutel'.",
        "log_relay_release": "Programma voor helpers op de website gezet (versie %s)",
        "log_relay_back": "Website voor helpers weer bereikbaar",
        "log_relay_away": "Website voor helpers niet bereikbaar: %s",
        "log_relay_synced": "Website voor helpers bijgewerkt: %s rondes erheen, %s daar opgepakt, %s antwoorden terug, %s weggehaald",
        "log_relay_local_key": "Website voor helpers: eigen sleutel gemaakt voor helper %s",
        "log_relay_local_key_failed": "Website voor helpers: sleutel voor helper %s niet gemaakt: %s",
        "log_relay_direct": "Daarvan %s rondes thuis direct op de opslag gezet (niet via de website)",
        "log_relay_file_busy": "%s is hier in gebruik en komt de volgende keer van de website (%s)",
        "log_relay_rest_on": "Website voor helpers: geen webhelper actief, de website rust (alleen nog eens per 5 minuten kijken)",
        "log_relay_rest_off": "Website voor helpers: een webhelper is er, de website loopt weer elke minuut mee",
        "log_relay_storage_held": "Opslag van de website (%s) thuis niet bereikbaar: de rondes blijven bewaard en worden over een minuut opnieuw geprobeerd",
        "log_relay_storage_back": "Opslag van de website (%s) weer bereikbaar: de rondes gaan er direct heen",
        "log_relay_local": "Deze pc rekent mee met de tests: %s",
        "log_relay_start_asked": "Tests gevraagd via de website",
        "log_relay_orphan_back": "Ronde %s terug naar de helpers thuis: webhelper %s is er niet meer",
        "relay_away_title": "Niet thuis",
        "relay_away_ask": "Deze pc is niet op het thuisnetwerk. De helpers werken via de website.\n\nRekent deze pc zelf ook mee?",
    },
    "en": {
        "log_relay_release_site": "The web site did not see version %s on the storage; put there through the site itself",
        "log_relay_release_refused": "The web site did not take version %s (%s); again in an hour",
        "log_relay_release_storage": "Version %s could not be put out (%s); through the web site, else again next pass - the rounds go on",
        "log_relay_release_big": "Not in the program for the helpers (too large): %s",
        "relay_sh_41": "cifs-utils installed (needed to mount the network storage)",
        "relay_sh_42": "cifs-utils is missing and could not be installed: dnf install cifs-utils",
        "relay_sh_43": "$CREDENTIALS has no user: run this script once by hand",
        "relay_sh_44": "User on $NAS: ",
        "relay_sh_45": "the ibay $IBAY is not there (Primary should always be there)",
        "relay_sh_46": "storage looked at every 2 minutes and mounted again when needed (cron)",
        "relay_sh_47": "no watch on the storage (kt_nas_watch)",
        "relay_sh_48": "watch on the storage (every 2 minutes)",
        "relay_sh_49": "kt-relay-check known to the SME configuration",
        "relay_sh_50": "kt-relay-check is not in the SME configuration",
        "relay_sh_52": "spool for a new login of the storage made ($SPOOL)",
        "relay_sh_53": "no spool $SPOOL: a new password of the storage cannot come through the web site",
        "relay_sh_51": "the storage is not mounted: no folders made under the mount point (the watch mounts again)",
        "relay_site": "Site:",
        "relay_site_new": "New site...",
        "relay_site_ask": "Address of the new site, for example tolot.net/karaoketool:",
        "relay_site_switched": "Switched to {name}. The helpers of the share get it at once; the program itself after a restart.",
        "relay_site_fill": "Fill in the keys and the server's side and press Keep.",
        "log_relay_site": "Web site for helpers: %s",
        "relay_sh_01": "Run this as root.",
        "relay_sh_02": "This is no SME Server (the command 'db' is missing).",
        "relay_sh_03": "files kept in $KEEP",
        "relay_sh_04": "no copy of the files in $KEEP: run this script once from the folder with index.php",
        "relay_sh_05": "Password of $NAS_USER on $NAS: ",
        "relay_sh_06": "password kept in $CREDENTIALS (only root can read it)",
        "relay_sh_07": "$CREDENTIALS is missing: run this script once by hand",
        "relay_sh_08": "/etc/fstab mounts $MOUNT too: take that line out, the service mounts it now",
        "relay_sh_09": "mount of $NAS on $MOUNT at every start ($UNIT)",
        "relay_sh_10": "no mount unit $UNIT",
        "relay_sh_11": "$MOUNT is mounted",
        "relay_sh_12": "$MOUNT is not mounted (journalctl -u $UNIT says why)",
        "relay_sh_13": "made $folder",
        "relay_sh_14": "$folder is missing",
        "relay_sh_15": "the web user can write in $folder",
        "relay_sh_16": "the web user cannot write in $folder",
        "relay_sh_17": "ibay $IBAY made",
        "relay_sh_18": "there is no ibay $IBAY",
        "relay_sh_19": "ibay $IBAY",
        "relay_sh_20": "PHP may reach $MOUNT (PHPBaseDir)",
        "relay_sh_21": "PHPBaseDir of $IBAY does not hold $MOUNT",
        "relay_sh_22": "PHP $NOW for the ibay",
        "relay_sh_23": "PHP $BEST for the ibay",
        "relay_sh_24": "the ibay has PHP ${NOW:-default}, 8.1 or later is needed",
        "relay_sh_25": "PHP $CLI",
        "relay_sh_26": "no PHP 8.1 or later found (install it, for example: yum install php81-php-fpm)",
        "relay_sh_27": "AllowOverride All for $WEB (custom template, survives upgrades)",
        "relay_sh_28": "no template fragment $FRAGMENT",
        "relay_sh_29": "Apache template fragment",
        "relay_sh_30": "$name put in $WEB",
        "relay_sh_31": "$name in $WEB differs or is missing",
        "relay_sh_32": "web files in $WEB",
        "relay_sh_33": "checked at every start (kt-relay-check.service)",
        "relay_sh_34": "no service kt-relay-check",
        "relay_sh_35": "service kt-relay-check",
        "relay_sh_36": "the site answers (without a key: 'not found', as it should)",
        "relay_sh_37": "the site answers",
        "relay_sh_38": "the site answers $CODE (expected 404 without a key); see /var/log/httpd/error_log",
        "relay_sh_39": "All right.",
        "relay_sh_40": "$PROBLEMS thing(s) to look at.",
        "relay_server_ibay": "Server: ibay",
        "relay_server_ibay_hint": "the ibay on the SME Server; Primary is the site itself",
        "relay_server_web": "Server: folder in the ibay",
        "relay_server_web_hint": "for example karaoketool (the address ends in it)",
        "relay_server_mount": "Server: mount point of the network storage",
        "relay_server_mount_hint": "for example /mnt/kt_nas",
        "relay_server_nas": "Server: network storage (CIFS)",
        "relay_server_nas_hint": "for example //192.168.1.10/share; empty: no mount",
        "relay_server_nas_user": "Server: user on the network storage",
        "relay_server_nas_user_hint": "the script asks the password on the server itself",
        "relay_copy_key": "Copy key",
        "relay_key_copied": "Key copied.",
        "relay_open_site": "Open the site",
        "relay_backup": "Keep the keys",
        "relay_restore": "Put the keys back",
        "relay_guide": "Guide",
        "relay_backup_made": "Kept in:\n{path}\n\nThis computer's key, the helper key and the keys of every helper on the web site (their hash and name).",
        "relay_backup_local": "Kept in:\n{path}\n\nThe web site did not answer: only this computer's keys are in it, not those of the helpers on the web site.",
        "relay_restored": "{count} helper keys put back on the web site.",
        "err_relay_no_backup": "There is no kept list of helper keys yet.",
        "relay_group": "Helpers through the web site",
        "relay_enabled": "Use the web site for helpers",
        "relay_note": "Off: the program sends nothing to the web site any more and the helpers of the share do not go through it either, not even when this computer is away from home. Helpers installed from the web site wait until it is on again.",
        "relay_url": "Address",
        "relay_key": "Key",
        "relay_show": "show",
        "relay_new_key": "New key",
        "relay_home": "Folder only reachable at home",
        "relay_helper_key": "Key for the helpers of the share",
        "relay_server_data": "Server: data folder",
        "relay_server_store": "Server: store folder",
        "relay_server_store_default": "empty: KT_overflow beside the data folder",
        "relay_server_stale": "Server: a round back after no sign of life for",
        "relay_server_fresh": "Server: a helper counts for",
        "relay_server_on": "Server answers (off: everything 'not found')",
        "relay_keep": "Keep",
        "relay_kept": "Kept.",
        "relay_files": "Make the server files...",
        "relay_files_where": "Folder for the server files",
        "relay_files_made": "Made in {folder}:\n{files}\n\nPut them in a folder on the server and run there as root: bash kt_server_setup.sh. The script sets the server up from these settings (after a restart too). config.php holds only the hash of the key; the key itself stays here.",
        "relay_on": "on",
        "relay_off": "off",
        "log_relay_switched": "Web site for helpers: %s",
        "err_relay_no_key": "There is no key yet; make one with 'New key'.",
        "log_relay_release": "Program for helpers put on the web site (version %s)",
        "log_relay_back": "Web site for helpers reachable again",
        "log_relay_away": "Web site for helpers not reachable: %s",
        "log_relay_synced": "Web site for helpers updated: %s rounds sent, %s taken there, %s answers back, %s withdrawn",
        "log_relay_local_key": "Web site for helpers: own key made for helper %s",
        "log_relay_local_key_failed": "Web site for helpers: key for helper %s not made: %s",
        "log_relay_direct": "Of those, %s rounds put on the storage directly at home (not through the web site)",
        "log_relay_file_busy": "%s is in use here and comes from the web site next time (%s)",
        "log_relay_rest_on": "Web site for helpers: no web helper active, the web site rests (a look every 5 minutes only)",
        "log_relay_rest_off": "Web site for helpers: a web helper is there, the web site keeps up every minute again",
        "log_relay_storage_held": "Storage of the web site (%s) not reachable at home: the rounds are kept and tried again in a minute",
        "log_relay_storage_back": "Storage of the web site (%s) reachable again: the rounds go there directly",
        "log_relay_local": "This computer computes along with the tests: %s",
        "log_relay_start_asked": "Tests asked through the web site",
        "log_relay_orphan_back": "Round %s back to the helpers at home: web helper %s is gone",
        "relay_away_title": "Not at home",
        "relay_away_ask": "This computer is not on the home network. The helpers work through the web site.\n\nShould this computer compute along as well?",
    },
}
