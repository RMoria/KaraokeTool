"""v1.0.105: the window "Update plannen...": when the installation that
lies ready is to be made - after the own round (as before), after chosen
tests, from a moment, or as soon as no test runs. Everything that is set
must hold; until then the program goes on as usual."""
from __future__ import annotations

import time

from PySide6.QtCore import QDateTime
from PySide6.QtWidgets import (QCheckBox, QDateTimeEdit, QDialog,
                               QDialogButtonBox, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from .translations import t


def build_when(codes, moment: float | None = None,
               idle: bool = False) -> dict:
    """The ``when`` of ``install.json`` for these choices; empty when none
    is set (the installation then waits for the own round only)."""
    when: dict = {}
    codes = [str(code) for code in codes or ()]
    if codes:
        when["after_tests"] = codes
    if moment is not None:
        when["from"] = time.strftime("%Y-%m-%d %H:%M",
                                     time.localtime(moment))
    if idle:
        when["when_idle"] = True
    return when


class UpdatePlanDialog(QDialog):
    """``result_kind`` is ``"plan"``, ``"cancel"`` or ``""``; for a plan
    :meth:`when` has the conditions."""

    def __init__(self, parent, version: str, current: str,
                 running_codes, planned: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("update_plan_title"))
        self.result_kind = ""
        layout = QVBoxLayout(self)
        intro = QLabel(t("update_plan_intro").format(version=version,
                                                     current=current))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self._tests: list[QCheckBox] = []
        codes = list(running_codes or ())
        layout.addWidget(QLabel(t("update_plan_tests") if codes
                                else t("update_plan_no_tests")))
        for code in codes:
            box = QCheckBox(str(code))
            self._tests.append(box)
            layout.addWidget(box)
        row = QHBoxLayout()
        self._from_box = QCheckBox(t("update_plan_from"))
        self._from_edit = QDateTimeEdit(
            QDateTime.currentDateTime().addSecs(3600))
        self._from_edit.setCalendarPopup(True)
        self._from_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        row.addWidget(self._from_box)
        row.addWidget(self._from_edit)
        row.addStretch(1)
        layout.addLayout(row)
        self._idle_box = QCheckBox(t("update_plan_idle"))
        layout.addWidget(self._idle_box)
        buttons = QDialogButtonBox()
        plan = buttons.addButton(t("update_plan_ok"),
                                 QDialogButtonBox.ButtonRole.AcceptRole)
        plan.clicked.connect(self._plan)
        if planned:
            undo = QPushButton(t("update_plan_cancel_planned"))
            undo.clicked.connect(self._cancel_planned)
            buttons.addButton(undo, QDialogButtonBox.ButtonRole.ActionRole)
        close = buttons.addButton(t("update_plan_close"),
                                  QDialogButtonBox.ButtonRole.RejectRole)
        close.clicked.connect(self.reject)
        layout.addWidget(buttons)

    def when(self) -> dict:
        moment = None
        if self._from_box.isChecked():
            moment = float(self._from_edit.dateTime().toSecsSinceEpoch())
        return build_when([box.text() for box in self._tests
                           if box.isChecked()], moment,
                          self._idle_box.isChecked())

    def _plan(self) -> None:
        self.result_kind = "plan"
        self.accept()

    def _cancel_planned(self) -> None:
        self.result_kind = "cancel"
        self.accept()
