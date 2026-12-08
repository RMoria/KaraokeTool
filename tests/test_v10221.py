"""v1.0.221: without a project no sound clusters - the stop buttons get
room and the helpers more lines, wider blocks (with a fallback to the
window as before); a helper shows its own version; a round of a computer
that fell silent (asleep, off) comes back after 10 minutes."""
from __future__ import annotations

import inspect
import json
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_lines_for_the_blocks() -> None:
    from modules.chip_row import SPACING, lines_for

    assert lines_for([100, 100, 100], 400, 4) == 1
    assert lines_for([100, 100, 100], 250, 4) == 2
    assert lines_for([300] * 10, 300, 4) == 4      # at most
    assert lines_for([], 300, 4) == 1
    assert lines_for([100, 100], 200 + SPACING, 1) == 1


def test_one_line_is_the_row_as_before_and_more_lines_stack(qapp) -> None:
    from PySide6.QtCore import QRect

    from modules.chip_row import add_chip, make_row

    row, layout = make_row()
    chips = [add_chip(layout) for _ in range(6)]
    for number, chip in enumerate(chips):
        chip.set_chip(f"Helper-{number}-extra1  K.6 3/9 sinds 10:00")
    layout.setGeometry(QRect(0, 0, 300, 20))
    assert {chip.geometry().y() for chip in chips
            if chip.geometry().width()} == {0}
    one = layout.sizeHint().height()
    layout.lines = 3
    assert layout.sizeHint().height() == 3 * layout.line_height() + 2 * 4
    layout.setGeometry(QRect(0, 0, 900, layout.sizeHint().height()))
    tops = sorted({chip.geometry().y() for chip in chips})
    assert len(tops) == 3 and tops[0] == 0
    assert all(chip.geometry().width() > 100 for chip in chips)
    layout.lines = 1
    assert layout.sizeHint().height() == one


def _context(tmp_path: Path, title: str = ""):
    from dataclasses import replace

    from modules import pipeline
    from modules.config import default_config
    from modules.filesystem import (ProjectPaths, ProjectStore,
                                    ensure_directories)

    paths = ProjectPaths(root=tmp_path, song=title)
    ensure_directories(paths)
    config = default_config()
    config = replace(config, song=replace(config.song, title=title))
    return pipeline.AppContext(paths=paths, config=config,
                               store=ProjectStore(paths.project_file))


def test_without_a_project_no_clusters_and_wide_helpers(qapp, tmp_path):
    from modules import gui

    window = gui.MainWindow(_context(tmp_path))
    window._apply_project_layout()
    assert window._wide_helpers
    assert not window._cluster_fragment_stack.isVisibleTo(window)
    # (4 December, a picture: lines grown in the bar ran over the stop
    # buttons) the helpers go to the place of the clusters, and only the
    # lines that fit in it
    assert window._helper_row.parentWidget() is window._helper_area
    assert window.helper_lines_room() >= 1
    window._context = _context(tmp_path / "p", "Proef")
    window._apply_project_layout()
    home, _index = window._helper_home
    assert window._helper_row.parentWidget() is not window._helper_area
    assert home.indexOf(window._helper_row) >= 0
    assert window._cluster_fragment_stack.isVisibleTo(window) or \
        not window._cluster_fragment_stack.isHidden()
    window.close()


def test_with_a_project_the_window_as_before(qapp, tmp_path) -> None:
    from modules import gui

    window = gui.MainWindow(_context(tmp_path, "Proef"))
    window._apply_project_layout()
    assert not window._wide_helpers
    assert window._helper_layout.lines == 1
    window.close()


def test_the_fallback_is_the_window_as_before(qapp, tmp_path) -> None:
    from modules import gui

    context = _context(tmp_path)
    (Path(context.paths.config_dir)).mkdir(parents=True, exist_ok=True)
    (Path(context.paths.config_dir) / gui.GUI_LAYOUT_FILE).write_text(
        json.dumps({"helpers_wide": False}), encoding="utf-8")
    assert gui.gui_layout(context.paths.config_dir)["helpers_wide"] is False
    window = gui.MainWindow(context)
    window._apply_project_layout()
    assert not window._wide_helpers
    assert window._cluster_fragment_stack.isVisibleTo(window) or \
        not window.isVisible()
    assert not window._cluster_fragment_stack.isHidden()
    window.close()


def test_the_helper_shows_its_own_version() -> None:
    import tools.helper as helper

    source = inspect.getsource(helper)
    assert 'version=__version__' not in source
    assert '"version": __version__' not in source
    assert "or __version__)" not in source.replace(
        'getattr(modules, "HELPER_VERSION", "") or modules.__version__)', "")


def test_a_round_of_a_silent_computer_comes_back_after_ten_minutes(
        tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    job = {"id": "r1", "kind": "x", "label": "K.6 1", "needs": []}
    (queue.claimed / "r1.json").write_text(json.dumps(job))
    (queue.claimed / "r1.alive").write_text(json.dumps(
        {"worker": "EDE-1PY1TM4-cpu", "beat": 3}))
    seen: dict = {}
    now = time.monotonic()
    assert queue.requeue_stale(seen, now) == []
    assert queue.requeue_stale(seen, now + 30) == []
    # still within ten minutes: stays
    assert queue.requeue_stale(seen, now + 50) == []
    back = []
    for step in range(60, 660, 50):
        back += queue.requeue_stale(seen, now + step)
    assert back == ["r1"]
    assert wq.GONE_S == 600.0 < wq.STALE_S
