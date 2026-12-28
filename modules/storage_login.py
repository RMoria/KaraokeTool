"""v1.0.224: the login of the shares, kept safe - M.7.

The owner, 4 December: "ivm verdachte activiteit moest mijn microsoft
wachtwoord worden gewijzigd. Zorg dat er in instellingen een veilige plek
komt waar ik usernaam en wachtwoord kan invullen, zodat shares eventueel
opnieuw kunnen worden geactiveerd, ook web-server" - Pav (the storage)
and MainPC (the program, the queue) share with that account.

* **Kept** in ``config\\storage_login.json``: the user, and the password
  protected by Windows (:mod:`modules.secret_box`, DPAPI - only the owner
  on this computer reads it back). A file of before (v1.0.177) with the
  password as it is, is protected the first time it is read.
* **Here** (:func:`apply`): Windows' own credential store gets it for
  every server of the shares (``cmdkey``), so Windows connects again by
  itself; a share that does not answer is connected at once (``net
  use``).
* **The helpers of the share** (:func:`send`): a task for each computer
  (``set_login``), the login sealed with that helper's own key of the web
  site - the queue and the web site never see the password; there it
  goes into the helper's own credential store, with its share of the
  queue and the storage.
* **The web server** (:func:`to_server`): through the web site with the
  main key (https); the site puts it where only the server's watch takes
  it, which mounts the storage again with it.

Never in a log, a report or a zip: the logs name servers only.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.7"
FILE = "storage_login.json"
TASK = "set_login"
#: How long a helper has to take its task.
WAIT_S = 6 * 3600.0


def load(config_dir) -> dict:
    """``{"user", "password"}`` (empty when nothing was saved)."""
    from . import secret_box

    path = Path(config_dir) / FILE
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict) or not found.get("user"):
        return {}
    stored = str(found.get("password") or "")
    password = secret_box.unprotect(stored)
    if password is None:
        # v1.0.177 kept it as it is: protected now
        password = stored
        try:
            save(config_dir, str(found["user"]), password)
        except OSError:
            pass
    return {"user": str(found["user"]), "password": password}


def save(config_dir, user: str, password: str) -> Path:
    from . import secret_box

    path = Path(config_dir) / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_name(path.name + ".tmp")
    spare.write_text(json.dumps({"user": str(user).strip(),
                                 "password": secret_box.protect(password),
                                 "at": time.strftime("%Y-%m-%d %H:%M")}),
                     encoding="utf-8")
    spare.replace(path)
    return path


def server_of(share: str) -> str:
    """``\\\\10.0.0.242\\g`` -> ``10.0.0.242``."""
    parts = [part for part in str(share).replace("/", "\\").split("\\")
             if part]
    return parts[0] if parts else ""


def share_of(path: str) -> str:
    """``\\\\server\\share`` of a network path (``""`` for a local one)."""
    from . import media_mirror

    text = str(path or "").replace("/", "\\")
    return media_mirror.share_of(text) if text.startswith("\\\\") else ""


def shares_here(config_dir) -> list[str]:
    """The shares of this program: the storage."""
    from . import media_mirror

    share = share_of(media_mirror.target_of(Path(config_dir)) or "")
    return [share] if share else []


def apply(user: str, password: str, shares, run=None,
          answers=None) -> dict:
    """The login in Windows' credential store for every server of
    ``shares``; a share that does not answer connected now. The counts
    (no password in them)."""
    from . import media_mirror, proc

    out = {"servers": 0, "connected": 0, "failed": []}
    shares = [share for share in dict.fromkeys(shares) if share]
    if not sys.platform.startswith("win") and run is None:
        return out
    run = run or (lambda args: proc.run(args, timeout=60, check=False))
    answers = answers or media_mirror._answers
    for server in dict.fromkeys(server_of(share) for share in shares):
        if not server:
            continue
        try:
            done = run(["cmdkey", f"/add:{server}", f"/user:{user}",
                        f"/pass:{password}"])
            if getattr(done, "returncode", 1) == 0:
                out["servers"] += 1
            else:
                out["failed"].append(server)
        except Exception:  # noqa: BLE001 - said, never the password
            out["failed"].append(server)
    for share in shares:
        if answers(share):
            continue
        try:
            done = run(["net", "use", share, password, f"/user:{user}",
                        "/persistent:yes"])
            if getattr(done, "returncode", 1) == 0:
                out["connected"] += 1
            else:
                out["failed"].append(share)
        except Exception:  # noqa: BLE001
            out["failed"].append(share)
    return out


def set_login(sealed: str, shares: list) -> dict:
    """Task, on a helper: the login sealed with its own key of the web
    site, into its own credential store - for ``shares`` and its own
    share of the queue."""
    from . import secret_box

    home = Path(os.environ.get("KT_HELPER_HOME") or ".")
    if secret_box.is_for_pair(sealed):
        # v1.0.296: sealed with the open half of this helper's own pair
        text = secret_box.unseal_own(sealed)
    else:
        try:
            key = str(json.loads((home / "relay.json").read_text(
                encoding="utf-8")).get("key") or "")
        except (OSError, ValueError, AttributeError):
            key = ""
        text = secret_box.unseal(key, sealed) if key else None
    if text is None:
        return {"ok": False, "why": "no key or not for this helper"}
    found = json.loads(text)
    own = []
    try:
        own.append(share_of((home / "share.txt").read_text(
            encoding="utf-8").strip()))
    except OSError:
        pass
    done = apply(found["user"], found["password"], list(shares) + own)
    return dict(done, ok=not done["failed"])


def helper_keys(queue_root: Path) -> dict[str, str]:
    """``{computer: its key of the web site}`` of the helpers of the
    share (``relay_helpers``, made by the program)."""
    out = {}
    folder = Path(queue_root) / "relay_helpers"
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("key"):
            out[path.stem] = str(data["key"])
    return out


def send(context, user: str, password: str, cancelled=lambda: False,
         background: bool = True) -> dict:
    """The login to every helper of the share that has a key of its own
    (a task for its computer; ``background``: answered beside, the counts
    of now); ``{"sent", "done", "failed", "no_key"}``."""
    from . import download_route, secret_box, work_queue

    queue = work_queue.queue_for(context).ensure()
    keys = helper_keys(queue.root)
    own = work_queue._safe(work_queue.host_name())
    hosts = sorted({str(data.get("host")) for data in
                    queue.registered_helpers()
                    if data.get("via") != "web" and data.get("host")})
    shares = shares_here(context.paths.config_dir)
    text = json.dumps({"user": user, "password": password})
    from . import hf_login

    states = hf_login.helper_states(queue.root)
    jobs, no_key = [], []
    for host in hosts:
        safe = work_queue._safe(host)
        if safe == own:
            continue
        # v1.0.296: the helper's own pair first, else its key of the site
        pair = (states.get(host) or {}).get("seal_key")
        sealed = secret_box.seal_for(pair, text) if pair else None
        if sealed is None and safe in keys:
            sealed = secret_box.seal(keys[safe], text)
        if sealed is None:
            no_key.append(host)
            continue
        jobs.append(download_route._job(
            TASK, {"sealed": sealed, "shares": shares}, host,
            f"login {host}", CODE))
    counts = {"sent": len(jobs), "done": 0, "failed": [], "no_key": no_key}

    def on_answer(answer: dict) -> None:
        host = download_route._host_of(answer)
        found = download_route._result(answer)
        if found.get("ok"):
            counts["done"] += 1
            logger.info(t("log_login_helper_done"), host)
        else:
            counts["failed"].append(host)
            logger.warning(t("log_login_helper_failed"), host)

    if jobs:
        # the helpers take it when they can (asleep: later) - beside
        def wait() -> None:
            try:
                download_route._run(context, jobs, cancelled, on_answer,
                                    WAIT_S, code=CODE)
                logger.info(t("log_login_helpers"), counts["sent"],
                            counts["done"],
                            ", ".join(counts["failed"]) or "-",
                            ", ".join(no_key) or "-")
            except Exception:  # noqa: BLE001 - said, never the program
                logger.exception(t("log_login_failed"))

        if background:
            import threading

            threading.Thread(target=wait, daemon=True,
                             name="storage_login_helpers").start()
        else:
            wait()
    return counts


def to_server(context, user: str, password: str) -> bool:
    """The login to the web server (through the web site, main key)."""
    from . import plugins, run_code

    relay = plugins.registry().relay
    if relay is None:
        return False
    config = relay.program_config(run_code.program_root())
    if config is None:
        return False
    relay.Client(config["url"], config["key"]).nas_login(user, password)
    return True


def renew(context, user: str, password: str,
          cancelled=lambda: False) -> dict:
    """Saved, here, to the web server and to the helpers (the button in
    the settings); the counts."""
    from . import test_board

    save(context.paths.config_dir, user, password)
    test_board.running(CODE, phase=t("m7_here"))
    here = apply(user, password, shares_here(context.paths.config_dir))
    logger.info(t("log_login_here"), here["servers"], here["connected"],
                ", ".join(here["failed"]) or "-")
    test_board.running(CODE, phase=t("m7_server"))
    try:
        server = to_server(context, user, password)
    except Exception as exc:  # noqa: BLE001 - said, then the helpers
        logger.warning(t("log_login_server_failed"), str(exc)[:200])
        server = False
    if server:
        logger.info(t("log_login_server"))
    helpers = send(context, user, password, cancelled)
    test_board.done(CODE)
    return {"here": here, "server": server, "helpers": helpers}


def reconnect(config_dir, target: str | None) -> bool:
    """At the start of the copy to the storage: when it does not answer,
    connected with the saved login (v1.0.177's place, kept safe now)."""
    found = load(config_dir)
    share = share_of(target or "")
    if not found or not share:
        return False
    return not apply(found["user"], found["password"], [share])["failed"]
