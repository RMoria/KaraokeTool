"""The sites the original lyrics are fetched from (v1.0.42, B715).

The program looks a song up on several sites and compares what they give
(:mod:`modules.lyrics_fetch`). Which sites, and in which order, is the
owner's: the settings show the list, every site can be switched off, and he
can add a site of his own with nothing more than its search address and
what the address of a song page on it looks like - the text on such a page
is found the way it is found on any lyrics page (the longest run of short
lines).

What he chose is kept in ``config/lyrics_sites.json``: an update of the
program never touches it.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[1]
#: Where the owner's choice is kept.
SETTINGS_FILE = _ROOT / "config" / "lyrics_sites.json"


@dataclass(frozen=True)
class Site:
    """One site. A built-in one has finding code of its own; one the owner
    added has a search address and the mark of a song page."""

    name: str
    label: str
    home: str
    builtin: bool = True
    #: Search address with ``{artist}``, ``{title}`` or ``{query}``.
    search: str = ""
    #: What the address of a song page holds (plain text, or ``re:`` and a
    #: regular expression).
    link: str = ""
    #: v1.0.43: on unless the owner switches it off (a site known to
    #: refuse automatic fetching starts off)
    default_on: bool = True

    def as_dict(self) -> dict:
        return asdict(self)


#: The sites the program knows by itself. v1.0.46 (B735): the readers of
#: sites whose terms forbid fetching by a program are private parts
#: (:mod:`modules.plugins`); this one is an open database.
BUILTIN: tuple[Site, ...] = (
    Site("lrclib", "LRCLIB", "https://lrclib.net"),
)
#: The first order when the private parts are there too (as before).
FIRST_ORDER = ("songteksten", "genius", "lrclib")


def builtin_sites() -> tuple[Site, ...]:
    """The program's own sites and those of the private parts, in their
    first order."""
    from . import plugins

    known = {site.name: site for site in BUILTIN}
    for site in plugins.registry().sites:
        known.setdefault(site.name, site)
    order = [n for n in FIRST_ORDER if n in known]
    order += [n for n in known if n not in order]
    return tuple(known[n] for n in order)


def _clean_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:40]


def load(path: Path | None = None) -> dict:
    """The owner's choice: ``order`` (names), ``off`` (names) and
    ``custom`` (his own sites as plain data)."""
    try:
        data = json.loads((path or SETTINGS_FILE).read_text(
            encoding="utf-8"))
        if isinstance(data, dict):
            return {"order": list(data.get("order") or []),
                    "off": list(data.get("off") or []),
                    "on": list(data.get("on") or []),
                    "custom": [dict(item) for item in data.get("custom") or []
                               if isinstance(item, dict)]}
    except (OSError, ValueError):
        pass
    return {"order": [], "off": [], "on": [], "custom": []}


def save(choice: dict, path: Path | None = None) -> None:
    target = path or SETTINGS_FILE
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(choice, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_lyrics_sites_not_saved"), exc)


def custom_site(item: dict) -> Site | None:
    name = _clean_name(item.get("name") or item.get("label") or "")
    search = str(item.get("search") or "").strip()
    if not name or not search.startswith(("http://", "https://")) or not \
            any(mark in search for mark in ("{artist}", "{title}",
                                            "{query}")):
        return None
    return Site("custom-" + name, str(item.get("label") or name),
                re.sub(r"^(https?://[^/]+).*$", r"\1", search),
                builtin=False, search=search,
                link=str(item.get("link") or "").strip())


def sites(choice: dict | None = None) -> list[tuple[Site, bool]]:
    """Every site, in the owner's order, with whether it is on. A built-in
    site that came with a newer version and is not in his order yet comes
    at the end of it, switched on."""
    choice = load() if choice is None else choice
    known = {site.name: site for site in builtin_sites()}
    for item in choice.get("custom") or []:
        site = custom_site(item)
        if site is not None:
            known[site.name] = site
    order = [name for name in choice.get("order") or [] if name in known]
    order += [name for name in known if name not in order]
    off = set(choice.get("off") or [])
    on = set(choice.get("on") or [])
    return [(known[name], name in on or (name not in off and
                                         known[name].default_on))
            for name in order]


def active_sources(choice: dict | None = None) -> tuple[str, ...]:
    """The names of the sites that are on, in their order."""
    return tuple(site.name for site, on in sites(choice) if on)


def site_named(name: str, choice: dict | None = None) -> Site | None:
    return next((site for site, _on in sites(choice) if site.name == name),
                None)


# -- in the settings ------------------------------------------------------------

def try_site(name: str, artist: str, title: str, fetch=None) -> str:
    """One site asked for one song, now: what it gave, in a sentence."""
    from . import lyrics_fetch

    finder = lyrics_fetch.finder_for(name)
    if finder is None:
        return t("lyrics_sites_try_no_finder")
    fetch = fetch or lyrics_fetch.http_fetch
    try:
        page = finder(artist, title, fetch)
        if page is None:
            return t("lyrics_sites_try_no_page")
        raw = str(page) if isinstance(page, lyrics_fetch.Text) \
            else fetch(page)
        lines = lyrics_fetch.parse_lyrics(name, raw)
    except (lyrics_fetch.FetchError, OSError, ValueError) as exc:
        return t("lyrics_sites_try_failed").format(error=str(exc)[:200])
    if not lines:
        # what the page was instead: often a check whether a person asks
        found = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
        title = re.sub(r"\s+", " ", found.group(1)).strip()[:120] \
            if found else "-"
        return t("lyrics_sites_try_empty").format(page=page, title=title)
    shown = [line for line in lines if line][:2]
    return t("lyrics_sites_try_found").format(
        count=sum(1 for line in lines if line), page=page,
        start=" / ".join(shown))


def build_group(parent=None):
    """The group in the settings tab: the sites, their order, on or off,
    and the owner's own."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QGroupBox, QHBoxLayout, QLabel,
                                   QListWidget, QListWidgetItem, QPushButton,
                                   QVBoxLayout)

    from . import site_pace

    group = QGroupBox(t("lyrics_sites_group"), parent)
    layout = QVBoxLayout(group)
    note = QLabel(t("lyrics_sites_note"))
    note.setWordWrap(True)
    note.setStyleSheet("color: #666;")
    layout.addWidget(note)
    listing = QListWidget()
    listing.setMinimumHeight(150)
    layout.addWidget(listing)
    state = {"choice": load()}

    def fill(select: str | None = None) -> None:
        listing.blockSignals(True)
        listing.clear()
        for site, on in sites(state["choice"]):
            item = QListWidgetItem(
                site.label + ("" if site.builtin
                              else "  " + t("lyrics_sites_own")))
            item.setData(Qt.UserRole, site.name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if on else Qt.Unchecked)
            hint = t(f"lyrics_site_hint_{site.name}") if site.builtin \
                else site.search
            # v1.0.328: how often this location asks it, and any rest
            how = site_pace.said(site.name)
            item.setText(f"{item.text()}  -  {how}")
            item.setToolTip(f"{site.home}\n{hint}\n{how}")
            listing.addItem(item)
            if site.name == select:
                listing.setCurrentItem(item)
        listing.blockSignals(False)

    def remember() -> None:
        names, off, on = [], [], []
        for row in range(listing.count()):
            item = listing.item(row)
            names.append(item.data(Qt.UserRole))
            (on if item.checkState() == Qt.Checked else off).append(
                item.data(Qt.UserRole))
        state["choice"]["order"], state["choice"]["off"] = names, off
        state["choice"]["on"] = on
        save(state["choice"])

    def current() -> str | None:
        item = listing.currentItem()
        return None if item is None else item.data(Qt.UserRole)

    def move(step: int) -> None:
        row = listing.currentRow()
        if row < 0 or not 0 <= row + step < listing.count():
            return
        name = current()
        item = listing.takeItem(row)
        listing.insertItem(row + step, item)
        remember()
        fill(name)

    def own_index(name: str) -> int | None:
        for number, item in enumerate(state["choice"]["custom"]):
            site = custom_site(item)
            if site is not None and site.name == name:
                return number
        return None

    def edit(name: str | None = None) -> None:
        number = own_index(name) if name else None
        if name and number is None:
            return                          # a built-in site: on/off only
        before = state["choice"]["custom"][number] if number is not None \
            else {}
        answer = ask_site(group, before)
        if answer is None:
            return
        if number is None:
            state["choice"]["custom"].append(answer)
        else:
            state["choice"]["custom"][number] = answer
        remember()
        site = custom_site(answer)
        fill(site.name if site else None)

    def remove() -> None:
        number = own_index(current() or "")
        if number is None:
            return
        del state["choice"]["custom"][number]
        remember()
        fill()

    def try_it() -> None:
        from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

        name = current()
        if not name:
            return
        text, ok = QInputDialog.getText(group, t("lyrics_sites_try"),
                                        t("lyrics_sites_try_ask"),
                                        text="Queen - Bohemian Rhapsody")
        if not ok or "-" not in text:
            return
        artist, title = (part.strip() for part in text.split("-", 1))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            said = try_site(name, artist, title)
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.information(group, t("lyrics_sites_try"), said)

    listing.itemChanged.connect(lambda _item: remember())
    buttons = QHBoxLayout()
    for key, action in (("lyrics_sites_up", lambda: move(-1)),
                        ("lyrics_sites_down", lambda: move(1)),
                        ("lyrics_sites_add", lambda: edit(None)),
                        ("lyrics_sites_edit", lambda: edit(current())),
                        ("lyrics_sites_remove", remove),
                        ("lyrics_sites_try", try_it)):
        button = QPushButton(t(key))
        button.clicked.connect(action)
        buttons.addWidget(button)
    buttons.addStretch()
    layout.addLayout(buttons)
    fill()
    return group


def ask_site(parent, before: dict) -> dict | None:
    """The owner's own site: a name, its search address and the mark of a
    song page."""
    from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout,
                                   QLabel, QLineEdit, QMessageBox)

    dialog = QDialog(parent)
    dialog.setWindowTitle(t("lyrics_sites_add"))
    form = QFormLayout(dialog)
    label = QLineEdit(str(before.get("label", "")))
    search = QLineEdit(str(before.get("search", "")))
    search.setPlaceholderText("https://example.com/search?q={query}")
    link = QLineEdit(str(before.get("link", "")))
    link.setPlaceholderText("/lyrics/")
    form.addRow(t("lyrics_sites_name"), label)
    form.addRow(t("lyrics_sites_search"), search)
    form.addRow(t("lyrics_sites_link"), link)
    explain = QLabel(t("lyrics_sites_explain"))
    explain.setWordWrap(True)
    form.addRow(explain)
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    form.addRow(box)
    while dialog.exec():
        answer = {"name": label.text().strip(), "label": label.text().strip(),
                  "search": search.text().strip(), "link": link.text().strip()}
        if custom_site(answer) is not None:
            return answer
        QMessageBox.warning(dialog, t("lyrics_sites_add"),
                            t("lyrics_sites_invalid"))
    return None
