"""v1.0.286: a list of messages back at its newest lines.

The owner, 15 December: the scroll bar of the messages and the activity
(the program) and of the helpers' messages goes all the way down again
after five minutes without scrolling - not in other parts such as the
settings. :func:`follow` keeps the time of the last scroll, wheel, click
or key in the list; a timer puts it at the bottom once that is
:data:`IDLE_S` ago. At the bottom it follows new lines as before.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, QTimer

#: Five minutes without scrolling (the owner's choice).
IDLE_S = 300.0
#: How often it looks.
LOOK_MS = 15000

_USER_EVENTS = (QEvent.Type.Wheel, QEvent.Type.MouseButtonPress,
                QEvent.Type.MouseMove, QEvent.Type.KeyPress)


class _Watch(QObject):
    def __init__(self, view, idle_s: float, clock) -> None:
        super().__init__(view)
        self.view = view
        self.idle_s = idle_s
        self.clock = clock
        self.last = clock()
        bar = view.verticalScrollBar()
        bar.actionTriggered.connect(self.touched)
        for part in (view, view.viewport(), bar):
            part.installEventFilter(self)
        self.timer = QTimer(self)
        self.timer.setInterval(LOOK_MS)
        self.timer.timeout.connect(self.look)
        self.timer.start()

    def touched(self, *_args) -> None:
        self.last = self.clock()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt's
        if event.type() in _USER_EVENTS:
            if event.type() != QEvent.Type.MouseMove or event.buttons():
                self.touched()
        return False

    def look(self) -> bool:
        """At the bottom again when nobody scrolled for ``idle_s``."""
        bar = self.view.verticalScrollBar()
        if bar.value() >= bar.maximum():
            return False
        if self.clock() - self.last < self.idle_s:
            return False
        bar.setValue(bar.maximum())
        return True


def follow(view, idle_s: float = IDLE_S, clock=time.monotonic) -> _Watch:
    """``view`` (a text list) back at the bottom after ``idle_s`` without
    scrolling."""
    watch = _Watch(view, idle_s, clock)
    view._scroll_home = watch
    return watch
