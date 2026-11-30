"""Stop before a moment (v1.0.65, B799).

The laptop that holds the program goes along at times, and helpers have
to be off at a set hour. "Stop before" asks for a time (24 hours,
hours:minutes) in the program's window and in a helper's window. Until
then the program or helper takes only rounds it expects to finish in
time (by what rounds of that kind took on it, :func:`modules.work_queue.
estimate`); after the last round that fits it closes. A round that still
runs at the moment itself (a misjudged one) is stopped - it goes back into
the queue - and then it closes too.
"""
from __future__ import annotations

import datetime
import json
import time
from pathlib import Path

from .translations import t

#: In the helper's folder: the moment the lanes have to be done.
FLAG = "stop_before.json"
#: A round of a kind never timed here is counted this long.
UNKNOWN_S = 3600.0


def next_moment(hour: int, minute: int, now: float | None = None) -> float:
    """The next time the clock says ``hour:minute`` (today, or tomorrow
    when that has passed), as seconds since the epoch."""
    now = time.time() if now is None else now
    today = datetime.datetime.fromtimestamp(now)
    moment = today.replace(hour=int(hour), minute=int(minute), second=0,
                           microsecond=0)
    if moment.timestamp() <= now:
        moment += datetime.timedelta(days=1)
    return moment.timestamp()


def label(moment: float) -> str:
    return datetime.datetime.fromtimestamp(moment).strftime("%H:%M")


def fits(moment: float | None, expected_s: float | None,
         now: float | None = None) -> bool:
    """Does a round that takes about ``expected_s`` end before
    ``moment``? (No moment: always.)"""
    if moment is None:
        return True
    now = time.time() if now is None else now
    return now + (expected_s if expected_s else UNKNOWN_S) <= moment


def read(home: Path) -> float | None:
    try:
        data = json.loads((Path(home) / FLAG).read_text(encoding="utf-8"))
        return float(data["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write(home: Path, moment: float | None) -> None:
    path = Path(home) / FLAG
    try:
        if moment is None:
            path.unlink()
        else:
            path.write_text(json.dumps({"at": moment}), encoding="utf-8")
    except OSError:
        pass


#: v1.0.90: in the program's logs folder: its own moment (and whether the
#: helpers were told too), so that it survives an update or a restart.
PROGRAM_FLAG = "stop_before_program.json"


def remember(logs: Path, moment: float | None, everyone: bool = False,
             busy: bool = False) -> None:
    """The program's moment kept on disk (``None``: forgotten)."""
    path = Path(logs) / PROGRAM_FLAG
    try:
        if moment is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"at": moment, "everyone": everyone,
                                        "busy": busy}), encoding="utf-8")
    except OSError:
        pass


def remembered(logs: Path, now: float | None = None) -> dict | None:
    """The program's kept moment when it is still to come, else ``None``
    (a passed one is forgotten)."""
    now = time.time() if now is None else now
    path = Path(logs) / PROGRAM_FLAG
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        moment = float(data["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if moment <= now:
        remember(logs, None)
        return None
    return {"at": moment, "everyone": bool(data.get("everyone")),
            "busy": bool(data.get("busy"))}


def ask(parent, current: float | None = None) -> tuple[bool, float | None]:
    """The owner's moment: ``(chosen, moment)``; ``moment`` ``None`` when
    he took it back. ``chosen`` False when he cancelled."""
    from PySide6.QtCore import QTime
    from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel,
                                   QTimeEdit, QVBoxLayout)

    dialog = QDialog(parent)
    dialog.setWindowTitle(t("stop_before_title"))
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(t("stop_before_ask")))
    edit = QTimeEdit()
    edit.setDisplayFormat("HH:mm")
    # v1.0.90 (the owner): up past 23 hours is 0 and down past 0 is 23;
    # the minutes likewise go round (59 up is 0, 0 down is 59)
    edit.setWrapping(True)
    start = datetime.datetime.fromtimestamp(
        current if current else time.time() + 3600)
    edit.setTime(QTime(start.hour, start.minute))
    layout.addWidget(edit)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                               | QDialogButtonBox.StandardButton.Cancel)
    taken_back = {"yes": False}
    if current is not None:
        undo = buttons.addButton(t("stop_before_undo"),
                                 QDialogButtonBox.ButtonRole.ResetRole)
        undo.clicked.connect(lambda: (taken_back.update(yes=True),
                                      dialog.accept()))
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return False, current
    if taken_back["yes"]:
        return True, None
    chosen = edit.time()
    return True, next_moment(chosen.hour(), chosen.minute())
