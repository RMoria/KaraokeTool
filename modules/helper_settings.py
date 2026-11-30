"""The helper's settings, behind a small button in its window (v1.0.84).

The owner: "Helper heeft een kleine settings knop met submenu nodig.
Lokaal adres om naar te kijken (als ik hoofdprogramma en helper even in
een ander netwerk heb) en web-adres (en eventueel de sleutel waarmee die
is aangemeld op de site)(ook mogelijkheid om bij web-server aan te
melden)".

* **The main program's address** - the KaraokeTool folder on the share
  the helper looks at (``share.txt`` in the helper's folder). The helper
  finds the laptop by itself when it moves within a network; in another
  network the owner types the address here.
* **The web site** (only when the private part ``relay`` is installed) -
  its address and the helper's key; **Sign in** asks the site whether it
  knows the key and keeps both (``relay.json``), so the helper goes
  through the site when the laptop is away.

The new address counts from the helper's next look for the laptop (a
minute at most); the web site from its next start.

v1.0.85 (the owner: "Ook de mogelijkheid om van site te wisselen ... En
dus ook in de helper de mogelijkheid om site en interne hoofdprogramma
ip te wisselen"): the helper keeps every site it knew (``sites`` in
``relay.json``, and the backups the web installer leaves when it
installs over a helper that was there: ``relay.json.backup_<moment>``)
and every address of the main program it was given (``shares.json``);
both windows offer them to choose from.
"""
from __future__ import annotations

import json
from pathlib import Path

from .translations import t

SHARE_FILE = "share.txt"
WEB_FILE = "relay.json"
SHARES_FILE = "shares.json"
BACKUP_GLOB = "relay.json.backup_*"


def read_share(home: Path) -> str:
    try:
        return (Path(home) / SHARE_FILE).read_text(
            encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def share_ok(share: str) -> bool:
    """Is the program there (its code and its work folder)?"""
    share = str(share or "").strip()
    if not share:
        return False
    base = Path(share)
    try:
        return (base / "modules" / "__init__.py").is_file()
    except OSError:
        return False


def known_shares(home: Path) -> list[str]:
    """v1.0.85: the addresses of the main program this helper was given,
    the one in use first."""
    out = []
    current = read_share(home)
    if current:
        out.append(current)
    try:
        kept = json.loads((Path(home) / SHARES_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        kept = []
    for share in kept if isinstance(kept, list) else []:
        if str(share).strip() and str(share).strip() not in out:
            out.append(str(share).strip())
    return out


def write_share(home: Path, share: str) -> None:
    """Use ``share`` from now on, and remember it among the others."""
    share = str(share).strip()
    Path(home).mkdir(parents=True, exist_ok=True)
    every = known_shares(home)
    (Path(home) / SHARE_FILE).write_text(share + "\n", encoding="utf-8")
    every = [share] + [other for other in every if other != share]
    (Path(home) / SHARES_FILE).write_text(json.dumps(every, indent=1),
                                          encoding="utf-8")


def relay_part():
    """The private part that talks to the web site, ``None`` when it is
    not installed."""
    try:
        from . import plugins

        return plugins.registry().relay
    except Exception:  # noqa: BLE001 - no part: no web site
        return None


def read_web(home: Path) -> dict:
    try:
        found = json.loads((Path(home) / WEB_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def site_name(url: str) -> str:
    """A site's name: its address without the scheme."""
    text = str(url or "").strip()
    for prefix in ("https://", "http://"):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
    return text.rstrip("/")


def sites(home: Path) -> dict:
    """v1.0.85: every site this helper knows, ``{name: {"url", "key"}}``:
    the one in use, the ones kept, and those of the backups an
    installation left."""
    out: dict = {}
    data = read_web(home)
    if data.get("url"):
        out[site_name(data["url"])] = {"url": data["url"],
                                       "key": data.get("key", "")}
    for name, site in (data.get("sites") or {}).items():
        if isinstance(site, dict) and site.get("url"):
            out.setdefault(str(name), {"url": site["url"],
                                       "key": site.get("key", "")})
    for backup in sorted(Path(home).glob(BACKUP_GLOB), reverse=True):
        try:
            site = json.loads(backup.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(site, dict) and site.get("url"):
            out.setdefault(site_name(site["url"]),
                           {"url": site["url"], "key": site.get("key", "")})
    return out


def write_web(home: Path, url: str, key: str) -> dict:
    """Use this site from now on; the one used so far is kept among the
    sites (what else was there stays)."""
    data = read_web(home)
    kept = data.get("sites") if isinstance(data.get("sites"), dict) else {}
    if data.get("url"):
        kept[site_name(data["url"])] = {"url": data["url"],
                                        "key": data.get("key", "")}
    url, key = str(url).strip(), str(key).strip()
    kept[site_name(url)] = {"url": url, "key": key}
    data.update({"url": url, "key": key, "enabled": True, "sites": kept})
    data.setdefault("always", False)
    Path(home).mkdir(parents=True, exist_ok=True)
    (Path(home) / WEB_FILE).write_text(json.dumps(data, indent=1),
                                       encoding="utf-8")
    return data


def sign_in(url: str, key: str, part=None) -> tuple[bool, str]:
    """Ask the site whether it knows this key: ``(known, what it said)``."""
    part = part if part is not None else relay_part()
    if part is None:
        return False, t("helper_settings_no_web")
    if not str(url).strip() or not str(key).strip():
        return False, t("helper_settings_web_empty")
    try:
        part.Client(str(url).strip().rstrip("/") + "/",
                    str(key).strip(), timeout=20).ping()
    except Exception as exc:  # noqa: BLE001 - every way it can fail
        return False, t("helper_settings_web_failed").format(
            error=str(exc)[:200])
    return True, t("helper_settings_web_ok")


# ---------------------------------------------------------------------------
# The window's part
# ---------------------------------------------------------------------------

def button(parent, home: Path):
    """The small button with its menu."""
    from PySide6.QtWidgets import QMenu, QToolButton

    tool = QToolButton(parent)
    tool.setText("⚙")
    tool.setToolTip(t("helper_settings_tip"))
    tool.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    menu = QMenu(tool)
    menu.addAction(t("helper_settings_share"),
                   lambda: ask_share(parent, home))
    if relay_part() is not None:
        menu.addAction(t("helper_settings_web"),
                       lambda: ask_web(parent, home))
    tool.setMenu(menu)
    return tool


def ask_share(parent, home: Path) -> None:
    """The address of the main program: one of those it knows, or a new
    one."""
    from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                                   QLabel, QMessageBox, QVBoxLayout)

    dialog = QDialog(parent)
    dialog.setWindowTitle(t("helper_settings_share"))
    layout = QVBoxLayout(dialog)
    label = QLabel(t("helper_settings_share_ask"))
    label.setWordWrap(True)
    layout.addWidget(label)
    choice = QComboBox()
    choice.setEditable(True)
    for share in known_shares(home):
        choice.addItem(share)
    layout.addWidget(choice)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                               | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.resize(560, 140)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    text = choice.currentText().strip().strip('"')
    if not text:
        return
    if not share_ok(text) and QMessageBox.question(
            parent, t("helper_settings_share"),
            t("helper_settings_share_missing").format(share=text)) != \
            QMessageBox.StandardButton.Yes:
        return
    write_share(home, text)
    QMessageBox.information(parent, t("helper_settings_share"),
                            t("helper_settings_share_kept"))


def ask_web(parent, home: Path) -> None:
    from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                                   QFormLayout, QLabel, QLineEdit,
                                   QPushButton, QVBoxLayout)

    from PySide6.QtWidgets import QComboBox

    data = read_web(home)
    known = sites(home)
    dialog = QDialog(parent)
    dialog.setWindowTitle(t("helper_settings_web"))
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    # v1.0.85: the sites it knows, to switch between
    which = QComboBox()
    which.addItem(t("helper_settings_site_new"), "")
    for name in known:
        which.addItem(name, name)
    form.addRow(t("helper_settings_site"), which)
    url = QLineEdit(str(data.get("url") or ""))
    url.setPlaceholderText("https://<site>/karaoketool/")
    form.addRow(t("helper_settings_web_url"), url)
    key = QLineEdit(str(data.get("key") or ""))
    key.setEchoMode(QLineEdit.EchoMode.Password)
    form.addRow(t("helper_settings_web_key"), key)
    show = QCheckBox(t("helper_settings_show"))
    show.toggled.connect(lambda on: key.setEchoMode(
        QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
    form.addRow("", show)
    layout.addLayout(form)
    state = QLabel(t("helper_settings_web_note"))
    state.setWordWrap(True)
    layout.addWidget(state)
    check = QPushButton(t("helper_settings_sign_in"))
    layout.addWidget(check)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                               | QDialogButtonBox.StandardButton.Cancel)
    layout.addWidget(buttons)

    def try_it() -> None:
        known, said = sign_in(url.text(), key.text())
        state.setText(said)
        if known:
            write_web(home, url.text(), key.text())

    def pick(_index: int) -> None:
        site = known.get(which.currentData() or "")
        url.setText(site["url"] if site else "")
        key.setText(site["key"] if site else "")

    which.setCurrentIndex(max(0, which.findData(site_name(
        data.get("url") or ""))))
    which.currentIndexChanged.connect(pick)
    check.clicked.connect(try_it)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    if dialog.exec() == QDialog.DialogCode.Accepted and url.text().strip() \
            and key.text().strip():
        write_web(home, url.text(), key.text())
