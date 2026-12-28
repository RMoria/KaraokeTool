"""v1.0.281: the Hugging Face login for murmel, from the settings.

The owner, 14 December: "Ook een optie om in instellingen de murmel naam
en ww te zetten zodat het vanuit het programma kan en dat ik niet iedere
pc hoef te benaderen" - murmel-flash's model is gated: a computer needs to
be logged in to Hugging Face once (C.19: it ran on two of seven).
Hugging Face takes no password from a program, only an access token (made
on huggingface.co under Settings > Access Tokens, kind "read"); the name
is kept beside it to know whose it is.

* **Kept** in ``config\\hf_login.json``: the name, and the token protected
  by Windows (:mod:`modules.secret_box`, DPAPI).
* **Here**: the token in Hugging Face's own place
  (``%USERPROFILE%\\.cache\\huggingface\\token``, or ``HF_HOME``).
* **The helpers** (:func:`send`): a task for each computer that has a key
  of its own at the web site, the token sealed with that key (as the
  login of the shares, :mod:`modules.storage_login`) - the queue and the
  web site never see it; the helper puts it in its own place.

Never in a log, a report or a zip.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.16"
FILE = "hf_login.json"
TASK = "set_hf_token"
WAIT_S = 6 * 3600.0


def load(config_dir) -> dict:
    """``{"user", "token"}`` (empty when nothing was saved)."""
    from . import secret_box

    try:
        found = json.loads((Path(config_dir) / FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict) or not found.get("token"):
        return {}
    token = secret_box.unprotect(str(found["token"]))
    return {"user": str(found.get("user") or ""), "token": token or ""}


def save(config_dir, user: str, token: str) -> Path:
    from . import secret_box

    path = Path(config_dir) / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_name(path.name + ".tmp")
    spare.write_text(json.dumps({"user": str(user).strip(),
                                 "token": secret_box.protect(token.strip()),
                                 "at": time.strftime("%Y-%m-%d %H:%M")}),
                     encoding="utf-8")
    spare.replace(path)
    return path


def token_place() -> Path:
    home = os.environ.get("HF_HOME")
    if home:
        return Path(home) / "token"
    return Path.home() / ".cache" / "huggingface" / "token"


def put_here(token: str, place: Path | None = None) -> bool:
    """The token where Hugging Face's own code looks for it."""
    place = place or token_place()
    try:
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(token.strip(), encoding="utf-8")
        return True
    except OSError:
        return False


def set_hf_token(sealed: str) -> dict:
    """Task, on a helper: the token sealed for it, into its own place.
    v1.0.296: sealed with the open half of its own key pair
    (:func:`modules.secret_box.seal_for`), or - as before - with its own
    key of the web site."""
    from . import secret_box

    if secret_box.is_for_pair(sealed):
        token = secret_box.unseal_own(sealed)
        if not token:
            return {"ok": False, "why": "not for this pair"}
    else:
        home = Path(os.environ.get("KT_HELPER_HOME") or ".")
        try:
            key = str(json.loads((home / "relay.json").read_text(
                encoding="utf-8")).get("key") or "")
        except (OSError, ValueError, AttributeError):
            key = ""
        token = secret_box.unseal(key, sealed) if key else None
        if not token:
            return {"ok": False, "why": "no key or not for this helper"}
    done = put_here(token)
    if done:
        # murmel may run here now: the helper says so at its next start
        from . import murmel_trial

        try:
            murmel_trial.install_root().mkdir(parents=True, exist_ok=True)
            # v1.0.317: tried again at once; it says "murmel" once it ran
            murmel_trial.fresh_key()
        except OSError:
            pass
    return {"ok": done, "why": "" if done else "token not written"}


def helper_states(queue_root: Path) -> dict[str, dict]:
    """v1.0.296: per computer of a helper what its lanes say: the open
    half of its pair (``seal_key``) and whether it has murmel."""
    from . import work_queue

    out: dict[str, dict] = {}
    folder = Path(queue_root) / "workers"
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else ():
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(status, dict):
            continue
        host = str(status.get("host") or work_queue.host_of(
            str(status.get("worker") or "")))
        if not host:
            continue
        entry = out.setdefault(host, {"seal_key": "", "murmel": False})
        if status.get("seal_key"):
            entry["seal_key"] = str(status["seal_key"])
        if "murmel" in (status.get("can") or []):
            entry["murmel"] = True
    return out


def send(context, token: str, cancelled=lambda: False,
         only: list[str] | None = None) -> dict:
    """The token to every helper (``only``: to these computers), sealed
    with its own pair, else its own key of the web site; answered beside.
    ``{"sent", "no_key"}``; v1.0.296: every answer said in the log."""
    import threading

    from . import download_route, secret_box, storage_login, work_queue

    queue = work_queue.queue_for(context).ensure()
    keys = storage_login.helper_keys(queue.root)
    states = helper_states(queue.root)
    own = work_queue._safe(work_queue.host_name())
    hosts = sorted({str(data.get("host")) for data in
                    queue.registered_helpers() if data.get("host")}
                   | {host for host, state in states.items()
                      if state.get("seal_key")})
    if only is not None:
        wanted = {host.lower() for host in only}
        hosts = [host for host in hosts if host.lower() in wanted]
    jobs, no_key = [], []
    for host in hosts:
        safe = work_queue._safe(host)
        if safe == own:
            continue
        pair = (states.get(host) or {}).get("seal_key")
        sealed = secret_box.seal_for(pair, token.strip()) if pair else None
        if sealed is None and safe in keys:
            sealed = secret_box.seal(keys[safe], token.strip())
        if sealed is None:
            no_key.append(host)
            continue
        jobs.append(download_route._job(TASK, {"sealed": sealed}, host,
                                        f"murmel {host}", CODE))
    counts = {"sent": len(jobs), "done": 0, "no_key": no_key}
    _mark_sent(context, [job["for"] for job in jobs])

    def on_answer(answer: dict) -> None:
        found = download_route._result(answer)
        host = (answer.get("job") or {}).get("for", "")
        if found.get("ok"):
            counts["done"] += 1
            logger.info(t("log_hf_helper_ok"), host)
        else:
            # v1.0.298: where it went wrong it is tried again at the next
            # look, not a day later
            _mark_sent(context, [host], now=0.0)
            logger.warning(t("log_hf_helper_failed"), host,
                           found.get("why") or (answer.get("result") or {})
                           .get("failed") or "-")

    def wait() -> None:
        try:
            download_route._run(context, jobs, cancelled, on_answer,
                                WAIT_S, code=CODE)
            logger.info(t("log_hf_helpers"), counts["sent"], counts["done"],
                        ", ".join(no_key) or "-")
        except Exception:  # noqa: BLE001 - said, never the program
            logger.exception(t("log_hf_failed"))

    if jobs:
        threading.Thread(target=wait, daemon=True, name="hf_login").start()
    return counts


#: v1.0.296: when a helper last got the token (``config\hf_sent.json``).
SENT_FILE = "hf_sent.json"
#: A helper without murmel gets it again after this long at the soonest.
AGAIN_S = 24 * 3600.0
LOOK_S = 30 * 60.0


def _mark_sent(context, hosts: list[str], now: float | None = None) -> None:
    path = Path(context.paths.config_dir) / SENT_FILE
    try:
        sent = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sent = {}
    if not isinstance(sent, dict):
        sent = {}
    for host in hosts:
        sent[str(host)] = time.time() if now is None else now
    try:
        path.write_text(json.dumps(sent), encoding="utf-8")
    except OSError:
        pass


def missing(context, now: float | None = None) -> list[str]:
    """The helpers that can be sealed for, have no murmel and did not
    get the token in the last :data:`AGAIN_S` (a new or reinstalled
    helper, or one where it went wrong)."""
    from . import work_queue

    now = time.time() if now is None else now
    try:
        sent = json.loads((Path(context.paths.config_dir) / SENT_FILE)
                          .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sent = {}
    own = work_queue.host_name().lower()
    queue = work_queue.queue_for(context).ensure()
    return [host for host, state in sorted(helper_states(queue.root).items())
            if state.get("seal_key") and not state.get("murmel")
            and host.lower() != own
            and now - float((sent or {}).get(host) or 0) >= AGAIN_S]


def keep_up(context, stop=None) -> None:
    """v1.0.296 (the owner: every helper should get it by itself): every
    half hour, the token to the helpers in :func:`missing`."""
    while stop is None or not stop.is_set():
        try:
            own = load(context.paths.config_dir)
            hosts = missing(context) if own.get("token") else []
            if hosts:
                logger.info(t("log_hf_again"), ", ".join(hosts))
                send(context, own["token"], only=hosts)
        except Exception:  # noqa: BLE001 - a look, never the program
            logger.debug(t("log_hf_failed"), exc_info=True)
        if stop is not None:
            stop.wait(LOOK_S)
        else:
            time.sleep(LOOK_S)


def renew(context, user: str, token: str) -> dict:
    """Saved, put here, sent to the helpers."""
    save(context.paths.config_dir, user, token)
    here = put_here(token)
    return {"here": here, "helpers": send(context, token)}
