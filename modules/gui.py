"""Graphical interface (PySide6) on top of the same pipeline as the menu.

Features: file chooser for missing input files (the chosen file is
copied to ``input``; the original stays where it is), the pipeline steps
as buttons, a progress bar for Whisper and cluster selection directly in
the window. Long steps run in a background thread so that the window
does not freeze.
"""

from __future__ import annotations

import logging
import shutil
import sys
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PySide6.QtCore import (
    QObject, QRectF, QSettings, QSize, QThread, QTimer, Signal,
)
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFrame,
    QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QStackedWidget,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import __version__
from . import audio as audio_module
from . import cluster as cluster_module
from . import filesystem, models, pipeline, translations, waveform, whisper
from .translations import t
from . import config as config_module
from .pipeline import AppContext, AnalyseResult, PipelineError

logger = logging.getLogger(__name__)

#: v1.0.51 (B749): how often the row of helpers is read again.
#: v1.0.98: how often the board of the tests is drawn again.
BOARD_LOOK_MS = 2000
HELPER_LOOK_MS = 5000
#: v1.0.221 (the owner, 4 December: without a project no sound clusters -
#: the stop buttons get room and the helpers more rows, wider blocks): in
#: ``config\gui_layout.json``; ``{"helpers_wide": false}`` is the window
#: as it was before (the fallback the owner asked for).
GUI_LAYOUT_FILE = "gui_layout.json"
GUI_LAYOUT = {"helpers_wide": True, "most_lines": 12}


def gui_layout(config_dir) -> dict:
    """The layout of the window (:data:`GUI_LAYOUT`, what the file says
    over it)."""
    import json as _json

    out = dict(GUI_LAYOUT)
    try:
        found = _json.loads((Path(config_dir) / GUI_LAYOUT_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    if isinstance(found, dict):
        if "helpers_wide" in found:
            out["helpers_wide"] = bool(found["helpers_wide"])
        try:
            out["most_lines"] = max(1, min(20, int(found.get(
                "most_lines", out["most_lines"]))))
        except (TypeError, ValueError):
            pass
    return out
#: v1.0.55 (B764): a helper with less free disk than this says so.
LOW_ROOM_GB = 5.0
#: v1.0.59 (B780): a round this long past its expected end is called late.
LATE_S = 15 * 60.0

#: B477: which outline setting belongs to which text colour. The video
#: background gets none - that is not a letter. "After the singing" does
#: have one: on the ACTIVE line that colour is still being read. A line
#: that is wholly behind us gets no outline at all; that is decided in
#: ``_draw_line``, not here.
_OUTLINE_OF = {"color_before": "outline_before",
               "color_vocal": "outline_vocal",
               "color_after": "outline_after",
               "color_crowd": "outline_crowd"}

#: Shared minimum height for Sound clusters/Damped fragments (B284): they
#: alternate in the same QStackedWidget slot and must therefore be equal
#: in size, otherwise the window jumps when switching.
_CLUSTER_FRAGMENT_MIN_H = 140


def manual_text(language: str) -> str:
    """v1.0.84: the manual, all of it in the chosen language
    (``docs/manual_<language>.md``), with the pieces of the private parts
    that are installed (:func:`modules.plugins.manual_pieces`).

    Raises:
        OSError: When there is no manual at all.
    """
    from pathlib import Path as _Path

    from . import plugins

    docs = _Path(__file__).resolve().parents[1] / "docs"
    language = language if language in ("nl", "en") else "en"
    for name in (f"manual_{language}.md", "manual_en.md", "manual.md"):
        if (docs / name).is_file():
            text = (docs / name).read_text(encoding="utf-8")
            break
    else:
        raise OSError(t("help_missing"))
    pieces = plugins.manual_pieces(language)
    if pieces:
        text += "\n\n## " + t("help_private_title") + "\n\n" + \
            t("help_private_intro") + "\n"
        for title, piece in pieces:
            body = "\n".join(("#" + line) if line.startswith("#") else line
                             for line in piece.strip().splitlines())
            text += f"\n### {title}\n\n{body}\n"
    return text


def _app_icon() -> QIcon:
    """The app icon (window title + Windows taskbar); empty if missing.

    v1.0.67: the owner saw the plain icon on the taskbar. Every picture
    there is goes in (the .ico and the PNGs, so a size the .ico reader
    cannot give still has one), and what came of it is logged once - an
    empty icon is the reason Windows falls back on its own."""
    icons = Path(__file__).resolve().parent.parent / "assets" / "icons"
    found = QIcon()
    for name in ("karaoketool.ico", "karaoketool_256.png",
                 "karaoketool.png"):
        candidate = icons / name
        if candidate.exists():
            found.addFile(str(candidate))
    sizes = [f"{size.width()}" for size in found.availableSizes()]
    if not _ICON_SAID:
        _ICON_SAID.append(True)
        if found.isNull():
            logger.warning(t("log_app_icon_missing"), icons)
        else:
            logger.debug(t("log_app_icon_sizes"), ",".join(sizes) or "-")
    return found


_ICON_SAID: list = []


#: Task for the background thread: (progress, message) -> result.
Task = Callable[[Callable[[float, float], None], Callable[[str], None]], Any]


class _LogBridge(QObject):
    """Bridge that sends log lines (thread-safe) to the GUI."""

    message = Signal(str)


#: v1.0.237: the tests that begin at once beside the others (one task on
#: one computer, or measured here).
#: v1.0.258: how often the line is looked at for a test whose rounds are
#: in the queue already (s).
ROUNDS_LOOK_S = 60.0
#: v1.0.288 (the owner, 15 December: K.14 waited behind four tests): the
#: downloads from YouTube send nothing to the helpers - they begin at once
#: v1.0.322 (24 December: a song of priority waited in line behind three
#: tests): K.16 at once.
ASIDE_HERE = ("K.16", "E.17", "E.18", "E.19", "E.20", "C.16", "E.21", "E.22",
              "E.23", "K.12", "K.14", "K.15", "C.21", "C.23", "C.24", "C.25",
              "C.26",
              # v1.0.295: the trials of the update check
              "E.25", "E.26", "E.27", "E.28", "E.29",
              # v1.0.337: beside C.19, which goes on for days
              "E.33", "E.34", "E.35", "E.36", "C.22",
              # v1.0.355: one computer a location looks for lyrics; it took
              # the place of a test that keeps them all at work
              "C.15", "C.18", "K.7")


class _QtLogHandler(logging.Handler):
    """Logging handler that mirrors records to the GUI activity panel.

    The ``emit`` may come from a background thread; via a Qt signal the
    text is appended on the GUI thread (queued connection).
    """

    def __init__(self, bridge: "_LogBridge") -> None:
        super().__init__()
        self._bridge = bridge

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._bridge.message.emit(self.format(record))
        except Exception:  # noqa: BLE001 - logging must never crash
            pass


class _Worker(QThread):
    """Runs one pipeline task in a background thread."""

    progress = Signal(float, float)
    message = Signal(str)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, task: Task) -> None:
        super().__init__()
        self._task = task

    def run(self) -> None:  # noqa: D102 - Qt interface
        try:
            self.done.emit(self._task(self.progress.emit,
                                      self.message.emit))
        except whisper.CancelledError:
            logger.info(t("log_task_cancelled"))
            self.cancelled.emit()
        except PipelineError as exc:
            self.failed.emit(str(exc))
        # B359: BaseException, not Exception. SystemExit and
        # KeyboardInterrupt do NOT inherit from Exception, so those
        # slipped past here - and then none of the three signals is sent,
        # _set_busy(False) never happens and the GUI hangs on "busy"
        # forever while nothing is running (no CPU, no error, no log
        # line). Better an ugly message than a dead window.
        except BaseException as exc:  # noqa: BLE001 - report everything
            logger.exception(t("log_task_error"))
            self.failed.emit(t("task_failed").format(exc=exc))


class _TrackProgressBridge(QObject):
    """Bridge for per-track progress from (parallel) background threads.

    The bridge lives on the GUI thread; parallel detection tasks call
    :pyattr:`progress` (``track, verwerkte_s, totaal_s``) and Qt delivers
    that safely on the GUI thread via a queued connection (B90).
    """

    progress = Signal(str, float, float)
    done = Signal(str)


class WaveformWidget(QWidget):
    """Draws the waveform of the edited karaoke with damped fragments.

    (Prepared for a later extension: clicking and adding extra
    regions.)
    """

    def __init__(self) -> None:
        super().__init__()
        self._peaks: np.ndarray | None = None
        self._duration = 0.0
        self._intervals: list[tuple[float, float]] = []
        self.setMinimumHeight(130)

    def set_data(self, peaks: np.ndarray, duration: float,
                 intervals: list[tuple[float, float]]) -> None:
        """Fill the view with peaks, duration and damped fragments."""
        self._peaks = peaks
        self._duration = max(duration, 0.001)
        self._intervals = intervals
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt interface
        painter = QPainter(self)
        width, height = self.width(), self.height()
        painter.fillRect(0, 0, width, height, QColor(250, 250, 252))
        if self._peaks is None or width < 10:
            painter.setPen(QPen(QColor(150, 150, 150)))
            painter.drawText(12, height // 2, t("waveform_after_step4"))
            painter.end()
            return

        # Damped fragments (red, behind the waveform)
        for start, end in self._intervals:
            x1 = start / self._duration * width
            x2 = end / self._duration * width
            painter.fillRect(QRectF(x1, 2, max(2.0, x2 - x1), height - 18),
                             QColor(220, 60, 50, 70))

        # Waveform
        mid = (height - 14) / 2.0
        columns = waveform.resample_peaks(self._peaks, width)
        painter.setPen(QPen(QColor(90, 110, 150)))
        for x in range(width):
            extent = float(columns[x]) * (mid - 4)
            painter.drawLine(x, int(mid - extent), x, int(mid + extent))

        # Time markers every 30 s
        painter.setPen(QPen(QColor(130, 130, 130)))
        seconds = 30
        while seconds < self._duration:
            x = int(seconds / self._duration * width)
            painter.drawLine(x, height - 14, x, height - 10)
            painter.drawText(x + 2, height - 2,
                             f"{seconds // 60}:{seconds % 60:02d}")
            seconds += 30
        painter.end()


_NOTED_AT = [-1e9]


def gather_helpers(context) -> dict:
    """v1.0.106: everything the helper row shows, read from the share (no
    Qt here - it runs beside the window): the statuses (a round without an
    end time gets one from the speeds), this program while it prepares or
    finishes a test, the helpers that went quiet, and the computers that
    stopped for an update and did not come back."""
    import time as _time

    from . import work_queue

    queue = work_queue.queue_for(context)
    statuses = queue.active_workers()
    # v1.0.132: the times of every answer, also of tests not running now
    # (once a minute)
    if _time.monotonic() - _NOTED_AT[0] >= 60.0:
        _NOTED_AT[0] = _time.monotonic()
        try:
            queue.note_done_speeds()
        except OSError:
            pass
    speeds = queue.read_speeds()
    # v1.0.69: a round that began before its kind was timed gets its end
    # time as soon as one computer has done one
    for status in statuses:
        if status.get("state") == "working" and \
                not isinstance(status.get("until"), (int, float)):
            found = work_queue.round_progress(status, speeds=speeds)
            if found is not None and found.get("left_s") is not None:
                status["until"] = _time.time() + found["left_s"]
    # v1.0.90: this program shows itself while it prepares or finishes a
    # test, also when no run of rounds writes its status meanwhile
    try:
        own = work_queue.own_worker()
        if work_queue.doing_now() and not any(
                str(st.get("worker", "")) == own for st in statuses):
            statuses.append({"worker": own, "state": "waiting"})
            if not work_queue.running():
                queue.status(own, "waiting", "cpu")
    except Exception:  # noqa: BLE001 - a view, never the run
        pass
    stopped = queue.stopped_after_update()
    return {"statuses": statuses, "silent": queue.silent_workers(),
            "holding": queue.silent_holders(),
            "stopped": stopped, "neatly": queue.stopped_workers(),
            "stuck": [item for item in stopped if item["minutes"] >= 30],
            # v1.0.151: the computers big to small, as they take rounds
            "order": work_queue.size_order(
                speeds, [str(st.get("worker", "")) for st in statuses])}


class MainWindow(QMainWindow):
    """Main window of Karaoke Tool."""

    #: Progress of one work slot in the test panel (B357, TEMPORARY).
    #: A signal and not a direct call: the message comes from a worker
    #: thread and Qt widgets may only be touched from the GUI thread.
    _test_progress = Signal(int, str, int, int)
    #: B369: result of one action (code, text), as soon as it is done.
    _test_result = Signal(str, str)

    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._test_progress.connect(self._on_test_progress)
        self._test_result.connect(self._on_test_result)
        # Load the active project's titles from project.json (B210) - but
        # only if a project is really active. The app starts on an empty
        # project (B111); then the title fields should be empty, not show
        # the last project (B237).
        if context.config.song.title:
            self._context = pipeline.apply_project_titles(context)
            pipeline.migrate_input_names(self._context)   # B324
        else:
            from dataclasses import replace as _replace
            self._context = _replace(context, config=_replace(
                context.config, video=_replace(
                    context.config.video,
                    **{k: "" for k in pipeline.VIDEO_TITLE_KEYS})))
        self._worker: _Worker | None = None
        self._phase_start = 0.0
        self._analyse_results: dict[str, AnalyseResult] = {}
        self._cluster_boxes: list[tuple[QCheckBox, str, int]] = []
        self._extra_labels: dict[str, QLabel] = {}

        self.setWindowTitle(f"{t('app_title')} v{__version__}")
        self.setWindowIcon(_app_icon())     # top left in the title bar
        # Remember the window size between sessions; the first time the
        # default size (B187).
        self._settings = QSettings("KaraokeTool", "KaraokeTool")
        geo = self._settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        else:
            self.resize(1100, 900)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self._build_song_group())

        # Audio editing and video are separate workflows; adjusting the
        # karaoke sound is not always needed.
        tabs = QTabWidget()
        audio_tab = QWidget()
        audio_layout = QVBoxLayout(audio_tab)
        # Titles left of the input files (B171); the Options block is gone
        # (analysis always runs on original + karaoke) (B174).
        top_row = QHBoxLayout()
        top_row.addWidget(self._build_titles_group())
        top_row.addWidget(self._build_input_group(), stretch=1)
        audio_layout.addLayout(top_row)
        audio_layout.addWidget(self._build_steps_group())
        audio_layout.addWidget(self._build_progress_group())
        audio_layout.addWidget(self._build_waveform_group())
        # Sound clusters and Damped fragments are NEVER both shown at the
        # same time (B283/B284): it is one phase (before step 4) or the
        # other (after step 4). They therefore sit in the same slot in a
        # QStackedWidget instead of as two separate widgets below each
        # other - this way the outside (size/stretch) does not change when
        # switching, only the inside, and the window no longer jumps.
        self._cluster_fragment_stack = QStackedWidget()
        self._cluster_fragment_stack.addWidget(self._build_cluster_group())
        self._cluster_fragment_stack.addWidget(self._build_fragment_group())
        audio_layout.addWidget(self._cluster_fragment_stack, stretch=1)
        # v1.0.221 (4 December, a picture: the helpers' lines grown in the
        # bar ran over the stop buttons - the window had no room for
        # them): without a project the helpers go to the place of the
        # clusters, a place the window divides itself; they take only the
        # lines that fit in it
        self._helper_area = QWidget()
        self._helper_area_layout = QVBoxLayout(self._helper_area)
        self._helper_area_layout.setContentsMargins(0, 0, 0, 0)
        self._helper_area_layout.addStretch(1)
        self._helper_area.setVisible(False)
        audio_layout.addWidget(self._helper_area, stretch=1)
        tabs.addTab(audio_tab, t("tab_audio"))
        self._video_tab_index = tabs.addTab(self._build_video_tab(),
                                            t("tab_video"))
        # Settings can be long; now that the whole-window scroll is gone
        # (B216), this tab gets its own scroll bar.
        settings_scroll = QScrollArea()
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        settings_scroll.setWidget(self._build_settings_tab())
        self._settings_tab_index = tabs.addTab(settings_scroll,
                                               t("tab_settings"))
        # Manual to the right of Settings (B165).
        self._help_tab_index = tabs.addTab(self._build_help_tab(),
                                           t("tab_help"))
        # When opening the settings, read the font list from assets/fonts
        # again, so that new fonts appear automatically (B102).
        tabs.currentChanged.connect(self._on_tab_changed)
        self._tabs = tabs  # stored so that _switch_instance (B262) can
        # switch back to the first tab on every project change.
        layout.addWidget(tabs, stretch=1)

        self._log_group = self._build_log_group()
        layout.addWidget(self._log_group)
        # No whole-window scroll anymore: it used the preferred height of
        # the content, so the flexible sound cluster field never shrank
        # along (B216). Now the normal window layout sets the size: the
        # cluster field (the only stretch block) grows/shrinks with the
        # window. A modest window minimum keeps the rest readable on
        # small screens.
        self.setCentralWidget(central)
        # The window minimum stays deliberately BELOW what the layout
        # needs, so that shrinking afterwards is allowed (B216). The
        # starting size is set separately - see ``_apply_startup_size``.
        self.setMinimumSize(760, 520)
        self._apply_startup_size(restored=geo is not None)   # B322
        self._refresh_inputs()
        self._apply_theme()
        self._install_busy_indicator()   # buttons 'yellow' while busy (B229)
        # v1.0.28 (B673): tests a closed or fallen program was running go
        # on, once the window stands.
        QTimer.singleShot(self.RESUME_AFTER_MS, self._resume_tests)
        # v1.0.269 (the owner, 10 December: E.23 first at every build for
        # now): after an update E.23 goes in line first, once
        QTimer.singleShot(self.RESUME_AFTER_MS + 5000, self._e23_after_update)
        # v1.0.56 (B771): what the private parts watch for the owner
        QTimer.singleShot(self.RESUME_AFTER_MS, self._start_watchers)
        # v1.0.35: say it when the laptop's disk is nearly full.
        QTimer.singleShot(self.RESUME_AFTER_MS, self._check_store_room)

    #: v1.0.28 (B673): how long after the start interrupted tests go on.
    RESUME_AFTER_MS = 4000

    # -- Construction ----------------------------------------------------

    def _apply_startup_size(self, restored: bool) -> None:
        """Start at least as large as the content needs (B322).

        The window remembers its size between sessions (B187) and the
        minimum stands at 520 high, so that shrinking stays possible. The
        layout itself needs 807. Between those two the window fits, but
        the group boxes do not: at 520 the input block gets 54 pixels for
        four rows of thirty, and then the labels are drawn over each
        other. Measured per window height, the input block gets 54 / 90 /
        140 / 175 pixels at 520 / 600 / 700 / 800 - from about 800
        everything fits.

        The starting size is therefore raised to what the layout asks
        for, capped to what fits on the screen (``availableGeometry``
        already leaves the Windows taskbar out). Deliberately only at
        startup: raising the MINIMUM would make it impossible to shrink,
        and that is allowed to stay possible.
        """
        needed = self.centralWidget().layout().minimumSize()
        wanted = self.centralWidget().layout().sizeHint()
        screen = self.screen() or QApplication.primaryScreen()
        room = screen.availableGeometry() if screen is not None else None
        current = self.size()
        width = max(current.width(), needed.width())
        height = max(current.height(), wanted.height())
        if room is not None:
            width = min(width, room.width())
            height = min(height, room.height())
        if width != current.width() or height != current.height():
            self.resize(width, height)
            logger.info(t("log_startup_size"),
                        current.width(), current.height(), width, height,
                        t("value_restored") if restored
                        else t("value_default"))

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt interface
        """Store the window size on closing (B187), and let the workers
        go (B401).

        Nine measuring processes that outlive their window are orphans
        nobody sees any more except in the task manager. The atexit hook
        in ``measure_pool`` is the safety net; this is the ordinary way.
        """
        try:
            self._settings.setValue("geometry", self.saveGeometry())
        except Exception:  # noqa: BLE001 - saving must never break closing
            pass
        try:
            from . import measure_pool
            measure_pool.close_pool()
        except Exception:  # noqa: BLE001 - cleaning up may not break closing
            pass
        super().closeEvent(event)

    def _build_song_group(self) -> QGroupBox:
        group = QGroupBox(t("song_group"))
        layout = QHBoxLayout(group)
        layout.addWidget(QLabel(t("song_label")))
        self._song_combo = QComboBox()
        self._refresh_song_titles()
        # Apply immediately on a user selection; the programmatic
        # refilling in _refresh_song_titles happens under blockSignals, so
        # that does not trigger this (no loop). An "Open" button is
        # superfluous (B95a).
        self._song_combo.textActivated.connect(
            lambda _text: self._open_selected_project())
        layout.addWidget(self._song_combo, stretch=1)
        new_button = QPushButton(t("new_project"))
        new_button.clicked.connect(self._new_project)
        layout.addWidget(new_button)
        # v1.0.104 (the owner): a parody on the timing of a song at 100 %
        hundred_button = QPushButton(t("from_hundred_button"))
        hundred_button.setToolTip(t("from_hundred_tip"))
        hundred_button.clicked.connect(self._from_hundred)
        layout.addWidget(hundred_button)
        self._delete_button = QPushButton(t("delete_project"))
        self._delete_button.clicked.connect(self._delete_project)
        self._delete_button.setEnabled(bool(self._context.config.song.title))
        layout.addWidget(self._delete_button)
        # v1.0.46 (B736): a karaoke video of this song on YouTube
        self._links_button = QPushButton(t("song_links_button"))
        self._links_button.setToolTip(t("song_links_tip"))
        self._links_button.clicked.connect(self._show_song_links)
        self._links_button.setEnabled(bool(self._context.config.song.title))
        layout.addWidget(self._links_button)
        # v1.0.60 (B787): the new words of 1.5.24 taken over
        self._words_button = QPushButton(t("adopt_words_button"))
        self._words_button.setToolTip(t("adopt_words_tip"))
        self._words_button.clicked.connect(self._adopt_words)
        layout.addWidget(self._words_button)
        self._update_words_button()
        return group

    def _song_names(self) -> tuple[str, str]:
        """Artist and title of the open project: from its original audio,
        else the project's name."""
        from . import lyrics_fetch, video_trial

        folder = Path(self._context.paths.input_dir)
        original = next((f for f in sorted(folder.glob("original.*"))
                         if f.suffix.lower() in video_trial.ORIGINAL_SUFFIXES),
                        None)
        if original is not None:
            artist, title = lyrics_fetch.clean_title(
                video_trial._tag_title(original))
            if title:
                return artist, title
        return "", self._context.config.song.title.replace("_", " ")

    def _update_words_button(self) -> None:
        from . import word_retime

        found = None
        if self._context.config.song.title:
            try:
                found = word_retime.newest_words(self._context)
            except Exception:  # noqa: BLE001 - a button, not the window
                found = None
        self._words_button.setEnabled(found is not None)

    def _adopt_words(self) -> None:
        """B787: the newest new words (1.5.24) become the project's
        timing, after asking; the old timing is kept beside it."""
        from PySide6.QtWidgets import QMessageBox

        from . import word_retime

        source = word_retime.newest_words(self._context)
        if source is None:
            return
        answer = QMessageBox.question(
            self, t("adopt_words_button"),
            t("adopt_words_ask").format(file=source.name))
        if answer != QMessageBox.StandardButton.Yes:
            return
        kept = word_retime.adopt(self._context)
        if kept is not None:
            self._log(t("adopt_words_done").format(file=source.name,
                                                   kept=kept.name))

    def _show_song_links(self) -> None:
        from PySide6.QtCore import Qt, QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QMenu

        from . import song_links

        artist, title = self._song_names()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            found = song_links.links(artist, title, look_up=True)
        finally:
            QApplication.restoreOverrideCursor()
        if len(found) == 1:
            QDesktopServices.openUrl(QUrl(found[0].url))
            return
        menu = QMenu(self)
        for link in found:
            text = (t("song_links_direct") if link.kind == "direct"
                    else "") + link.label
            action = menu.addAction(text)
            action.triggered.connect(
                lambda _on=False, url=link.url:
                QDesktopServices.openUrl(QUrl(url)))
        menu.exec(self._links_button.mapToGlobal(
            self._links_button.rect().bottomLeft()))

    def _ask_yes_no(self, title: str, text: str) -> bool:
        """Yes/No question with translated buttons (Qt would otherwise
        show Yes/No, B116)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(t("yes"), QMessageBox.ButtonRole.YesRole)
        box.addButton(t("no"), QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(yes)
        box.exec()
        return box.clickedButton() is yes

    def _ask_video_done(self, title: str, text: str) -> str:
        """Video-done question with three buttons (B267): "Open video",
        "Open folder", "Close". Returns ``"video"``, ``"folder"`` or
        ``"close"``."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        video_btn = box.addButton(t("open_video_button"),
                                  QMessageBox.ButtonRole.AcceptRole)
        folder_btn = box.addButton(t("open_folder_button"),
                                   QMessageBox.ButtonRole.ActionRole)
        box.addButton(t("close"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(video_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is video_btn:
            return "video"
        if clicked is folder_btn:
            return "folder"
        return "close"

    def _ask_video_exists(self, target: Path):
        """There is already a render with this name (B354).

        Returns the path to write to, or ``None`` when the user
        cancels. "Keep side by side" numbers the NEW file, so the file
        already there is never touched.

        B490: "Overwrite" takes the LAST video of this project, not the
        one without a number. After a couple of renders side by side the
        newest one is ``_3``, and overwriting the very first render is
        never what is meant by "do it again".
        """
        following = pipeline.next_video_target(target)
        existing = pipeline.existing_videos(self._context, like=target)
        newest = existing[-1] if existing else target
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(t("video_exists_title"))
        box.setText(t("video_exists_body").format(name=newest.name,
                                                  next=following.name))
        beside = box.addButton(t("video_keep_both"),
                               QMessageBox.ButtonRole.AcceptRole)
        over = box.addButton(t("video_overwrite"),
                             QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(t("video_cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(beside)
        box.exec()
        clicked = box.clickedButton()
        if clicked is beside:
            return following
        if clicked is over:
            return newest
        return None

    def _delete_project(self) -> None:
        """Delete the active project after confirmation (B84)."""
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, t("app_title"),
                                    t("busy_step_body"))
            return
        title = self._context.config.song.title
        if not title:
            return
        if not self._ask_yes_no(
                t("delete_project_title"),
                t("delete_project_confirm").format(title=title)):
            return
        try:
            pipeline.delete_project(self._context)
        except PipelineError as exc:
            QMessageBox.warning(self, t("delete_project_title"), str(exc))
            return
        self._log(t("project_deleted_log").format(title=title))
        # Back to no-project (root).
        self._switch_instance("", is_new=False)

    def _change_language(self) -> None:
        """Store the chosen interface language (applied on restart)."""
        code = self._language_combo.currentData()
        config = self._context.config
        if code == config.interface.language:
            return
        self._update_config(
            replace(config, interface=replace(config.interface, language=code)))
        translations.set_language(code)
        QMessageBox.information(self, t("app_title"), t("lang_saved"))

    def _refresh_song_titles(self) -> None:
        """Fill the dropdown with existing song projects."""
        input_root = self._context.paths.input_root
        titles = sorted(entry.name for entry in input_root.iterdir()
                        if entry.is_dir()) if input_root.exists() else []
        current = self._context.config.song.title
        if current and current not in titles:
            titles.append(current)
        self._song_combo.blockSignals(True)
        self._song_combo.clear()
        self._song_combo.addItem(t("no_title"))
        self._song_combo.addItems(titles)
        self._song_combo.setCurrentText(current or t("no_title"))
        self._song_combo.blockSignals(False)
        if hasattr(self, "_delete_button"):
            self._delete_button.setEnabled(bool(current))
        if hasattr(self, "_links_button"):
            self._links_button.setEnabled(bool(current))
        if hasattr(self, "_words_button"):
            self._update_words_button()

    def _open_selected_project(self) -> None:
        """Switch to the chosen existing project (or the root)."""
        choice = self._song_combo.currentText()
        title = "" if choice == t("no_title") else filesystem.safe_name(
            choice)
        self._switch_instance(title, is_new=False)

    def _new_project(self) -> None:
        """Create a new, empty song project and switch to it."""
        name, ok = QInputDialog.getText(self, t("new_project_title"),
                                        t("new_project_prompt"))
        if not ok or not name.strip():
            return
        title = filesystem.safe_name(name)
        if not title:
            QMessageBox.information(self, t("new_project_title"),
                                    t("new_project_invalid_title"))
            return
        # Store the typed name (with spaces) as display name for the
        # video title; the folder name stays the safe _-variant (B70).
        self._switch_instance(title, is_new=True, display_name=name.strip())

    def _from_hundred(self) -> None:
        """v1.0.104: a new project from a song at 100 %."""
        from . import from_hundred, from_hundred_dialog, video_trial

        items = from_hundred.sources(
            video_trial.videos_folder(self._context))
        if not items:
            QMessageBox.information(self, t("from_hundred_title"),
                                    t("from_hundred_none"))
            return
        dialog = from_hundred_dialog.FromHundredDialog(self, items)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        source = dialog.chosen()
        if source is None:
            return
        name, ok = QInputDialog.getText(
            self, t("new_project_title"), t("new_project_prompt"))
        title = filesystem.safe_name(name) if ok else ""
        if not title:
            return
        self._switch_instance(title, is_new=True, display_name=name.strip())
        if self._context.config.song.title != title:
            return                       # the switch did not happen
        try:
            done = from_hundred.make_project(
                self._context.paths, source, dialog.parody_lines())
        except Exception:  # noqa: BLE001 - said, not a crash
            logger.exception(t("log_from_hundred_failed"))
            QMessageBox.warning(self, t("from_hundred_title"),
                                t("from_hundred_failed"))
            return
        self._log(t("from_hundred_done").format(
            made=len(done["made"]), kept=len(done["kept"]), title=title))

    def _switch_instance(self, title: str, is_new: bool,
                         display_name: str = "") -> None:
        """Switch to a project instance without moving files.

        Every song title is an independent project with its own input,
        output and cache folder. If the folder already exists, work
        continues with it; otherwise an empty project starts.
        """
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(
                self, t("busy_switch_title"), t("busy_switch_body"))
            return
        config = self._context.config
        if title == config.song.title:
            self._log(t("project_already_active").format(
                title=title or t("no_title")))
            return
        old_paths = self._context.paths
        old_title = config.song.title
        new_paths = filesystem.ProjectPaths(
            root=old_paths.root, song=title,
            output_base=old_paths.output_base)   # own output folder (B214)
        existed = new_paths.input_dir.exists() or new_paths.output_dir.exists()
        if is_new and existed and title:
            if not self._ask_yes_no(
                    t("project_exists_title"),
                    t("project_exists_body").format(title=title)):
                return
        filesystem.ensure_directories(new_paths)

        # Only when you started without a title and now create a NEW,
        # empty project: move the loose root files here.
        moved = 0
        if old_title == "" and title != "" and not existed:
            moved = self._migrate_root_into(old_paths, new_paths)

        # Titles belong to the project (B210): start empty so that nothing
        # of the previous project lingers; project.json refills them soon.
        empty_titles = {k: "" for k in pipeline.VIDEO_TITLE_KEYS}
        new_config = replace(config, song=replace(config.song, title=title),
                             video=replace(config.video, **empty_titles))
        config_module.save_config(new_config, old_paths.config_file)
        # B445: without a title this is the record of no project at all,
        # and it lands in output/settings/. Reading yes, writing no -
        # otherwise switching back to "no song" recreates exactly the
        # loose file the start warns about.
        new_store = filesystem.ProjectStore(new_paths.project_file,
                                            writable=bool(title))
        if display_name and title:
            new_store.set_meta("display_name", display_name)
        if moved:
            new_store.rewrite_prefix(old_paths.input_dir, new_paths.input_dir)
            new_store.rewrite_prefix(old_paths.output_dir,
                                     new_paths.output_dir)
            new_store.rewrite_prefix(old_paths.cache_dir, new_paths.cache_dir)
            # Clean up leftover empty folders of the title-less root
            # (B60): e.g. the empty output/settings and the empty cache.
            for leftover in (old_paths.settings_dir, old_paths.output_dir,
                             old_paths.cache_dir, old_paths.input_dir):
                filesystem.remove_empty_tree(leftover)
        self._context = replace(self._context, config=new_config,
                                paths=new_paths, store=new_store)
        # Load per-project titles (B210); then prefill the karaoke title
        # if it is still empty (also per project) (B185, one-way).
        self._context = pipeline.apply_project_titles(self._context)
        pipeline.migrate_input_names(self._context)      # B324
        if title and not self._context.config.video.karaoke_title.strip():
            prefill = (display_name or title.replace("_", " ")).strip()
            self._context = replace(self._context, config=replace(
                self._context.config, video=replace(
                    self._context.config.video, karaoke_title=prefill)))
            pipeline.set_project_title(self._context, "karaoke_title",
                                       prefill)
        # Verify that all paths/project.json belong to the right subdir
        # (B95b); on a mismatch we warn instead of silently continuing.
        ok, message = pipeline.check_project_paths(self._context)
        if not ok:
            logger.warning(t("log_project_switch"), message)
            QMessageBox.warning(self, t("app_title"), message)
        self._reset_project_view()
        self._refresh_song_titles()
        self._refresh_inputs()
        self._show_timing_lines()
        # B262: on every project change (new and existing project) back
        # to the first tab ("Audio"), so that you do not stay on e.g.
        # Settings/Manual while the workflow of the new project starts
        # precisely at the input files.
        if hasattr(self, "_tabs"):
            self._tabs.setCurrentIndex(0)
        state = (t("project_state_opened") if existed
                 else t("project_state_new"))
        extra = (t("project_moved_extra").format(count=moved)
                 if moved else "")
        self._log(t("project_opened_log").format(
            title=title or t("no_title"), state=state, extra=extra))

    def _migrate_root_into(self, old_paths, new_paths) -> int:
        """Move loose files from the title-less root into the project.

        Only input/output/cache files (no subfolders, no LEESMIJ.txt).
        Happens exclusively from the root to a new project, never
        between existing projects.
        """
        moved = 0
        pairs = ((old_paths.input_dir, new_paths.input_dir),
                 (old_paths.output_dir, new_paths.output_dir),
                 (old_paths.cache_dir, new_paths.cache_dir))
        for source, target in pairs:
            if source == target or not source.exists():
                continue
            target.mkdir(parents=True, exist_ok=True)
            for item in sorted(source.iterdir()):
                if item.is_file() and item.name != "LEESMIJ.txt":
                    try:
                        shutil.move(str(item), str(target / item.name))
                        moved += 1
                    except OSError:
                        logger.exception(t("log_move_failed"), item)
        return moved

    def _reset_project_view(self) -> None:
        """Clear views that belonged to the previous project."""
        self._analyse_results = {}
        self._cluster_boxes = []
        while self._cluster_layout.count():
            item = self._cluster_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._cluster_layout.addStretch()
        self._open_report_button.setEnabled(False)
        # Sound clusters is on again by default when (re)opening a
        # project - it only disappears once "Damped fragments" becomes
        # active (step 4 has run), not already at the opening itself
        # (B283).
        self._show_cluster_group()
        self._waveform_group.setVisible(False)
        self._timing_list.clear()
        self._apply_project_layout()
        # B478/B480: the video button and the background belong to the
        # project, not to the session.
        self._refresh_video_button()
        if getattr(self, "_bg_label", None) is not None:
            self._refresh_background_view()

    def _apply_project_layout(self) -> None:
        """v1.0.221: without a project no sound clusters (their room to
        the stop buttons and the helpers' rows); with one, or with the
        fallback (``helpers_wide`` false), the window as before."""
        try:
            layout = gui_layout(self._context.paths.config_dir)
            project = bool(self._context.config.song.title)
        except Exception:  # noqa: BLE001 - the window as before then
            layout, project = {"helpers_wide": False, "most_lines": 1}, True
        self._wide_helpers = bool(layout["helpers_wide"]) and not project
        self._most_lines = int(layout["most_lines"])
        stack = getattr(self, "_cluster_fragment_stack", None)
        if stack is not None:
            stack.setVisible(not self._wide_helpers)
        self._place_helpers(self._wide_helpers)
        if not self._wide_helpers:
            self._set_helper_lines(1)

    def _place_helpers(self, wide: bool) -> None:
        """v1.0.221: the helpers' row in the place of the clusters
        (``wide``) or back in the bar, where it was."""
        row = getattr(self, "_helper_row", None)
        area = getattr(self, "_helper_area", None)
        if row is None or area is None:
            return
        home, index = self._helper_home
        if wide and row.parentWidget() is not area:
            home.removeWidget(row)
            self._helper_area_layout.insertWidget(0, row)
        elif not wide and row.parentWidget() is area:
            self._helper_area_layout.removeWidget(row)
            home.insertWidget(index, row)
        area.setVisible(wide)

    def helper_lines_room(self) -> int:
        """v1.0.221: how many lines of helpers fit in their place."""
        from .chip_row import SPACING

        line = max(1, self._helper_layout.line_height())
        room = self._helper_area.height() if self._wide_helpers else 0
        return max(1, (room + SPACING) // (line + SPACING))

    def _set_helper_lines(self, lines: int) -> None:
        """v1.0.221: the helpers' row over ``lines`` lines (1: one row,
        as before)."""
        row = getattr(self, "_helper_row", None)
        if row is None:
            return
        layout = self._helper_layout
        if layout.lines == lines and getattr(self, "_helper_lines_set",
                                             None) == lines:
            return
        layout.lines = lines
        self._helper_lines_set = lines
        if lines <= 1:
            row.setMinimumHeight(0)
            row.setMaximumHeight(16777215)
        else:
            row.setFixedHeight(layout.sizeHint().height())
        layout.invalidate()

    def _show_cluster_group(self) -> None:
        """Show "Sound clusters" instead of "Damped fragments" (B284)."""
        self._cluster_fragment_stack.setCurrentWidget(self._cluster_group)

    def _show_fragment_group(self) -> None:
        """Show "Damped fragments" instead of "Sound clusters" (B284)."""
        self._cluster_fragment_stack.setCurrentWidget(self._fragment_group)

    def _build_video_tab(self) -> QWidget:
        """Tab for the karaoke video (separate from the audio editing)."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        actions = QGroupBox(t("video_prep_group"))
        actions_layout = QHBoxLayout(actions)
        # Order: first edit stress, then refine timing (which takes the
        # stress along), then edit timing (B200). 'Check video input' is
        # gone (B178); every button checks its own requirements itself.
        stress_button = QPushButton(t("video_edit_stress"))
        stress_button.clicked.connect(self._open_stress_editor)
        actions_layout.addWidget(stress_button)
        timing_button = QPushButton(t("video_timing"))
        timing_button.clicked.connect(self._do_generate_timing)
        actions_layout.addWidget(timing_button)
        editor_button = QPushButton(t("video_edit_timing"))
        editor_button.clicked.connect(self._open_timing_editor)
        actions_layout.addWidget(editor_button)
        render_button = QPushButton(t("video_render"))
        render_button.clicked.connect(self._do_render_video)
        actions_layout.addWidget(render_button)
        self._open_video_button = QPushButton(t("open_video"))
        self._open_video_button.setEnabled(False)
        self._open_video_button.clicked.connect(self._open_last_video)
        actions_layout.addWidget(self._open_video_button)
        # B532: everything that is finished together in one folder, to
        # hand over. Only useful once there is something to collect, so
        # the button follows the output folder just like "Open video".
        self._collect_button = QPushButton(t("video_collect"))
        self._collect_button.setEnabled(False)
        self._collect_button.clicked.connect(self._do_collect_videos)
        actions_layout.addWidget(self._collect_button)
        # v1.0.83: the karaoke CDs to videos; v1.0.89 (the owner): in the
        # row with the other buttons, 2.7
        cdg_button = QPushButton(t("cdg_videos_button"))
        cdg_button.setToolTip(t("cdg_videos_button_tip"))
        cdg_button.clicked.connect(self._make_cdg_videos)
        actions_layout.addWidget(cdg_button)
        actions_layout.addStretch()
        layout.addWidget(actions)

        # B278: own progress bar + status on this tab itself, so that the
        # progress of 'Make video' is also visible without having to
        # switch to the Audio tab. Fed by the same callback as the bar
        # there (_on_progress/_on_message/_set_busy keep them in sync);
        # no separate background-task wiring needed.
        video_progress_row = QHBoxLayout()
        video_progress_row.setContentsMargins(0, 0, 0, 0)
        self._video_progress = QProgressBar()
        self._video_progress.setRange(0, 100)
        self._video_progress.setValue(0)
        self._video_status = QLabel(t("ready"))
        video_progress_row.addWidget(self._video_progress, stretch=1)
        video_progress_row.addWidget(self._video_status, stretch=1)
        layout.addLayout(video_progress_row)

        timing_group = QGroupBox(t("video_timing_group"))
        timing_layout = QVBoxLayout(timing_group)
        self._timing_list = QPlainTextEdit()
        self._timing_list.setReadOnly(True)
        timing_layout.addWidget(self._timing_list)
        layout.addWidget(timing_group, stretch=1)
        return tab

    def _make_cdg_videos(self) -> None:
        """v1.0.83: choose the discs and how, then the videos are made by
        the helpers - beside the tests when they run."""
        from . import cdg_videos

        if not cdg_videos.choose(self, self._context):
            return
        if self.tests_busy():
            self.add_tests_by_code([cdg_videos.CODE], first=True)
            self._log(t("cdg_videos_queued"))
        else:
            self.start_tests_by_code([cdg_videos.CODE])

    def _show_timing_lines(self) -> None:
        """Show the karaoke text coloured by timing confidence."""
        from . import timing as timing_module
        timing_path = self._context.paths.timing_file
        if not timing_path.exists():
            return
        try:
            timed = pipeline.mark_inline_pieces(
                self._context, timing_module.load_timing(timing_path))
        except (OSError, ValueError, KeyError):
            self._log(t("timing_unreadable"))
            return
        colors = {"high": "#1b7f3b", "syllable": "#1b7f3b",
                  "medium": "#b8860b", "word": "#b8860b"}
        rows = []
        for line in sorted(timed, key=lambda item: item.index):
            color = colors.get(line.quality, "#b3261e")
            crowd = " [crowd]" if line.crowd else ""
            rows.append(
                f'<span style="color:{color};">'
                f"{_format_time(line.start)} - {_format_time(line.end)}  "
                f"{_escape_html(line.text)}{crowd}</span>")
        self._timing_list.clear()
        self._timing_list.appendHtml("<br>".join(rows))
        self._timing_list.moveCursor(
            self._timing_list.textCursor().MoveOperation.Start)

    def _do_generate_timing(self) -> None:
        """Build the timing skeleton in the background."""
        self._commit_pending_field()
        context = self._context

        def task(progress: Any, message: Any) -> tuple:
            message(t("timing_making"))
            return pipeline.generate_timing(context)

        def on_done(result: tuple) -> None:
            target, count, detail = result
            self._log(t("timing_made").format(
                target=target, count=count, detail=detail))
            # B235: did the timing fall back to even spacing (no
            # transcription/coupling)? Then warn instead of silently
            # showing everything in red. B326: compare against the same
            # translated text, not against a Dutch fragment.
            if detail == t("timing_detail_even"):
                QMessageBox.warning(self, t("timing_fallback_title"),
                                    t("timing_fallback_body"))
            self._show_timing_lines()

        self._run(task, on_done)

    def _open_stress_editor(self) -> None:
        """Open the stress editor on the stored timing (B151)."""
        self._commit_pending_field()
        from . import timing as timing_module
        from .stress_editor import StressEditorDialog
        context = self._context
        timing_path = context.paths.timing_file
        if not timing_path.exists():
            QMessageBox.information(self, t("prereq_title"),
                                    t("no_timing_error"))
            return
        # B485: the inline crowd/bg marking comes from the text; read it
        # back so the editor shows it even when the timing is older.
        lines = pipeline.mark_inline_pieces(
            context, timing_module.load_timing(timing_path))
        offset = timing_module.load_offset(timing_path)

        # B450: the original sentence as timed PHONETIC pieces, on the
        # same timeline as the karaoke. The word boundaries come from the
        # forced alignment, so those are measured; within a word the
        # division is the same phonetic rule the karaoke side uses. The
        # editor lays the two rows on one axis and you say which piece
        # belongs to which.
        coupling = pipeline.build_coupling(context) or {}
        original_items, mapping = pipeline.editor_originals(context)
        original_words = coupling.get("original_words") or {}
        language = pipeline.language_for_original(context)
        # ``mapping`` is {karaoke line: original line} - that is how
        # ``couple_timing`` builds it and how the two other readers in
        # this file use it. Reading it the other way round is invisible
        # while the coupling is one-to-one and wrong the moment it is
        # not, which is exactly the case the editor exists for.
        by_karaoke = {int(k): int(v) for k, v in (mapping or {}).items()}
        original_lines: list = []
        for karaoke_index in range(len(lines)):
            original_index = by_karaoke.get(karaoke_index)
            item = (original_items[original_index]
                    if original_index is not None
                    and 0 <= original_index < len(original_items) else None)
            if item is None:
                original_lines.append(None)
                continue
            pieces = pipeline.original_pieces(
                item["text"], original_words.get(original_index, []),
                language)
            original_lines.append(timing_module.TimedLine(
                index=karaoke_index, text=item["text"], crowd=False,
                syllables=tuple(pieces)))

        def on_save(karaoke: list, original: list, anchors: dict) -> None:
            timing_module.save_timing(karaoke, timing_path, offset=offset,
                                      project=context.config.song.title,
                                      version=__version__)
            pipeline.set_stress_anchors(context, anchors)
            self._log(t("stress_saved"))
            self._show_timing_lines()

        dialog = StressEditorDialog(lines, on_save,
                                      original_lines=original_lines,
                                      anchors=pipeline.stress_anchors(context),
                                      parent=self)
        dialog.exec()

    def _open_timing_editor(self) -> None:
        """Load audio + timing in the background and open the editor."""
        self._commit_pending_field()
        from . import timing as timing_module
        context = self._context
        timing_path = context.paths.timing_file

        def task(progress: Any, message: Any) -> dict[str, Any]:
            if not timing_path.exists():
                raise PipelineError(t("no_timing_error"))
            message(t("editor_loading"))
            # Re-anchor if the offset changed since storing (B98).
            timed = pipeline.load_timing_reanchored(context)
            # Use the adjusted (damped) karaoke if it exists.
            step = context.store.get_step("karaoke")
            if step and Path(step["wav"]).exists():
                karaoke_wav = Path(step["wav"])
            else:
                karaoke_wav = pipeline.prepare_track(
                    context, pipeline.TRACK_KARAOKE)
            data, sample_rate = audio_module.load_audio(karaoke_wav)
            duration = data.shape[0] / sample_rate
            peaks = waveform.compute_peaks(data,
                                           max(1000, int(duration * 100)))

            # Original (optional): waveform + playback source + offset.
            original_wav = None
            original_peaks = None
            try:
                original_wav = pipeline.prepare_track(
                    context, pipeline.TRACK_ORIGINAL)
                original_data, original_rate = audio_module.load_audio(
                    original_wav)
                original_duration = len(original_data) / original_rate
                original_peaks = waveform.compute_peaks(
                    original_data, max(1000, int(original_duration * 100)))
            except PipelineError:
                message(t("no_original_editor"))

            # Vocal stem of the original (B196): waveform + playback
            # source. On the original timeline, so the same length basis
            # as the original.
            vocal_wav = None
            vocal_peaks = None
            try:
                vocal_wav = pipeline.ensure_original_vocals(context)
                if vocal_wav is not None:
                    vocal_data, vocal_rate = audio_module.load_audio(vocal_wav)
                    vocal_dur = len(vocal_data) / vocal_rate
                    vocal_peaks = waveform.compute_peaks(
                        vocal_data, max(1000, int(vocal_dur * 100)))
            except (PipelineError, OSError, ValueError):
                logger.debug(t("log_vocal_waveform_missing"))
            offset = 0.0
            regions = ()
            try:
                pipeline.ensure_alignment(context)
            except Exception:  # noqa: BLE001
                pass
            step = context.store.get_step("align")
            if step is not None and step.get("regions"):
                from . import align as align_module
                regions = align_module.regions_from_dicts(step["regions"])
                offset = float(step["regions"][0].get("offset", 0.0))

            # Original sentences via the same coupling as the timing. The
            # original lane is placed 1-to-1 above its coupled karaoke
            # sentence (span from the already cleaned karaoke timing), so
            # that the original text no longer squashes and sits straight
            # above the karaoke sentence (B137/B138).
            originals: list[dict] = []
            original_items, mapping = pipeline.editor_originals(context)
            # B485: a loose crowd interjection got a coupling of its own
            # in B472 (every karaoke line has one), but in this lane it
            # is mirrored on its own row (B193/B257) - counting it in
            # here as well would make it disappear from the lane and
            # stretch the bar of the original sentence over it.
            def _mirrored(row: int) -> bool:
                line = timed[row] if 0 <= row < len(timed) else None
                return bool(line is not None and line.crowd
                            and not line.crowd_section)

            for original_index, item in enumerate(original_items):
                rows = [karaoke_index for karaoke_index, orig_index
                        in mapping.items()
                        if orig_index == original_index
                        and not _mirrored(karaoke_index)]
                kar_rows = [timed[r] for r in rows if 0 <= r < len(timed)]
                if kar_rows:
                    start = min(r.start for r in kar_rows)
                    end = max(r.end for r in kar_rows)
                else:
                    start, end = item["start"], item["end"]
                originals.append({
                    "text": item["text"],
                    "line_no": item.get("line_no"),
                    "bg": item.get("bg", ""),          # B485
                    "start": start,
                    "end": end,
                    "rows": rows,
                    "crowd": False,
                })
            # Loose crowd lines exist only in the karaoke (not in the
            # lyrics) and were therefore part of no coupling at all.
            # Mirror them 1-to-1 in the original lane so that they are
            # visible and can be shifted along (B193/B179b).
            # ``crowd=True`` so that the editor visibly draws them
            # differently from real original text (B257): it is
            # karaoke-only text that runs along here only for
            # orientation.
            # B489: an uncoupled original sentence hangs on its own
            # clock; put it between its neighbours before the crowd rows
            # are added (those are not original sentences).
            pipeline.place_between_neighbours(originals)
            coupled = {r for o in originals for r in o["rows"]}
            for karaoke_index, line in enumerate(timed):
                if karaoke_index in coupled or not line.crowd:
                    continue
                originals.append({
                    "text": line.text, "line_no": None,
                    "start": line.start, "end": line.end,
                    "rows": [karaoke_index], "crowd": True})
            originals.sort(key=lambda o: o["start"])
            # v1.0.87: the original's own word timing, when kept
            pipeline.attach_original_words(
                originals, pipeline.original_word_timing(context))
            return {"timed": timed, "peaks": peaks, "duration": duration,
                    "original_peaks": original_peaks,
                    "vocal_peaks": vocal_peaks,
                    "original_duration": locals().get("original_duration",
                                                      0.0),
                    "audio_paths": {"karaoke": karaoke_wav,
                                    "original": original_wav,
                                    "vocals": vocal_wav},
                    "offset": offset, "regions": regions,
                    "originals": originals}

        def on_done(payload: dict[str, Any]) -> None:
            from .timing_editor import TimingEditorDialog

            def save(lines: tuple, original_overrides: dict,
                     restore_rows: list | None = None,
                     reset_moves: list | None = None,
                     restore_words: list | None = None,
                     reset_word_moves: list | None = None) -> None:
                # Safeguard integrity: start < end, no 0 lines, no
                # reordering (B108).
                lines = timing_module.enforce_monotonic(lines)
                timing_module.save_timing(
                    lines, timing_path,
                    offset=pipeline.current_offset(context),
                    project=context.config.song.title, version=__version__)
                existing = pipeline.original_overrides(context)
                existing.update(original_overrides)
                pipeline.set_original_overrides(context, existing)
                if restore_rows is not None:            # B496
                    pipeline.set_restore_lines(context, restore_rows)
                for number in (reset_moves or ()):      # B499
                    pipeline.reset_moved_restore(context, number)
                if restore_words is not None:           # B587
                    pipeline.set_restore_words(context, restore_words)
                for key in (reset_word_moves or ()):
                    pipeline.reset_moved_word_restore(context, *key)
                self._log(t("timing_saved_log").format(path=timing_path)
                          + (t("timing_saved_corrections").format(
                              count=len(original_overrides))
                             if original_overrides else "")
                          + (t("timing_saved_restore").format(
                              count=len(restore_rows or ())
                              + len(restore_words or ()))
                             if (restore_rows or restore_words) else ""))
                self._show_timing_lines()

            def save_original_words(lines: list) -> None:
                path = pipeline.save_original_word_timing(
                    context, lines, payload.get("regions") or ())
                self._log(t("original_words_saved").format(
                    count=sum(1 for line in lines if line.get("by_hand")),
                    total=len(lines), path=path))

            def reset_original() -> dict:
                pipeline.clear_original_overrides(context)
                fresh = pipeline.build_coupling(context)
                self._log(t("orig_timing_restored"))
                if fresh is None:
                    return {"originals": [], "lines": []}
                # Same cleanup + onset anchor as with the skeleton, so
                # that "Restore original" gives the same neat result.
                # B539: including the sung windows. Without them this
                # button built a timing the build step itself would
                # never make - B336 and B539 both need them, and
                # "restore" that gives something else than "build" is
                # the kind of difference nobody can explain afterwards.
                clean = timing_module.sanitize_timing(
                    fresh["timed"],
                    first_start=pipeline.ensure_vocal_onset(context),
                    song_duration=pipeline._karaoke_duration(context),
                    active_windows=pipeline._vocal_windows(context))
                mapping = fresh["mapping"]
                items = []
                def _mirrored_row(row: int) -> bool:       # B485
                    line = clean[row] if 0 <= row < len(clean) else None
                    return bool(line is not None and line.crowd
                                and not line.crowd_section)

                for oidx, item in enumerate(fresh["original_items"]):
                    rows = [k for k, v in mapping.items()
                            if v == oidx and not _mirrored_row(k)]
                    kar_rows = [clean[r] for r in rows if 0 <= r < len(clean)]
                    if kar_rows:
                        start = min(r.start for r in kar_rows)
                        end = max(r.end for r in kar_rows)
                    else:
                        start, end = item["start"], item["end"]
                    items.append({"text": item["text"],
                                  "line_no": item["line_no"],
                                  "bg": item.get("bg", ""),      # B485
                                  "start": start, "end": end, "rows": rows,
                                  "crowd": False})
                # Mirror loose crowd lines (B193/B257), just as when
                # first building the editor - otherwise that marking
                # disappears again after "Restore original timing".
                pipeline.place_between_neighbours(items)      # B489
                coupled = {r for o in items for r in o["rows"]}
                for karaoke_index, line in enumerate(clean):
                    if karaoke_index in coupled or not line.crowd:
                        continue
                    items.append({
                        "text": line.text, "line_no": None,
                        "start": line.start, "end": line.end,
                        "rows": [karaoke_index], "crowd": True})
                items.sort(key=lambda o: o["start"])
                # Also return the fresh (cleaned) karaoke lines so that
                # "Restore original" resets those too (B100).
                return {"originals": items, "lines": list(clean)}

            dialog = TimingEditorDialog(payload["peaks"],
                                        payload["original_peaks"],
                                        payload["duration"],
                                        payload["timed"], save,
                                        audio_paths=payload["audio_paths"],
                                        offset=payload["offset"],
                                        originals=payload["originals"],
                                        on_reset=reset_original,
                                        original_duration=payload[
                                            "original_duration"],
                                        regions=payload["regions"],
                                        vocal_peaks=payload["vocal_peaks"],
                                        restore_rows=pipeline.restore_lines(
                                            context),           # B496
                                        moved_restores=sorted(
                                            pipeline.moved_restores(
                                                context)),      # B499
                                        restore_words=pipeline.restore_words(
                                            context),           # B587
                                        moved_word_restores=sorted(
                                            pipeline.moved_word_restores(
                                                context)),
                                        block_links=pipeline.block_links(
                                            context),           # B601
                                        # v1.0.87: the original's words
                                        on_save_original_words=lambda lines:
                                        save_original_words(lines),
                                        # v1.0.61 (B794)
                                        on_relay_words=lambda lines, rows:
                                        pipeline.relay_words(context, lines,
                                                             rows),
                                        parent=self)
            dialog.exec()

        self._run(task, on_done)

    def _ask_render_options(self) -> tuple[str, str] | None:
        """Small pop-up: choose one text type + one music type (B226).

        Default = karaoke music + timed karaoke text. Returns
        ``(text_source, audio_source)`` or ``None`` on cancel."""
        from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox,
                                       QRadioButton)
        dlg = QDialog(self)
        dlg.setWindowTitle(t("render_opts_title"))
        lay = QVBoxLayout(dlg)

        text_group = QGroupBox(t("render_opts_text"))
        tl = QVBoxLayout(text_group)
        text_bg = QButtonGroup(dlg)
        text_choices = [("karaoke", t("render_text_karaoke")),
                        ("original", t("render_text_original"))]
        for i, (code, label) in enumerate(text_choices):
            rb = QRadioButton(label)
            rb.setProperty("code", code)
            if i == 0:
                rb.setChecked(True)
            text_bg.addButton(rb)
            tl.addWidget(rb)
        lay.addWidget(text_group)

        music_group = QGroupBox(t("render_opts_audio"))
        ml = QVBoxLayout(music_group)
        music_buttons = QButtonGroup(dlg)
        # 'Karaoke from original' (demucs) is deliberately gone from this
        # pop-up (B247): the karaoke music is the audio against which the
        # alignment and timing were made, regardless of whether it comes
        # from the original. The 'demucs' code path in _render_audio
        # remains in place for reuse.
        music_choices = [("karaoke", t("render_audio_karaoke")),
                         ("original", t("render_audio_original")),
                         ("vocals", t("render_audio_vocals"))]
        for i, (code, label) in enumerate(music_choices):
            rb = QRadioButton(label)
            rb.setProperty("code", code)
            if i == 0:
                rb.setChecked(True)
            music_buttons.addButton(rb)
            ml.addWidget(rb)
        lay.addWidget(music_group)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return (text_bg.checkedButton().property("code"),
                music_buttons.checkedButton().property("code"))

    def _do_render_video(self) -> None:
        """Render the karaoke video in the background."""
        self._commit_pending_field()
        context = self._context
        choice = self._ask_render_options()
        if choice is None:
            return
        text_source, audio_source = choice
        # B354: an existing render used to be silently overwritten. Ask
        # first; "keep side by side" gives the NEW file a sequence
        # number, so nothing ever happens to the file already there.
        target = pipeline.video_target(context, text_source, audio_source)
        if target.exists():
            answer = self._ask_video_exists(target)
            if answer is None:
                return
            target = answer

        def task(progress: Any, message: Any) -> Path:
            message(t("video_rendering"))
            return pipeline.run_video(context, progress=progress,
                                      text_source=text_source,
                                      audio_source=audio_source,
                                      target=target)

        def on_done(target: Path) -> None:
            # B478: the name (with its sequence number) no longer goes on
            # the button; the number belongs in the choice dialog.
            self._refresh_video_button()
            self._progress.setRange(0, 100)
            self._progress.setValue(100)
            self._video_progress.setRange(0, 100)  # B278
            self._video_progress.setValue(100)
            self._video_status.setText(t("video_done_status"))
            self._log(t("video_done_log").format(target=target))
            choice = self._ask_video_done(
                t("video_done_title"),
                t("video_done_prompt").format(
                    title=t("video_done_title"), target=target))
            if choice == "video":
                pipeline.open_file(target)
            elif choice == "folder":
                pipeline.open_folder(target)

        self._run(task, on_done)

    def _refresh_video_button(self) -> None:
        """Switch "Open video" on or off by what is in the output folder
        of THIS project (B478).

        Called on every project change as well, because the button used
        to keep pointing at the video of the previous project.
        """
        button = getattr(self, "_open_video_button", None)
        if button is None:
            return
        button.setText(t("open_video"))
        button.setEnabled(bool(pipeline.existing_videos(self._context)))
        # B532: collecting looks across ALL projects, so this one is on
        # as soon as a single video exists anywhere.
        collect = getattr(self, "_collect_button", None)
        if collect is not None:
            collect.setEnabled(bool(pipeline.projects_with_video(
                self._context)))

    def _choose_video(self) -> Path | None:
        """Which video to open (B478).

        One video opens straight away. Several: a choice, with the
        highest sequence number selected - that is the most recent
        render, and ``existing_videos`` sorts by number and not by name.
        """
        videos = pipeline.existing_videos(self._context)
        if not videos:
            return None
        if len(videos) == 1:
            return videos[0]
        names = [path.name for path in videos]
        name, ok = QInputDialog.getItem(self, t("video_pick_title"),
                                        t("video_pick_body"), names,
                                        len(names) - 1, False)
        if not ok or not name:
            return None
        return videos[names.index(name)]

    def _do_collect_videos(self) -> None:
        """Copy the finished work to a folder of the user's choice (B532).

        Two questions and then it runs: what goes along, and where to.
        The copying itself is a background task, because twenty videos
        of fifteen megabytes is not instant and the window should not
        freeze on it.
        """
        songs = pipeline.projects_with_video(self._context)
        if not songs:
            QMessageBox.information(self, t("video_collect"),
                                    t("collect_none"))
            return
        choices = [t("collect_only_video"), t("collect_with_sources")]
        choice, ok = QInputDialog.getItem(
            self, t("video_collect"),
            t("collect_what").format(count=len(songs)), choices, 0, False)
        if not ok or not choice:
            return
        with_sources = choice == choices[1]
        folder = QFileDialog.getExistingDirectory(self, t("collect_where"))
        if not folder:
            return
        destination = Path(folder)
        cancel = threading.Event()

        def task(progress: Any, message: Any) -> tuple[int, int]:
            def report(done: int, total: int, song: str) -> None:
                message(t("collect_busy").format(song=song, done=done,
                                                 total=total))
                # The progress signal carries two numbers, like every
                # other task; one argument would raise on the first call
                # and the whole copy would never start.
                progress(float(done), float(total))

            return pipeline.collect_videos(self._context, destination,
                                           with_sources, progress=report,
                                           cancelled=cancel.is_set)

        # Ask before the work starts, not from the worker thread.
        try:
            pipeline.collect_destination_ok(self._context, destination)
        except pipeline.PipelineError as exc:
            QMessageBox.warning(self, t("video_collect"), str(exc))
            return

        def on_done(result: tuple[int, int]) -> None:
            projects, files = result
            message_text = t("collect_done").format(
                projects=projects, files=files, folder=destination)
            self._video_status.setText(message_text)

        self._run(task, on_done, cancel_event=cancel)

    def _open_last_video(self) -> None:
        """Open a rendered video of this project with the default
        player."""
        chosen = self._choose_video()
        if chosen is not None:
            pipeline.open_file(chosen)

    def _open_last_video_folder(self) -> None:
        """Open the folder of the rendered video in the file
        manager (B267)."""
        chosen = self._choose_video()
        if chosen is not None:
            pipeline.open_folder(chosen)

    def _build_input_group(self) -> QGroupBox:
        group = QGroupBox(t("inputs_group"))
        layout = QVBoxLayout(group)
        self._input_labels: dict[str, QLabel] = {}
        for stem in (pipeline.TRACK_ORIGINAL, pipeline.TRACK_KARAOKE):
            row = QHBoxLayout()
            label = QLabel()
            self._input_labels[stem] = label
            row.addWidget(QLabel(f"{t(stem)}:"))
            row.addWidget(label, stretch=1)
            # On the karaoke row: "Karaoke from original" before "Choose
            # file..." (no separate row below it anymore, B88).
            if stem == pipeline.TRACK_KARAOKE:
                make_button = QPushButton(t("make_karaoke"))
                make_button.setToolTip(t("make_karaoke_tip"))
                make_button.clicked.connect(
                    self._make_karaoke_from_original)
                row.addWidget(make_button)
            if stem == pipeline.TRACK_ORIGINAL:
                # v1.0.19: the ordinary karaoke path, from the original
                # alone - music, words, a text to check, timing, video.
                full_button = QPushButton(t("full_karaoke_button"))
                full_button.setToolTip(t("full_karaoke_tip"))
                full_button.clicked.connect(self._make_full_karaoke)
                row.addWidget(full_button)
            button = QPushButton(t("choose_file"))
            button.clicked.connect(
                lambda _=False, s=stem: self._choose_file(s))
            row.addWidget(button)
            layout.addLayout(row)

        # B557: keyed on the id the program uses everywhere else, not
        # on a word. These were "Songtekst" and "Karaoketekst" - Dutch
        # literals that were never shown (the visible text has always
        # come from ``t(tkey)``) but WERE the key of ``_extra_labels``.
        # Reading that dictionary back under a translated name would
        # have raised a KeyError the moment the interface was set to
        # English.
        for tkey, handler in (
                ("lyrics", self._choose_lyrics),
                ("karaoke_text", self._choose_karaoke_text),
                ("logo", self._choose_logo)):
            row = QHBoxLayout()
            label = QLabel()
            self._extra_labels[tkey] = label
            button = QPushButton(t("choose_file"))
            button.clicked.connect(handler)
            row.addWidget(QLabel(f"{t(tkey)}:"))
            row.addWidget(label, stretch=1)
            if tkey == "karaoke_text":
                # B600: which blocks of the text are linked.
                links_button = QPushButton(t("block_links_button"))
                links_button.setToolTip(t("block_links_tip"))
                links_button.clicked.connect(self._edit_block_links)
                row.addWidget(links_button)
            row.addWidget(button)
            layout.addLayout(row)
        return group

    def _edit_block_links(self) -> None:
        """Link and unlink the blocks of the karaoke text (B600)."""
        from PySide6.QtWidgets import QDialog

        from .block_dialog import BlockLinksDialog

        context = self._context
        blocks = pipeline.text_blocks(context)
        if not blocks:
            QMessageBox.information(self, t("block_links_title"),
                                    t("block_links_none"))
            return
        dialog = BlockLinksDialog(blocks, pipeline.block_links(context),
                                  parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            pipeline.set_block_links(context, dialog.groups())
            self._log(t("block_links_saved").format(
                count=len(dialog.groups())))

    def _copy_into_input(self, chosen: str, target_name: str, key: str,
                         note: str = "") -> None:
        """Copy a chosen file into the input folder of the project.

        ``key`` is the key under which the original name and folder are
        kept. It is passed explicitly (B324): deriving it from the file
        name gave ``songtekst``/``karaoketekst``, while everything that
        reads it asks for ``lyrics``/``karaoke_text``.
        """
        source = Path(chosen)
        target = self._context.paths.input_dir / target_name
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copyfile(source, target)
        except OSError as exc:
            QMessageBox.warning(self, t("copy_failed"), str(exc))
            return
        # Remember original name + location for display and reuse (B206).
        pipeline.set_input_origin(self._context, key, source)
        self._log(t("copied_to_log").format(
            name=source.name, target=target, note=note).strip())
        self._refresh_inputs()

    def _choose_karaoke_text(self) -> None:
        from . import karaoke_text
        chosen, _ = QFileDialog.getOpenFileName(
            self, t("choose_karaoke_text_title"),
            pipeline.input_start_dir(self._context, "karaoke_text"),
            t("filter_text"))
        if not chosen:
            return
        # Read the old text before overwriting, to be able to update an
        # existing timing.json along with it (B99).
        old_path = self._context.paths.input_dir / karaoke_text.FILENAME
        old_lines = (karaoke_text.parse_lines(old_path)
                     if old_path.exists() else ())
        self._copy_into_input(chosen, karaoke_text.FILENAME, "karaoke_text",
                              t("karaoke_text_note"))
        pipeline.forget_own_text(self._context)
        if old_lines:
            try:
                new_lines = karaoke_text.parse_lines(old_path)
                updated, message = pipeline.sync_timing_with_text_change(
                    self._context, old_lines, new_lines)
                if message:
                    self._log(message)
                if updated:
                    self._show_timing_lines()
            except Exception:  # noqa: BLE001 - sync must not break choosing
                logger.exception(t("log_timing_sync_failed"))
        # B311: through the filler-word priority the karaoke text also
        # steers the WORD COUPLING of the lyrics, and thereby the line
        # times. With an equal block structure that coupling stayed put
        # while it referred to the old text. What hangs off it now lapses;
        # the manual word couplings stay (those are about the lyrics and
        # the transcription, not about the parody).
        pipeline.invalidate(self._context, ["input:karaoke_text"])
        pipeline.remember_sources(self._context)
        self._check_text_alignment()

    def _check_text_alignment(self) -> None:
        """Check section structure and whether lines fit on screen."""
        # Quick sanity check: are the lyrics and karaoke text not by
        # accident both set to the same (wrong) text? (B115)
        # A text made from what was heard is both texts on purpose.
        if pipeline.texts_identical(self._context) and \
                not pipeline.own_text(self._context):
            self._log(t("lyrics_duplicate_warn"))
            QMessageBox.warning(self, t("text_structure_title"),
                                t("lyrics_duplicate_warn"))
        ok, message = pipeline.check_text_alignment(self._context)
        self._log(message)
        if not ok:
            QMessageBox.warning(self, t("text_structure_title"), message)
        self._check_line_overflow()

    def _check_line_overflow(self) -> None:
        """Warn about karaoke lines that do not fit in the video frame."""
        from . import karaoke_text
        from . import timing as timing_module
        from . import video
        kt = self._context.paths.input_dir / karaoke_text.FILENAME
        if not kt.exists():
            return
        try:
            lines = karaoke_text.parse_lines(kt)
            timed = timing_module.generate_skeleton(lines)
        except (OSError, ValueError):
            return
        vs = self._context.config.video
        too_long = video.overflowing_lines(timed, vs.width, vs.height,
                                           vs.font)
        if too_long:
            preview = "\n  - ".join(line_number[:60]
                                    for line_number in too_long[:8])
            QMessageBox.warning(
                self, t("lines_overflow_title"),
                t("lines_overflow_body").format(count=len(too_long),
                                                preview=preview))

    def _choose_logo(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, t("choose_logo_title"),
            pipeline.input_start_dir(self._context, "logo"),
            t("filter_images"))
        if chosen:
            for old_logo in self._context.paths.input_dir.glob("logo.*"):
                try:
                    old_logo.unlink()
                except OSError:
                    pass
            self._copy_into_input(chosen,
                                  f"logo{Path(chosen).suffix.lower()}",
                                  "logo")

    def _choose_lyrics(self) -> None:
        """Choose the official lyrics (txt) and copy them to input."""
        from . import song_text

        chosen, _ = QFileDialog.getOpenFileName(
            self, t("choose_lyrics_title"),
            pipeline.input_start_dir(self._context, "lyrics"),
            t("filter_text"))
        if chosen:
            self._copy_into_input(chosen, song_text.LYRICS_FILENAME,
                                  "lyrics", t("lyrics_note"))
            pipeline.forget_own_text(self._context)
            # New lyrics -> everything derived from them lapses (B113/B311).
            pipeline.invalidate(self._context, ["input:lyrics"])
            pipeline.remember_sources(self._context)
            self._log(t("derived_invalidated"))
            self._show_timing_lines()
            self._check_text_alignment()

    def _toggle_cache(self, checked: bool) -> None:
        """Turn clearing of the cache on or off."""
        config = self._context.config
        self._update_config(replace(
            config, cache=replace(config.cache, clear=checked)))
        self._log(t("cache_clear_log").format(
            state=t("on") if checked else t("off")))

    def _clear_cache_now(self) -> None:
        """Empty the cache once, independent of the setting (B236)."""
        from .filesystem import clean_cache
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, t("busy_title"),
                                    t("busy_running_body"))
            return
        clean_cache(self._context.paths.cache_root)
        self._log(t("cache_cleared_now_log"))

    def _toggle_parallel(self, checked: bool) -> None:
        """Turn parallel detection (original+karaoke at once) on or off."""
        config = self._context.config
        self._update_config(replace(
            config, advanced=replace(
                config.advanced, parallel_detection=checked)))
        self._log(t("parallel_detect_log").format(
            state=t("on") if checked else t("off")))

    def _toggle_diagnostics(self, checked: bool) -> None:
        """Turn writing of local diagnostic files on or off (B143)."""
        config = self._context.config
        self._update_config(replace(
            config, advanced=replace(
                config.advanced, diagnostics=checked)))
        self._log(t("diagnostics_log").format(
            state=t("on") if checked else t("off")))

    def _change_profile(self) -> None:
        """B606: the stand for new projects."""
        name = str(self._profile_combo.currentData())
        config = self._context.config
        if name == config.advanced.profile:
            return
        self._update_config(replace(config, advanced=replace(
            config.advanced, profile=name)))
        self._show_profile_note()
        self._log(t("profile_log").format(
            name=self._profile_combo.currentText()))

    def _show_profile_note(self) -> None:
        """What the chosen stand does, in one line under the choice."""
        name = str(self._profile_combo.currentData())
        self._profile_note.setText(t(f"profile_{name}_note"))

    def _update_config(self, new_config: Any) -> None:
        """Store a changed configuration and update the context."""
        config_module.save_config(new_config,
                                  self._context.paths.config_file)
        self._context = replace(self._context, config=new_config)

    def _build_titles_group(self) -> QWidget:
        """Karaoke title + original artist/title (leading for the render).

        Sits on the first tab, left of the input files (B171).
        """
        video = self._context.config.video
        group = QGroupBox(t("video_meta_group"))
        outer = QVBoxLayout(group)
        self._meta_fields: dict[str, QLineEdit] = {}
        for key, label in (("karaoke_title", t("meta_karaoke_title")),
                           ("orig_artist", t("meta_orig_artist")),
                           ("orig_title", t("meta_orig_title"))):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            field = QLineEdit(getattr(video, key))
            field.editingFinished.connect(
                lambda k=key: self._save_meta_field(k))
            self._meta_fields[key] = field
            row.addWidget(field, stretch=1)
            outer.addLayout(row)
        outer.addStretch()
        return group

    def _build_output_dir_group(self) -> QWidget:
        """Configurable output folder (Windows path or UNC), global (B214)."""
        group = QGroupBox(t("output_dir_group"))
        outer = QVBoxLayout(group)
        row = QHBoxLayout()
        current = (self._context.config.advanced.output_dir
                  or str(self._context.paths.output_root))
        self._output_dir_label = QLabel(current)
        self._output_dir_label.setStyleSheet("color: #333;")
        row.addWidget(self._output_dir_label, stretch=1)
        pick = QPushButton(t("choose_folder"))
        pick.clicked.connect(self._pick_output_dir)
        reset = QPushButton(t("reset"))
        reset.clicked.connect(self._reset_output_dir)
        row.addWidget(pick)
        row.addWidget(reset)
        outer.addLayout(row)
        hint = QLabel(t("output_dir_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #666;")
        outer.addWidget(hint)
        return group

    def _pick_output_dir(self) -> None:
        start = (self._context.config.advanced.output_dir
                 or str(self._context.paths.output_root))
        chosen = QFileDialog.getExistingDirectory(
            self, t("output_dir_group"), start)
        if chosen:
            self._apply_output_dir(Path(chosen))

    def _reset_output_dir(self) -> None:
        self._apply_output_dir(self._context.paths.root / "output")

    def _apply_output_dir(self, new_base: Path) -> None:
        ok, message, new = pipeline.relocate_output_base(
            self._context, new_base)
        if ok:
            self._context = new
            self._output_dir_label.setText(
                self._context.config.advanced.output_dir
                or str(self._context.paths.output_root))
            self._log(message)
            self._refresh_inputs()
        else:
            QMessageBox.warning(self, t("output_dir_group"), message)
            self._log(message)

    def _build_background_group(self) -> QWidget:
        """Background image for the video (B126).

        B480: on Settings this no longer stands as a group of its own but
        under "Video background", with the colour it replaces. Chosen
        pictures are kept centrally, so one chosen once can be picked
        again for the next song.
        """
        group = QWidget()
        outer = QVBoxLayout(group)
        outer.setContentsMargins(0, 0, 0, 0)
        bg_row = QHBoxLayout()
        bg_row.addWidget(QLabel(t("meta_background")))
        self._bg_label = QLabel("")
        bg_row.addWidget(self._bg_label, stretch=1)
        pick = QPushButton(t("choose_file"))
        pick.clicked.connect(self._pick_background)
        bg_row.addWidget(pick)
        # v1.0.66: into the store only, also without a song (preparing)
        add = QPushButton(t("background_add"))
        add.setToolTip(t("background_add_tip"))
        add.clicked.connect(self._add_backgrounds)
        bg_row.addWidget(add)
        # B480: was "Back to default", and after pressing it the picture
        # said 'default' - while there simply was no picture any more.
        self._bg_clear_button = QPushButton(t("background_remove"))
        self._bg_clear_button.clicked.connect(self._clear_background)
        bg_row.addWidget(self._bg_clear_button)
        outer.addLayout(bg_row)

        # The stored pictures as thumbnails; only there once there is
        # something stored (B480).
        self._bg_list = QListWidget()
        self._bg_list.setViewMode(QListWidget.ViewMode.IconMode)
        self._bg_list.setIconSize(QSize(120, 68))
        self._bg_list.setMaximumHeight(120)
        self._bg_list.setMovement(QListWidget.Movement.Static)
        self._bg_list.itemSelectionChanged.connect(self._stored_selection)
        # A double click picks it straight away; the button below does
        # the same for anyone who would rather click once.
        self._bg_list.itemDoubleClicked.connect(
            lambda _item: self._use_selected_background())
        outer.addWidget(self._bg_list)
        stored_row = QHBoxLayout()
        self._bg_use_button = QPushButton(t("background_use_stored"))
        self._bg_use_button.clicked.connect(self._use_selected_background)
        stored_row.addWidget(self._bg_use_button)
        self._bg_delete_button = QPushButton(t("background_delete_stored"))
        self._bg_delete_button.setToolTip(t("background_delete_stored_tip"))
        self._bg_delete_button.clicked.connect(self._delete_stored_background)
        stored_row.addWidget(self._bg_delete_button)
        stored_row.addStretch()
        self._bg_stored_row = QWidget()
        self._bg_stored_row.setLayout(stored_row)
        outer.addWidget(self._bg_stored_row)
        self._refresh_background_view()
        return group

    def _refresh_background_view(self) -> None:
        """Label, buttons and thumbnails after every change (B480).

        The picture in use is selected in the list, so it can be seen at
        a glance which one is on - and only then can it be deleted from
        the store.
        """
        has_song = bool(self._context.paths.song)
        current = (pipeline.project_background(self._context)
                   if has_song else None)
        in_use = pipeline.stored_match(self._context, current)
        self._bg_label.setText(in_use.stem if in_use is not None else (
            current.name if current is not None else (
                t("background_none") if has_song
                else t("background_no_song"))))
        self._bg_clear_button.setEnabled(current is not None)
        stored = pipeline.stored_backgrounds(self._context)
        self._bg_list.blockSignals(True)
        self._bg_list.clear()
        for path in stored:
            item = QListWidgetItem(QIcon(self._thumbnail(path)), path.stem)
            item.setData(0x0100, str(path))       # Qt.ItemDataRole.UserRole
            self._bg_list.addItem(item)
            if in_use is not None and path == in_use:
                item.setSelected(True)
        self._bg_list.blockSignals(False)
        self._bg_list.setVisible(bool(stored))
        self._bg_stored_row.setVisible(bool(stored))
        self._stored_selection()

    @staticmethod
    def _thumbnail(path: Path) -> QPixmap:
        """Small preview of a stored background (B480). Made when the
        list is built; a picture that cannot be read gives an empty
        square instead of an error."""
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            empty = QPixmap(120, 68)
            empty.fill(QColor("#444444"))    # else uninitialised memory
            return empty
        from PySide6.QtCore import Qt
        return pixmap.scaled(120, 68,
                             Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)

    def _selected_background(self) -> Path | None:
        items = self._bg_list.selectedItems()
        if not items:
            return None
        return Path(str(items[0].data(0x0100)))

    def _use_background(self, stored: Path) -> None:
        """Store the choice and put a copy in the project (B480)."""
        from dataclasses import replace as _replace
        try:
            pipeline.apply_background(self._context, stored)
        except pipeline.PipelineError as exc:
            QMessageBox.warning(self, t("meta_background"), str(exc))
            return
        except OSError:
            QMessageBox.warning(self, t("meta_background"), t("copy_failed"))
            return
        config = self._context.config
        self._update_config(_replace(
            config, video=_replace(config.video,
                                   background_image=str(stored))))
        self._refresh_background_view()

    def _add_backgrounds(self) -> None:
        """v1.0.66: one or more pictures into the central store, without
        putting one on a song - also when no song is chosen."""
        chosen, _ = QFileDialog.getOpenFileNames(
            self, t("meta_background"),
            pipeline.picture_start_dir(self._context),
            t("filter_image"))
        if not chosen:
            return
        try:
            added, same = pipeline.add_backgrounds(self._context, chosen)
        except OSError:
            QMessageBox.warning(self, t("meta_background"), t("copy_failed"))
            return
        self._log(t("background_added").format(added=added, same=same))
        self._refresh_background_view()

    def _pick_background(self) -> None:
        if not self._context.paths.song:
            # v1.0.66: no song chosen - the picture goes into the store
            self._add_backgrounds()
            return
        chosen, _ = QFileDialog.getOpenFileName(
            self, t("meta_background"),
            pipeline.picture_start_dir(self._context),
            t("filter_image"))
        if not chosen:
            return
        try:
            stored = pipeline.store_background(self._context, Path(chosen))
        except OSError:
            QMessageBox.warning(self, t("meta_background"), t("copy_failed"))
            return
        self._use_background(stored)

    def _stored_selection(self) -> None:
        """B480: selecting says WHICH picture the buttons work on; it
        does not switch the background by itself. Otherwise a stored
        picture could not be deleted without first putting it on this
        project."""
        chosen = bool(self._bg_list.selectedItems())
        # v1.0.66: without a song there is nothing to use it on
        self._bg_use_button.setEnabled(chosen
                                       and bool(self._context.paths.song))
        self._bg_delete_button.setEnabled(chosen)

    def _use_selected_background(self) -> None:
        stored = self._selected_background()
        if stored is not None:
            self._use_background(stored)

    def _delete_stored_background(self) -> None:
        """Remove a picture from the central store (B480). Projects that
        use it keep their own copy in ``input``."""
        stored = self._selected_background()
        if stored is None:
            return
        answer = QMessageBox.question(
            self, t("meta_background"),
            t("background_delete_ask").format(name=stored.name))
        if answer != QMessageBox.StandardButton.Yes:
            return
        if not pipeline.remove_stored_background(stored):
            QMessageBox.warning(self, t("meta_background"),
                                t("background_delete_failed"))
        self._refresh_background_view()

    def _clear_background(self) -> None:
        """Remove the picture from THIS project (B480); the central store
        keeps it."""
        from dataclasses import replace as _replace
        pipeline.clear_background(self._context)
        config = self._context.config
        self._update_config(_replace(
            config, video=_replace(config.video, background_image="")))
        self._refresh_background_view()

    def _save_meta_field(self, key: str) -> None:
        from dataclasses import replace as _replace
        field_value = self._meta_fields[key].text().strip()
        config = self._context.config
        if getattr(config.video, key) == field_value:
            return
        self._update_config(_replace(
            config, video=_replace(config.video, **{key: field_value})))
        # Titles belong to the project: store them per project too (B210).
        pipeline.set_project_title(self._context, key, field_value)

    def _build_help_tab(self) -> QWidget:
        """Tab with the manual (B165); v1.0.84: all of it in the chosen
        language, with the installed private parts (:func:`manual_text`)."""
        tab = QWidget()
        outer = QVBoxLayout(tab)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        try:
            browser.setMarkdown(manual_text(
                self._context.config.interface.language))
        except Exception:  # noqa: BLE001 - manual must never break the GUI
            browser.setPlainText(t("help_missing"))
        outer.addWidget(browser)
        return tab

    def _dark_changed(self, on: bool) -> None:
        from . import dark_mode

        dark_mode.remember(self._context.paths.config_dir, on)
        dark_mode.apply(QApplication.instance(), on)

    def _build_settings_tab(self) -> QWidget:
        """Tab with all global (cross-project) settings."""
        tab = QWidget()
        outer = QVBoxLayout(tab)
        config = self._context.config

        # v1.0.269 (the owner: the dark mode on and off at the top of the
        # settings)
        from . import dark_mode

        self._dark_box = QCheckBox(t("dark_mode"))
        self._dark_box.setChecked(dark_mode.is_on(
            self._context.paths.config_dir))
        self._dark_box.toggled.connect(self._dark_changed)
        outer.addWidget(self._dark_box)

        language_group = QGroupBox(t("language_label"))
        language_layout = QHBoxLayout(language_group)
        self._language_combo = QComboBox()
        for code, label in translations.LANGUAGES.items():
            self._language_combo.addItem(label, code)
        idx = self._language_combo.findData(config.interface.language)
        if idx >= 0:
            self._language_combo.setCurrentIndex(idx)
        self._language_combo.currentIndexChanged.connect(
            self._change_language)
        language_layout.addWidget(self._language_combo)
        language_layout.addStretch()
        outer.addWidget(language_group)

        # B606: one choice - how much time a new project may cost -
        # instead of a Whisper model, a way of separating and a row of
        # switches for the listening paths.
        from . import profiles, separation as separation_module
        profile_group = QGroupBox(t("profile_group"))
        profile_layout = QVBoxLayout(profile_group)
        profile_row = QHBoxLayout()
        self._profile_combo = QComboBox()
        for name in profiles.NAMES:
            self._profile_combo.addItem(t(f"profile_{name}"), name)
        pidx = self._profile_combo.findData(config.advanced.profile)
        self._profile_combo.setCurrentIndex(pidx if pidx >= 0 else 0)
        self._profile_combo.currentIndexChanged.connect(self._change_profile)
        profile_row.addWidget(self._profile_combo)
        profile_row.addStretch()
        profile_layout.addLayout(profile_row)
        self._profile_note = QLabel()
        self._profile_note.setWordWrap(True)
        self._profile_note.setStyleSheet("color: #666;")
        profile_layout.addWidget(self._profile_note)
        missing = [t(f"model_{key}_desc") for key in ("demucs",
                                                      "forced_alignment")
                   if not models.is_available(key)]
        roformer = separation_module.roformer_python() is not None
        installed = QLabel(
            t("profile_installed").format(
                roformer=t("on") if roformer else t("off"))
            + ("" if not missing else "  " + t("profile_missing").format(
                names=", ".join(missing))))
        installed.setWordWrap(True)
        installed.setStyleSheet("color: #666;")
        profile_layout.addWidget(installed)
        outer.addWidget(profile_group)
        self._show_profile_note()

        self._parallel_box = QCheckBox(t("parallel_detect"))
        self._parallel_box.setToolTip(t("parallel_detect_tip"))
        self._parallel_box.setChecked(config.advanced.parallel_detection)
        self._parallel_box.toggled.connect(self._toggle_parallel)
        outer.addWidget(self._parallel_box)

        self._diagnostics_box = QCheckBox(t("diagnostics_option"))
        self._diagnostics_box.setToolTip(t("diagnostics_tip"))
        self._diagnostics_box.setChecked(config.advanced.diagnostics)
        self._diagnostics_box.toggled.connect(self._toggle_diagnostics)
        outer.addWidget(self._diagnostics_box)

        cache_row = QHBoxLayout()
        self._cache_box = QCheckBox(t("cache_clear"))
        self._cache_box.setChecked(config.cache.clear)
        self._cache_box.toggled.connect(self._toggle_cache)
        cache_row.addWidget(self._cache_box)
        cache_now = QPushButton(t("cache_clear_now"))       # B236
        cache_now.setToolTip(t("cache_clear_now_tip"))
        cache_now.clicked.connect(self._clear_cache_now)
        cache_row.addWidget(cache_now)
        cache_row.addStretch()
        outer.addLayout(cache_row)

        outer.addWidget(self._build_output_dir_group())   # B214

        outer.addWidget(self._build_video_colors_group())
        outer.addWidget(self._build_theme_group())
        outer.addWidget(self._build_word_timed_group())    # v1.0.55
        # v1.0.42 (B715): where the original lyrics are fetched from
        from . import lyrics_sites

        outer.addWidget(lyrics_sites.build_group(tab))
        outer.addWidget(self._build_store_group())         # B728
        outer.addWidget(self._build_login_group())         # v1.0.224
        outer.addWidget(self._build_hf_group())            # v1.0.281
        # v1.0.46 (B735): the groups of the private parts, when they are
        # there (the YouTube key, the song lists)
        from . import plugins

        for build in plugins.registry().settings:
            try:
                outer.addWidget(build(tab, self._context))
            except Exception:  # noqa: BLE001 - a plug-in, not the window
                logger.exception(t("log_plugin_failed"),
                                 getattr(build, "__module__", "?"))
        outer.addStretch()
        return tab

    def _build_hf_group(self) -> QGroupBox:
        """v1.0.281 (the owner: the murmel login in the settings, sent to
        every computer from here): modules.hf_login."""
        import threading

        from PySide6.QtWidgets import QFormLayout, QLineEdit

        from . import hf_login

        group = QGroupBox(t("hf_group"))
        layout = QVBoxLayout(group)
        intro = QLabel(t("hf_intro"))
        intro.setWordWrap(True)
        intro.setOpenExternalLinks(True)
        layout.addWidget(intro)
        own = hf_login.load(self._context.paths.config_dir)
        form = QFormLayout()
        user = QLineEdit(str(own.get("user") or ""))
        token = QLineEdit(str(own.get("token") or ""))
        token.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(t("hf_user"), user)
        form.addRow(t("hf_token"), token)
        layout.addLayout(form)
        button = QPushButton(t("hf_send"))
        state = QLabel()
        state.setWordWrap(True)
        layout.addWidget(button)
        layout.addWidget(state)
        said: dict = {}

        def renew() -> None:
            secret = token.text().strip()
            if not secret:
                state.setText(t("hf_missing"))
                return
            button.setEnabled(False)
            state.setText(t("login_busy"))
            context = self._context
            said.clear()

            def work() -> None:
                try:
                    found = hf_login.renew(context, user.text(), secret)
                    said["text"] = t("hf_done").format(
                        here=t("yes") if found["here"] else t("no"),
                        sent=found["helpers"]["sent"],
                        no_key=len(found["helpers"]["no_key"]))
                except Exception as exc:  # noqa: BLE001 - said in the box
                    logger.exception(t("log_hf_failed"))
                    said["text"] = t("login_failed").format(
                        why=str(exc)[:200])

            threading.Thread(target=work, daemon=True,
                             name="hf_login").start()

            def look() -> None:
                if "text" not in said:
                    QTimer.singleShot(1000, look)
                    return
                state.setText(said["text"])
                button.setEnabled(True)

            QTimer.singleShot(1000, look)

        button.clicked.connect(renew)
        return group

    def _build_login_group(self) -> QGroupBox:
        """v1.0.224 (the owner, 4 December: his password changed - a safe
        place for user and password, so the shares and the web server can
        be connected again): modules.storage_login."""
        import threading

        from PySide6.QtWidgets import QFormLayout, QLineEdit

        from . import storage_login

        group = QGroupBox(t("login_group"))
        layout = QVBoxLayout(group)
        intro = QLabel(t("login_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        own = storage_login.load(self._context.paths.config_dir)
        form = QFormLayout()
        user = QLineEdit(str(own.get("user") or ""))
        password = QLineEdit(str(own.get("password") or ""))
        password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(t("login_user"), user)
        form.addRow(t("login_password"), password)
        layout.addLayout(form)
        button = QPushButton(t("login_renew"))
        state = QLabel()
        state.setWordWrap(True)
        layout.addWidget(button)
        layout.addWidget(state)
        self._login_fields = (user, password, button, state)

        def renew() -> None:
            name, secret = user.text().strip(), password.text()
            if not name or not secret:
                state.setText(t("login_missing"))
                return
            button.setEnabled(False)
            state.setText(t("login_busy"))
            context = self._context

            def work() -> None:
                try:
                    found = storage_login.renew(context, name, secret)
                    text = t("login_done").format(
                        servers=found["here"]["servers"],
                        server=t("yes") if found["server"] else t("no"),
                        sent=found["helpers"]["sent"],
                        done=found["helpers"]["done"],
                        no_key=len(found["helpers"]["no_key"]))
                except Exception as exc:  # noqa: BLE001 - said in the box
                    logger.exception(t("log_login_failed"))
                    text = t("login_failed").format(why=str(exc)[:200])
                self._login_said = text

            self._login_said = None
            threading.Thread(target=work, daemon=True,
                             name="storage_login").start()

            def look() -> None:
                if self._login_said is None:
                    QTimer.singleShot(1000, look)
                    return
                state.setText(self._login_said)
                button.setEnabled(True)

            QTimer.singleShot(1000, look)

        button.clicked.connect(renew)
        return group

    def _build_store_group(self) -> QGroupBox:
        """v1.0.44 (B728): where separations and transcriptions are kept -
        beside the data, or a disk in the network that the laptop and the
        helpers reach by its network address."""
        from . import result_store, work_queue

        data_root = work_queue.data_root(work_queue.queue_for(self._context))
        group = QGroupBox(t("store_group"))
        layout = QVBoxLayout(group)
        note = QLabel(t("store_group_note"))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        layout.addWidget(note)
        row = QHBoxLayout()
        field = QLineEdit()
        try:
            field.setText((data_root / result_store.LOCATION_FILE).read_text(
                encoding="utf-8").strip())
        except OSError:
            pass
        field.setPlaceholderText(str(data_root / "store"))
        row.addWidget(field, 1)
        choose = QPushButton(t("store_choose"))
        choose.clicked.connect(lambda: field.setText(
            QFileDialog.getExistingDirectory(group, t("store_group"),
                                             field.text()) or field.text()))
        row.addWidget(choose)
        keep = QPushButton(t("store_keep"))

        def store_it() -> None:
            wrong = result_store.set_location(data_root, field.text())
            if wrong:
                QMessageBox.warning(group, t("store_group"),
                                    t("store_wrong").format(error=wrong))
                return
            result_store.configure(result_store.location(data_root))
            QMessageBox.information(group, t("store_group"), t(
                "store_kept").format(where=result_store.root()))

        keep.clicked.connect(store_it)
        row.addWidget(keep)
        layout.addLayout(row)
        return group

    def _color_button(self, hex_value: str,
                      handler) -> QPushButton:
        """Button showing its colour that opens a colour picker on click."""
        button = QPushButton(hex_value or t("default_value"))
        if hex_value:
            button.setStyleSheet(f"background-color: {hex_value};")
        button.clicked.connect(handler)
        return button

    def _pick_color(self, current: str) -> str | None:
        from PySide6.QtGui import QColor
        colour = QColorDialog.getColor(QColor(current or "#ffffff"), self)
        return colour.name() if colour.isValid() else None

    def _build_video_colors_group(self) -> QGroupBox:
        group = QGroupBox(t("video_colors_group"))
        layout = QVBoxLayout(group)
        video = self._context.config.video
        self._color_buttons: dict[str, QPushButton] = {}
        rows = (("color_before", t("color_before")),
                ("color_vocal", t("color_during")),
                ("color_after", t("color_after")),
                ("color_crowd", t("color_crowd")),
                ("color_background", t("color_background")))
        for key, label in rows:
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            btn = self._color_button(getattr(video, key),
                                     lambda _=False, k=key: self._pick_video_color(k))
            self._color_buttons[key] = btn
            row.addWidget(btn)
            # B477: every text colour of the active line has its own
            # outline colour right next to it; empty = the contra colour
            # of that letter colour.
            edge = _OUTLINE_OF.get(key)
            if edge is not None:
                row.addWidget(QLabel(t("outline_label")))
                edge_btn = self._color_button(
                    getattr(video, edge),
                    lambda _=False, k=edge: self._pick_video_color(k))
                self._color_buttons[edge] = edge_btn
                row.addWidget(edge_btn)
            layout.addLayout(row)
            # B480: the background image belongs with the background
            # colour, not in a group of its own.
            if key == "color_background":
                layout.addWidget(self._build_background_group())
        font_row = QHBoxLayout()
        font_row.addWidget(QLabel(t("font_ttf")))
        # Dropdown with the bundled fonts from assets/fonts (B102); is
        # refilled when the settings tab is opened.
        self._font_combo = QComboBox()
        self._font_combo.currentIndexChanged.connect(self._change_video_font)
        font_row.addWidget(self._font_combo, stretch=1)
        font_btn = QPushButton(t("choose_file"))
        font_btn.clicked.connect(self._pick_video_font)
        font_row.addWidget(font_btn)
        layout.addLayout(font_row)
        # Live preview of the chosen font (B102).
        self._font_preview = QLabel(t("font_preview_text"))
        self._font_preview.setMinimumHeight(48)
        layout.addWidget(self._font_preview)
        self._populate_font_combo()
        self._update_font_preview()
        reset = QPushButton(t("reset"))
        reset.clicked.connect(self._reset_video_colors)
        layout.addWidget(reset)
        return group

    def _pick_video_color(self, key: str) -> None:
        from dataclasses import replace as _replace
        current = getattr(self._context.config.video, key)
        chosen = self._pick_color(current)
        if chosen is None:
            return
        config = self._context.config
        self._update_config(_replace(
            config, video=_replace(config.video, **{key: chosen})))
        self._color_buttons[key].setText(chosen)
        self._color_buttons[key].setStyleSheet(
            f"background-color: {chosen};")

    def _on_tab_changed(self, index: int) -> None:
        """Refresh the font list when opening the settings tab (B102);
        hide the messages/activity panel on Settings and Manual (no
        added value there, B173)."""
        if index == getattr(self, "_settings_tab_index", -1):
            self._populate_font_combo()
        if index == getattr(self, "_video_tab_index", -1):
            self._show_timing_lines()          # always the latest state (B240)
        log_group = getattr(self, "_log_group", None)
        if log_group is not None:
            hide_log = index in (getattr(self, "_settings_tab_index", -1),
                                  getattr(self, "_help_tab_index", -1))
            log_group.setVisible(not hide_log)

    def _populate_font_combo(self) -> None:
        """Fill the font menu from assets/fonts; select the current choice."""
        from . import fonts as fonts_module
        combo = getattr(self, "_font_combo", None)
        if combo is None:
            return
        # The config stores a portable value (file name for fonts from
        # assets/fonts); resolve that to the absolute path that sits as
        # item data in the combo, so that the selection matches again
        # after a folder move or on another computer (B245).
        current = fonts_module.resolve_font(self._context.config.video.font)
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(t("font_default"), "")           # empty choice = default
        for item_name, path in fonts_module.available_fonts():
            combo.addItem(item_name, path)
        # Still show a manually chosen file outside assets/fonts.
        if current and combo.findData(current) < 0:
            combo.addItem(Path(current).name, current)
        idx = combo.findData(current)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)
        self._update_font_preview()

    def _change_video_font(self) -> None:
        """Store the font chosen from the dropdown menu."""
        from dataclasses import replace as _replace
        from . import fonts as _fonts
        combo = self._font_combo
        path = combo.currentData() or ""
        key = _fonts.store_key(path)           # store portably (B245)
        config = self._context.config
        self._update_font_preview()
        if key == config.video.font:
            return
        self._update_config(_replace(
            config, video=_replace(config.video, font=key)))

    def _update_font_preview(self) -> None:
        """Show a sample line in the chosen font (B102)."""
        label = getattr(self, "_font_preview", None)
        if label is None:
            return
        from PySide6.QtGui import QFont, QFontDatabase
        path = self._font_combo.currentData() or ""
        family = ""
        if path:
            font_id = QFontDatabase.addApplicationFont(path)
            families = QFontDatabase.applicationFontFamilies(font_id) \
                if font_id != -1 else []
            family = families[0] if families else ""
        label.setFont(QFont(family, 22) if family else QFont("", 22))

    def _pick_video_font(self) -> None:
        from dataclasses import replace as _replace
        chosen, _ = QFileDialog.getOpenFileName(
            self, t("choose_font_title"), "", t("filter_font"))
        if not chosen:
            return
        from . import fonts as _fonts
        config = self._context.config
        self._update_config(_replace(
            config, video=_replace(config.video,
                                   font=_fonts.store_key(chosen))))  # B245
        self._populate_font_combo()

    def _reset_video_colors(self) -> None:
        from dataclasses import replace as _replace
        from .config import VideoSettings
        d = VideoSettings()
        config = self._context.config
        self._update_config(_replace(config, video=_replace(
            config.video, font="", color_before=d.color_before,
            color_vocal=d.color_vocal, color_after=d.color_after,
            color_crowd=d.color_crowd,
            color_background=d.color_background,
            outline_before=d.outline_before, outline_vocal=d.outline_vocal,
            outline_after=d.outline_after, outline_crowd=d.outline_crowd)))
        for key, btn in self._color_buttons.items():
            value = getattr(d, key)
            btn.setText(value or t("default_value"))
            btn.setStyleSheet(f"background-color: {value};" if value else "")
        self._populate_font_combo()
        self._log(t("video_colors_reset_log"))

    def _build_word_timed_group(self) -> QGroupBox:
        """v1.0.55: which own songs have a hand timing per word (the
        tests compare words only for those)."""
        from . import front_to_back, jamendo_trial, work_queue

        group = QGroupBox(t("word_timed_group"))
        group.setToolTip(t("word_timed_tip"))
        layout = QVBoxLayout(group)
        try:
            queue = work_queue.queue_for(self._context)
            chosen = jamendo_trial.word_timed(queue)
            songs = front_to_back.songs_with_hand_timing(self._context)
        except Exception:  # noqa: BLE001 - a setting, never the window
            logger.exception(t("log_word_timed_failed"))
            return group
        boxes: dict[str, QCheckBox] = {}

        def keep() -> None:
            try:
                jamendo_trial.set_word_timed(
                    queue, [name for name, box in boxes.items()
                            if box.isChecked()])
            except OSError:
                logger.exception(t("log_word_timed_failed"))

        for song in songs:
            box = QCheckBox(song)
            box.setChecked(song in chosen)
            box.toggled.connect(lambda _on: keep())
            boxes[song] = box
            layout.addWidget(box)
        if not songs:
            layout.addWidget(QLabel(t("word_timed_none")))
        return group

    def _build_theme_group(self) -> QGroupBox:
        group = QGroupBox(t("theme_group"))
        layout = QVBoxLayout(group)
        theme = self._context.config.theme
        self._theme_buttons: dict[str, QPushButton] = {}
        for key, label in (("background", t("theme_background")),
                           ("button", t("theme_buttons")),
                           ("button_active", t("theme_button_active"))):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            btn = self._color_button(getattr(theme, key),
                                     lambda _=False, k=key: self._pick_theme_color(k))
            self._theme_buttons[key] = btn
            row.addWidget(btn)
            layout.addLayout(row)
        reset = QPushButton(t("reset"))
        reset.clicked.connect(self._reset_theme)
        layout.addWidget(reset)
        return group

    def _pick_theme_color(self, key: str) -> None:
        from dataclasses import replace as _replace
        chosen = self._pick_color(getattr(self._context.config.theme, key))
        if chosen is None:
            return
        config = self._context.config
        self._update_config(_replace(
            config, theme=_replace(config.theme, **{key: chosen})))
        self._theme_buttons[key].setText(chosen)
        self._theme_buttons[key].setStyleSheet(
            f"background-color: {chosen};")
        self._apply_theme()

    def _reset_theme(self) -> None:
        from dataclasses import replace as _replace
        config = self._context.config
        # button_active back to the default yellow, not empty (B229).
        self._update_config(_replace(config, theme=_replace(
            config.theme, background="", button="", button_active="#f2c200")))
        for key, btn in self._theme_buttons.items():
            field_value = getattr(self._context.config.theme, key)
            btn.setText(field_value or t("default_value"))
            btn.setStyleSheet(f"background-color: {field_value};" if field_value else "")
        self._apply_theme()
        self._log(t("gui_colors_reset_log"))

    def _apply_theme(self) -> None:
        """Apply the GUI colours via a Qt stylesheet (empty = default)."""
        theme = self._context.config.theme
        parts = []
        if theme.background:
            parts.append(f"QWidget {{ background-color: "
                         f"{theme.background}; }}")
        if theme.button:
            parts.append(f"QPushButton {{ background-color: "
                         f"{theme.button}; }}")
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet("\n".join(parts))

    def _build_steps_group(self) -> QGroupBox:
        group = QGroupBox(t("steps_group"))
        layout = QHBoxLayout(group)
        self._step_buttons: list[QPushButton] = []
        steps = (
            (t("step_detect"), self._do_detect),
            (t("step_couple"), self._open_word_couple),
            (t("step_analyse"), self._do_analyse),
            (t("step_karaoke"), self._do_karaoke),
            # TEMPORARY (1.5): fills the transcription cache file of
            # projects whose copy is gone, without throwing anything
            # away. May go once the benchmark set is complete again.
            (t("step_fill_cache"), self._do_fill_cache),
        )
        for text, handler in steps:
            button = QPushButton(text)
            button.clicked.connect(handler)
            layout.addWidget(button)
            self._step_buttons.append(button)
            if handler == self._do_fill_cache:
                self._tests_button = button      # v1.0.60 (B786)
        return group

    def _do_fill_cache(self) -> None:
        """The test panel behind 1.5 (TEMPORARY).

        It used to be called "Cache vullen"; that is action 1.5.1 in a
        list now. The name of this method stays as it is - the button
        refers to it, and the whole panel goes out again one day.
        """
        self._commit_pending_field()
        context = self._context
        from PySide6.QtWidgets import QDialog

        from .test_panel import TestPanel

        panel = TestPanel(self, context)
        if panel.exec() != QDialog.DialogCode.Accepted:
            return
        actions = panel.chosen()
        if not actions:
            return
        self._start_tests(actions, panel.scope(), panel.remeasure(),
                          panel.heavy_choice(), panel.stop_helpers())

    def _check_store_room(self) -> None:
        from . import result_store

        text = result_store.say_if_low(force=True)
        if text:
            self._log(text)

    def _start_watchers(self) -> None:
        from . import cdg_watch, plugins

        try:
            cdg_watch.start(self)              # v1.0.78: new karaoke CDs
        except Exception:  # noqa: BLE001 - a look, not the window
            logger.exception(t("log_cdg_watch_failed"))

        try:
            from . import llm_rounds

            llm_rounds.watch(self)             # v1.0.244: C.16 at night
        except Exception:  # noqa: BLE001 - a look, not the window
            logger.exception(t("log_c16_watch_failed"))

        for start in plugins.registry().watchers:
            try:
                start(self)
            except Exception:  # noqa: BLE001 - a private part, not the window
                logger.exception(t("log_plugin_failed"), getattr(
                    start, "__module__", "?"))

    def tests_busy(self) -> bool:
        """v1.0.56: a test (or other work) runs in the window."""
        return self._worker is not None and self._worker.isRunning()

    def add_tests_by_code(self, codes, first: bool = False) -> list[str]:
        """v1.0.82 (the owner: tests to the helpers while this program
        finishes one, and switching during a test): tests with these
        codes put in line of the run that goes on - first (they begin
        beside what runs) or after those that wait; the codes taken."""
        from . import cdg_watch, test_hold, test_panel

        known = {a.code for a in test_panel.runnable_actions()}
        taken = [code for code in test_hold.without_held(
            self._context.paths.config_dir, codes) if code in known]
        for code in taken:
            cdg_watch.ask(code, first=first)
        return taken

    def start_tests_by_code(self, codes, scope: str = "all",
                            remeasure: bool = False) -> list[str]:
        """v1.0.56 (B771): the tests with these codes, as if ticked in the
        panel and started; the codes it started. Only codes of the panel."""
        from . import test_hold, test_panel

        known = {a.code: a for a in test_panel.runnable_actions()}
        # v1.0.174: a held test is never started by the program itself
        actions = [known[code] for code in test_hold.without_held(
            self._context.paths.config_dir, codes) if code in known]
        if not actions or self.tests_busy():
            return []
        scope = scope if scope in test_panel.SCOPES else "all"
        self._start_tests(actions, scope, bool(remeasure), [], False)
        return [a.code for a in actions]

    def _e23_after_update(self) -> None:
        from . import __version__, cdg_watch, llm_rules_trial

        try:
            if llm_rules_trial.due_after_update(
                    self._context.paths.config_dir,
                    llm_rules_trial.question_stamp(
                        Path(self._context.paths.root))):
                cdg_watch.ask(llm_rules_trial.CODE, first=True)
                logger.info(t("log_e23_after_update"), __version__)
        except Exception:  # noqa: BLE001 - a measure, never the window
            logger.debug(t("log_e23_after_update"), __version__,
                         exc_info=True)

    def _resume_tests(self) -> None:
        """v1.0.28 (B673): the tests a closed or fallen program was
        running go on at once - the queue keeps every answer that came
        in, so only what is missing is done."""
        from . import test_panel

        if self._worker is not None and self._worker.isRunning():
            return
        from . import work_queue

        # v1.0.113: an update that should begin with no test
        flag = work_queue.queue_for(self._context).root / "commands" / \
            work_queue.NO_RESUME
        if flag.exists():
            test_panel.forget_running(self._context.paths.logs_dir)
            from .housekeeping import done_with

            done_with(flag)
            logger.info(t("log_no_resume"))
            return
        found = test_panel.interrupted(self._context.paths.logs_dir)
        if found is None:
            return
        # v1.0.68: in the order they ran (C.2 first stayed first), not in
        # the order of the panel
        from . import test_hold

        known = {a.code: a for a in test_panel.runnable_actions()}
        actions = [known[code] for code in test_hold.without_held(
            self._context.paths.config_dir, found["codes"]) if code in known]
        if not actions:
            test_panel.forget_running(self._context.paths.logs_dir)
            return
        self._log(t("tests_resumed").format(
            codes=", ".join(a.code for a in actions), at=found.get("at", "")))
        # v1.0.203 (the owner, 2 December: K.6 went first, and after an
        # update waited behind C.11 again): those that went first are put
        # in line first again, beside what runs
        firsts = [a.code for a in actions if a.code in
                  test_panel.running_first(self._context.paths.logs_dir)]
        if firsts and len(firsts) < len(actions):
            from . import cdg_watch

            actions = [a for a in actions if a.code not in firsts]
            for code in firsts:
                cdg_watch.ask(code, first=True)
        # v1.0.65: never measure again on a resume - that gave up the run
        # that was going on and began all its rounds anew (17 Oct: 79
        # rounds of 1.5.16 again beside 41 that still waited)
        self._start_tests(actions, str(found.get("scope") or "all"),
                          False,
                          list(found.get("heavy") or ()),
                          bool(found.get("stop_helpers")),
                          list(found.get("again") or ()))

    def _finish_tests(self) -> None:
        """v1.0.97 (the owner: for the program alone, so MainPC can be
        rebooted while the helpers go on): this program finishes its own
        round and takes no new one; the rounds stay in the queue for the
        helpers and the tests go on at the next start (before v1.0.97 the
        tests ended with what they had - C.8 ended with 0 of 60)."""
        from . import work_queue

        # v1.0.225 (the owner, 4 December: the button red while it holds;
        # a second click takes it back)
        if work_queue.pausing():
            work_queue.clear_pause()
            self._show_finish_buttons()
            self._log(t("pause_taken_back"))
            return
        work_queue.request_pause()
        self._show_finish_buttons()
        self._log(t("pause_asked"))

    #: v1.0.225: a "stop after the current rounds" that holds.
    _BUTTON_ON = ("QPushButton { background:#d9534f; color:white;"
                  " font-weight:bold; border:1px solid #b52b27;"
                  " border-radius:3px; padding:2px 8px; }")

    def _show_finish_buttons(self) -> None:
        """v1.0.225: both "stop after the current rounds" red while they
        hold (also when the one for everyone set the program's)."""
        from . import work_queue

        own = work_queue.pausing() or getattr(self, "_all_finish_on", False)
        self._finish_button.setStyleSheet(self._BUTTON_ON if own else "")
        self._finish_button.setText(t("stop_after_current_undo") if
                                    work_queue.pausing() else
                                    t("stop_after_current"))
        self._all_finish_button.setStyleSheet(
            self._BUTTON_ON if getattr(self, "_all_finish_on", False)
            else "")

    def _start_tests(self, actions, scope: str, remeasure: bool,
                     heavy, stop_helpers: bool = False,
                     again=()) -> None:
        context = self._context
        from . import plugins, test_panel, work_queue

        work_queue.clear_finish()
        work_queue.clear_pause()
        work_queue.clear_stop_all()
        # v1.0.98: every test of this run on the board, waiting
        from . import test_board

        test_board.waiting([action.code for action in actions])
        # v1.0.63 (B798): a private part may ask first (this computer away
        # from home: does it compute along?)
        for hook in plugins.registry().before_tests:
            try:
                hook(self)
            except Exception:  # noqa: BLE001 - a question, never the start
                logger.exception(t("log_plugin_failed"), "before_tests")
        # v1.0.60 (B786): button 1.5 yellow however the tests began - by
        # hand, through the command file or carried on after a restart
        button = getattr(self, "_tests_button", None)
        if button is not None:
            if not hasattr(self, "_busy_buttons"):
                self._busy_buttons = set()
            self._busy_buttons.add(button)
            self._apply_busy_style(button, True)
        # B359: the radio buttons at the bottom of the panel did
        # nothing. The choice applies to this run and is set afresh every
        # time, so a previous choice never lingers.
        # v1.0.22 (B630): the test set, all projects, or this one.
        test_panel.limit_to(scope)
        # B362: "measure again" ignores the kept results of this
        # version. This too is set afresh every run.
        test_panel.REMEASURE = remeasure
        # B453: which letters of 1.5.11 to run. Set afresh per run, like
        # the two above, so a previous choice never lingers.
        test_panel.limit_heavy_to(list(heavy))
        # v1.0.28 (B673): written down, so a next start goes on with it.
        logs_dir = context.paths.logs_dir
        # v1.0.122 (6 November: E.10 was paused with 14 rounds still to do,
        # then C.3 and K.1 were started and E.10 was never carried on): the
        # tests a pause left come after the ones started now
        # (v1.0.203: not those asked to go first - they go beside)
        from . import cdg_watch as _watch

        actions = list(actions) + [
            action for action in test_panel.paused_actions(
                logs_dir, [action.code for action in actions])
            if not _watch.asked_first(action.code)]
        test_panel.remember_running(logs_dir,
                                    [action.code for action in actions],
                                    scope, remeasure, list(heavy),
                                    stop_helpers, list(again))
        # B524: every action also writes its lines to a file (the log
        # window keeps them, but that text cannot leave the machine).
        test_panel.start_trial_report(
            [action.code for action in actions],
            t(f"report_scope_{scope}"),
            __version__)
        if scope == "set":
            from . import test_set

            test_panel.note_in_report(test_set.describe(context))
        cancel = threading.Event()
        self._show_test_bars([actions[0].code, actions[0].code])
        self._finish_button.setEnabled(True)

        def task(progress: Any, message: Any) -> list[tuple[str, str]]:
            results: list[tuple[str, str]] = []
            active: list = []           # [thread, box, action]

            def busy_others() -> bool:
                return sum(1 for item in active
                           if item[0].is_alive()) > 1

            again_box: dict = {}        # v1.0.97: asked again meanwhile
            # v1.0.100 (the owner: "1.5.27 draait" stood there while it
            # was done and others ran): the line names what runs now
            now_running: list[str] = []
            now_lock = threading.Lock()

            def say_running() -> None:
                from . import test_board

                with now_lock:
                    codes = list(now_running)
                if codes:
                    # v1.0.114: with the number of the run each is on
                    message(t("tests_running_now").format(
                        codes=", ".join(
                            f"{code} #{test_board.run_of(code)}"
                            if test_board.run_of(code) else code
                            for code in codes)))

            def say_run(code: str, seq) -> None:
                with now_lock:
                    there = code in now_running
                if there:
                    message(t("test_run_number").format(code=code, run=seq))

            from . import test_board as _board

            _board.listen(say_run)

            def run_one(action) -> tuple[str, str]:
                # v1.0.22: a job (filling the cache, the videos) is for
                # every project; only the measurements take the test set.
                its_scope = "all" if scope == "set" \
                    and not action.on_the_set else scope
                test_panel.limit_to(its_scope)
                with now_lock:
                    now_running.append(action.code)
                # v1.0.114 (the owner): every test says what it does
                # when it starts, not only the first
                message(t("test_running").format(
                    code=action.code, name=t(action.name_key)))
                if len(now_running) > 1:
                    say_running()

                def report(slot: int, name: str, done: int = 0,
                           total: int = 0, code=action.code) -> None:
                    # B357: every work slot has its own bar and puts the
                    # project it is busy with on it. The labels used to
                    # stay on the first action number and the bars on
                    # their busy animation.
                    #
                    # B409: the code is only prefixed when the name does
                    # not already start with it. An action that names
                    # itself - 1.5.11 reports "1.5.11b" to show the
                    # letter of the trial - otherwise read
                    # "1.5.11  1.5.11b  2/4".
                    label = (str(name) if str(name).startswith(code)
                             else f"{code}  {name}")
                    try:
                        self._test_progress.emit(slot, label, done, total)
                    except (RuntimeError, TypeError) as exc:
                        # v1.0.112 (3 November: E.4 "stumbled" after 3 h
                        # 20 min when the program closed for the update -
                        # the signal was gone - and was never resumed): the
                        # window is closing; the test stops as paused and
                        # goes on at the next start
                        from . import work_queue as _paused

                        raise _paused.Paused() from exc

                # B359: an action that reports nothing itself (1.5.9
                # works on the current project and has no queue to walk)
                # must move the label too. Otherwise the previous action
                # still stands above the bar and it looks like a hang.
                for slot in range(len(self._progress_bars)):
                    report(slot, t(action.name_key), 0, 0)

                import time as _time
                # B435: every action starts with a clean slate, otherwise
                # an alarm from the previous action turns up in this
                # report. B436: the CPU time beside the wall clock - runs
                # far apart mean the machine was doing something else and
                # the number cannot be compared with an earlier one.
                if not busy_others():
                    test_panel.reset_alarms()
                    self._clear_slot_chips()
                started = _time.monotonic()
                started_cpu = _time.process_time()
                from . import work_queue as _queue

                from . import test_child

                from . import test_hold

                try:
                    # v1.0.174: or this test alone (stop.json "tests")
                    stopped = (lambda: cancel.is_set() or
                               work_queue.stopping_all() or
                               test_hold.stopping(action.code))
                    # v1.0.157 (the owner: the window first): a test of
                    # the queue runs in a process of its own
                    if test_child.wanted(action.code,
                                         context.paths.config_dir):
                        # v1.0.197: a child that ended itself because it
                        # heard nothing of this program begins again
                        for attempt in range(test_child.AGAIN_TIMES + 1):
                            try:
                                text = test_child.run(
                                    action, context, report, stopped,
                                    scope=its_scope)
                                break
                            except test_child.ChildOrphaned:
                                if attempt >= test_child.AGAIN_TIMES or \
                                        stopped():
                                    raise
                                logger.warning(t("log_child_again"),
                                               action.code)
                    else:
                        text = action.function(context, report, stopped)
                except _queue.Paused:
                    # v1.0.97: this program paused; the test stays
                    # running and goes on at the next start
                    logger.info(t("log_test_paused"), action.code)
                    from . import test_board

                    test_board.waiting([action.code])
                    with now_lock:
                        if action.code in now_running:
                            now_running.remove(action.code)
                    text = t("test_paused").format(code=action.code)
                    logger.info(t("log_gui"), text)
                    self._test_result.emit(action.code, text)
                    return action.code, text
                except _queue.StoppedEarly as exc:
                    # B712: its rounds gave nothing usable - said, not
                    # waited for.
                    logger.warning(t("log_test_failed"), action.code)
                    text = t("test_stopped_early").format(code=action.code,
                                                          why=str(exc))
                except Exception:  # noqa: BLE001 - one test may not stop the rest
                    logger.exception(t("log_test_failed"), action.code)
                    text = t("test_failed").format(code=action.code)
                seconds = _time.monotonic() - started
                cpu = _time.process_time() - started_cpu
                # B369: write it down NOW, not at the end. To the log
                # file first - that happens from this worker thread and is
                # therefore the only thing that survives a crash; the
                # signal to the window is still in the GUI thread's queue
                # afterwards and is the first thing lost in a fall.
                logger.info(t("log_test_result"), action.code, seconds)
                with now_lock:
                    if action.code in now_running:
                        now_running.remove(action.code)
                say_running()
                from . import test_board

                alone = test_hold.stopping(action.code)
                if cancel.is_set():
                    test_board.waiting([action.code])
                else:
                    test_board.done(action.code)
                # v1.0.86 (the owner saw finished tests begin again after
                # a restart): a test that is done does not begin again; a
                # stopped one does - v1.0.174: one stopped alone does not
                if alone and not cancel.is_set():
                    test_panel.drop_running(logs_dir, action.code)
                    test_hold.stopped(action.code)
                elif not cancel.is_set():
                    if test_panel.done_running(logs_dir, action.code):
                        again_box[action.code] = True
                    # v1.0.180: held tests that waited for this one
                    from . import cdg_watch

                    for code in test_hold.free_after(context.paths.config_dir,
                                                     action.code):
                        cdg_watch.ask(code, first=False)
                # (v1.0.352: of a measurement only - a task whose rounds the
                # helpers do always waits)
                if seconds > 5.0 and cpu < seconds * 0.35 and \
                        action.code[:1].isdigit():
                    logger.warning(t("log_test_busy_machine"),
                                   action.code, seconds, cpu)
                for line in str(text).splitlines():
                    logger.info(t("log_gui"), line)
                # B524: to the file from this worker thread, for the same
                # reason as the log line above - it survives a crash.
                test_panel.add_trial_result(
                    action.code, t(action.name_key), text, seconds, cpu,
                    # B537: only when there IS an alarm; the report
                    # writes a line above the block.
                    test_panel.alarm_rows())
                # B399: the worker processes may go once an action is done.
                from . import measure_pool as _pool
                if not busy_others():
                    _pool.close_pool()
                test_panel.remember_duration(action.code, seconds)
                self._test_result.emit(action.code, text)
                return action.code, text

            # v1.0.55 (B766): the next test begins as soon as the one
            # before has no rounds waiting any more (only rounds being
            # worked on, on the helpers) and this computer has no round of
            # it running: the free computers go on with the next test, and
            # each test still writes its own report when its last round is
            # in.
            def _spare_helpers(context) -> bool:
                # v1.0.76: only tests with rounds out count, and a pause
                # after a test begun this way, so its rounds are out first
                import time as _clock

                if _clock.monotonic() - spare_said[0] < \
                        work_queue.SPARE_PAUSE_S:
                    return False
                try:
                    queue = work_queue.queue_for(context)
                    busy = work_queue.tests_with_rounds(
                        queue, [item[2].code for item in active
                         if item[2].code not in ASIDE_HERE])
                    if len(busy) >= work_queue.MAX_TESTS_AT_ONCE:
                        return False
                    found = work_queue.spare_waiting(queue)
                except OSError:
                    return False
                if found:
                    spare_said[0] = _clock.monotonic()
                    logger.info(t("log_tests_spare"), ", ".join(found))
                return bool(found)

            spare_said: list = [-1e18]
            rounds_looked: list = [-1e18]

            def _counted(active) -> int:
                """v1.0.260 (the owner, 9 December: C.11 waited behind C.16,
                C.3 and C.17): a script on one helper (C.16, E.17...) does
                not count among the tests at once."""
                return sum(1 for item in active
                           if item[2].code not in ASIDE_HERE)

            def _rounds_out(context, pending, active):
                """v1.0.258: the first test waiting in line whose open run
                has rounds in the queue (looked at once a minute)."""
                import time as _clock

                if not pending or _counted(active) >= \
                        work_queue.MAX_TESTS_AT_ONCE or \
                        _clock.monotonic() - rounds_looked[0] < \
                        ROUNDS_LOOK_S:
                    return None
                rounds_looked[0] = _clock.monotonic()
                try:
                    queue = work_queue.queue_for(context)
                    busy = work_queue.tests_with_rounds(
                        queue, [item[2].code for item in active
                         if item[2].code not in ASIDE_HERE])
                    if len(busy) >= work_queue.MAX_TESTS_AT_ONCE:
                        return None
                    out = set(work_queue.tests_with_rounds(
                        queue, [item.code for item in pending]))
                except OSError:
                    return None
                for item in pending:
                    if item.code in out:
                        logger.info(t("log_test_rounds_out"), item.code)
                        return item
                return None

            pending = list(actions)
            from . import cdg_watch as _watch
            from . import test_board
            # v1.0.296 (K.14 on 17 December, C.16 on 16 December: a test a
            # start file put in line while the last test ended waited for
            # the next start): the run ends only when nothing was asked
            from . import loop_watch

            # v1.0.329: an error in a turn is said and the line goes on;
            # a loop that stands still says where
            loop = loop_watch.Watch().start()

            def go_through() -> None:
                while pending or active or (_watch.has_asked() and not (
                        cancel.is_set() or work_queue.stopping_all())):
                    loop.beat()
                    for item in list(active):
                        if not item[0].is_alive():
                            active.remove(item)
                            if "result" in item[1]:
                                results.append(item[1]["result"])
                            # v1.0.97: asked again while it ran - once more
                            if item[1].get("again") and \
                                    not work_queue.pausing() and \
                                    not cancel.is_set():
                                pending.append(item[2])
                                test_board.waiting([item[2].code])
                                logger.info(t("log_test_again_now"),
                                            item[2].code)
                    if cancel.is_set() or work_queue.finishing() or \
                            work_queue.pausing() or work_queue.stopping_all():
                        pending.clear()
                    # v1.0.174: tests stopped alone leave the line
                    from . import test_hold

                    for item in [p for p in pending
                                 if test_hold.stopping(p.code)]:
                        pending.remove(item)
                        test_hold.stopped(item.code)
                        test_panel.drop_running(logs_dir, item.code)
                        test_board.forget(item.code)
                    # v1.0.78: new karaoke CDs: C.3 first in line
                    from . import cdg_watch

                    # v1.0.82: and the tests a start file adds while tests
                    # run - first (in their order) or after those that wait
                    known = {a.code: a for a in test_panel.runnable_actions()}
                    ahead = []
                    # v1.0.174: a held test is not put in line by the program
                    asked = test_hold.without_held(context.paths.config_dir,
                                                   cdg_watch.take_asked())
                    if asked and work_queue.stopping_all():
                        # v1.0.149: never silently - everything stops
                        logger.info(t("log_test_asked_skipped"),
                                    ", ".join(asked))
                        asked = []
                    for code in asked:
                        found = known.get(code)
                        # v1.0.300 (C.16 asked at 15:28 never began): what
                        # became of every test asked, in the log
                        logger.info(t("log_test_asked_where"), code,
                                    "unknown" if found is None else
                                    "waiting" if found in pending else
                                    "running" if any(item[2].code == code
                                                     for item in active)
                                    else "in line")
                        if found is None:
                            continue
                        if found in pending:
                            # v1.0.204: waiting already (a resume put it in
                            # line) and now asked first: to the front, and
                            # first again after a restart
                            if cdg_watch.is_first(code):
                                pending.remove(found)
                                ahead.append(found)
                                test_panel.add_running(logs_dir, code,
                                                       first=True)
                            continue
                        running = [item for item in active
                                       if item[2].code == code]
                        if running:
                            # v1.0.183 (28 November: K.1 ran twice, 11 hours,
                            # for 26 videos its run had taken already): only
                            # when something came after this run began
                            began = float(running[0][1].get("started") or 0)
                            if began and cdg_watch.newest(code) and \
                                    cdg_watch.newest(code) < began:
                                logger.info(t("log_test_again_not_needed"),
                                            code)
                                continue
                            # v1.0.97: it runs now - once more after this run
                            # (the request was thrown away before)
                            test_panel.ask_again(logs_dir, code)
                            # v1.0.300 (C.16 asked again at 12:48:09, seven
                            # seconds after its run ended, never began): the
                            # run's own box says it too - read when it ends
                            running[0][1]["again"] = True
                            logger.info(t("log_test_again_later"), code)
                            continue
                        first = cdg_watch.is_first(code)
                        if first:
                            ahead.append(found)
                        else:
                            pending.append(found)
                        test_board.waiting([code])
                        # v1.0.86: a test put in line goes on after a restart
                        # (v1.0.203: and first again, when it went first)
                        test_panel.add_running(logs_dir, code, first=first)
                    pending[0:0] = ahead
                    # v1.0.230 (4 December: E.17 waited an hour behind four
                    # long tests): a script on one helper is not a test of
                    # rounds - it begins at once
                    aside = [item for item in pending
                             if item.code in ASIDE_HERE]
                    if aside:
                        pending.remove(aside[0])
                        pending.insert(0, aside[0])
                    # v1.0.258 (the owner, 9 December, C.11 waiting behind C.3
                    # while the helpers worked on C.11's rounds: "Ze moeten
                    # tegelijk gaan"): a test whose rounds are in the queue
                    # already goes on beside the others
                    going_on = _rounds_out(context, pending, active)
                    if going_on is not None:
                        pending.remove(going_on)
                        pending.insert(0, going_on)
                    may_start = pending and (
                        going_on is not None or
                        pending[0].code in ASIDE_HERE or
                        not active or (work_queue.TAIL.is_set()
                                       and work_queue.local_free())
                        # v1.0.75 (the owner): computers too slow for the big
                        # rounds there are get the small ones of the next test
                        or _spare_helpers(context)
                        # v1.0.78: new karaoke CDs go first, beside what runs
                        or (cdg_watch.is_first(pending[0].code) and
                            _counted(active) < work_queue.MAX_TESTS_AT_ONCE)
                        # v1.0.204: what runs only went first, beside the
                        # line (after a restart K.6 began first and C.11
                        # waited behind it): the line goes on beside it
                        or (all(item[1].get("beside") for item in active)
                            and _counted(active) < work_queue.MAX_TESTS_AT_ONCE))
                    if may_start:
                        action = pending.pop(0)
                        beside = cdg_watch.asked_first(action.code)
                        cdg_watch.done_first(action.code)
                        work_queue.TAIL.clear()
                        work_queue.NEWEST[0] = f"action:{action.code}"
                        box: dict = {}

                        box["started"] = _time_now()
                        box["beside"] = beside

                        def go(action=action, box=box) -> None:
                            box["result"] = run_one(action)
                            box["again"] = again_box.pop(action.code, False) \
                                or bool(box.get("again"))

                        thread = threading.Thread(target=go, daemon=True)
                        active.append([thread, box, action])
                        thread.start()
                        if active and len(active) > 1:
                            logger.info(t("log_test_overlaps"), action.code,
                                        active[0][2].code)
                        continue
                    if not pending and active:
                        # v1.0.334 (26 December: the loop stood still for
                        # over an hour in a join of two seconds, as on the
                        # 25th): looked at, not joined
                        cancel.wait(1.0)
                    else:
                        cancel.wait(2.0)

            try:
                loop_watch.turns(go_through, lambda: cancel.is_set() or
                                 work_queue.stopping_all())
            finally:
                loop.stop()
            # B673: the run ended - all done, stopped, or stopped after
            # the current rounds: nothing to go on with at the next start.
            # v1.0.97: paused - the tests go on at the next start
            if work_queue.pausing():
                logger.info(t("log_tests_paused"))
            else:
                test_panel.forget_running(logs_dir)
            if stop_helpers and not cancel.is_set() and \
                    not work_queue.pausing():
                # B666: everything is in; the helpers may stop.
                try:
                    work_queue.queue_for(context).ensure() \
                        .ask_helpers_to_stop()
                    logger.info(t("log_helpers_asked_to_stop"))
                except OSError:
                    pass
            work_queue.clear_finish()
            return results

        def on_done(results: list[tuple[str, str]]) -> None:
            self._finish_button.setEnabled(False)
            work_queue.clear_pause()
            # v1.0.296: a test put in line in the last moment of the run
            # begins now, not at the next start
            from . import cdg_watch as _watch

            left = _watch.take_asked()
            if left and not work_queue.stopping_all():
                QTimer.singleShot(2000, lambda: self.start_tests_by_code(
                    left))
            self._show_finish_buttons()
            # B369: the results are already there; only the closer here.
            self._log_view_only(t("test_done").format(
                code=", ".join(code for code, _ in results)))

        self._run(task, on_done, cancel_event=cancel)

    def _show_test_bars(self, labels: list[str]) -> None:
        # B398: fresh run, fresh slots - otherwise the second line still
        # names projects from the previous action.
        self._slot_names = {}
        for chip in getattr(self, "_slot_chips", ()):
            chip.setText("")
            chip.setStyleSheet(self._CHIP_IDLE)
        """Two bars while testing (TEMPORARY).

        The same machinery as the parallel detection of B90; the only
        difference is that an action number plus a project name stands
        above them instead of a track name.
        """
        for index, bar in enumerate(self._progress_bars):
            active = index < max(1, len(labels))
            self._progress_rows[index].setVisible(active)
            self._progress_labels[index].setVisible(active)
            if active:
                self._progress_labels[index].setText(
                    labels[index] if index < len(labels) else "")
                bar.setRange(0, 0)

    #: B398: how wide the second line may get before the song titles are
    #: dropped. The line has to stay ONE line - the user asked for two
    #: rows and two rows only - so past this the names give way to a
    #: count. Better an honest "9 werkplekken" than a title cut in half.

    #: B402: the slot number meaning "the action as a whole" instead of
    #: one work slot. A channel of its own, so the top row can show how
    #: far 1.5.10 is while the slots show what they are chewing on. The
    #: two used to fight over the same bar and the round always won -
    #: which is why an eight-minute run sat at 11%.
    ACTION_SLOT = -1

    #: B402: how a chip looks. Busy is filled, idle is faint, so the row
    #: shows at a glance how many slots are really working - which is
    #: what the user went to the task manager for.
    _CHIP_BUSY = ("background:#e8f0d8; color:#111111;"
                  " border:1px solid #b5c99a;"
                  " border-radius:8px; padding:1px 6px;")
    _CHIP_IDLE = ("background:#f4f4f4; color:#111111;"
                  " border:1px solid #dcdcdc;"
                  " border-radius:8px; padding:1px 6px; color:#999;")

    def _on_test_progress(self, slot: int, name: str, done: int,
                          total: int) -> None:
        """A work slot reports what it is busy with (B357, B398).

        There are two rows and there will stay two rows, but since B396
        there can be nine work slots. So the rows changed meaning: the
        first is the run as a whole, the second is who is busy right now.
        Before this, slot 3 to 9 simply fell off the end of
        ``_progress_bars`` and the user saw two queues while nine were
        running.
        """
        self._progress_rows[0].setVisible(True)
        self._progress_labels[0].setVisible(True)

        if slot == self.ACTION_SLOT:
            # B402: the action as a whole. THIS is the row to read "how
            # far is 1.5.10" from - not how far one round is.
            bar = self._progress_bars[0]
            if total > 0:
                bar.setRange(0, total)
                bar.setValue(min(done, total))
            else:
                bar.setRange(0, 0)
            self._progress_labels[0].setText(
                f"{name}  {done}/{total}" if total > 0 else name)
            return
        if slot < 0:
            return

        self._slot_names[slot] = name
        self._show_slot_chips(max(len(self._slot_names),
                                  max(self._slot_names) + 1))
        chip = self._slot_chips[slot]
        chip.setText(name.split("  ")[-1])
        chip.setStyleSheet(self._CHIP_BUSY)
        chip.setToolTip(name)

        # The second bar keeps the progress WITHIN the current round.
        # B409: without a label. It named the same projects that are on
        # the chips just below it, only cut off on line width - a line
        # that only repeated what was already legible.
        self._progress_rows[1].setVisible(True)
        self._progress_labels[1].setVisible(False)
        second = self._progress_bars[1]
        if total > 0:
            second.setRange(0, total)
            second.setValue(min(done, total))
        else:
            second.setRange(0, 0)

    def _helper_chip_busy(self) -> str:
        color = self._context.config.theme.button_active or "#f2c200"
        return (f"background:{color}; color:#111111; "
                f"border:1px solid #c9a400;"
                " border-radius:8px; padding:1px 6px;")

    def _log_silent_helpers(self, found: dict) -> None:
        """Once per change, and at most every 10 minutes."""
        import time as _time

        silent = found.get("silent") or []
        # v1.0.105: stopped for an update and not back after half an hour
        stuck = [f"{item['worker']} ({item['minutes']} min)"
                 for item in found.get("stuck") or []]
        names = sorted(name for name, _minutes in silent) + sorted(
            f"update:{item}" for item in stuck)
        if names == getattr(self, "_silent_names", None) or \
                _time.monotonic() - getattr(self, "_silent_at", -1e9) < 600:
            return
        self._silent_names, self._silent_at = names, _time.monotonic()
        if stuck:
            logger.info(t("log_helpers_update_stuck"), ", ".join(stuck))
        if silent:
            logger.info(t("log_helpers_silent"), ", ".join(
                f"{name} ({minutes} min)" if minutes >= 0 else
                f"{name}: {t('log_helpers_never')}"
                for name, minutes in silent))

    def _look_helpers(self) -> None:
        """v1.0.106 (3 November: the window stood still 5-36 s in
        ``active_workers`` and ``stopped_after_update``): what the helper
        row shows is read from the share beside the window, one look at a
        time; the window shows the newest answer (:func:`gather_helpers`)."""
        import threading

        running = getattr(self, "_helper_look", None)
        if running is not None and running.is_alive():
            return
        context = self._context

        def look() -> None:
            try:
                self._helper_found = gather_helpers(context)
            except Exception:  # noqa: BLE001 - a view, never the run
                logger.exception(t("log_helper_look_failed"))

        self._helper_look = threading.Thread(target=look, daemon=True,
                                             name="helper_look")
        self._helper_look.start()

    def _show_helpers(self) -> None:
        """B749: who takes part in the running test, and who is busy."""
        if not self._progress_rows[0].isVisible():
            self._helper_row.setVisible(False)
            self._own_round_label.setText("")
            return
        from . import work_queue

        self._look_helpers()
        found = getattr(self, "_helper_found", None)
        if found is None:
            return
        statuses = [dict(status) for status in found["statuses"]]
        self._show_own_round(statuses)
        # v1.0.100 (the owner): an extra lane shows only while it works
        from . import extra_lanes

        # v1.0.104 (the owner: not every helper shows): a helper that
        # updates shows too (its chip says so), and the log says which
        # helpers went quiet and for how long
        self._log_silent_helpers(found)
        statuses = [st for st in statuses
                    if st.get("state") in ("working", "waiting", "updating",
                                           "paused")
                    and (st.get("state") == "working" or not
                         extra_lanes.is_extra(str(st.get("worker", ""))
                                              .rsplit("-", 1)[-1]))]
        # v1.0.151 (the owner: the big computers "bovenaan"): big to small
        order = {name: place for place, name in
                 enumerate(found.get("order") or [])}
        statuses.sort(key=lambda st: (order.get(str(st.get("worker", "")),
                                                len(order)),
                                      str(st.get("worker", ""))))
        # v1.0.105: a computer that stopped for an update and did not come
        # back shows too, with since when
        for item in found.get("stopped") or []:
            statuses.append({"worker": item["worker"],
                             "state": "stopped_update",
                             "minutes": item["minutes"]})
        # v1.0.117 (the owner: make clear what runs where):
        # a lane that fell silent on a round shows with it and since when
        for item in found.get("holding") or []:
            statuses.append({"worker": item["worker"], "state": "silent",
                             "job": item["job"], "quiet": item["since"]})
        from .chip_row import add_chip

        while len(self._helper_chips) < len(statuses):
            self._helper_chips.append(add_chip(self._helper_layout))
        for number, chip in enumerate(self._helper_chips):
            if number >= len(statuses):
                chip.setVisible(False)
                continue
            status = statuses[number]
            name = str(status.get("worker", "?"))
            busy = status.get("state") == "working"
            job = str(status.get("job") or "")
            text = f"{name}  {job}" if busy and job else name
            # v1.0.90: this program says what it does besides a round
            doing = work_queue.doing_now() \
                if name == work_queue.own_worker() else ""
            if doing and not busy:
                # v1.0.131: the whole line (what waits where)
                text = f"{name}  {doing[:160]}"
            if status.get("state") == "stopped_update":
                text += "  " + t("helper_chip_update_stopped").format(
                    minutes=status.get("minutes", "?"))
            if status.get("state") == "silent":
                import time as _time

                text = f"{name}  {job}  " + t("helper_chip_silent").format(
                    at=_time.strftime("%H:%M", _time.localtime(
                        status["quiet"])))
            # v1.0.299: everything pauses
            if status.get("state") == "paused":
                text += "  " + t("helper_chip_paused")
            # v1.0.59 (B778): waiting for an update
            if status.get("state") == "updating":
                text += "  " + t("helper_chip_update").format(
                    have=status.get("version") or "?",
                    coming=status.get("offered") or "?")
            # v1.0.57 (B774): since when it is on this round
            since = status.get("since")
            if busy and isinstance(since, (int, float)):
                import time as _time

                text += "  " + t("helper_chip_since").format(
                    at=_time.strftime("%H:%M", _time.localtime(since)))
                # B777: and when it should be done
                until = status.get("until")
                if isinstance(until, (int, float)):
                    text += ", " + t("helper_chip_until").format(
                        end=_time.strftime("%H:%M", _time.localtime(until)))
                    # v1.0.59 (B780): well past it - it may hang
                    if _time.time() > until + LATE_S:
                        text += "  " + t("helper_chip_late")
            # v1.0.55 (B764): a computer short of room says so
            free = status.get("free_gb")
            if isinstance(free, (int, float)) and free < LOW_ROOM_GB:
                text += "  " + t("helper_chip_low_room").format(
                    free=f"{free:.0f}")
            # v1.0.60 (B792): a computer that cannot reach the store
            if status.get("store") is False:
                text += "  " + t("helper_chip_no_store")
            # v1.0.98: how hard the computer works
            load = load_chip_text(status.get("load") or {})
            if load:
                text += "  " + load
            left = status.get("left_s")
            # v1.0.110: the whole text and the rest in the tooltip
            tip = t("helper_chip_tip").format(
                worker=name, job=job or "-",
                left=f"{float(left) / 60:.0f}" if left else "-")
            chip.set_chip(text, tip + ("\n" + doing if doing else ""))
            chip.setStyleSheet(self._helper_chip_busy() if busy or doing
                               else self._CHIP_IDLE)
            chip.setVisible(True)
        # v1.0.90 (the owner): helpers that stopped neatly say so - v1.0.95
        # (the owner: a helper that stopped neatly goes from the window):
        # once, in the log, not as a chip
        try:
            told = self.__dict__.setdefault("_stops_told", set())
            for status in found.get("neatly") or []:
                key = (status.get("worker"), status.get("stopped_at"))
                if key not in told:
                    told.add(key)
                    logger.info(t("log_helper_stopped_neatly"),
                                stopped_chip_text(status))
        except Exception:  # noqa: BLE001 - a view, never the run
            pass
        self._helper_row.setVisible(bool(statuses))
        # v1.0.221: without a project the helpers over more lines, each
        # block its whole text where that fits
        if getattr(self, "_wide_helpers", False):
            from .chip_row import lines_for

            wanted = [chip.sizeHint().width() for chip in self._helper_chips
                      if not chip.isHidden()]
            self._set_helper_lines(lines_for(
                wanted, self._helper_row.width(),
                min(getattr(self, "_most_lines", 1),
                    self.helper_lines_room())))

    def _show_own_round(self, statuses) -> None:
        """v1.0.66: this computer's own round at the end of the running
        bar (:func:`own_round_text`)."""
        from . import work_queue

        text = own_round_text(statuses, work_queue.own_worker())
        self._own_round_label.setText(text)
        if text and not self._progress_rows[1].isVisible():
            self._progress_rows[1].setVisible(True)

    _CHIP_DONE = ("background:#cfe8c4; color:#111111;"
                  " border:1px solid #8fbf7a;"
                  " border-radius:8px; padding:1px 6px;")
    _CHIP_WAITING = ("background:#d9d9d9; color:#111111;"
                     " border:1px solid #b5b5b5;"
                     " border-radius:8px; padding:1px 6px; color:#333;")

    def _count_rounds_later(self) -> None:
        """v1.0.260: the rounds of every test in the queue counted beside
        the window, once a minute (the board says what a test that counted
        through still waits for)."""
        import threading
        import time as _clock

        from . import test_board, work_queue

        state = getattr(self, "_rounds_counted", None)
        if state is None or _clock.monotonic() - state[0] < ROUNDS_LOOK_S:
            return
        if state[1] is not None and state[1].is_alive():
            return
        state[0] = _clock.monotonic()

        def count() -> None:
            try:
                test_board.note_rounds(work_queue.rounds_by_test(
                    work_queue.queue_for(self._context)))
            except Exception:  # noqa: BLE001 - the board, never the window
                pass

        state[1] = threading.Thread(target=count, daemon=True,
                                    name="board_rounds")
        state[1].start()

    def _show_board(self) -> None:
        """v1.0.98: the board of the tests and processes."""
        from . import test_board

        self._count_rounds_later()
        entries = test_board.snapshot()
        texts = []
        for entry in entries:
            # v1.0.100 (the owner): done green, running yellow, waiting
            # grey - nothing in between
            style = {test_board.RUNNING: self._helper_chip_busy(),
                     test_board.DONE: self._CHIP_DONE,
                     test_board.WAITING: self._CHIP_WAITING}.get(
                entry["state"])
            if style is None:
                continue
            texts.append((test_board.chip_text(entry), style))
        everything = test_board.overall_text(entries)
        if everything:
            texts.append((everything, self._CHIP_WAITING + " font-weight:"
                          "bold;"))
        from .chip_row import add_chip

        while len(self._board_chips) < len(texts):
            self._board_chips.append(add_chip(self._board_layout))
        for number, chip in enumerate(self._board_chips):
            if number < len(texts):
                chip.set_chip(texts[number][0])
                chip.setStyleSheet(texts[number][1])
            chip.setVisible(number < len(texts))
        self._board_row.setVisible(bool(texts))

    def _show_slot_chips(self, count: int) -> None:
        """v1.0.98 (the owner: too many, unreadable grey chips): the chips
        of the old work slots are not shown any more - the board of the
        tests (:meth:`_show_board`) has their place; they are kept
        (hidden) for what still reports to them."""
        while len(self._slot_chips) < count:
            chip = QLabel("")
            chip.setStyleSheet(self._CHIP_IDLE)
            self._slot_layout.addWidget(chip)
            self._slot_chips.append(chip)
        for number, chip in enumerate(self._slot_chips):
            chip.setVisible(number < count)
        self._slot_row.setVisible(False)

    def _build_progress_group(self) -> QWidget:
        # B398: which work slot is busy with what. A dict and not a list,
        # because the number of slots is decided per action now (two for
        # Python work, nine for the measurement, see ``measure_pool``).
        # Deliberately created HERE and not as a class attribute: a
        # mutable class attribute is shared by every window, and then a
        # second window would inherit the first one's work slots.
        self._slot_names: dict = {}
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        # Two labelled bars; the second is only visible with parallel
        # detection (original + karaoke at once, B90).
        self._progress_rows: list[QWidget] = []
        self._progress_labels: list[QLabel] = []
        self._progress_bars: list[QProgressBar] = []
        for _ in range(2):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            label = QLabel("")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            row.addWidget(label)
            row.addWidget(bar, stretch=1)
            widget = QWidget()
            widget.setLayout(row)
            outer.addWidget(widget)
            self._progress_rows.append(widget)
            self._progress_labels.append(label)
            self._progress_bars.append(bar)
        # v1.0.66: at the end of the running bar, how far this
        # computer's own round is - to know whether to wait with a
        # restart or to stop
        self._own_round_label = QLabel("")
        self._progress_rows[1].layout().addWidget(self._own_round_label)
        self._progress = self._progress_bars[0]   # generic (single) bar
        self._progress2 = self._progress_bars[1]
        self._progress_rows[1].setVisible(False)
        self._progress_labels[0].setVisible(False)

        # B402: one chip per work slot. The second bar showed a list of
        # names on one line, and with nine slots that line ran out of
        # room while the top bar showed the progress WITHIN a round - so
        # the user could not read how far 1.5.10 was as a whole. Now the
        # top row is the action and every slot has its own chip saying
        # what it is chewing on.
        self._slot_row = QWidget()
        self._slot_layout = QHBoxLayout(self._slot_row)
        self._slot_layout.setContentsMargins(0, 0, 0, 0)
        self._slot_layout.setSpacing(4)
        self._slot_chips: list[QLabel] = []
        self._slot_row.setVisible(False)
        outer.addWidget(self._slot_row)

        # v1.0.98: in their place the board - a block per running (yellow,
        # with count, share and time left), done (green) and waiting
        # (grey) test or process, and when all will be done
        # v1.0.110 (the owner): one line, the blocks fit to its width
        from .chip_row import make_row

        self._rounds_counted = [-1e18, None]

        self._board_row, self._board_layout = make_row()
        self._board_chips: list = []
        self._board_row.setVisible(False)
        outer.addWidget(self._board_row)
        self._board_timer = QTimer(self)
        self._board_timer.setInterval(BOARD_LOOK_MS)
        self._board_timer.timeout.connect(self._show_board)
        self._board_timer.start()

        # v1.0.51 (B749): the computers that take part in a test through
        # the work queue - yellow while busy (with what), faint while they
        # wait. Read every few seconds from the status every worker keeps
        # in the queue; one that said nothing lately is not shown.
        self._helper_row, self._helper_layout = make_row()
        self._helper_chips: list = []
        self._helper_row.setVisible(False)
        outer.addWidget(self._helper_row)
        # v1.0.221: where it goes back to (see _place_helpers)
        self._helper_home = (outer, outer.indexOf(self._helper_row))
        self._helper_timer = QTimer(self)
        self._helper_timer.setInterval(HELPER_LOOK_MS)
        self._helper_timer.timeout.connect(self._show_helpers)
        self._helper_timer.start()

        #: Coupling track -> bar during (parallel) detection.
        self._track_bars: dict[str, QProgressBar] = {}

        self._stop_button = QPushButton(t("stop"))
        self._stop_button.setEnabled(False)
        self._stop_button.clicked.connect(self._stop_current)
        # v1.0.28 (B665): the tests stop after the rounds being worked on,
        # here and on the helpers.
        self._finish_button = QPushButton(t("stop_after_current"))
        self._finish_button.setToolTip(t("stop_after_current_hint"))
        self._finish_button.setEnabled(False)
        self._finish_button.clicked.connect(self._finish_tests)
        # v1.0.65 (B799): done before a moment, then the program closes
        self._before_button = QPushButton(t("stop_before_button"))
        self._before_button.setToolTip(t("stop_before_tip_program"))
        self._before_button.clicked.connect(self._ask_stop_before)
        self._stop_before_at: float | None = None
        self._stop_before_busy = False
        self._before_timer = QTimer(self)
        self._before_timer.setInterval(15000)
        self._before_timer.timeout.connect(self._check_stop_before)
        self._before_timer.start()
        # v1.0.90: a moment set before an update or a restart counts again
        QTimer.singleShot(0, self._restore_stop_before)
        # v1.0.221: the window as the project (or none) wants it
        QTimer.singleShot(0, self._apply_project_layout)
        # v1.0.225: a stop for the helpers of before this start goes
        QTimer.singleShot(0, self._take_back_old_command)
        # v1.0.67: two rows, plainly named - this program, and this
        # program with every helper (also those through the web site)
        # v1.0.100 (the owner): both rows in one grid - the same buttons
        # under each other, with the same names, never cut off
        # v1.0.102 (the owner: the buttons were half visible): every
        # button as wide as its text, the status on a line of its own
        from PySide6.QtWidgets import QGridLayout, QSizePolicy

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        # v1.0.225 (the owner: the stop buttons closer together, so a
        # second line of helpers may fit - not forced)
        grid.setVerticalSpacing(1)
        grid.addWidget(QLabel(t("buttons_program")), 0, 0)
        grid.addWidget(self._stop_button, 0, 1)
        grid.addWidget(self._finish_button, 0, 2)
        grid.addWidget(self._before_button, 0, 3)
        # v1.0.69: an installation after the own round
        self._update_button = QPushButton(t("update_after_button"))
        self._update_button.setToolTip(t("update_after_tip"))
        self._update_button.clicked.connect(self._ask_update_after)
        grid.addWidget(self._update_button, 0, 4)
        # v1.0.105: an installation planned - after tests, from a moment
        self._update_plan_button = QPushButton(t("update_plan_button"))
        self._update_plan_button.setToolTip(t("update_plan_tip"))
        self._update_plan_button.clicked.connect(self._plan_update)
        grid.addWidget(self._update_plan_button, 0, 5)
        self._update_waiter = None
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(15000)
        self._update_timer.timeout.connect(self._look_update)
        self._update_timer.start()
        grid.setColumnStretch(6, 1)
        grid.addWidget(QLabel(t("buttons_everyone")), 1, 0)
        self._all_stop_button = QPushButton(t("all_stop"))
        self._all_stop_button.setToolTip(t("all_stop_tip"))
        self._all_stop_button.clicked.connect(self._all_stop)
        self._all_finish_button = QPushButton(t("all_finish"))
        self._all_finish_button.setToolTip(t("all_finish_tip"))
        self._all_finish_button.clicked.connect(self._all_finish)
        self._all_before_button = QPushButton(t("all_before"))
        self._all_before_button.setToolTip(t("all_before_tip"))
        self._all_before_button.clicked.connect(self._all_before)
        self._all_finish_on = False
        self._all_before_at: float | None = None
        for column, button in enumerate((self._all_stop_button,
                                         self._all_finish_button,
                                         self._all_before_button), 1):
            grid.addWidget(button, 1, column)
        # v1.0.299 (the owner, 18 December: a pause beside the stop
        # buttons, for x minutes, 60 by default - the helpers stay open
        # and everything goes on by itself when the time is up)
        from PySide6.QtWidgets import QSpinBox

        self._pause_minutes = QSpinBox()
        self._pause_minutes.setRange(1, 24 * 60)
        self._pause_minutes.setValue(60)
        self._pause_minutes.setSuffix(t("pause_minutes_suffix"))
        self._pause_minutes.setToolTip(t("pause_tip"))
        self._all_pause_button = QPushButton(t("all_pause"))
        self._all_pause_button.setToolTip(t("pause_tip"))
        self._all_pause_button.clicked.connect(self._all_pause)
        pause_row = QHBoxLayout()
        pause_row.setContentsMargins(0, 0, 0, 0)
        pause_row.addWidget(self._all_pause_button)
        pause_row.addWidget(self._pause_minutes)
        grid.addLayout(pause_row, 1, 4, 1, 2)
        # v1.0.301 (the owner: the minutes count down while paused and a
        # new number typed there goes to the helpers - once nothing changed
        # for 30 s, not at every click of the arrows)
        self._pause_typed: dict = {"value": None, "at": 0.0}
        self._pause_minutes.valueChanged.connect(self._pause_typed_now)
        self._pause_timer = QTimer(self)
        self._pause_timer.setInterval(5000)
        self._pause_timer.timeout.connect(self._show_pause)
        self._pause_timer.start()
        QTimer.singleShot(0, self._show_pause)
        for button in (self._stop_button, self._finish_button,
                       self._before_button, self._update_button,
                       self._all_stop_button, self._all_finish_button,
                       self._all_before_button):
            button.setMinimumWidth(button.sizeHint().width() + 12)
            button.setSizePolicy(QSizePolicy.Policy.Fixed,
                                 QSizePolicy.Policy.Fixed)
        outer.addLayout(grid)
        # v1.0.110 (the owner: the stop buttons squeezed): this block keeps
        # the height it needs; what lies below it gives way
        container.setSizePolicy(QSizePolicy.Policy.Preferred,
                                QSizePolicy.Policy.Fixed)
        return container

    # -- v1.0.299: a pause of everything for some minutes ---------------

    def _paused_until(self) -> float:
        from . import work_queue

        try:
            return work_queue.queue_for(self._context).paused_until()
        except Exception:  # noqa: BLE001 - not known: no pause
            return 0.0

    def _all_pause(self) -> None:
        """Pause for the minutes chosen, or (while paused) go on now."""
        import time

        from . import work_queue

        queue = work_queue.queue_for(self._context).ensure()
        if self._paused_until():
            queue.resume_all()
            logger.info(t("log_pause_over"))
        else:
            until = queue.pause_all(self._pause_minutes.value())
            logger.info(t("log_pause_all"), self._pause_minutes.value(),
                        time.strftime("%H:%M", time.localtime(until)))
        self._show_pause()

    #: v1.0.301: a number typed while paused goes out after this quiet.
    PAUSE_TYPED_QUIET_S = 30.0

    def _pause_typed_now(self, value: int) -> None:
        import time

        if self._paused_until():
            self._pause_typed.update(value=int(value), at=time.monotonic())

    def _show_pause(self) -> None:
        import math
        import time

        from . import work_queue

        until = self._paused_until()
        typed = self._pause_typed
        if until and typed["value"] is not None and \
                time.monotonic() - typed["at"] >= self.PAUSE_TYPED_QUIET_S:
            try:
                queue = work_queue.queue_for(self._context).ensure()
                why = queue.hold_why() or "pause"
                until = queue.pause_all(typed["value"], why=why)
                logger.info(t("log_pause_all"), typed["value"],
                            time.strftime("%H:%M", time.localtime(until)))
            except OSError:
                pass
            typed["value"] = None
        if not until:
            typed["value"] = None
        if until:
            self._all_pause_button.setText(t("all_pause_go_on").format(
                until=time.strftime("%H:%M", time.localtime(until))))
            self._all_pause_button.setStyleSheet(self._BUTTON_ON)
            if typed["value"] is None:
                left = max(1, math.ceil((until - time.time()) / 60.0))
                self._pause_minutes.blockSignals(True)
                self._pause_minutes.setValue(min(left,
                                                 self._pause_minutes.maximum()))
                self._pause_minutes.blockSignals(False)
        else:
            self._all_pause_button.setText(t("all_pause"))
            self._all_pause_button.setStyleSheet("")
            if getattr(self, "_pause_was", False):
                self._pause_minutes.blockSignals(True)
                self._pause_minutes.setValue(work_queue.PAUSE_DEFAULT_MIN)
                self._pause_minutes.blockSignals(False)
        self._pause_was = bool(until)

    # -- v1.0.69: install after the own round ---------------------------

    def _commands_folder(self):
        from . import work_queue

        return work_queue.queue_for(self._context).root / "commands"

    def _ask_update_after(self) -> None:
        from . import self_update

        found = self_update.newest_zip(self_update.program_root().parent,
                                       __version__)
        if found is None:
            QMessageBox.information(self, t("update_after_title"),
                                    t("update_none").format(
                                        current=__version__))
            return
        archive, version = found
        answer = QMessageBox.question(
            self, t("update_after_title"),
            t("update_ask").format(version=version, current=__version__))
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            # v1.0.84: a zip per private part - only the parts that are
            # installed here are brought up to date
            parts = self_update.installed_part_zips(archive.parent, version)
            self_update.request(self._commands_folder(), archive, version,
                                None if parts else self_update.private_zip(
                                    archive.parent, version), parts)
        except OSError as exc:
            QMessageBox.warning(self, t("update_after_title"), str(exc))
            return
        self._look_update()

    def _plan_update(self) -> None:
        """v1.0.105: choose when the installation that lies ready is made."""
        from . import self_update, test_panel
        from .update_plan_dialog import UpdatePlanDialog

        found = self_update.newest_zip(self_update.program_root().parent,
                                       __version__)
        commands = self._commands_folder()
        planned = (commands / self_update.COMMAND).exists()
        if found is None and not planned:
            QMessageBox.information(self, t("update_plan_title"),
                                    t("update_none").format(
                                        current=__version__))
            return
        version = found[1] if found else "?"
        dialog = UpdatePlanDialog(
            self, version, __version__,
            test_panel.running_codes(self._context.paths.logs_dir), planned)
        dialog.exec()
        if dialog.result_kind == "cancel":
            self_update.cancel(commands)
        elif dialog.result_kind == "plan" and found is not None:
            archive = found[0]
            try:
                parts = self_update.installed_part_zips(archive.parent,
                                                        version)
                self_update.request(
                    commands, archive, version,
                    None if parts else self_update.private_zip(
                        archive.parent, version), parts,
                    when=dialog.when())
            except OSError as exc:
                QMessageBox.warning(self, t("update_plan_title"), str(exc))
                return
        self._look_update()

    def _look_update(self) -> None:
        """v1.0.69: an installation that waits, and memory too high."""
        import os as _os

        from . import self_update, work_queue

        self._look_hot()
        if self._update_waiter is None:
            try:
                self._update_waiter = self_update.Waiter(
                    self._commands_folder(), __version__)
            except OSError:
                return
        worker_busy = self._worker is not None and self._worker.isRunning()
        busy = work_queue.own_round_busy() or (worker_busy
                                               and not self.tests_busy())
        from . import test_panel

        state = self._update_waiter.look(
            busy, test_panel.running_codes(self._context.paths.logs_dir),
            self.tests_busy())
        if state == "planned":
            self._update_button.setText(t("update_planned_button").format(
                version=self._update_waiter.order["version"]))
            self._update_button.setToolTip(t("update_planned_tip").format(
                what=", ".join(self._update_waiter.planned_for)))
        elif state == "waiting":
            self._update_button.setToolTip(t("update_after_tip"))
            self._update_button.setText(t("update_waiting_button").format(
                version=self._update_waiter.order["version"]))
        elif state == "go":
            language = self._context.config.interface.language
            if self._update_waiter.go(_os.getpid(), language):
                self.close()
        else:
            self._update_button.setText(t("update_after_button"))
            self._update_button.setToolTip(t("update_after_tip"))

    def _look_hot(self) -> None:
        """v1.0.172 (the owner: no new start of the program for every
        new test): an installation marked ``"hot"`` is made ready next to
        the program at once (:mod:`modules.hot_code`); the tests that
        start from then on run on it, the window keeps its code until the
        installation proper (when nothing runs)."""
        import json as _json
        import threading as _threading

        from . import hot_code, self_update

        if getattr(self, "_hot_thread", None) is not None and \
                self._hot_thread.is_alive():
            return
        try:
            order = _json.loads((self._commands_folder() /
                                 self_update.COMMAND).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(order, dict) or not order.get("hot") or \
                order.get("version") in getattr(self, "_hot_done", set()):
            return
        if self_update.version_key(str(order.get("version"))) <= \
                self_update.version_key(__version__):
            return
        self._hot_done = getattr(self, "_hot_done", set()) | {
            order.get("version")}

        def work() -> None:
            try:
                hot_code.prepare(hot_code.order_zips(order),
                                 str(order["version"]))
            except Exception:  # noqa: BLE001 - the window goes on
                logger.exception(t("log_hot_failed"), order.get("version"))

        self._hot_thread = _threading.Thread(target=work, daemon=True,
                                             name="hot-code")
        self._hot_thread.start()

    # -- v1.0.67: the program and every helper -------------------------

    def _take_back_old_command(self) -> None:
        """v1.0.225 (the owner, 4 December: helpers not reached - web
        helpers away a while - must not get the signal once the program
        started again): a stop, a stop after the round or a stop before a
        moment for the helpers that is still there is taken back."""
        from . import work_queue

        try:
            found = work_queue.queue_for(self._context).ensure()\
                .helpers_command(0.0)
        except OSError:
            return
        if found and found.get("command") in work_queue.HELPER_COMMANDS:
            self._tell_helpers("")
            self._log(t("helpers_command_taken_back"))
        # v1.0.301 (the owner): a pause or the hold of a stop of before
        # this start goes too
        try:
            queue = work_queue.queue_for(self._context).ensure()
            if queue.paused_until():
                queue.resume_all()
                self._log(t("pause_taken_back_at_start"))
        except OSError:
            pass

    def _tell_helpers(self, command: str, moment: float | None = None
                      ) -> None:
        from . import work_queue

        try:
            work_queue.queue_for(self._context).ensure().tell_helpers(
                command, moment)
        except OSError:
            QMessageBox.warning(self, t("buttons_everyone"),
                                t("all_not_told"))

    def _all_stop(self) -> None:
        """Stop now: here and on every helper; the rounds go back into
        the queue."""
        answer = QMessageBox.question(self, t("buttons_everyone"),
                                      t("all_stop_ask"))
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._tell_helpers("stop")
        self._log(t("all_stop_done"))
        self._stop_current()

    def _all_finish(self) -> None:
        """Stop after the current round, here and on every helper; a
        second click takes it back."""
        from . import work_queue

        if self._all_finish_on:
            self._all_finish_on = False
            self._tell_helpers("")
            work_queue.clear_finish()
            work_queue.clear_pause()
            self._finish_button.setEnabled(self.tests_busy())
            self._all_finish_button.setText(t("all_finish"))
            self._show_finish_buttons()
            self._log(t("all_taken_back"))
            return
        self._all_finish_on = True
        self._tell_helpers("finish")
        if self.tests_busy() and not work_queue.pausing():
            self._finish_tests()
        self._all_finish_button.setText(t("all_finish_undo"))
        self._show_finish_buttons()
        self._log(t("all_finish_done"))

    def _all_before(self) -> None:
        """Stop before a moment, here and on every helper; a second click
        takes it back."""
        from . import stop_before, work_queue

        if self._all_before_at is not None:
            self._all_before_at = None
            self._tell_helpers("")
            self._stop_before_at = None
            work_queue.STOP_BEFORE = None
            self._keep_stop_before()
            self._before_button.setText(t("stop_before_button"))
            self._all_before_button.setText(t("all_before"))
            self._log(t("all_taken_back"))
            return
        chosen, moment = stop_before.ask(self, None)
        if not chosen or moment is None:
            return
        self._all_before_at = moment
        self._tell_helpers("before", moment)
        self._stop_before_at = moment
        self._stop_before_busy = self.tests_busy()
        work_queue.STOP_BEFORE = moment
        self._keep_stop_before()
        label = stop_before.label(moment)
        self._before_button.setText(
            t("stop_before_undo_at").format(at=label))
        self._all_before_button.setText(
            t("all_before_undo").format(at=label))
        self._log(t("all_before_done").format(at=label))

    def _start_track_progress(self, tracks: list[str]) -> None:
        """One bar per track (with track name) before (parallel) detection."""
        self._track_bars = {}
        for index, bar in enumerate(self._progress_bars):
            active = index < len(tracks)
            self._progress_rows[index].setVisible(active)
            if active:
                track = tracks[index]
                self._progress_labels[index].setVisible(True)
                self._progress_labels[index].setText(f"{t(track)}:")
                bar.setRange(0, 0)  # 'busy' until the first progress
                self._track_bars[track] = bar

    def _clear_slot_chips(self) -> None:
        """Empty the work-slot chips (B430/B435).

        Also BETWEEN rounds: 1.5.11 is four investigations under one
        button, and the chips of the previous one stayed on screen while
        the next was already running.
        """
        self._slot_names = {}
        for chip in getattr(self, "_slot_chips", ()):
            chip.setText("")
            chip.setStyleSheet(self._CHIP_IDLE)
            chip.setToolTip("")
        if getattr(self, "_slot_row", None) is not None:
            self._slot_row.setVisible(False)

    def _reset_track_progress(self) -> None:
        """Hide the second bar and restore the labels afterwards.

        B430: the work-slot chips go too. This routine has cleaned up
        after every action since B90, but the chips arrived later (B402)
        and were never added - they were only emptied at the START of a
        next test run. So after a finished run they stayed on screen with
        the names of the last projects, next to bars that had already been
        reset.
        """
        self._track_bars = {}
        self._progress_rows[1].setVisible(False)
        self._progress_labels[0].setVisible(False)
        for label in self._progress_labels:
            label.setText("")
        self._clear_slot_chips()

    #: B356: seconds a polite abort gets before the external programs
    #: are killed. Whisper looks at the cancel event per segment and
    #: stops within a second; ffmpeg and Demucs look at nothing at all
    #: and would otherwise finish their three minutes.
    HARD_STOP_MS = 5000

    def _ask_stop_before(self) -> None:
        from . import stop_before, work_queue

        if self._stop_before_at is not None:
            # set: one click takes it back, as "stop after the current"
            chosen, moment = True, None
        else:
            chosen, moment = stop_before.ask(self, None)
        if not chosen:
            return
        self._stop_before_at = moment
        self._stop_before_busy = self.tests_busy()
        work_queue.STOP_BEFORE = moment
        self._keep_stop_before()
        if moment is None:
            self._before_button.setText(t("stop_before_button"))
            self._log(t("stop_before_taken_back"))
            return
        self._before_button.setText(t("stop_before_undo_at").format(
            at=stop_before.label(moment)))
        self._log(t("stop_before_program").format(
            at=stop_before.label(moment)))

    def _check_stop_before(self) -> None:
        """B799: the moment come, the work stopped and the program closed;
        before it, closed once the work that ran is done."""
        import time as _time

        moment = self._stop_before_at
        if moment is None:
            return
        busy = self.tests_busy()
        if _time.time() >= moment:
            if busy:
                if getattr(self, "_active_cancel", None) is not None and \
                        not self._active_cancel.is_set():
                    self._log(t("stop_before_now"))
                    self._stop_current()
                return              # closed at the next look, when stopped
            self._close_for_stop_before()
            return
        if busy:
            self._stop_before_busy = True
        elif self._stop_before_busy:
            self._close_for_stop_before()

    def _keep_stop_before(self) -> None:
        """v1.0.90: the moment on disk, so that it survives an update."""
        from . import stop_before

        stop_before.remember(self._context.paths.logs_dir,
                             self._stop_before_at,
                             everyone=self._all_before_at is not None,
                             busy=bool(self._stop_before_busy))

    def _restore_stop_before(self) -> None:
        """v1.0.90 (the owner: the stop-before signal has to survive a
        program update): the moment kept before the restart, back on the
        buttons while it is still to come."""
        from . import stop_before, work_queue

        try:
            kept = stop_before.remembered(self._context.paths.logs_dir)
        except Exception:  # noqa: BLE001 - a convenience, not the start
            kept = None
        if kept is None or self._stop_before_at is not None:
            return
        moment = kept["at"]
        self._stop_before_at = moment
        self._stop_before_busy = kept["busy"]
        work_queue.STOP_BEFORE = moment
        label = stop_before.label(moment)
        self._before_button.setText(
            t("stop_before_undo_at").format(at=label))
        if kept["everyone"]:
            self._all_before_at = moment
            self._all_before_button.setText(
                t("all_before_undo").format(at=label))
        self._log(t("stop_before_restored").format(at=label))

    def _close_for_stop_before(self) -> None:
        from . import work_queue

        logger.info(t("log_stop_before_close"))
        try:            # v1.0.90: the program says it stopped neatly too
            work_queue.queue_for(self._context).status(
                work_queue.own_worker(), "stopped", "cpu", why="before")
        except Exception:  # noqa: BLE001 - a report, never the close
            pass
        work_queue.STOP_BEFORE = None
        self._stop_before_at = None
        self._all_before_at = None
        self._keep_stop_before()
        self.close()

    def _stop_current(self) -> None:
        """Cancel the running (cancellable) task."""
        cancel = getattr(self, "_active_cancel", None)
        if cancel is not None:
            cancel.set()
            self._stop_button.setEnabled(False)
            self._log(t("cancelling"))
            QTimer.singleShot(self.HARD_STOP_MS, self._stop_hard)

    def _stop_hard(self) -> None:
        """Really kill what is still running (B356).

        Only when the task is still going: a neatly finished abort must
        not shoot down the programs of a NEXT run.
        """
        if self._worker is None or not self._worker.isRunning():
            return
        from . import proc
        if proc.terminate_all():
            self._log(t("cancel_hard"))

    def _build_waveform_group(self) -> QGroupBox:
        self._waveform_group = QGroupBox(t("waveform_group"))
        layout = QVBoxLayout(self._waveform_group)
        self._waveform = WaveformWidget()
        layout.addWidget(self._waveform)
        self._waveform_group.setVisible(False)
        return self._waveform_group

    def _build_fragment_group(self) -> QGroupBox:
        self._fragment_group = QGroupBox(t("fragments_group"))
        layout = QVBoxLayout(self._fragment_group)
        self._fragment_container = QWidget()
        self._fragment_layout = QVBoxLayout(self._fragment_container)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._fragment_container)
        # Same minimum height as the sound cluster group (B284): both sit
        # in the same slot in a QStackedWidget, so they must be equal in
        # size - otherwise the window jumps when switching.
        scroll.setMinimumHeight(_CLUSTER_FRAGMENT_MIN_H)
        layout.addWidget(scroll, stretch=1)
        edit_row = QHBoxLayout()
        editor_button = QPushButton(t("damping_editor_button"))
        editor_button.clicked.connect(self._open_damping_editor)
        edit_row.addWidget(editor_button)
        reset_button = QPushButton(t("damping_reset"))
        reset_button.clicked.connect(self._reset_damping)
        edit_row.addWidget(reset_button)
        edit_row.addStretch()
        layout.addLayout(edit_row)
        self._fragment_rows: list[tuple[QCheckBox, Any]] = []
        return self._fragment_group

    def _refresh_fragments(self, result: pipeline.KaraokeResult) -> None:
        """(Re)fill the fragment list; ticks show the active damping."""
        while self._fragment_layout.count():
            item = self._fragment_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._fragment_rows = []
        active = {(round(iv.start, 2), round(iv.end, 2))
                  for iv in result.intervals}
        for interval in result.all_intervals:
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(2, 0, 2, 0)
            checkbox = QCheckBox(
                f"{_format_time(interval.start)} - "
                f"{_format_time(interval.end)}  "
                f"({interval.end - interval.start:.2f} s)  "
                f"{interval.label}")
            checkbox.setChecked(
                (round(interval.start, 2), round(interval.end, 2)) in active)
            checkbox.toggled.connect(
                lambda _=False: self._apply_fragment_changes())
            row_layout.addWidget(checkbox, stretch=1)
            self._fragment_layout.addWidget(row)
            self._fragment_rows.append((checkbox, interval))
        self._fragment_layout.addStretch()
        # "Damped fragments" is now active; the sound cluster group
        # disappears entirely (empty or not) - what was ticked there is
        # here (B283/B284: both in the same stack slot, so this switches
        # instead of hiding).
        self._show_fragment_group()

    def _apply_fragment_changes(self) -> None:
        """Process ticking/unticking: store, damp again and export."""
        if self._worker is not None and self._worker.isRunning():
            return  # is rebuilt as soon as the running task is finished
        exclusions = [(interval.start, interval.end)
                      for checkbox, interval in self._fragment_rows
                      if not checkbox.isChecked()]
        pipeline.set_fragment_exclusions(self._context, exclusions)
        context = self._context

        def task(progress: Any, message: Any) -> dict[str, Any]:
            message(t("damping_reapply"))
            result = pipeline.run_karaoke(context)
            message(t("reexporting"))
            exported = pipeline.run_export(context)
            return {"karaoke": result, "export": exported,
                    **_waveform_payload(result.output_wav)}

        def on_done(payload: dict[str, Any]) -> None:
            self._show_waveform(payload)
            self._refresh_fragments(payload["karaoke"])
            self._log(t("fragments_applied_log").format(
                export=payload['export']))

        self._run(task, on_done)

    def _open_damping_editor(self) -> None:
        """Open the waveform editor to edit the damping manually.

        Only requires that step 1 (prepare source tracks) has run - no
        longer step 4 (cluster selection), so that "back from original"
        is also reachable without a cluster selection (B282).
        """
        context = self._context
        try:
            pipeline.stored_wav(context, pipeline.TRACK_KARAOKE)
        except PipelineError:
            QMessageBox.information(
                self, t("editor_damping_title"), t("damping_need_step_body"))
            return

        def task(progress: Any, message: Any) -> dict[str, Any]:
            message(t("karaoke_wave_loading"))
            step = context.store.get_step("karaoke")
            damped = Path(step["wav"]) if step and Path(step["wav"]).exists() \
                else None
            audio_path = damped or pipeline.stored_wav(
                context, pipeline.TRACK_KARAOKE)
            data, sample_rate = audio_module.load_audio(audio_path)
            duration = data.shape[0] / sample_rate
            peaks = waveform.compute_peaks(data,
                                           max(1000, int(duration * 100)))
            # B590: playback makes the blocks audible itself, so it
            # plays the bare karaoke, and the original for the restore
            # blocks on its own clock through the alignment.
            original_wav = None
            regions = ()
            try:
                original_wav = pipeline.stored_wav(
                    context, pipeline.TRACK_ORIGINAL)
                regions = pipeline.alignment_regions(context)
            except Exception:  # noqa: BLE001 - the preview does less
                logger.debug(t("log_restore_preview_limited"))
            return {"peaks": peaks, "duration": duration,
                    "audio": pipeline.stored_wav(context,
                                                 pipeline.TRACK_KARAOKE),
                    "original": original_wav, "regions": regions,
                    "intervals": pipeline.current_damping_intervals(context),
                    "restore_intervals": [
                        (iv.start, iv.end, iv.label)
                        for iv in pipeline.restore_fragments(context)]}

        def on_done(payload: dict[str, Any]) -> None:
            from .damping_editor import DampingEditorDialog

            def apply_and_reload(spans: list, restore_spans: list) -> dict:
                # Synchronous: apply damping/restore, export and return
                # the new waveform so that the editor shows it.
                result = pipeline.apply_manual_damping(
                    context, spans, restore_spans=restore_spans)
                exported = pipeline.run_export(context)
                data, sample_rate = audio_module.load_audio(
                    result.output_wav)
                duration = data.shape[0] / sample_rate
                peaks = waveform.compute_peaks(
                    data, max(1000, int(duration * 100)))
                self._show_waveform({"karaoke": result, "peaks": peaks,
                                     "duration": duration})
                self._refresh_fragments(result)
                self._log(t("damping_applied_log").format(export=exported))
                return {"peaks": peaks, "duration": duration,
                        "audio": result.output_wav}

            from . import align as align_module

            regions = payload["regions"]
            dialog = DampingEditorDialog(
                payload["peaks"], payload["duration"], payload["intervals"],
                payload["audio"], apply_and_reload,
                restore_intervals=payload["restore_intervals"],
                original_path=payload["original"],
                to_original=lambda moment: align_module.project_time_reverse(
                    moment, regions),
                damped_volume=10 ** (context.config.karaoke.gain_db / 20.0),
                parent=self)
            dialog.exec()

        self._run(task, on_done)

    def _reset_damping(self) -> None:
        """Reset the karaoke back to the original sound."""
        if self._worker is not None and self._worker.isRunning():
            return
        pipeline.reset_damping(self._context)
        self._waveform_group.setVisible(False)
        self._show_cluster_group()
        self._log(t("damping_reset_log"))

    def _build_cluster_group(self) -> QGroupBox:
        group = QGroupBox(t("clusters_group"))
        self._cluster_group = group
        layout = QVBoxLayout(group)
        self._cluster_container = QWidget()
        self._cluster_layout = QVBoxLayout(self._cluster_container)
        self._cluster_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._cluster_container)
        # Same minimum height as the fragment group (B284, see
        # _CLUSTER_FRAGMENT_MIN_H); the field may grow with the window
        # and fills its group (stretch), so that no empty frame appears
        # around it (B216/B211).
        scroll.setMinimumHeight(_CLUSTER_FRAGMENT_MIN_H)
        layout.addWidget(scroll, stretch=1)
        row = QHBoxLayout()
        hint = QLabel(t("clusters_hint"))
        hint.setStyleSheet("color: #666;")
        self._open_report_button = QPushButton(t("open_report"))
        self._open_report_button.clicked.connect(self._open_report)
        self._open_report_button.setEnabled(False)
        row.addWidget(hint)
        row.addStretch()
        row.addWidget(self._open_report_button)
        layout.addLayout(row)
        return group

    def _build_log_group(self) -> QWidget:
        """Messages (left) and live Activity (right), split 50/50."""
        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)

        # Modest minimum height so that the window can also get smaller
        # vertically (B187); growing is allowed via the stretch above.
        panel_min_h = 110
        messages = QGroupBox(t("log_group"))
        m_layout = QVBoxLayout(messages)
        self._log_view = QPlainTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setMinimumHeight(panel_min_h)
        m_layout.addWidget(self._log_view)

        activity = QGroupBox(t("activity_group"))
        a_layout = QVBoxLayout(activity)
        self._activity_view = QPlainTextEdit()
        self._activity_view.setReadOnly(True)
        self._activity_view.setMaximumBlockCount(1000)  # do not let it fill
        self._activity_view.setMinimumHeight(panel_min_h)
        a_layout.addWidget(self._activity_view)
        # v1.0.286: both lists back at their newest lines after five
        # minutes without scrolling
        from . import scroll_home

        scroll_home.follow(self._log_view)
        scroll_home.follow(self._activity_view)

        row.addWidget(messages, stretch=1)
        row.addWidget(activity, stretch=1)

        # Mirror the root log lines (INFO+, as previously in the cmd) to
        # the activity panel; thread-safe via a Qt signal.
        from .logger import GUI_FORMAT, GUI_TIME
        self._log_bridge = _LogBridge()
        self._log_bridge.message.connect(self._activity_view.appendPlainText)
        handler = _QtLogHandler(self._log_bridge)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter(GUI_FORMAT, GUI_TIME))
        logging.getLogger().addHandler(handler)
        self._log_handler = handler
        return container

    # -- Input files -------------------------------------------------------

    def _refresh_inputs(self) -> None:
        """Update the status lines of the input files."""
        for stem, label in self._input_labels.items():
            found = filesystem.find_audio_file(self._context.paths.input_dir,
                                               stem)
            if found is None:
                # Karaoke can also come via 'Karaoke from original' (B186).
                label.setText(t("missing_choose_karaoke")
                              if stem == pipeline.TRACK_KARAOKE
                              else t("missing_choose"))
                label.setStyleSheet("color: #b3261e;")
            elif (stem == pipeline.TRACK_KARAOKE
                    and pipeline.input_origin(self._context, stem) is None
                    and self._context.store.get_meta("karaoke_from_original")):
                # B335: this karaoke was not chosen but made from the
                # original with Demucs. Then "karaoke.wav" says nothing
                # and where it comes from says everything. The marker
                # lapses along with input:karaoke, so as soon as a real
                # karaoke is chosen the name appears again by itself.
                label.setText(t("karaoke_from_original_label"))
                label.setStyleSheet("color: #1b7f3b;")
            else:
                # Show the original name the user chose (B206), with
                # fallback to the under-the-hood name.
                label.setText(pipeline.input_display_name(
                    self._context, stem, found.name))
                label.setStyleSheet("color: #1b7f3b;")
        from . import karaoke_text, song_text

        input_dir = self._context.paths.input_dir
        logos = sorted(input_dir.glob("logo.*"))
        # B555: the file names come from the modules that own them.
        # They were typed out here, which is why renaming one file meant
        # touching seventeen of them.
        statuses = {
            "lyrics": (input_dir / song_text.LYRICS_FILENAME).exists()
            and pipeline.input_display_name(
                self._context, "lyrics", song_text.LYRICS_FILENAME),
            "karaoke_text": (input_dir / karaoke_text.FILENAME).exists()
            and pipeline.input_display_name(
                self._context, "karaoke_text", karaoke_text.FILENAME),
            "logo": bool(logos) and pipeline.input_display_name(
                self._context, "logo", logos[0].name if logos else ""),
        }
        required = {"lyrics", "karaoke_text"}
        for name, value in statuses.items():
            label = self._extra_labels[name]
            if value:
                label.setText(str(value))
                label.setStyleSheet("color: #1b7f3b;")
            elif name in required:
                label.setText(t("missing_required"))
                label.setStyleSheet("color: #b3261e;")
            else:
                label.setText(t("missing_video"))
                label.setStyleSheet("color: #666;")
        # Synchronise the title fields with the (possibly prefilled)
        # config on a project change (B185).
        video = self._context.config.video
        for key, field in getattr(self, "_meta_fields", {}).items():
            field_value = getattr(video, key, "")
            if field.text() != field_value:
                field.blockSignals(True)
                field.setText(field_value)
                field.blockSignals(False)

    def _choose_file(self, stem: str) -> None:
        """Choose a supported audio file and copy it to the input folder."""
        patterns = " ".join(f"*{ext}"
                            for ext in filesystem.SUPPORTED_EXTENSIONS)
        chosen, _ = QFileDialog.getOpenFileName(
            self, t("choose_file_for").format(stem=t(stem)),
            pipeline.input_start_dir(self._context, stem),   # B206
            t("filter_audio").format(patterns=patterns))
        if not chosen:
            return
        source = Path(chosen)
        input_dir = self._context.paths.input_dir
        input_dir.mkdir(parents=True, exist_ok=True)
        for extension in filesystem.SUPPORTED_EXTENSIONS:
            existing = input_dir / f"{stem}{extension}"
            if existing.exists():
                existing.unlink()
        target = input_dir / f"{stem}{source.suffix.lower()}"
        try:
            shutil.copyfile(source, target)
        except OSError as exc:
            QMessageBox.warning(self, t("copy_failed"), str(exc))
            return
        pipeline.set_input_origin(self._context, stem, source)   # B206
        if stem == pipeline.TRACK_ORIGINAL:
            # New original -> the derived Demucs mp3s are outdated (B215).
            pipeline.remove_demucs_stems(self._context)
        self._log(t("copied_untouched_log").format(
            name=source.name, target=target))
        # New audio -> everything derived from it lapses (B113/B311).
        # Also the project-wide marker "karaoke made from the original":
        # that survived a new ORIGINAL, after which the alignment was
        # skipped with offset 0 while the karaoke belonged to the
        # previous original.
        changed = ("input:original" if stem == pipeline.TRACK_ORIGINAL
                   else "input:karaoke")
        pipeline.invalidate(self._context, [changed])
        pipeline.remember_sources(self._context)
        self._log(t("derived_invalidated"))
        self._show_timing_lines()
        self._refresh_inputs()

    def _make_karaoke_from_original(self) -> None:
        """Make (on request) an instrumental from the original (Demucs,
        or the project's own way of separating, B591)."""
        # Only whether the backend is there: the full check of the
        # Roformer environment imports torch and may take a minute, so it
        # runs inside the task, not on the window.
        from . import separation as separation_module

        way = pipeline.separation_way(self._context)
        present = (separation_module.roformer_python() is not None
                   if way.backend == "roformer"
                   else separation_module.is_available())
        if not present:
            QMessageBox.information(self, t("app_title"), t("demucs_missing"))
            return
        context = self._context

        def task(progress: Any, message: Any) -> Path:
            message(t("making_karaoke"))
            return pipeline.make_karaoke_from_original(context)

        def on_done(target: Path) -> None:
            self._log(t("karaoke_made"))
            self._refresh_inputs()

        self._run(task, on_done)

    def _make_full_karaoke(self) -> None:
        """"Make full karaoke" (v1.0.19): the first half (music, words,
        a text of them), the one pause to check the text, the second
        half (listen once more with it, timing, video). Closing the
        check leaves the text in place; the next click opens it again."""
        from . import separation as separation_module

        self._commit_pending_field()
        context = self._context
        folder = context.paths.input_dir
        if filesystem.find_audio_file(
                folder, pipeline.TRACK_ORIGINAL) is None:
            QMessageBox.information(self, t("app_title"),
                                    t("full_karaoke_needs_original"))
            return
        if pipeline.own_text(context) and pipeline.full_karaoke_heard(
                context):
            self._review_full_karaoke()
            return
        if filesystem.find_audio_file(
                folder, pipeline.TRACK_KARAOKE) is None:
            way = pipeline.separation_way(context)
            present = (separation_module.roformer_python() is not None
                       if way.backend == "roformer"
                       else separation_module.is_available())
            if not present:
                QMessageBox.information(self, t("app_title"),
                                        t("demucs_missing"))
                return
        if pipeline.has_texts(context) and not pipeline.own_text(context):
            answer = QMessageBox.question(
                self, t("app_title"), t("full_karaoke_overwrite"),
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        cancel = threading.Event()

        def task(progress: Any, message: Any) -> Path:
            message(t("full_karaoke_start"))
            return pipeline.normal_karaoke_start(
                context, progress=progress, cancelled=cancel.is_set)

        def on_done(_path: Path) -> None:
            self._refresh_inputs()
            self._review_full_karaoke()

        self._run(task, on_done, cancel_event=cancel)

    def _review_full_karaoke(self) -> None:
        """The pause: the text to check; saved, the second half runs."""
        from PySide6.QtWidgets import QDialog

        from . import karaoke_text
        from .text_review import TextReviewDialog

        context = self._context
        path = context.paths.input_dir / karaoke_text.FILENAME
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            text = ""
        dialog = TextReviewDialog(
            text, context.store.get_meta("own_text_times") or [],
            filesystem.find_audio_file(context.paths.input_dir,
                                                pipeline.TRACK_ORIGINAL),
            parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            self._log(t("full_karaoke_paused"))
            return
        pipeline.save_own_text(context, dialog.text())
        self._refresh_inputs()
        cancel = threading.Event()

        def task(progress: Any, message: Any) -> Path:
            return pipeline.normal_karaoke_finish(
                context, progress=progress, cancelled=cancel.is_set,
                message=message)

        def on_done(target: Path) -> None:
            self._refresh_video_button()
            self._show_timing_lines()
            self._log(t("full_karaoke_done").format(target=target))

        self._run(task, on_done, cancel_event=cancel)

    # -- Steps -------------------------------------------------------------

    def _ensure_language_choice(self) -> bool:
        """Ask for a manual language choice if needed (B64).

        Only when there are lyrics and the detection is uncertain (top
        below the threshold) and no choice is stored yet. Returns
        ``False`` if the user cancels the dialog (detection is aborted).
        """
        context = self._context
        if pipeline.language_choice(context):
            return True
        candidates = pipeline.language_candidates(context)
        # B495: a passage in another SCRIPT is not a probability but a
        # fact, and the language detection cannot see it - it works on
        # Latin words. Ask which language Whisper should run in before
        # the transcription starts, because afterwards it costs a whole
        # run again.
        second = pipeline.second_language_of(context)
        if second is not None:
            code, number = second
            first = candidates[0][0] if candidates else "auto"
            chosen = self._ask_second_language(first, code, number)
            if chosen is None:
                self._log(t("lang_cancelled"))
                return False
            pipeline.set_language_choice(context, chosen)
            self._log(t("lang_chosen").format(code=chosen))
            return True
        if not candidates:
            return True  # no lyrics -> Whisper chooses by itself
        # Certain enough and not too close to number two (B208) -> auto.
        if candidates[0][1] >= pipeline.LANGUAGE_MIN_PROB \
                and not pipeline.language_ambiguous(candidates):
            return True
        code = self._ask_language(candidates)
        if code is None:
            self._log(t("lang_cancelled"))
            return False
        pipeline.set_language_choice(context, code)
        self._log(t("lang_chosen").format(code=code))
        return True

    def _ask_second_language(self, first: str, second: str,
                             number: int) -> str | None:
        """There is a passage in another script; in which language should
        Whisper run (B495)?"""
        choices = [t("lang_second_first").format(code=first),
                   t("lang_second_other").format(code=second),
                   t("lang_auto")]
        choice, ok = QInputDialog.getItem(
            self, t("lang_second_title"),
            t("lang_second_prompt").format(code=second, count=number),
            choices, 0, False)
        if not ok:
            return None
        if choice == choices[1]:
            return second
        if choice == choices[2]:
            return "auto"
        return first

    def _ask_language(self, candidates: list) -> str | None:
        """Show the top 3 language candidates with 'Other...' paging;
        return the chosen language code ('auto' = Whisper chooses by
        itself), or ``None``."""
        page = 0
        while True:
            chunk = candidates[page * 3:page * 3 + 3]
            if not chunk:
                page = 0
                chunk = candidates[:3]
            items = [f"{code}  ({prob:.0%})" for code, prob in chunk]
            items.append(t("lang_auto"))
            more = len(candidates) > (page + 1) * 3
            if more:
                items.append(t("lang_other"))
            choice, ok = QInputDialog.getItem(
                self, t("lang_uncertain_title"), t("lang_uncertain_prompt"),
                items, 0, False)
            if not ok:
                return None
            if more and choice == t("lang_other"):
                page += 1
                continue
            if choice == t("lang_auto"):
                return "auto"
            return choice.split(" ")[0]

    def _commit_pending_field(self) -> None:
        """Force storing a still-active input field before a step (B275).

        The title fields (karaoke title/artist/title) only store via
        ``editingFinished``, which normally fires as soon as the field
        loses focus. A mouse click on a button, however, does not always
        reliably take over that focus (depending on platform/style) - the
        step buttons (Detect/Couple/Analyse/Karaoke video) therefore
        sometimes still read the OLD value from ``self._context``, while
        the field itself already showed the new text. By explicitly
        releasing the focus of any active input field here,
        ``editingFinished`` always fires first - regardless of whether
        the button itself takes over the focus.
        """
        app = QApplication.instance()
        if app is None:
            return
        widget = app.focusWidget()
        if isinstance(widget, QLineEdit):
            widget.clearFocus()

    def _do_detect(self) -> None:
        self._commit_pending_field()
        if not self._ensure_language_choice():
            return
        context = self._context
        cancel = threading.Event()
        tracks = list(pipeline.enabled_tracks(context))
        parallel = (context.config.advanced.parallel_detection
                    and len(tracks) > 1)

        # Per-track progress bars (two when parallel, one otherwise, B90).
        self._start_track_progress(tracks)
        bridge = _TrackProgressBridge(self)
        bridge.progress.connect(self._on_track_progress)
        bridge.done.connect(self._on_track_done)

        def task(progress: Any,
                 message: Any) -> dict[str, pipeline.DetectResult]:
            message(t("detect_preparing"))
            pipeline.prepare_track(context, pipeline.TRACK_ORIGINAL)
            pipeline.prepare_track(context, pipeline.TRACK_KARAOKE)
            if not whisper.model_cached(pipeline.effective_config(context).whisper):
                message(t("detect_downloading"))
            message(t("detect_transcribing_parallel") if parallel
                    else t("detect_transcribing"))
            results = pipeline.detect_tracks(
                context, progress=bridge.progress.emit,
                cancelled=cancel.is_set, parallel=parallel,
                track_done=bridge.done.emit)
            if cancel.is_set():
                raise whisper.CancelledError()
            message(t("detect_aligning"))
            regions = None
            align_error = None
            try:
                regions = pipeline.run_alignment(context)
            except Exception as exc:  # noqa: BLE001
                align_error = str(exc)
            return {"results": results, "regions": regions,
                    "align_error": align_error}

        def on_done(payload: dict[str, Any]) -> None:
            for track, result in payload["results"].items():
                if result.from_cache:
                    self._log(t("detect_from_cache").format(
                        track=t(track), segments=len(result.segments)))
                else:
                    self._log(t("detect_ready").format(
                        track=t(track), segments=len(result.segments),
                        words=result.word_count))
            self._report_alignment(payload["regions"],
                                   payload["align_error"])

        self._run(task, on_done, cancel_event=cancel)

    def _report_alignment(self, regions, align_error) -> None:
        """Report the (automatic) alignment; warn on low confidence."""
        if align_error is not None or not regions:
            error = align_error or t("no_result")
            self._log(t("alignment_failed_log").format(error=error))
            QMessageBox.warning(
                self, t("alignment_failed_title"),
                t("alignment_failed_body").format(error=error))
            return
        best = max(region.confidence for region in regions)
        for region in regions:
            self._log(t("alignment_region_log").format(
                start=region.start, end=region.end,
                offset=region.offset * 1000, conf=region.confidence))
        if best < pipeline.ALIGN_MIN_CONFIDENCE:
            QMessageBox.warning(
                self, t("alignment_weak_title"),
                t("alignment_weak_body").format(conf=best))
        drift = pipeline.drift_ms(regions)
        if drift > pipeline.DRIFT_WARN_MS:
            if not self._ask_yes_no(
                    t("drift_title"), t("drift_body").format(drift=drift)):
                pipeline.collapse_alignment(self._context)
                self._log(t("drift_off_log"))
            else:
                self._log(t("drift_corrected_log").format(
                    drift=drift, count=len(regions)))

    def _require(self, ok: bool, message_key: str) -> bool:
        """Guard a step dependency; report which step is missing (B134)."""
        if not ok:
            QMessageBox.warning(self, t("prereq_title"), t(message_key))
        return ok

    def _open_word_couple(self) -> None:
        """Word coupling editor between step 1 and 2 (B121)."""
        self._commit_pending_field()
        context = self._context
        if not self._require(pipeline.has_transcription(context),
                             "prereq_need_detect"):
            return
        view = pipeline.word_coupling_view(context)
        if not view or not view.get("words"):
            QMessageBox.information(self, t("prereq_title"),
                                    t("couple_no_data"))
            return
        from .coupling_editor import CouplingEditorDialog

        def on_save(pins: dict) -> None:
            pipeline.set_word_pins(context, pins)
            # Everything built on the coupling has to be made again
            # (zinkoppeling, timing, video) - B311.
            pipeline.invalidate(context, ["word_coupling"])
            self._log(t("couple_saved").format(count=len(pins)))

        def on_save_transcript(transcript: list) -> None:
            # Store split/merged detected words (B153).
            pipeline.set_transcript_override(context, transcript)
            pipeline.invalidate(context, ["transcript_override"])  # B311

        def on_save_lyrics(lyrics: list) -> None:
            # Store split/merged lyrics words (B156). Cutting or merging
            # renumbers the lyrics words, so everything counting on those
            # positions (klemtonen, handmatige regeltijden) lapses - B311.
            pipeline.set_lyrics_override(context, lyrics)
            pipeline.invalidate(context, ["lyrics_override"])

        def on_mark(kind: str, word: str) -> bool:
            # B337: put the word in the list of the AUDIO language, so
            # every following project in that language benefits.
            changed, language = pipeline.mark_language_word(
                context, kind, word)
            if changed:
                self._log(t("mark_word_added").format(
                    word=word, language=language))
            else:
                self._log(t("mark_word_removed").format(
                    word=word, language=language))
            return True

        dialog = CouplingEditorDialog(view["transcript"], view["words"],
                                    on_save,
                                    on_save_transcript=on_save_transcript,
                                    on_save_lyrics=on_save_lyrics,
                                    parent=self,
                                    filtered=view.get("filtered", ()),  # B309
                                    on_mark=on_mark,                    # B337
                                    found_status=view.get(
                                        "found_status"),               # B502
                                    in_lyrics=view.get(
                                        "in_lyrics", ()),              # B521
                                    origins=view.get("origins", ()),
                                    can_listen_again=True)       # v1.0.12
        dialog.exec()
        if dialog.listen_again_requested:
            self._listen_again()
            return
        self._report_missing(context)                                   # B350

    def _listen_again(self) -> None:
        """Hear every problem place of the coupling again (v1.0.12).

        Runs in the background like every other long step, then shows
        the candidates; what the user takes over is kept, and the
        coupling editor opens again on the result - also after Stop, a
        failure, or when another task is still busy, because the user
        came from the editor and expects to be back in it.

        Stop is NOT the general cancel of a step: that clears the
        half-made work of the step it stopped, and this step makes
        nothing until the user accepts - clearing would cost him his
        couplings for nothing. So the task catches it itself.
        """
        context = self._context
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, t("busy_title"),
                                    t("busy_running_body"))
            self._open_word_couple()
            return
        cancel_event = threading.Event()

        def task(progress: Any, message: Any) -> dict:
            message(t("listen_again_busy"))
            try:
                return {"areas": pipeline.listen_again(
                    context, progress=progress,
                    cancelled=cancel_event.is_set)}
            except whisper.CancelledError:
                return {"cancelled": True}
            except PipelineError as exc:
                return {"error": str(exc)}
            except Exception as exc:  # noqa: BLE001 - back to the editor
                logger.exception(t("log_task_error"))
                return {"error": t("task_failed").format(exc=exc)}

        def on_done(result: dict) -> None:
            if result.get("cancelled"):
                self._log(t("cancelled_done"))
            elif result.get("error"):
                self._on_failed(result["error"])
            else:
                self._choose_heard_again(result.get("areas") or [])
            self._open_word_couple()

        self._run(task, on_done, cancel_event=cancel_event)

    def _choose_heard_again(self, areas: list) -> None:
        """Show what was heard again and keep what the user takes."""
        context = self._context
        earlier = pipeline.heard_again(context)
        # Places where nothing at all was found offer nothing to take
        # over: then it is the same as finding no places. Otherwise they
        # stay in the window, greyed out, so the user sees them.
        if not any(area.get("candidates") for area in areas):
            areas = []
        if not areas and not earlier:
            QMessageBox.information(self, t("listen_again_title"),
                                    t("listen_again_nothing"))
            return
        from .coupling_editor import ListenAgainDialog

        dialog = ListenAgainDialog(areas, earlier=earlier, parent=self)
        if not dialog.exec():
            return
        if dialog.clear_requested:
            count = pipeline.clear_heard_again(context,
                                               dialog.clear_requested)
            self._log(t("listen_again_cleared").format(count=count))
            return
        count = pipeline.accept_heard_again(context, dialog.chosen())
        if count:
            self._log(t("listen_again_saved").format(count=count))

    def _report_missing(self, context) -> None:
        """Report what was heard but is not in the lyrics (B350).

        Deliberately no pop-up: it is a hint, not an error, and with a
        repetitive outro there can be a few of them. One line in the
        status area and the details in the log.
        """
        try:
            missing = pipeline.missing_repetitions(context)
        except Exception:  # noqa: BLE001 - a hint must never break a step
            logger.exception(t("log_missing_failed"))
            return
        repeats = [m for m in missing if m["repetition"]]
        unknown = [m for m in missing if not m["repetition"]]
        for item in missing:
            self._log((t("missing_repeat_log") if item["repetition"]
                       else t("missing_unknown_log")).format(
                          start=item["start"], line=item["line"] + 1,
                          text=item["text"]))
        if not repeats and not unknown:
            return
        parts = []
        if repeats:
            spots = ", ".join(t("missing_spot").format(
                start=m["start"], line=m["line"] + 1) for m in repeats[:3])
            more = (t("missing_more").format(count=len(repeats) - 3)
                    if len(repeats) > 3 else "")
            parts.append(t("missing_repeat_summary").format(
                count=len(repeats), spots=spots, more=more))
        if unknown:
            parts.append(t("missing_unknown_summary").format(
                count=len(unknown)))
        self._log_view_only(" ".join(parts))

    def _do_analyse(self) -> None:
        self._commit_pending_field()
        context = self._context
        if not self._require(pipeline.has_transcription(context),
                             "prereq_need_detect"):
            return

        def task(progress: Any, message: Any) -> dict[str, AnalyseResult]:
            message(t("analysing"))
            return pipeline.run_analyses(context)

        self._run(task, self._show_analyse_results)

    def _do_karaoke(self) -> None:
        self._commit_pending_field()
        context = self._context
        if not self._require(pipeline.has_transcription(context),
                             "prereq_need_detect"):
            return
        # B428: the analysis is only needed for DAMPING. Someone who just
        # wants to put a fragment back from the original has nothing to
        # select, and used to be sent through step 3 for a selection that
        # was then thrown away.
        if not pipeline.restore_fragments(context) and \
                not self._require(pipeline.has_analysis(context),
                                  "prereq_need_analyse"):
            return

        def task(progress: Any, message: Any) -> dict[str, Any]:
            message(t("karaoke_adjusting"))
            result = pipeline.run_karaoke(context)
            message(t("exporting"))
            exported = pipeline.run_export(context)
            message(t("computing_wave"))
            return {"karaoke": result, "export": exported,
                    **_waveform_payload(result.output_wav)}

        def on_done(payload: dict[str, Any]) -> None:
            result: pipeline.KaraokeResult = payload["karaoke"]
            settings = self._context.config.karaoke
            self._log(t("karaoke_adjusted_log").format(
                count=len(result.intervals),
                seconds=result.total_damped_s,
                gain=settings.gain_db, export=payload['export']))
            self._show_waveform(payload)
            self._refresh_fragments(result)

        self._run(task, on_done)

    def _show_analyse_results(self,
                              results: dict[str, AnalyseResult]) -> None:
        """Show the found clusters per track with check boxes."""
        self._analyse_results = results
        # New step 3 results: the sound cluster group is relevant again
        # (B283); "Damped fragments" only returns after a new step 4.
        self._show_cluster_group()
        while self._cluster_layout.count():
            item = self._cluster_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._cluster_boxes = []
        for track, result in results.items():
            self._log(t("analyse_done_log").format(
                track=t(track), words=result.stats.words,
                clusters=len(result.clusters), report=result.html_path))
            header = QLabel(f"—  {t(track).upper()}  —")
            header.setStyleSheet("font-weight: 600; margin-top: 6px;")
            self._cluster_layout.addWidget(header)
            suggested = set(result.suggested)
            for cluster in result.clusters:
                frame = QFrame()
                frame.setFrameShape(QFrame.Shape.StyledPanel)
                box_layout = QVBoxLayout(frame)
                tip = (t("cluster_suggestion_tag")
                       if cluster.id in suggested else "")
                checkbox = QCheckBox(t("cluster_checkbox").format(
                    id=cluster.id, label=cluster.label.upper(),
                    freq=cluster.frequency,
                    conf=cluster.avg_confidence, tip=tip))
                checkbox.setChecked(False)  # unticked by default
                checkbox.toggled.connect(
                    lambda _=False, tr=track: self._persist_selection(tr))
                variants = ", ".join(f"{member.upper()} ({count}x)"
                                     for member, count in cluster.members[:6])
                detail = QLabel(t("variants_label").format(variants=variants))
                detail.setWordWrap(True)
                box_layout.addWidget(checkbox)
                box_layout.addWidget(detail)
                self._cluster_layout.addWidget(frame)
                self._cluster_boxes.append((checkbox, track, cluster.id))
            # Nothing selected by default; store empty selection at once.
            self._persist_selection(track, log=False)
            if suggested:
                self._log(t("suggestion_log").format(
                    track=t(track),
                    clusters=', '.join(map(str, sorted(suggested)))))
        self._cluster_layout.addStretch()
        self._open_report_button.setEnabled(True)

    def _persist_selection(self, track: str, log: bool = True) -> None:
        """Store the current selection of one track (on every change)."""
        result = self._analyse_results.get(track)
        if result is None:
            return
        selection = [cluster_id for checkbox, box_track, cluster_id
                     in self._cluster_boxes
                     if box_track == track and checkbox.isChecked()]
        pipeline.save_cluster_selection(self._context, track, selection,
                                        result.json_path,
                                        len(result.clusters))
        if log:
            labels = [cluster.label for cluster in result.clusters
                      if cluster.id in set(selection)]
            self._log(t("selection_saved_log").format(
                track=t(track),
                labels=', '.join(labels) if labels else t("none_word")))

    def _show_waveform(self, payload: dict[str, Any]) -> None:
        """Show the waveform with the damped fragments."""
        result: pipeline.KaraokeResult = payload["karaoke"]
        self._waveform.set_data(
            payload["peaks"], payload["duration"],
            [(interval.start, interval.end)
             for interval in result.intervals])
        self._waveform_group.setVisible(True)

    def _open_report(self) -> None:
        for result in self._analyse_results.values():
            pipeline.open_in_browser(result.html_path)

    # -- Background tasks ----------------------------------------------------

    def _run(self, task: Task, on_done: Callable[[Any], None],
             cancel_event: "threading.Event | None" = None) -> None:
        """Start a task in the background and connect the signals.

        ``cancel_event`` (if supplied) activates the Stop button; the
        task checks that event itself and stops neatly.
        """
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, t("busy_title"),
                                    t("busy_running_body"))
            return
        self._active_cancel = cancel_event
        self._set_busy(True)
        self._stop_button.setEnabled(cancel_event is not None)
        import time as _time
        self._phase_start = _time.monotonic()
        worker = _Worker(task)
        worker.progress.connect(self._on_progress)
        worker.message.connect(self._on_message)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)

        def finish(result: Any) -> None:
            self._set_busy(False)
            on_done(result)

        worker.done.connect(finish)
        self._worker = worker
        worker.start()

    def _on_cancelled(self) -> None:
        """Handling after the user has cancelled a task."""
        self._set_busy(False)
        try:
            pipeline.cleanup_after_cancel(self._context)
        except Exception:  # noqa: BLE001 - cleanup must not crash
            logger.exception(t("log_cleanup_failed"))
        self._log(t("cancelled_done"))

    def _set_busy(self, busy: bool) -> None:
        for button in self._step_buttons:
            button.setEnabled(not busy)
        for checkbox, _ in self._fragment_rows:
            checkbox.setEnabled(not busy)
        if busy:
            self._progress.setRange(0, 0)  # 'busy' animation
            self._video_progress.setRange(0, 0)  # B278
        else:
            for bar in self._progress_bars:
                bar.setRange(0, 100)
                bar.setValue(0)
            self._reset_track_progress()
            self._video_progress.setRange(0, 100)  # B278
            self._video_progress.setValue(0)
            self._video_status.setText(t("ready"))
            self._stop_button.setEnabled(False)
            self._active_cancel = None
            self._release_busy_button()      # busy button normal again (B229)

    # -- Busy colour per button (B229) -----------------------------------

    def _install_busy_indicator(self) -> None:
        """Make every button 'yellow' (busy) while its action runs (B229).

        We hook afterwards onto the click of all buttons: the own handler
        runs first, then we colour the button. If the handler starts a
        background task, it stays yellow until that is finished;
        otherwise we set it back immediately (a short flash).
        Double-clicking is still caught with the message.

        Stop is deliberately left out (B323): it starts no task of its
        own but ends the running one. Colouring it in made it the owner
        of the busy colour, after which the step button that was really
        running stayed yellow for good.
        """
        self._busy_buttons: set = set()
        self._worker_before_click = None
        for button in self.findChildren(QPushButton):
            if button is self._stop_button:
                continue
            # ``pressed`` fires BEFORE ``clicked``, and therefore before
            # the button's own handler; that is the only moment at which
            # we can still see whether a task was already running (B341).
            button.pressed.connect(self._remember_worker)
            button.clicked.connect(
                lambda _=False, b=button: self._mark_busy_click(b))

    def _remember_worker(self) -> None:
        """Note which task was running before this click (B341)."""
        self._worker_before_click = self._worker

    def _mark_busy_click(self, button) -> None:
        # B323: Stop never gets the busy colour (it ends a task, it does
        # not start one), and a click while a task is running does not
        # take the colour over - the running button keeps it until it is
        # really done.
        if button is self._stop_button:
            return
        # B341: that test used to read "is a task running", but we only
        # get here AFTER the button's own handler, and that handler has
        # already set and started its worker - ``isRunning()`` is true
        # the moment ``start()`` has been called. Every step button thus
        # stepped aside for its own task, so the busy colour had been
        # dead since B323. The question is not whether something is
        # running but whether something was ADDED: a worker other than
        # the one from before the click belongs to this click.
        worker = self._worker
        if (worker is not None and worker.isRunning()
                and worker is self._worker_before_click):
            return
        self._busy_buttons.add(button)
        self._apply_busy_style(button, True)
        QTimer.singleShot(0, self._busy_settle)

    def _busy_settle(self) -> None:
        if self._worker is None or not self._worker.isRunning():
            self._release_busy_button()

    def _release_busy_button(self) -> None:
        """Take the busy colour off every button that is still marked.

        A set, not one button (B323): if more than one button ever ends
        up marked, they all go back to normal instead of leaving one
        yellow behind.
        """
        for button in list(getattr(self, "_busy_buttons", ())):
            self._apply_busy_style(button, False)
        self._busy_buttons = set()

    def _apply_busy_style(self, button, busy: bool) -> None:
        if busy:
            color = (self._context.config.theme.button_active or "#f2c200")
            button.setStyleSheet(f"background-color: {color};")
        else:
            button.setStyleSheet("")   # back to theme/default

    def _on_progress(self, done_s: float, total_s: float) -> None:
        if total_s > 0:
            import time as _time

            from . import step_times
            from .test_panel import duration_text
            percent = int(min(100.0, done_s / total_s * 100))
            self._progress.setRange(0, 100)
            self._progress.setValue(percent)
            text_value = t("progress_pct").format(
                pct=percent, done=done_s, total=total_s)
            # v1.0.20: how long it will still take, from the bar itself.
            left = step_times.left_from_progress(
                done_s, total_s, _time.monotonic() - self._phase_start)
            if left is not None:
                text_value = t("progress_left").format(
                    progress=text_value, left=duration_text(left))
            # B278: Video tab mirrors the same progress.
            self._video_progress.setRange(0, 100)
            self._video_progress.setValue(percent)
            self._video_status.setText(text_value)

    def _on_track_progress(self, track: str, done_s: float,
                           total_s: float) -> None:
        """Update the bar of one track (parallel detection, B90)."""
        bar = self._track_bars.get(track)
        if bar is None or total_s <= 0:
            return
        percent = int(min(100.0, done_s / total_s * 100))
        bar.setRange(0, 100)
        bar.setValue(percent)

    def _on_track_done(self, track: str) -> None:
        """Freeze the bar of a finished track at 100% + 'done' (B96)."""
        bar = self._track_bars.get(track)
        if bar is not None:
            bar.setRange(0, 100)
            bar.setValue(100)
        index = {b: i for i, b in enumerate(self._progress_bars)}.get(bar)
        if index is not None:
            self._progress_labels[index].setText(
                t("track_done").format(track=t(track)))

    def _on_message(self, text: str) -> None:
        import time as _time
        self._phase_start = _time.monotonic()
        self._video_status.setText(text)  # B278
        self._log(text)

    def _on_failed(self, text: str) -> None:
        self._set_busy(False)
        self._log(text)
        QMessageBox.warning(self, t("app_title"), text)

    def _log(self, text: str) -> None:
        self._log_view.appendPlainText(text)
        logger.info(t("log_gui"), text)

    def _log_view_only(self, text: str) -> None:
        """Only in the window (B369).

        The worker thread already wrote the line straight to the log
        file - that is the part that survives a crash. Logging it again
        would put every line in the file twice.
        """
        self._log_view.appendPlainText(text)

    def _on_test_result(self, code: str, text: str) -> None:
        """Result of one test action, as soon as it is done (B369)."""
        self._log_view_only(f"--- {code} ---")
        for line in str(text).splitlines():
            self._log_view_only(line)


def _escape_html(text: str) -> str:
    """Make text safe for the HTML display in the list."""
    import html as html_module
    return html_module.escape(text)


# B293: a literally identical copy of this function used to be here. The
# time display now lives in one place (``cluster.format_time``), so that
# the cluster report and the windows in the interface cannot drift apart.
_format_time = cluster_module.format_time


def _waveform_payload(wav_path: Path) -> dict[str, Any]:
    """Compute waveform data of a wav file (in the worker thread)."""
    data, sample_rate = audio_module.load_audio(wav_path)
    return {"peaks": waveform.compute_peaks(data, 2400),
            "duration": data.shape[0] / sample_rate}


def run_gui(context: AppContext) -> int:
    """Start the graphical interface.

    Returns:
        The exit code of the Qt application.
    """
    # On Windows the taskbar otherwise shows the (pythonw) default icon;
    # with an own AppUserModelID it picks the window icon of the app.
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "RoodWitteZangers.KaraokeTool")
        except Exception:  # noqa: BLE001 - nice-to-have
            logger.debug(t("log_appusermodelid_failed"))
    app = QApplication.instance() or QApplication([])
    app.setWindowIcon(_app_icon())          # also on the Windows taskbar
    # v1.0.269 (the owner: a dark mode, on by default)
    from . import dark_mode

    dark_mode.apply(app, dark_mode.is_on(context.paths.config_dir))
    # v1.0.102 (the owner): the program above the work it starts - its
    # rounds run in processes of their own at normal priority
    raise_priority()
    from . import work_queue as _queue

    _queue.ISOLATE_OWN_ROUNDS = True
    # v1.0.103: and C.3's learning
    from . import cdg_survey as _survey

    _survey.LEARN_APART = True
    # v1.0.104: and the look at all the projects (1.5.2) and K.1's lyrics
    from . import apart as _apart

    _apart.ENABLED = True
    # v1.0.157: and the tests of the queue, sharing the lock of the own
    # round with the program
    from . import test_child as _child

    _child.ENABLED = True
    _queue.use_own_round_lock(_queue.queue_for(context).root)
    # v1.0.163: tests that waited for this version
    try:
        from . import self_update as _update

        _update.start_after_update(
            _queue.queue_for(context).root / "commands", __version__)
    except Exception:  # noqa: BLE001 - a start command, never the program
        logger.exception(t("log_update_tests_after"), "-")
    # v1.0.173: yt-dlp up to date, the versions in the log - beside the
    # window; v1.0.311: at every start (the models, ffmpeg and the
    # packages are a monthly task of Claude, not of the program)
    def tools() -> None:
        from . import test_board, tool_updates

        # v1.0.182 (the owner: such actions get a number and show in the
        # window): M.2
        test_board.running("M.2", phase=t("m2_phase"))
        try:
            tool_updates.log_versions(context.paths.config_dir)
        except Exception:  # noqa: BLE001 - a look, never the program
            logger.exception(t("log_tool_update_failed"), "-", "-")
        # v1.0.215: the cards of helpers not known yet
        try:
            from . import helper_cards

            helper_cards.check(context)
        except Exception:  # noqa: BLE001 - a look, never the program
            logger.exception(t("log_tool_update_failed"), "cards", "-")
        finally:
            test_board.done("M.2")

    import threading as _threading

    _threading.Thread(target=tools, daemon=True, name="tools").start()
    # v1.0.304: old work folders of rounds in %TEMP% cleared
    from . import temp_tidy as _temp_tidy

    _temp_tidy.in_background()
    # v1.0.296: the Hugging Face token to every helper without murmel
    from . import hf_login as _hf_login

    _threading.Thread(target=_hf_login.keep_up, args=(context,),
                      daemon=True, name="hf_keep_up").start()
    # v1.0.317: the parts of every helper tried, daily (M.17)
    from . import helper_parts as _helper_parts

    _threading.Thread(target=_helper_parts.keep_up, args=(context,),
                      daemon=True, name="helper_parts").start()
    # v1.0.197: the order of the waiting rounds, put down for the helpers
    try:
        from . import round_order as _round_order

        _round_order.keep_writing(_queue.queue_for(context))
    except Exception:  # noqa: BLE001 - the helpers decide then
        logger.exception(t("log_round_order_failed"))
    # v1.0.198: the register of the discs copied every hour
    try:
        from . import song_db as _song_db

        _song_db.keep_backing_up(context)
    except Exception:  # noqa: BLE001 - a copy, never the program
        logger.exception(t("log_db_backup_failed"), "-", "-")
    # v1.0.215: M.5, the library in step with the folders
    try:
        from . import library as _library

        _library.keep_in_step(context)
    except Exception:  # noqa: BLE001 - the library, never the program
        logger.exception(t("log_library_failed"), "-")
    # v1.0.201: M.3, the program clears up after itself (at the start,
    # then once a day)
    try:
        from . import housekeeping as _housekeeping

        _housekeeping.keep_clearing(context)
    except Exception:  # noqa: BLE001 - clearing up, never the program
        logger.exception(t("log_m3_failed"))
    # v1.0.157: the karaoke media copied to the storage, in a process of
    # its own
    try:
        from . import media_mirror

        media_mirror.start(context.paths.root)
        # v1.0.224: the login is no longer put in the queue as it is (a
        # copy of before goes; modules.storage_login sends it sealed)
        try:
            (_queue.queue_for(context).root / "storage_login.json").unlink()
        except OSError:
            pass
    except Exception:  # noqa: BLE001 - a copy, never the program
        logger.exception(t("log_mirror_start_failed"), "-")
    # v1.0.69: how much memory the program itself holds, in the log
    from . import memory_watch
    memory_watch.start()
    # v1.0.98: how hard the whole computer works (the owner)
    from . import load_watch, work_queue
    load_watch.start(work_queue.own_worker(), context.paths.logs_dir)
    window = MainWindow(context)
    window.show()
    # v1.0.102: where the window hangs, in the log
    try:
        from . import gui_watchdog

        gui_watchdog.start(window)
    except Exception:  # noqa: BLE001 - a watch, never the program
        pass
    return app.exec()


#: Windows: ABOVE_NORMAL_PRIORITY_CLASS.
ABOVE_NORMAL = 0x8000


def raise_priority() -> bool:
    """The program's own process above normal priority (Windows); the
    processes it starts get normal priority."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes

        kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
        return bool(kernel.SetPriorityClass(kernel.GetCurrentProcess(),
                                            ABOVE_NORMAL))
    except Exception:  # noqa: BLE001 - a wish, never a failure
        return False


def load_chip_text(load: dict, fresh_s: float = 180.0) -> str:
    """v1.0.98: "cpu 85% · 12/16 GB · kaart 90%" of a fresh measurement."""
    import time as _time

    if not load or _time.time() - float(load.get("at") or 0) > fresh_s:
        return ""
    parts = []
    if load.get("cpu") is not None:
        parts.append(t("load_chip_cpu").format(cpu=round(load["cpu"])))
    if load.get("ram_mb") and load.get("ram_total_mb"):
        parts.append(t("load_chip_ram").format(
            used=round(load["ram_mb"] / 1024), total=round(
                load["ram_total_mb"] / 1024)))
    if load.get("gpu") is not None:
        parts.append(t("load_chip_gpu").format(gpu=round(load["gpu"])))
    return " · ".join(parts)


def _time_now() -> float:
    import time

    return time.time()


def stopped_chip_text(status: dict) -> str:
    """v1.0.90: "Probook-cpu gestopt 07:12 (stoppen voor)"."""
    import time as _time

    moment = status.get("stopped_at")
    at = _time.strftime("%H:%M", _time.localtime(float(moment))) \
        if isinstance(moment, (int, float)) else "?"
    why = str(status.get("why") or "")
    reason = t(f"helper_stopped_{why}") if why in (
        "stop", "finish", "before", "update", "switch", "ended") else ""
    return t("helper_chip_stopped").format(
        worker=status.get("worker", "?"), at=at,
        why=f" ({reason})" if reason else "")


def own_round_text(statuses, own: str, now: float | None = None,
                   doing: str | None = None) -> str:
    """v1.0.66: what the end of the running bar says: how far this
    computer's own round is (percent and minutes left, or how far past
    what such a round takes here, or how long it runs when that was never
    timed); without an own round, when the first helper is done."""
    import time as _time

    from . import work_queue

    now = _time.time() if now is None else now
    mine = next((st for st in statuses
                 if str(st.get("worker", "")) == own), None)
    found = work_queue.round_progress(mine, now)
    if found is not None:
        job = found["job"][:40]
        if found["share"] is not None:
            return t("own_round_share").format(
                job=job, share=found["share"],
                left=max(1, round(found["left_s"] / 60)))
        if found["over_s"] is not None:
            return t("own_round_over").format(
                job=job, over=max(1, round(found["over_s"] / 60)))
        return t("own_round_running").format(
            job=job, minutes=round(found["elapsed_s"] / 60))
    ends = [float(st["until"]) for st in statuses
            if st.get("state") == "working"
            and isinstance(st.get("until"), (int, float))
            and float(st["until"]) > now]
    # v1.0.90 (the owner): without an own round, what it does instead
    doing = work_queue.doing_now() if doing is None else doing
    if doing:
        if ends:
            return t("own_round_doing_helper").format(
                doing=doing[:200],
                end=_time.strftime("%H:%M", _time.localtime(min(ends))))
        return t("own_round_doing").format(doing=doing[:200])
    if ends:
        return t("own_round_none_helper").format(
            end=_time.strftime("%H:%M", _time.localtime(min(ends))))
    if any(st.get("state") == "working" for st in statuses):
        return t("own_round_none")
    return ""
