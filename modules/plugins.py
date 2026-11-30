"""Parts for home and private use only, kept apart (v1.0.46, B735).

Some parts of the program may serve the owner at home but may not be
published: readers of lyrics sites whose terms forbid fetching by a
program, links that use a key of the owner's, a maker's song list. They
live in the folder ``private`` beside ``modules``; the publishable copy
(``tools/github_export.py``) leaves that folder out, and the program
works without it - with fewer lyrics sources and search links only.

Every module in ``private`` (a name not starting with ``_``) may have a
``register(registry)`` that adds to the :class:`Registry`:

* ``sites`` - :class:`modules.lyrics_sites.Site` entries, with their
  ``finders`` (``name -> finder(artist, title, fetch)``) and ``parsers``
  (``name -> parse(html) -> lines``);
* ``links`` - ``provider(artist, title, look_up) -> [SongLink]``: links
  to a song (a video of it), ``look_up`` allows asking a service;
* ``settings`` - ``build(parent, context) -> QWidget``: a group in the
  settings tab.

A module's ``TRANSLATIONS`` (``{"nl": {...}, "en": {...}}``) are added to
the program's table: the texts of a private part stay with it.

``KT_NO_PRIVATE=1`` in the environment loads nothing (to test the
publishable program).

v1.0.84 (the owner: "Per prive onderdeel een aparte subdir. Ook een
aparte zip bij oplevering. Echt behandelen als plugin, dus ook pas
knoppen aanwezig, instelling-mogelijkheid, etc, hebben naar de prive
onderdelen als dat stukje geinstalleerd is"): every private part is a
folder of its own, ``private/<part>/`` with its code in ``__init__.py``,
a ``plugin.json`` (its titles and the parts it ``needs``) and its piece
of the manual (``manual_nl.md``, ``manual_en.md``). A part is installed
when its folder is there, and is delivered as a zip of its own. A part
whose needs are not installed is not loaded (it says so in the log).
Files of the old layout (``private/<part>.py``) are moved aside at the
first start.
"""
from __future__ import annotations

import importlib
import logging
import os
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .translations import t

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[1]
FOLDER = _ROOT / "private"
#: Set to load nothing.
OFF_VARIABLE = "KT_NO_PRIVATE"


@dataclass
class Registry:
    sites: list = field(default_factory=list)
    finders: dict[str, Callable] = field(default_factory=dict)
    parsers: dict[str, Callable] = field(default_factory=dict)
    links: list[Callable] = field(default_factory=list)
    settings: list[Callable] = field(default_factory=list)
    #: v1.0.50: ``build() -> TestAction`` - an experiment of a private
    #: part in the test panel.
    tests: list[Callable] = field(default_factory=list)
    #: v1.0.56: ``start(window)`` - called once when the window stands;
    #: a private part that watches something for the owner (B771).
    watchers: list[Callable] = field(default_factory=list)
    #: v1.0.64: ``kind -> handler(job, queue, stop)`` - rounds of a
    #: private part (its tests through the queue).
    kinds: dict = field(default_factory=dict)
    #: v1.0.63 (B798): ``hook(window)`` - called before tests start.
    before_tests: list[Callable] = field(default_factory=list)
    #: v1.0.63 (B798): the private part that carries the queue over the
    #: internet (a module), for the helper.
    relay: object | None = None
    #: The modules that registered (their names).
    loaded: list[str] = field(default_factory=list)
    #: v1.0.84: the parts that are there (folder name -> plugin.json).
    parts: dict = field(default_factory=dict)
    #: v1.0.84: parts that could not load because a part they need is
    #: missing (name -> the missing ones).
    missing: dict = field(default_factory=dict)


_registry: Registry | None = None
_lock = threading.Lock()


def folder() -> Path:
    return FOLDER


def enabled() -> bool:
    return os.environ.get(OFF_VARIABLE, "") not in ("1", "true", "yes")


def registry() -> Registry:
    """What the private parts added (loaded once)."""
    global _registry
    with _lock:
        if _registry is None:
            _registry = _load()
        return _registry


def reset() -> None:
    """Load again at the next use (tests; a plug-in put in place)."""
    global _registry
    with _lock:
        _registry = None


def installed() -> bool:
    return bool(registry().loaded)


def part_info(path: Path) -> dict:
    """What ``plugin.json`` of a part says (empty when there is none)."""
    import json

    try:
        found = json.loads((Path(path) / "plugin.json").read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def part_folders(base: Path | None = None) -> list[Path]:
    """v1.0.84: the folders of the parts that are there."""
    base = Path(base or folder())
    if not base.is_dir():
        return []
    return sorted(path for path in base.iterdir()
                  if path.is_dir() and not path.name.startswith(("_", "."))
                  and (path / "__init__.py").is_file())


def tidy_old_layout(base: Path | None = None) -> list[Path]:
    """v1.0.84: a part that came as ``private/<part>.py`` (up to v1.0.83)
    and is now a folder: the old file goes aside, beside the program in
    ``_to_delete`` (never deleted), so it cannot shadow the folder."""
    import shutil
    import time

    base = Path(base or folder())
    moved = []
    if not base.is_dir():
        return moved
    aside = base.parent.parent / "_to_delete" / \
        f"private_old_layout_{time.strftime('%Y%m%d_%H%M%S')}"
    for path in sorted(base.glob("*.py")):
        if path.name.startswith("_"):
            continue
        if (base / path.stem / "__init__.py").is_file():
            aside.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(path), str(aside / path.name))
                moved.append(path)
            except OSError:
                pass
    old_web = base / "web_relay"
    if old_web.is_dir() and (base / "relay" / "web_relay").is_dir():
        aside.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(old_web), str(aside / "web_relay"))
            moved.append(old_web)
        except OSError:
            pass
    return moved


def manual_pieces(language: str) -> list[tuple[str, str]]:
    """v1.0.84: the manual of every installed part in ``language``
    (``(title, markdown)``), the other language when that is missing."""
    out = []
    reg = registry()
    for name in reg.loaded:
        path = folder() / name
        info = reg.parts.get(name) or {}
        titles = info.get("title") or {}
        text = ""
        for code in (language, "en", "nl"):
            candidate = path / f"manual_{code}.md"
            if candidate.is_file():
                try:
                    text = candidate.read_text(encoding="utf-8")
                except OSError:
                    text = ""
                break
        if text:
            out.append((str(titles.get(language) or titles.get("en")
                            or name), text))
    return out


def _load() -> Registry:
    found = Registry()
    base = folder()
    if not enabled() or not (base / "__init__.py").is_file():
        return found
    parent = str(base.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    try:
        moved = tidy_old_layout(base)
        if moved:
            logger.info(t("log_plugins_old_layout"), len(moved))
    except OSError:
        pass
    folders = part_folders(base)
    present = {path.name for path in folders}
    for path in folders:
        found.parts[path.name] = part_info(path)
    for path in folders:
        needs = [str(name) for name in
                 found.parts[path.name].get("needs") or []]
        lacking = [name for name in needs if name not in present]
        if lacking:
            found.missing[path.name] = lacking
            logger.warning(t("log_plugin_needs"), path.name,
                           ", ".join(lacking))
            continue
        name = f"{base.name}.{path.name}"
        try:
            module = importlib.import_module(name)
            from . import translations

            translations.add(getattr(module, "TRANSLATIONS", None))
            register = getattr(module, "register", None)
            if callable(register):
                register(found)
            found.loaded.append(path.name)
        except Exception:  # noqa: BLE001 - one plug-in, not the program
            logger.exception(t("log_plugin_failed"), path.name)
    if found.loaded:
        logger.info(t("log_plugins_loaded"), ", ".join(found.loaded))
    return found
