"""v1.0.110: the blocks on one row (cut off, the rest in the tooltip), the
status line under the buttons gone, the buttons at their height, numpy's
all-NaN warning of E.8 quiet, a held status file of the start part no
error, and a round for one computer that hung there twice is failed."""
import inspect
import json
import warnings
from pathlib import Path

import numpy as np

from modules import work_queue


def test_a_block_cuts_its_text_and_keeps_it_whole_in_the_tooltip() -> None:
    from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

    from modules.chip_row import add_chip, make_row

    app = QApplication.instance() or QApplication([])
    window = QWidget()
    outer = QVBoxLayout(window)
    row, layout = make_row()
    outer.addWidget(row)
    window.resize(400, 120)
    window.show()
    long_text = "BarWin10-cpu  #92 Frank Lammers - King Van De Camping.mp4" \
        "  since 14:12, done 14:17  cpu 68% - 5/8 GB"
    chips = [add_chip(layout) for _ in range(4)]
    for chip in chips:
        chip.set_chip(long_text, "lane BarWin10-cpu")
    app.processEvents()
    tops = {chip.geometry().y() for chip in chips}
    assert len(tops) == 1, "one row"
    assert all(chip.geometry().right() <= row.width() for chip in chips)
    assert all(chip.text() != long_text and chip.text().endswith("…")
               for chip in chips)
    assert all(long_text in chip.toolTip() and "lane BarWin10-cpu" in
               chip.toolTip() for chip in chips)
    assert chips[0].full_text() == long_text
    window.close()


def test_the_window_uses_one_row_for_both_kinds_of_blocks() -> None:
    from modules import gui

    source = inspect.getsource(gui)
    assert "flow_layout" not in source and "fit_height" not in source
    assert "make_row()" in source
    assert "chip.set_chip(text" in inspect.getsource(
        gui.MainWindow._show_helpers)
    assert not (Path(gui.__file__).parent / "flow_layout.py").exists()


def test_the_status_line_under_the_buttons_is_gone() -> None:
    from modules import gui, translations

    source = inspect.getsource(gui)
    assert "self._status" not in source
    assert "_tick_elapsed" not in source and "_show_elapsed" not in source
    for key in ("busy_phase", "phase_elapsed", "update_waiting_status",
                "memory_high_short"):
        assert key not in translations.TRANSLATIONS["nl"]
        assert key not in translations.TRANSLATIONS["en"]


def test_the_buttons_keep_their_height() -> None:
    from modules import gui

    source = inspect.getsource(gui.MainWindow._build_progress_group)
    assert "container.setSizePolicy(QSizePolicy.Policy.Preferred,\n" \
        "                                QSizePolicy.Policy.Fixed)" in source


def test_e8_says_nothing_about_frequencies_without_loud_karaoke() -> None:
    from modules import difference

    rate = 22050
    tone = np.sin(np.linspace(0, 440 * 2 * np.pi, rate)).astype(np.float32)
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        voice, figures = difference.voice_by_difference(tone, tone * 0.5)
    assert len(voice) == len(tone) and "gain" in figures


def test_a_held_status_file_is_written_at_the_next_look() -> None:
    from private import remote_start

    # v1.0.138: written beside the window (write_status)
    source = inspect.getsource(remote_start.write_status)
    assert "except OSError:" in source.split("_write(folder / STATUS")[1][
        :600]


def test_a_round_for_one_computer_that_hung_twice_fails(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    job = {"id": "j1", "kind": "k", "class": "c:x", "for": "Mini-cpu",
           "label": "compare on Mini-cpu", "payload": {}}
    (queue.claimed / "j1.json").write_text(json.dumps(job))
    assert queue.note_hang(job) == 1
    assert queue.note_hang(job) == 2
    assert work_queue.PINNED_HANGS == 2
    source = inspect.getsource(work_queue._work)
    assert 'queue.note_hang(job) >= PINNED_HANGS' in source
    assert '_text("queue_pinned_hung")' in source
