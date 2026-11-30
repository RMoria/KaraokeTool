"""v1.0.104: the window of "Van een 100%-liedje...": search the songs at
100 % (CDs and KaraFun videos), choose one, and type the parody lines
(or paste them; they are laid on the song's lines one for one)."""
from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QLineEdit,
                               QListWidget, QPlainTextEdit, QVBoxLayout)

from . import from_hundred
from .translations import t

#: The list shows this many hits at most.
SHOW_MAX = 200


class FromHundredDialog(QDialog):
    def __init__(self, parent, items: list[dict]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("from_hundred_title"))
        self._items = items
        self.resize(640, 560)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(t("from_hundred_intro").format(
            count=len(items))))
        self._query = QLineEdit()
        self._query.setPlaceholderText(t("from_hundred_search"))
        self._query.textChanged.connect(self._filter)
        layout.addWidget(self._query)
        self._list = QListWidget()
        layout.addWidget(self._list, stretch=1)
        layout.addWidget(QLabel(t("from_hundred_parody")))
        self._parody = QPlainTextEdit()
        layout.addWidget(self._parody, stretch=1)
        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)
        self._shown: list[dict] = []
        self._filter("")

    def _filter(self, text: str) -> None:
        self._shown = from_hundred.search(self._items, text)[:SHOW_MAX]
        self._list.clear()
        for item in self._shown:
            self._list.addItem(f"{item['name']}  ({item['kind']})")
        if self._shown:
            self._list.setCurrentRow(0)
        self._buttons.button(
            QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self._shown))

    def chosen(self) -> dict | None:
        row = self._list.currentRow()
        return self._shown[row] if 0 <= row < len(self._shown) else None

    def parody_lines(self) -> list[str]:
        return [line for line in self._parody.toPlainText().splitlines()
                if line.strip()]
