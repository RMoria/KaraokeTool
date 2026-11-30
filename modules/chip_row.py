"""v1.0.110: a row of blocks that stays one line (the owner, 3 November:
"de knopjes wel op 1 rij houden, fit to size; de rest van de info kan ik
zien met mouseover"). A block whose text does not fit shows it cut off
with "…", and the whole text is its tooltip.

v1.0.112 (the owner, 4 November, a picture: the helper row ran out of the
window on the right, MiniPC3 out of sight): the row divides its width
itself (:class:`ShareLayout`) instead of a box layout - every block its
own width while there is room, what is too much taken off the widest
first, never wider than the row and never asking the window to be wider.
When even the least width each does not fit, the last blocks give way to
a block "+N" whose tooltip names them."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QSizePolicy, QWidget, QWidgetItem

#: The least width of a block (pixels): a few letters.
LEAST_WIDTH = 48
SPACING = 4


class Chip(QWidget):
    """A block whose text is cut to its width ("…"); the whole text is
    kept (:meth:`full_text`) and shown as tooltip. v1.0.113 (4 November:
    the window stood still 5-6 s seven times in this row): the block
    paints the cut text itself - a new width no longer sets a text, which
    asked the row to divide its width again and again."""

    #: The style sheets of the window give a block a border of 1 and a
    #: padding of 6 (left and right) and 1 (top and bottom).
    PAD_X = 7
    PAD_Y = 2

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._full = ""
        self._tip = ""
        self._hint: tuple | None = None
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def set_chip(self, text: str, tip: str = "") -> None:
        changed = str(text) != self._full
        self._full = str(text)
        self._tip = str(tip)
        self.setToolTip(self._full + (f"\n{self._tip}" if self._tip
                                      and self._tip != self._full else ""))
        if changed:
            self._hint = None
            self.updateGeometry()
            self.update()

    def full_text(self) -> str:
        return self._full

    def text(self) -> str:
        """The text as it shows at this width."""
        room = max(0, self.width() - 2 * self.PAD_X)
        return self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideRight, room)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt's name
        key = (self._full, self.font().key())
        if self._hint is None or self._hint[0] != key:
            metrics = self.fontMetrics()
            self._hint = (key, QSize(
                metrics.horizontalAdvance(self._full) + 2 * self.PAD_X + 2,
                metrics.height() + 2 * self.PAD_Y + 2))
        return self._hint[1]

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(min(LEAST_WIDTH, self.sizeHint().width()),
                     self.sizeHint().height())

    def paintEvent(self, event) -> None:  # noqa: N802
        from PySide6.QtGui import QPainter, QPalette
        from PySide6.QtWidgets import QStyle, QStyleOption

        painter = QPainter(self)
        option = QStyleOption()
        option.initFrom(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget,
                                   option, painter, self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        area = self.rect().adjusted(self.PAD_X, 0, -self.PAD_X, 0)
        painter.drawText(area, int(Qt.AlignmentFlag.AlignVCenter |
                                   Qt.AlignmentFlag.AlignLeft), self.text())
        painter.end()


def share(wanted: list[int], room: int, least: int = LEAST_WIDTH
          ) -> list[int]:
    """The widths of blocks that want ``wanted`` in ``room`` (the spaces
    between them already off): each what it wants while that fits, else
    an equal share for the widest - not under ``least`` unless it wants
    less."""
    widths = [0] * len(wanted)
    left = max(0, room)
    order = sorted(range(len(wanted)), key=lambda k: wanted[k])
    for done, k in enumerate(order):
        fair = left // max(1, len(order) - done)
        widths[k] = min(wanted[k], max(least, fair))
        left -= widths[k]
    return widths


class ShareLayout(QLayout):
    """One line of blocks that never grows wider than its room; the block
    ``more`` ("+N") stands last when not every block fits."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._items: list = []
        self.more: Chip | None = None
        self.setContentsMargins(0, 0, 0, 0)

    # -- what a layout must have ------------------------------------------
    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) \
            else None

    def add_widget(self, widget: QWidget) -> None:
        self.addChildWidget(widget)
        self._items.append(QWidgetItem(widget))
        self.invalidate()

    def _shown(self) -> list:
        return [item for item in self._items
                if item.widget() is not None and not item.widget().isHidden()]

    def sizeHint(self) -> QSize:  # noqa: N802
        shown = self._shown()
        width = sum(item.sizeHint().width() for item in shown) + \
            SPACING * max(0, len(shown) - 1)
        return QSize(width, self._height(shown))

    def minimumSize(self) -> QSize:  # noqa: N802
        # never asks the window to be wider than it is
        return QSize(0, self._height(self._shown()))

    def _height(self, shown) -> int:
        heights = [item.sizeHint().height() for item in shown]
        if self.more is not None:
            heights.append(self.more.sizeHint().height())
        return max(heights or [0])

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        shown = self._shown()
        height = self._height(shown)
        room = rect.width()
        hidden: list[str] = []
        count = len(shown)

        def needs(n: int) -> int:
            return n * LEAST_WIDTH + SPACING * max(0, n - 1)

        if count and needs(count) > room:
            more_width = LEAST_WIDTH + SPACING
            count = max(0, (room - more_width + SPACING) //
                        (LEAST_WIDTH + SPACING))
            hidden = [item.widget().full_text()
                      if isinstance(item.widget(), Chip) else ""
                      for item in shown[count:]]
        widths = share([item.sizeHint().width() for item in shown[:count]],
                       room - SPACING * max(0, count - 1) -
                       ((LEAST_WIDTH + SPACING) if hidden else 0))
        x = rect.x()
        for item, width in zip(shown[:count], widths):
            item.setGeometry(QRect(x, rect.y(), width, height))
            x += width + SPACING
        for item in shown[count:]:
            item.setGeometry(QRect(x, rect.y(), 0, 0))
        if self.more is not None:
            if hidden:
                style = shown[count].widget().styleSheet()
                if self.more.styleSheet() != style:
                    self.more.setStyleSheet(style)
                self.more.set_chip(f"+{len(hidden)}", "\n".join(hidden))
                self.more.setGeometry(QRect(x, rect.y(), LEAST_WIDTH,
                                            height))
                if self.more.isHidden():
                    self.more.show()
            elif not self.more.isHidden():
                self.more.hide()


def make_row() -> tuple[QWidget, ShareLayout]:
    """A row for blocks: one line, the blocks from the left."""
    row = QWidget()
    layout = ShareLayout(row)
    layout.more = Chip(row)
    layout.more.hide()
    row.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    return row, layout


def add_chip(layout: ShareLayout) -> Chip:
    """A new block at the end of the row."""
    chip = Chip()
    layout.add_widget(chip)
    return chip
