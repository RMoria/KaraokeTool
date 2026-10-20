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


def _load() -> Registry:
    found = Registry()
    base = folder()
    if not enabled() or not (base / "__init__.py").is_file():
        return found
    parent = str(base.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    for path in sorted(base.glob("*.py")):
        if path.name.startswith("_"):
            continue
        name = f"{base.name}.{path.stem}"
        try:
            module = importlib.import_module(name)
            from . import translations

            translations.add(getattr(module, "TRANSLATIONS", None))
            register = getattr(module, "register", None)
            if callable(register):
                register(found)
                found.loaded.append(path.stem)
        except Exception:  # noqa: BLE001 - one plug-in, not the program
            logger.exception(t("log_plugin_failed"), path.name)
    if found.loaded:
        logger.info(t("log_plugins_loaded"), ", ".join(found.loaded))
    return found
