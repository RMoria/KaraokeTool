"""v1.0.209: the models looked at for newer versions (with M.2, once a day).

The owner, 3 December: "Bij de upstarten-versie-check taak, worden ook
alle modellen e.d. nagekeken op updates?" - until now only yt-dlp and
ffmpeg were. The models of Hugging Face (Whisper, murmel, ...) lie in
its cache (:func:`modules.whisper.hub_cache_dir`) with the revision they
were fetched at (``models--<org>--<name>/refs/main``); the revision there
now is asked of Hugging Face. A newer one is **said** (the log, M.2 on the
board, ``config\\model_updates.json``), never fetched by itself: a model
that changes changes every measurement, and that has to be a choice.

The other models stay as they are: the Roformer models are files of a
fixed name (a newer model is another file), RapidOCR and PARSeq come
with their Python package (``requirements.txt``).
"""
from __future__ import annotations

import json
import logging
import time
import urllib.request
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

STATE = "model_updates.json"
EVERY_S = 86400.0
API = "https://huggingface.co/api/models/{repo}"


def local_models(cache: Path) -> dict[str, str]:
    """``org/name`` -> the revision kept, for every model in the cache."""
    out = {}
    try:
        folders = sorted(Path(cache).glob("models--*"))
    except OSError:
        return out
    for folder in folders:
        parts = folder.name.split("--")[1:]
        if len(parts) < 2:
            continue
        try:
            revision = (folder / "refs" / "main").read_text(
                encoding="utf-8").strip()
        except OSError:
            continue
        out["/".join(parts)] = revision
    return out


def remote_revision(repo: str, get=None) -> str:
    get = get or (lambda url: urllib.request.urlopen(url, timeout=20)
                  .read().decode("utf-8", "replace"))
    try:
        return str(json.loads(get(API.format(repo=repo))).get("sha") or "")
    except Exception:  # noqa: BLE001 - not known now
        return ""


def check(cache: Path, get=None) -> list[dict]:
    """``[{"model", "here", "there"}]`` for every model with a newer
    revision on Hugging Face."""
    newer = []
    for repo, here in local_models(cache).items():
        there = remote_revision(repo, get)
        if there and there != here:
            newer.append({"model": repo, "here": here[:10],
                          "there": there[:10]})
    return newer


def due(config_dir: Path, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    try:
        last = float(json.loads((Path(config_dir) / STATE).read_text(
            encoding="utf-8")).get("at") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        last = 0.0
    return now - last >= EVERY_S


def look(config_dir: Path, cache: Path | None = None, get=None,
         now: float | None = None) -> list[dict] | None:
    """Once a day: the models with a newer version, said in the log and
    kept in ``config\\model_updates.json``; ``None`` when not due."""
    from . import whisper

    now = time.time() if now is None else now
    if not due(config_dir, now):
        return None
    cache = Path(cache) if cache is not None else whisper.hub_cache_dir()
    newer = check(cache, get)
    for row in newer:
        logger.info(t("log_model_newer"), row["model"], row["here"],
                    row["there"])
    if not newer:
        logger.info(t("log_models_current"),
                    len(local_models(cache)))
    try:
        (Path(config_dir) / STATE).write_text(json.dumps(
            {"at": now, "newer": newer}, indent=1), encoding="utf-8")
    except OSError:
        pass
    return newer
