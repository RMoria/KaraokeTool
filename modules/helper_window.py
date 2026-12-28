"""The helper's own small window (v1.0.23, B640).

The owner's wish: start the helpers with a minimal window instead of a
console, with the program's icon - and a way to stop one after the round
it is on, so a computer can be switched off without throwing an hour of
work away.

The window shows, per lane, what it is doing (waiting, working on which
round and how long that still takes, cooling down), and under that the
lines the lanes write - what the console showed before. Two buttons:

* **Stoppen na huidige taak** - every lane finishes the round it is on
  and takes no new one; then the helper ends. Clicked again before that
  it is taken back.
* **Nu stoppen** - the rounds that run go back into the queue at once,
  for another computer, and the helper ends.

Closing the window asks which of the two. The lanes read the choice from
a file in the helper's folder (``tools/helper.py``), so it reaches them
whatever they are busy with.

v1.0.24: the window is there from the start (B653) - while the helper
still looks for the laptop, its lanes come in when they start - and a
third button, **Helper verwijderen**, stops the helper and takes it off
this computer (B655).
"""
from __future__ import annotations

import queue as queue_module
import sys
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QCheckBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .translations import t

_ROOT = Path(__file__).resolve().parents[1]
#: How many lines the window keeps.
MAX_LINES = 3000


def icon() -> QIcon:
    # v1.0.67: every picture there is (see ``gui._app_icon``)
    found = QIcon()
    for name in ("karaoketool.ico", "karaoketool_256.png",
                 "karaoketool.png"):
        candidate = _ROOT / "assets" / "icons" / name
        if candidate.exists():
            found.addFile(str(candidate))
    return found


def _own_taskbar_icon() -> None:
    """Windows shows pythonw's icon on the taskbar unless the process has
    an id of its own; then it takes the window's icon."""
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "RoodWitteZangers.KaraokeTool.Helper")
        except Exception:  # noqa: BLE001 - nice-to-have
            pass


def _left(seconds) -> str:
    if seconds is None:
        return ""
    minutes = int(round(float(seconds) / 60.0))
    if minutes < 1:
        return t("duration_under_minute")
    hours, minutes = divmod(minutes, 60)
    return t("duration_hours").format(hours=hours, minutes=minutes) \
        if hours else t("duration_minutes").format(minutes=minutes)


CHIP_BUSY = ("background:#f2c200; color:#111111;"
             " border:1px solid #c9a400;"
             " border-radius:8px; padding:1px 6px;")
CHIP_IDLE = ("background:#d9d9d9; color:#111111;"
             " border:1px solid #b5b5b5;"
             " border-radius:8px; padding:1px 6px; color:#333;")


def lane_label(lane: str) -> str:
    """The name of a lane in the window (v1.0.114: the extra lanes too)."""
    from . import extra_lanes

    if extra_lanes.is_extra(lane):
        return t("helper_lane_extra").format(
            number=lane[len(extra_lanes.PREFIX):])
    return t(f"helper_lane_{lane}")


def lane_block(lane: str, status: dict, now: float | None = None
               ) -> tuple[str, bool]:
    """v1.0.114 (the owner, 4 November): ``(text, busy)`` of a lane's
    block - every lane that works, with how far its round is; a main lane
    that does not work shows what it does; an extra lane that does not
    work shows nothing (its block goes)."""
    from . import extra_lanes

    progress = lane_chip_text(lane, status, now)
    if str(status.get("state") or "") == "working":
        # v1.0.317 (the owner, 24 December): what the round uses and when
        # it began
        extra = " · ".join(part for part in (
            ", ".join(status.get("uses") or ()), began_at(status)) if part)
        return " ".join(part for part in (
            lane_label(lane), progress, f"[{extra}]" if extra else "")
            if part).rstrip(), True
    if extra_lanes.is_extra(lane):
        return "", False
    state = str(status.get("state") or "")
    return (f"{lane_label(lane)}  " + (t(f"helper_state_{state}")
                                        if state else "-"), False)


#: v1.0.249: the background of a task the computer is kept for.
EXCLUSIVE_COLOUR = "#f6d58e"
#: v1.0.252 (the owner: each kind of helper task a colour of its own): a
#: soft colour per kind of round (by the start of its class), the first
#: that fits.
KIND_COLOURS = (
    ("storage:", "#cfe3f7"),       # the storage's tasks
    ("lyrics", "#d5efd0"),         # lyrics
    ("cdg:", "#fbf3c4"),           # reading and finishing a disc
    ("vid:", "#e6dcf5"),           # videos
    ("ocr", "#e6dcf5"),
    ("sep:", "#fde0c8"),           # separating the voice
    ("mus:", "#fde0c8"),
    ("stem:", "#fde0c8"),
    ("jam:", "#f7d3e0"),           # whole songs, timing
    ("own:", "#f7d3e0"),
    ("alone:", "#f7d3e0"),
    ("e9:", "#dfe7ea"),            # measures
    ("e10:", "#dfe7ea"),
)


def colour_of(status: dict) -> str:
    """The background of a lane's task: the task the computer is kept for
    its own, else one per kind; nothing when it does not work."""
    if str(status.get("state") or "") != "working":
        return ""
    if status.get("exclusive") and "storage:script" in str(
            status.get("class") or ""):
        return EXCLUSIVE_COLOUR
    kind = str(status.get("class") or "")
    for start, colour in KIND_COLOURS:
        if kind.startswith(start):
            return colour
    return "#eeeeee" if kind else ""

def began_at(status: dict) -> str:
    """v1.0.317: when the round began, as the clock says it."""
    import time as _time

    since = status.get("since")
    if not isinstance(since, (int, float)):
        return ""
    return t("helper_since").format(
        at=_time.strftime("%H:%M", _time.localtime(float(since))))


def lane_chip_text(lane: str, status: dict, now: float | None = None) -> str:
    """v1.0.105 (the owner: the progress of the running round, not the
    processor's): "45% · 3 min left" while the lane works on a round; past
    its estimate "99% · running over (+12 min)"; without an estimate how
    long it has been busy. The lane's name is the chip's tooltip."""
    import time as _time

    if str(status.get("state") or "") != "working":
        return ""
    now = _time.time() if now is None else now
    since = status.get("since")
    left = status.get("left_s")
    spent = max(0.0, now - float(since)) \
        if isinstance(since, (int, float)) else None
    if isinstance(left, (int, float)) and float(left) > 0 and \
            spent is not None:
        percent = min(99, int(100 * spent / (spent + float(left))))
        return t("helper_chip_progress").format(
            percent=percent, left=t("helper_left").format(
                left=_left(left)))
    if isinstance(left, (int, float)):
        # at or past the estimate: how far past, when it is known
        until = status.get("until")
        over = now - float(until) if isinstance(until, (int, float)) \
            else None
        if over is not None and over > 0:
            return t("helper_chip_overrun").format(over=_left(over))
        return t("helper_chip_progress").format(
            percent=99, left=t("helper_left").format(
                left=t("duration_under_minute")))
    if spent is not None:
        return t("helper_chip_spent").format(spent=_left(spent))
    return ""


#: v1.0.104: written by the button "try again now"; the helper's waits
#: (:func:`tools.helper._wait`) end when it exists.
RETRY_FLAG = "retry_now.flag"
#: v1.0.114: written by the helper while it waits to try again
#: (:data:`tools.helper.WAITING_FLAG`).
WAITING_FLAG = "waiting_retry.flag"


class HelperWindow(QWidget):
    """What the helper does, and the two ways to stop it."""

    def __init__(self, title: str, lanes, status_of:
                 Callable[[str], dict | None], lines: "queue_module.Queue",
                 finish: Callable[[bool], None], stop_now: Callable[[], None],
                 finished: Callable[[], bool],
                 remove: Callable[[], None] | None = None,
                 ended: Callable[[], bool] | None = None,
                 options=None, stop_before=None,
                 settings_home: Path | None = None,
                 finishing: Callable[[], bool] | None = None) -> None:
        super().__init__()
        # v1.0.225: whether "stop after the current round" holds - set
        # here or by the program for every helper
        self._finishing_now = finishing
        # v1.0.31: the parts the owner can switch off on this computer
        # (:mod:`modules.helper_options`): ``options`` has ``keys``,
        # ``is_on(key)`` and ``change(key, on) -> text``.
        self._options = options
        self._done: list[str] = []
        self.setWindowTitle(title)
        self.setWindowIcon(icon())
        # v1.0.24: the lanes may come in later (a list, or what gives it).
        self._lanes_of = lanes if callable(lanes) else (lambda: lanes)
        self._lanes: list[str] = []
        self._status_of = status_of
        self._lines = lines
        self._finish = finish
        self._stop_now = stop_now
        self._finished = finished
        self._remove = remove
        self._ended = ended or (lambda: False)
        self._ended_said = False
        self._finishing = False
        self._stopping = False
        # v1.0.154 (the owner: the window keeps its place, minimized too,
        # over an update): where it stood, kept beside the helper
        self._place_file = Path(settings_home) / PLACE_FILE \
            if settings_home is not None else None
        self._placing = False
        self._place_timer = QTimer(self)
        self._place_timer.setSingleShot(True)
        self._place_timer.setInterval(500)
        self._place_timer.timeout.connect(self._keep_place)
        outer = QVBoxLayout(self)
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(
            [t("helper_col_lane"), t("helper_col_state"),
             t("helper_col_job")])
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setStretchLastSection(True)
        outer.addWidget(self._table)
        self._lanes_changed()
        self._log = QPlainTextEdit()
        self._log.setReadOnly(True)
        self._log.setMaximumBlockCount(MAX_LINES)
        outer.addWidget(self._log, stretch=1)
        # v1.0.286: back at the newest lines after five minutes without
        # scrolling
        from . import scroll_home

        scroll_home.follow(self._log)
        self._boxes: dict[str, QCheckBox] = {}
        if options is not None:
            parts = QHBoxLayout()
            for key in options.keys:
                box = QCheckBox(t(f"helper_part_{key}"))
                box.setToolTip(t(f"helper_part_{key}_hint"))
                box.setChecked(options.is_on(key))
                box.toggled.connect(
                    lambda on, key=key: self._option_changed(key, on))
                parts.addWidget(box)
                self._boxes[key] = box
        else:
            parts = QHBoxLayout()
        if settings_home is not None:
            # v1.0.114 (the owner, his KeepAwake.ps1): no sleep while the
            # helper runs
            from . import keep_awake

            self._awake_home = Path(settings_home)
            awake = QCheckBox(t("helper_keep_awake"))
            awake.setToolTip(t("helper_keep_awake_hint"))
            awake.setChecked(keep_awake.wanted(self._awake_home))
            keep_awake.apply(awake.isChecked())
            # v1.0.256: this helper holds it now - a keeper of the update
            # may stop
            keep_awake.taken_over()
            awake.toggled.connect(self._awake_changed)
            parts.addWidget(awake)
            # v1.0.269 (the owner: the dark mode on and off with the other
            # settings of the helper)
            from . import dark_mode

            dark = QCheckBox(t("dark_mode"))
            dark.setChecked(dark_mode.is_on(self._awake_home))
            dark.toggled.connect(self._dark_changed)
            parts.addWidget(dark)
        # v1.0.102 (the owner): per lane a block with how far its round is
        # and the time left, behind the ticks
        # v1.0.114 (the owner): a block per lane - the extra lanes too,
        # only while they work - in a row that stays in the window
        from .chip_row import make_row

        self._chip_row, self._lane_chips = make_row()
        self._chip_labels: dict = {}
        parts.addWidget(self._chip_row, 1)
        outer.addLayout(parts)
        row = QHBoxLayout()
        # v1.0.84: the small settings button (the main program's address,
        # the web site) - :mod:`modules.helper_settings`
        if settings_home is not None:
            from . import helper_settings

            row.addWidget(helper_settings.button(self, settings_home))
            # v1.0.104 (the owner): "try again now" - the wait before the
            # next try at the web site (or the share) is cut short
            self._retry_button = QPushButton(t("helper_retry_now"))
            self._retry_button.setToolTip(t("helper_retry_now_tip"))
            self._retry_button.clicked.connect(
                lambda: self._ask_retry(settings_home))
            row.addWidget(self._retry_button)
            # v1.0.114 (the owner: unclear what it does): only there while
            # the helper waits to connect again
            self._retry_home = Path(settings_home)
            self._retry_button.setVisible(False)
        self._note = QLabel("")
        row.addWidget(self._note, stretch=1)
        self._finish_button = QPushButton(t("helper_finish"))
        self._finish_button.clicked.connect(self._toggle_finish)
        row.addWidget(self._finish_button)
        self._stop_button = QPushButton(t("helper_stop_now"))
        self._stop_button.clicked.connect(self._ask_stop_now)
        row.addWidget(self._stop_button)
        # v1.0.65 (B799): done before a moment, then closed
        self._stop_before = stop_before
        self._before_button = QPushButton(t("stop_before_button"))
        self._before_button.setToolTip(t("stop_before_tip"))
        self._before_button.clicked.connect(self._ask_stop_before)
        self._before_button.setVisible(stop_before is not None)
        row.addWidget(self._before_button)
        self._shown_before = None
        # v1.0.95 (the owner): removing is a tick that goes with "stop
        # now", "stop after this round" and "stop before" - the helper
        # takes itself off this computer once it stopped neatly
        self._remove_button = QCheckBox(t("helper_remove_after"))
        self._remove_button.setToolTip(t("helper_remove_after_tip"))
        is_on = getattr(remove, "is_on", None)
        self._remove_button.setChecked(bool(is_on and is_on()))
        self._remove_button.toggled.connect(self._remove_toggled)
        self._remove_button.setVisible(remove is not None)
        row.addWidget(self._remove_button)
        outer.addLayout(row)
        self.resize(760, 460)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(500)
        self._status_every = 0

    # -- what happens --------------------------------------------------------

    def _dark_changed(self, on: bool) -> None:
        from PySide6.QtWidgets import QApplication

        from . import dark_mode

        dark_mode.remember(self._awake_home, on)
        dark_mode.apply(QApplication.instance(), on)

    def _awake_changed(self, on: bool) -> None:
        from . import keep_awake

        keep_awake.remember(self._awake_home, on)
        keep_awake.apply(on)

    def _option_changed(self, key: str, on: bool) -> None:
        """A switch clicked: done on a thread of its own (taking an
        environment away takes a while); the answer comes in the log."""
        import threading

        box = self._boxes[key]
        box.setEnabled(False)

        def work() -> None:
            try:
                text = self._options.change(key, on)
            except Exception as exc:                    # noqa: BLE001
                text = str(exc)[:200]
            self._lines.put(text)
            self._done.append(key)

        threading.Thread(target=work, daemon=True).start()

    def add_line(self, text: str) -> None:
        self._log.appendPlainText(str(text).rstrip())

    def _lanes_changed(self) -> None:
        lanes = list(self._lanes_of() or ())
        if lanes == self._lanes:
            return
        self._lanes = lanes
        self._table.setRowCount(len(lanes))
        for row, lane in enumerate(lanes):
            self._table.setItem(row, 0, QTableWidgetItem(lane_label(lane)))
        self._table.setMaximumHeight(40 + 30 * max(1, len(lanes)))

    def _tick(self) -> None:
        # v1.0.225 (the owner, 4 December: the button red when it holds,
        # also when the program's button for everyone set it)
        if self._finishing_now is not None:
            try:
                now = bool(self._finishing_now())
            except OSError:
                now = self._finishing
            if now != self._finishing:
                self._finishing = now
                self._show_finish()
        while self._done:
            box = self._boxes.get(self._done.pop())
            if box is not None:
                box.setEnabled(True)
        for _n in range(500):
            try:
                self.add_line(self._lines.get_nowait())
            except queue_module.Empty:
                break
        self._status_every -= 1
        if self._status_every <= 0:
            self._status_every = 4            # every two seconds
            self._lanes_changed()
            self.show_status()
            self._show_retry()
            # v1.0.90: a moment kept from before the start, or set by
            # the program's "everyone" button, shows on the button too
            if self._stop_before is not None and \
                    self._stop_before.get() != self._shown_before:
                self._show_stop_before()
        if self._ended() and not self._ended_said:
            # The helper stopped by itself: the window stays, to be read,
            # and closes without a question.
            self._ended_said = True
            self._stopping = True
            self._note.setText(t("helper_ended_note"))
            for button in (self._finish_button, self._stop_button,
                           self._before_button):
                button.setEnabled(False)
        if self._finished():
            self._timer.stop()
            self.close_quietly()

    def show_status(self) -> None:
        for row, lane in enumerate(self._lanes):
            try:
                status = self._status_of(lane) or {}
            except (OSError, ValueError):
                status = {}
            state = str(status.get("state") or "-")
            left = _left(status.get("left_s")) if state == "working" else ""
            self._table.setItem(row, 1, QTableWidgetItem(
                t(f"helper_state_{state}") if state != "-" else "-"))
            label = str(status.get("job") or "")
            if state == "working":
                # v1.0.317: what it uses, since when
                extra = " · ".join(part for part in (
                    ", ".join(status.get("uses") or ()), began_at(status))
                    if part)
                if extra:
                    label += f"  [{extra}]"
            if left:
                label += f"  ({t('helper_left').format(left=left)})"
            item = QTableWidgetItem(label)
            # v1.0.249 (the owner: a task of its own gets a colour of its
            # own); v1.0.252: every kind of round one
            colour = colour_of(status)
            if colour:
                from PySide6.QtGui import QBrush, QColor

                item.setBackground(QBrush(QColor(colour)))
                item.setForeground(QBrush(QColor("#111111")))
            self._table.setItem(row, 2, item)
            self._show_chip(lane, status)
        self._hide_gone_chips()

    def _show_chip(self, lane: str, status: dict) -> None:
        from .chip_row import add_chip

        chip = self._chip_labels.get(lane)
        if chip is None:
            chip = add_chip(self._lane_chips)
            self._chip_labels[lane] = chip
        text, busy = lane_block(lane, status)
        chip.setVisible(bool(text))
        if text:
            chip.set_chip(text, lane)
            style = CHIP_BUSY if busy else CHIP_IDLE
            if chip.styleSheet() != style:
                chip.setStyleSheet(style)

    def _hide_gone_chips(self) -> None:
        for lane, chip in self._chip_labels.items():
            if lane not in self._lanes and not chip.isHidden():
                chip.hide()

    # -- stopping ------------------------------------------------------------

    #: v1.0.225: the button while it holds.
    BUTTON_ON = ("QPushButton { background:#d9534f; color:white;"
                 " font-weight:bold; border:1px solid #b52b27;"
                 " border-radius:3px; padding:2px 8px; }")

    def _toggle_finish(self) -> None:
        self._finishing = not self._finishing
        self._finish(self._finishing)
        self._show_finish()

    def _show_finish(self) -> None:
        self._finish_button.setText(t("helper_finish_undo") if self._finishing
                                    else t("helper_finish"))
        self._finish_button.setStyleSheet(self.BUTTON_ON if self._finishing
                                          else "")
        self._note.setText(t("helper_finish_note") if self._finishing
                           else "")

    def _ask_stop_before(self) -> None:
        from . import stop_before

        if self._stop_before.get() is not None:
            # set: one click takes it back, as "stop after the current"
            self._stop_before.set(None)
            self._show_stop_before()
            return
        chosen, moment = stop_before.ask(self, None)
        if not chosen:
            return
        self._stop_before.set(moment)
        self._show_stop_before()

    def _show_stop_before(self) -> None:
        from . import stop_before

        moment = self._stop_before.get() if self._stop_before else None
        self._shown_before = moment
        if moment is None:
            self._before_button.setText(t("stop_before_button"))
            if not self._finishing:
                self._note.setText("")
            return
        self._before_button.setText(t("stop_before_undo_at").format(
            at=stop_before.label(moment)))
        self._note.setText(t("stop_before_note").format(
            at=stop_before.label(moment)))

    def _show_retry(self) -> None:
        home = getattr(self, "_retry_home", None)
        if home is None:
            return
        waiting = (home / WAITING_FLAG).exists()
        if self._retry_button.isHidden() == waiting:
            self._retry_button.setVisible(waiting)

    def _ask_retry(self, home: Path) -> None:
        try:
            (Path(home) / RETRY_FLAG).write_text("1", encoding="utf-8")
            self._note.setText(t("helper_retry_now_note"))
        except OSError:
            pass

    def _ask_stop_now(self) -> None:
        answer = QMessageBox.question(self, t("helper_stop_now"),
                                      t("helper_stop_now_ask"))
        if answer == QMessageBox.StandardButton.Yes:
            self._now()

    def _remove_toggled(self, on: bool) -> None:
        """v1.0.95: the tick "remove after stopping"."""
        if self._remove is None:
            return
        if on:
            answer = QMessageBox.question(self, t("helper_remove"),
                                          t("helper_remove_after_ask"))
            if answer != QMessageBox.StandardButton.Yes:
                self._remove_button.blockSignals(True)
                self._remove_button.setChecked(False)
                self._remove_button.blockSignals(False)
                return
        self._remove(on)
        self._note.setText(t("helper_remove_after_note") if on else "")

    def _now(self) -> None:
        self._stopping = True
        self._stop_now()
        self._note.setText(t("helper_stopping_note"))
        self._finish_button.setEnabled(False)
        self._stop_button.setEnabled(False)

    # -- v1.0.154: the place of the window ----------------------------------

    def _keep_place(self) -> None:
        if self._place_file is None or self._placing:
            return
        place = load_place(self._place_file)
        if not self.isMinimized():
            rect = self.normalGeometry() if self.isMaximized() \
                else self.geometry()
            place.update(x=rect.x(), y=rect.y(), w=rect.width(),
                         h=rect.height())
        place["minimized"] = self.isMinimized()
        save_place(self._place_file, place)

    def _placed(self) -> None:
        self._place_timer.start()

    def moveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        super().moveEvent(event)
        self._placed()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        self._placed()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        super().changeEvent(event)
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Type.WindowStateChange:
            self._placed()

    def show_in_place(self) -> None:
        """Where it stood last (when that is still on a screen), minimized
        when it was; else as before."""
        place = load_place(self._place_file) \
            if self._place_file is not None else {}
        self._placing = True
        try:
            if on_a_screen(place):
                self.setGeometry(int(place["x"]), int(place["y"]),
                                 int(place["w"]), int(place["h"]))
            if place.get("minimized"):
                self.showMinimized()
                return
            self.show()
            # The start file runs minimized, and Windows gives its way of
            # showing to the first window it opens; the second time counts.
            self.showNormal()
            self.raise_()
            self.activateWindow()
        finally:
            self._placing = False

    def close_quietly(self) -> None:
        self._stopping = True
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if self._stopping or self._finished():
            event.accept()
            return
        app = QApplication.instance()
        if app is not None and app.isSavingSession():
            # Windows shuts down: no question that would hold it up; the
            # rounds go back into the queue.
            self._now()
            event.accept()
            return
        box = QMessageBox(self)
        box.setWindowTitle(t("helper_close_title"))
        box.setText(t("helper_close_ask"))
        after = box.addButton(t("helper_finish"),
                              QMessageBox.ButtonRole.AcceptRole)
        now = box.addButton(t("helper_stop_now"),
                            QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is after:
            if not self._finishing:
                self._toggle_finish()
        elif clicked is now:
            self._now()
        event.ignore()          # the window goes when the lanes are done


def run(title: str, lanes, status_of, lines, finish, stop_now,
        finished, remove=None, ended=None, options=None,
        stop_before=None, settings_home=None, finishing=None) -> None:
    """Show the window until the lanes are done."""
    _own_taskbar_icon()
    app = QApplication.instance() or QApplication([])
    app.setWindowIcon(icon())
    from . import dark_mode

    dark_mode.apply(app, dark_mode.is_on(settings_home))
    window = HelperWindow(title, lanes, status_of, lines, finish, stop_now,
                          finished, remove, ended, options, stop_before,
                          settings_home, finishing)
    window.show_in_place()
    app.exec()


#: v1.0.154: where the window stood, beside the helper.
PLACE_FILE = "window.json"


def load_place(path: Path) -> dict:
    import json

    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def save_place(path: Path, place: dict) -> None:
    import json

    try:
        Path(path).write_text(json.dumps(place), encoding="utf-8")
    except OSError:
        pass


def on_a_screen(place: dict) -> bool:
    """Is the kept place still on one of the screens (a screen may be
    gone)? At least a corner of 100 by 50 pixels must show."""
    try:
        x, y, w, h = (int(place[key]) for key in ("x", "y", "w", "h"))
    except (KeyError, TypeError, ValueError):
        return False
    from PySide6.QtCore import QRect

    app = QApplication.instance()
    screens = app.screens() if app is not None else []
    wanted = QRect(x, y, max(1, w), max(1, h))
    return any(screen.availableGeometry().intersected(wanted).width() >= 100
               and screen.availableGeometry().intersected(wanted).height()
               >= 50 for screen in screens)
