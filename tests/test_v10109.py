"""v1.0.109: a row of blocks takes the height its blocks need."""
import inspect
from pathlib import Path


def test_a_row_in_a_full_window_takes_the_height_its_blocks_need() -> None:
    """v1.0.109: the next lines of blocks lay under the buttons below."""
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton, \
        QVBoxLayout, QWidget

    from modules.flow_layout import FlowLayout, chip_policy, fit_height

    app = QApplication.instance() or QApplication([])
    window = QWidget()
    outer = QVBoxLayout(window)
    row = QWidget()
    flow = FlowLayout(row)
    outer.addWidget(row)
    for number in range(6):
        outer.addWidget(QPushButton(f"button {number}"))
    window.resize(500, 260)
    window.show()
    app.processEvents()
    for number in range(6):
        chip = QLabel(f"Helper{number}-cpu  #92 a long video.mp4 since 13:19")
        chip_policy(chip)
        flow.addWidget(chip)
        chip.show()
    fit_height(row, flow)
    app.processEvents()
    lowest = max(chip.geometry().bottom() for chip in row.findChildren(QLabel))
    assert row.height() > lowest, "every line of blocks lies inside its row"
    window.close()


def test_both_rows_fit_their_blocks() -> None:
    from modules import gui

    assert "fit_height(self._helper_row, self._helper_layout)" in \
        inspect.getsource(gui.MainWindow._show_helpers)
    assert "fit_height(self._board_row, self._board_layout)" in \
        inspect.getsource(gui.MainWindow._show_board)


def test_the_version_is_109() -> None:
    from modules import __version__

    assert __version__ == "1.0.109"
    root = Path(__file__).resolve().parents[1]
    for name in ("helper_start.bat", "install_helper.bat"):
        assert "HELPER_VERSION=1.0.109" in (root / "helper" / name
                                            ).read_text(encoding="cp1252")
